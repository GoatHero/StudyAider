"""
Utility functions for text processing, file hashing, JSON extraction,
and UI formatting.
"""
import re
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List


def sanitize_text(text: str) -> str:
    """Cleans up text, removes control characters, and collapses redundant spaces."""
    if not text:
        return ""
    # Replace non-breaking spaces and zero-width spaces
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    # Remove null characters
    text = text.replace("\x00", "")
    # Normalize excessive blank lines (more than 2 to 2)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def compute_file_hash(file_path: Path) -> str:
    """Calculates MD5 hash of a file for cache verification."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_text_hash(text: str) -> str:
    """Calculates MD5 hash of a string."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def extract_json_block(raw_text: str) -> Optional[Any]:
    """
    Robustly extracts and parses JSON from raw LLM output.
    Handles:
      - Markdown code blocks: ```json ... ``` or ``` ... ```
      - JSON arrays [...] or objects {...} embedded in conversational preamble
      - Trailing text or commentary
    """
    if not raw_text:
        return None
    
    clean_str = raw_text.strip()

    # 1. First attempt: Direct parse
    try:
        return json.loads(clean_str)
    except Exception:
        pass

    # 2. Match markdown code block ```json ... ```
    code_block_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", clean_str, re.IGNORECASE)
    if code_block_match:
        candidate = code_block_match.group(1).strip()
        try:
            return json.loads(candidate)
        except Exception:
            pass

    # 3. Locate array bounds [...]
    first_bracket = clean_str.find("[")
    last_bracket = clean_str.rfind("]")
    if first_bracket != -1 and last_bracket > first_bracket:
        candidate = clean_str[first_bracket:last_bracket + 1]
        try:
            return json.loads(candidate)
        except Exception:
            pass

    # 4. Locate object bounds {...}
    first_brace = clean_str.find("{")
    last_brace = clean_str.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidate = clean_str[first_brace:last_brace + 1]
        try:
            return json.loads(candidate)
        except Exception:
            pass

    return None


def format_source_badge(tier: str) -> str:
    """Returns a readable badge string denoting source authority."""
    tier_lower = str(tier).lower()
    if "instructor" in tier_lower:
        return "[Instructor / Professor Material]"
    return "[Student / Peer Notes]"

