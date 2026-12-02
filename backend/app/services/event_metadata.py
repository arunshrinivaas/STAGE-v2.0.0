"""Shared metadata extraction, embedding, and sanitization for STAGE event descriptions."""
import json
import re
from typing import Any, Dict, Optional, Tuple

_STAGE_MODEL_PATTERN = re.compile(
    r"\s*<!--\s*STAGE_MODEL:\s*(.*?)\s*-->",
    re.DOTALL,
)


def extract_and_sanitize_event_metadata(
    raw_description: Optional[str],
) -> Tuple[Dict[str, Any], str]:
    """
    Extracts internal STAGE_MODEL JSON metadata from an event description and
    returns (metadata_dict, sanitized_human_description).

    - Only strips <!-- STAGE_MODEL: {...} --> comments.
    - Preserves unrelated HTML comments and user content.
    - Handles malformed JSON safely without crashing.
    """
    raw = str(raw_description or "")
    meta: Dict[str, Any] = {}

    match = _STAGE_MODEL_PATTERN.search(raw)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                meta = parsed
        except (json.JSONDecodeError, TypeError, ValueError):
            meta = {}

    clean_desc = _STAGE_MODEL_PATTERN.sub("", raw).strip()
    return meta, clean_desc


def sanitize_event_description(raw_description: Optional[str]) -> str:
    """Returns the human-readable description with internal STAGE_MODEL metadata stripped."""
    _, clean_desc = extract_and_sanitize_event_metadata(raw_description)
    return clean_desc


def embed_event_metadata(
    description: Optional[str],
    meta: Dict[str, Any],
) -> str:
    """
    Safely embeds STAGE_MODEL metadata into a description without duplicating or
    corrupting existing metadata tags or unrelated HTML comments.
    """
    _, clean_desc = extract_and_sanitize_event_metadata(description)
    tag = f"<!-- STAGE_MODEL: {json.dumps(meta)} -->"
    if clean_desc:
        return f"{clean_desc}\n{tag}"
    return tag
