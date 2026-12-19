"""ACARS messages: decoding of the strings carried by the datarefs and of the server replies. No X-Plane here."""

import ast
import json
import re
from typing import Any, Optional

from . import log

Message = dict[str, Any]
# origin ('poll' | 'response'), source callsign, message type, packet
ParsedMessage = tuple[Optional[str], Optional[str], Optional[str], Optional[str]]

# {SOURCE TYPE {PACKET}}
HOPPIE_PATTERN = re.compile(r'\{([^\s]+)\s+([^\s]+)\s+\{(.+?)\}\}', re.DOTALL)


def looks_like_json(raw: str) -> bool:
    """Cheap heuristic: starts with '{' and contains a ':' and a double quote"""
    s = raw.lstrip()
    return s.startswith('{') and ':' in s and '"' in s


def parse_message(raw: str) -> Message:
    """Best-effort decoder for inbox/outbox payloads.

    Tries strict JSON (only if the payload looks like JSON), then a Python literal (legacy clients).
    Returns an empty dict on failure.
    """
    raw = (raw or '').strip()
    if not raw:
        return {}

    if looks_like_json(raw):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass  # fall through

    try:
        value = ast.literal_eval(raw)
        return value if isinstance(value, dict) else {}
    except (ValueError, SyntaxError):
        log.warning("cannot parse message: %r", raw)
        return {}


def format_message(message: Message) -> str:
    """Dict to the JSON string stored in the datarefs"""
    try:
        return json.dumps(message)
    except (TypeError, ValueError):
        return str(message)


def parse_hoppie_message(data: Message) -> ParsedMessage:
    """Split an inbox message ({'poll': ...} or {'response': ...}) in origin, source, type and packet"""
    if 'poll' in data:
        origin = 'poll'
    elif 'response' in data:
        origin = 'response'
    else:
        return None, None, None, None

    raw = data[origin]
    if not raw:
        return origin, None, None, None

    raw = raw.strip()
    if raw == 'ok':
        return origin, None, None, 'ok'

    match = HOPPIE_PATTERN.fullmatch(raw)
    if match:
        return origin, match.group(1), match.group(2), match.group(3).strip()

    # unexpected but non-fatal content
    return origin, None, None, raw


def split_hoppie_poll(raw: str) -> list[str]:
    """Split a poll reply in its `{SOURCE TYPE {PACKET}}` blocks, braces included"""
    return [m.group(0) for m in HOPPIE_PATTERN.finditer(raw or '')]
