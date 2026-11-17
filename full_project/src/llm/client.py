"""
Client for interacting with local LLMs hosted in LM Studio.
Provides connection health checks, model auto-detection, and completion generation.
"""
import logging
from typing import List, Dict, Any, Optional
import httpx
from openai import OpenAI

from config import (
    DEFAULT_LM_STUDIO_URL, DEFAULT_MODEL_NAME, DEFAULT_TEMPERATURE,
    DEFAULT_MAX_TOKENS, REQUEST_TIMEOUT_SECONDS
)

logger = logging.getLogger(__name__)


class LMStudioClient:
    """
    Manages communication with LM Studio's OpenAI-compatible server.
    """
    def __init__(self, base_url: str = DEFAULT_LM_STUDIO_URL, default_model: str = DEFAULT_MODEL_NAME):
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        # LM Studio doesn't require a real API key, but the OpenAI client expects a non-empty string
        self.client = OpenAI(base_url=self.base_url, api_key="lm-studio")

    def check_connection(self) -> Dict[str, Any]:
        """
        Pings LM Studio's /v1/models endpoint to verify if the server is running
        and inspects whether a model is currently loaded in memory.
        """
        models_url = f"{self.base_url}/models"
        try:
            with httpx.Client(timeout=4.0) as http_client:
                resp = http_client.get(models_url)
                if resp.status_code == 200:
                    data = resp.json()
                    raw_data = data.get("data", [])
                    model_list = [
                        m["id"] for m in raw_data 
                        if isinstance(m, dict) and "id" in m
                    ]
                    has_model = len(model_list) > 0
                    active_model = model_list[0] if has_model else None
                    
                    if has_model:
                        msg = f"Connected to LM Studio. Active model: {active_model}"
                    else:
                        msg = (
                            "Connected to LM Studio local server, but NO model is currently loaded in memory.\n"
                        )

                    return {
                        "connected": True,
                        "has_model": has_model,
                        "base_url": self.base_url,
                        "models": model_list,
                        "active_model": active_model,
                        "message": msg
                    }
                else:
                    return {
                        "connected": False,
                        "has_model": False,
                        "base_url": self.base_url,
                        "error": f"Server responded with HTTP {resp.status_code}",
                        "message": f"LM Studio server returned HTTP {resp.status_code} on /v1/models."
                    }
        except httpx.ConnectError:
            return {
                "connected": False,
                "has_model": False,
                "base_url": self.base_url,
                "error": "Connection refused",
                "message": (
                    f"Could not connect to LM Studio at '{self.base_url}'.\n"
                    "Please ensure LM Studio is open, a model is loaded, and the local server is started (Status: Started on port 1234)."
                )
            }
        except Exception as e:
            return {
                "connected": False,
                "has_model": False,
                "base_url": self.base_url,
                "error": str(e),
                "message": f"Connection check failed: {e}"
            }

    def generate_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> str:
        """
        Sends chat completion request to LM Studio with robust response inspection.
        """
        # Determine model to use
        target_model = model
        if not target_model or target_model == "auto":
            status = self.check_connection()
            if not status.get("connected"):
                raise RuntimeError(
                    f"Cannot reach LM Studio at '{self.base_url}'.\n"
                    "Please verify that LM Studio is open and the local server is started on port 1234."
                )
            if not status.get("has_model"):
                raise RuntimeError(
                    "LM Studio's local server is running, but NO model is currently loaded in memory.\n"
                    "Action: In LM Studio, select and load a model (e.g. Qwen 2.5 3B Instruct) into memory, then retry."
                )
            target_model = status["active_model"]

        try:
            response = self.client.chat.completions.create(
                model=target_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT_SECONDS
            )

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
