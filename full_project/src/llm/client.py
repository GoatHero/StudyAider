"""
Client for interacting with local LLMs hosted in LM Studio.
Provides connection health checks, model auto-detection, and completion generation.
"""
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Type, TypeVar
import httpx
from openai import OpenAI
from pydantic import BaseModel

from config import (
    DEFAULT_LM_STUDIO_URL, DEFAULT_MODEL_NAME, DEFAULT_TEMPERATURE,
    DEFAULT_MAX_TOKENS, REQUEST_TIMEOUT_SECONDS
)
from src.utils.helpers import extract_json_block

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def normalize_base_url(url: str) -> str:
    """
    Normalizes the user-provided LM Studio URL to ensure it has a scheme
    and points to the OpenAI-compatible /v1 endpoint.
    Returns an empty string if no URL is provided.
    """
    if not url or not url.strip():
        return ""
    
    clean = url.strip().rstrip("/")
    if not clean.startswith("http://") and not clean.startswith("https://"):
        clean = f"http://{clean}"
    
    # If the user omitted /v1, append it
    if not clean.endswith("/v1") and not clean.endswith("/api/v0"):
        clean = f"{clean}/v1"
        
    return clean


def get_root_url(normalized_url: str) -> str:
    """Extracts root server URL without API version prefixes."""
    clean = normalized_url.rstrip("/")
    for prefix in ("/v1", "/api/v0"):
        if clean.endswith(prefix):
            return clean[:-len(prefix)]
    return clean


class LMStudioClient:
    """
    Manages communication with LM Studio's OpenAI-compatible server.
    """
    def __init__(self, base_url: Optional[str] = None, default_model: str = DEFAULT_MODEL_NAME):
        raw_url = base_url if base_url is not None else DEFAULT_LM_STUDIO_URL
        self.base_url = normalize_base_url(raw_url)
        self.root_url = get_root_url(self.base_url) if self.base_url else ""
        self.default_model = default_model
        # OpenAI client requires base_url ending with /v1
        self.client = OpenAI(base_url=self.base_url, api_key="lm-studio") if self.base_url else None

    def check_connection(self) -> Dict[str, Any]:
        """
        Pings LM Studio endpoints to verify server availability and loaded models.
        Tries both /v1/models (OpenAI standard) and /api/v0/models (LM Studio native).
        """
        if not self.base_url:
            return {
                "connected": False,
                "has_model": False,
                "base_url": "",
                "error": "No server URL configured",
                "message": "No LM Studio Server Base URL configured. Enter a server URL (e.g. http://<host>:1234/v1)."
            }

        candidate_endpoints = [
            f"{self.base_url}/models",             # e.g. http://127.0.0.1:1234/v1/models
            f"{self.root_url}/v1/models",           # fallback standard
            f"{self.root_url}/api/v0/models",       # LM Studio 0.3 native API
        ]

        last_error = None
        last_status = None

        for endpoint in candidate_endpoints:
            try:
                with httpx.Client(timeout=3.0) as http_client:
                    resp = http_client.get(endpoint)
                    last_status = resp.status_code
                    if resp.status_code == 200:
                        data = resp.json()
                        model_list = []

                        # Format 1: OpenAI style {"data": [{"id": "..."}, ...]}
                        if isinstance(data, dict) and "data" in data and isinstance(data["data"], list):
                            model_list = [
                                m["id"] for m in data["data"] 
                                if isinstance(m, dict) and "id" in m
                            ]
                        # Format 2: LM Studio native style {"models": [...]}
                        elif isinstance(data, dict) and "models" in data and isinstance(data["models"], list):
                            for m in data["models"]:
                                if isinstance(m, dict):
                                    model_list.append(m.get("id") or m.get("name") or str(m))
                                elif isinstance(m, str):
                                    model_list.append(m)
                        # Format 3: Raw list of models
                        elif isinstance(data, list):
                            for m in data:
                                if isinstance(m, dict) and "id" in m:
                                    model_list.append(m["id"])
                                elif isinstance(m, str):
                                    model_list.append(m)

                        has_model = len(model_list) > 0
                        active_model = model_list[0] if has_model else None

                        if has_model:
                            msg = f"Connected to LM Studio. Active model: {active_model}"
                        else:
                            msg = (
                                "Connected to LM Studio local server, but NO model is currently loaded in memory.\n"
                                "Please select and load a model in LM Studio."
                            )

                        return {
                            "connected": True,
                            "has_model": has_model,
                            "base_url": self.base_url,
                            "working_endpoint": endpoint,
                            "models": model_list,
                            "active_model": active_model,
                            "message": msg
                        }
            except httpx.ConnectError as ce:
                last_error = f"Connection refused to {endpoint}."
            except Exception as e:
                last_error = f"Error querying {endpoint}: {e}"

        # If all candidates failed
        if last_status is not None and last_status != 200:
            return {
                "connected": False,
                "has_model": False,
                "base_url": self.base_url,
                "error": f"HTTP {last_status}",
                "message": (
                    f"LM Studio server reached at '{self.root_url}', but endpoints returned HTTP {last_status}.\n"
                    "Ensure the Local Server is started in LM Studio."
                )
            }

        return {
            "connected": False,
            "has_model": False,
            "base_url": self.base_url,
            "error": last_error or "Connection failed",
            "message": (
                f"Could not connect to LM Studio at '{self.base_url}'.\n"
                f"Details: {last_error}\n\n"
                "Please verify:\n"
                "1. LM Studio is open and a model is loaded.\n"
                "2. The Local Server is started (tab with '<->' icon).\n"
                "3. The Server Base URL is reachable (e.g. http://<host>:<port>/v1)."
            )
        }

    def _resolve_target_model(self, model: Optional[str] = None) -> str:
        """Resolves target model ID, validating server connection and loaded model status."""
        if not self.base_url or self.client is None:
            raise RuntimeError(
                "LM Studio Server Base URL is not configured.\n"
                "Please enter the Server Base URL in the sidebar, pass --url, or set LM_STUDIO_URL."
            )

        target_model = model
        if not target_model or target_model == "auto":
            status = self.check_connection()
            if not status.get("connected"):
                raise RuntimeError(
                    f"Cannot reach LM Studio at '{self.base_url}'.\n"
                    "Please verify that LM Studio is open and the local server is started."
                )
            if not status.get("has_model"):
                raise RuntimeError(
                    "LM Studio's local server is running, but NO model is currently loaded in memory.\n"
                    "Action: In LM Studio, select and load an instruct model into memory, then retry."
                )
            target_model = status["active_model"]
        return target_model

    def generate_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        response_format: Optional[Any] = None
    ) -> str:
        """
        Sends chat completion request to LM Studio with robust response inspection.
        Optionally supports response_format for OpenAI JSON object or JSON schema modes.
        """
        target_model = self._resolve_target_model(model)

        try:
            kwargs: Dict[str, Any] = {
                "model": target_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "timeout": REQUEST_TIMEOUT_SECONDS
            }
            if response_format is not None:
                kwargs["response_format"] = response_format

            response = self.client.chat.completions.create(**kwargs)

            # Check if LM Studio returned an error object inside a 200 OK wrapper
            if getattr(response, "error", None):
                err = response.error
                err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                raise RuntimeError(f"LM Studio Server returned error: {err_msg}")

            # Safe check on choices list
            choices = getattr(response, "choices", None)
            if not choices:
                raise RuntimeError(
                    f"LM Studio returned no completion choices (choices is {choices}).\n"
                    "Possible causes:\n"
                    "1. The model is not fully loaded in LM Studio.\n"
                    "2. The prompt exceeded LM Studio's context window (n_ctx). In LM Studio, try increasing Context Length to 4096 or 8192.\n"
                    f"3. Target model '{target_model}' was ejected from VRAM."
                )

            choice = choices[0]
            if not choice or not getattr(choice, "message", None):
                raise RuntimeError("LM Studio returned an empty message block.")

            content = choice.message.content or ""
            if not content.strip():
                raise RuntimeError(
                    "LM Studio returned an empty text completion. "
                    "Please verify that the model is responding properly in LM Studio's Chat tab."
                )

            return content.strip()

        except RuntimeError:
            raise
        except Exception as e:
            logger.error(f"Error during LM Studio completion: {e}")
            raise RuntimeError(
                f"Failed to generate completion from LM Studio ({target_model}): {e}\n"
                "Please verify that LM Studio's Local Server is active and a model is loaded."
            )

    def generate_structured(
        self,
        messages: List[Dict[str, str]],
        response_format: Type[T],
        model: Optional[str] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> T:
        """
        Generates completions constrained to a Pydantic schema using OpenAI Structured Outputs
        (client.beta.chat.completions.parse).
        Gracefully falls back to json_object mode or resilient JSON extraction if the local server
        does not support strict json_schema grammar.
        """
        target_model = self._resolve_target_model(model)

        # 1. Primary path: OpenAI Structured Outputs beta parse API
        try:
            completion = self.client.beta.chat.completions.parse(
                model=target_model,
                messages=messages,
                response_format=response_format,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT_SECONDS
            )

            if getattr(completion, "error", None):
                err = completion.error
                err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                raise RuntimeError(f"LM Studio Server returned error: {err_msg}")

            choices = getattr(completion, "choices", None)
            if not choices:
                raise RuntimeError(
                    f"LM Studio returned no completion choices for model '{target_model}'.\n"
                    "Please ensure the model is loaded and context window is sufficient."
                )

            choice = choices[0]
            if getattr(choice.message, "refusal", None):
                raise RuntimeError(f"Model refused generation: {choice.message.refusal}")

            # If OpenAI SDK parsed it successfully into the Pydantic model
            if getattr(choice.message, "parsed", None) is not None:
                return choice.message.parsed

            # If choice.message.content is available, validate against the Pydantic model
            content = choice.message.content or ""
            if content.strip():
                return response_format.model_validate_json(content)

        except Exception as e:
            logger.warning(
                f"OpenAI beta.chat.completions.parse encountered issue on LM Studio ({e}). "
                "Attempting fallback to json_object / resilient extraction..."
            )

        # 2. Fallback path 1: Standard chat completion with response_format={"type": "json_object"}
        try:
            raw_text = self.generate_completion(
                messages=messages,
                model=target_model,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"}
            )
            return response_format.model_validate_json(raw_text)
        except Exception as e1:
            logger.warning(f"json_object fallback failed: {e1}. Trying resilient JSON extraction...")

        # 3. Fallback path 2: Standard completion with resilient JSON block extraction
        raw_text = self.generate_completion(
            messages=messages,
            model=target_model,
            temperature=temperature,
            max_tokens=max_tokens
        )
        extracted = extract_json_block(raw_text)
        if extracted is not None:
            if isinstance(extracted, dict):
                return response_format.model_validate(extracted)
            elif isinstance(extracted, list):
                # If a list was returned directly, wrap it into the questions field
                if "questions" in getattr(response_format, "model_fields", {}):
                    return response_format.model_validate({"questions": extracted})

        raise RuntimeError(
            f"Failed to obtain structured output matching {response_format.__name__} from LM Studio ({target_model}).\n"
            f"Raw output snippet: {raw_text[:300]}..."
        )
