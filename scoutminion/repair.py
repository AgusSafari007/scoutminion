"""Tolerant repair layer for structured-output validation failures.

Observed with an open-weight model on a custom OpenAI-compatible endpoint
(see README findings): replies arrive wrapped in Markdown fences, prefixed
with the agent name ("scout: ..."), with nulls for optional string fields,
near-miss key names ("title" for "name"), and JSON-native types that drift
from the schema (boolean `solo_allowed`, prose `format`, string amounts).
`AgentOutputValidationError` carries the raw reply text, so a bounded
repair is possible: extract the JSON object span, map key aliases, drop
nulls so schema defaults apply, and coerce types WITHOUT inventing facts
(every coercion is a normalisation of a value the model itself emitted).
Anything still invalid afterwards is rejected.
"""

from __future__ import annotations

import json

from .schema import ListingEntry

_KEY_ALIASES = {"title": "name", "event_name": "name", "deadline": "deadline_iso"}


def extract_json_object(text: str) -> dict | None:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _coerce(data: dict) -> dict:
    out = dict(data)

    solo = out.get("solo_allowed")
    if isinstance(solo, bool):
        out["solo_allowed"] = "yes" if solo else "no"
    elif isinstance(solo, str) and solo.strip().lower() in ("true", "false"):
        out["solo_allowed"] = "yes" if solo.strip().lower() == "true" else "no"

    fmt = out.get("format")
    if isinstance(fmt, str):
        low = fmt.lower()
        if "hybrid" in low:
            out["format"] = "hybrid"
        elif "in-person" in low or "in person" in low or "offline" in low:
            out["format"] = "in-person"
        elif "online" in low or "virtual" in low:
            out["format"] = "online"

    for field in ("entry_fee_usd", "prize_usd"):
        value = out.get(field)
        if isinstance(value, str):
            cleaned = value.replace("$", "").replace(",", "").strip()
            if cleaned.lower() in ("free", "none", ""):
                out[field] = 0.0 if field == "entry_fee_usd" else None
            else:
                try:
                    out[field] = float(cleaned)
                except ValueError:
                    if field == "prize_usd":
                        out[field] = None

    live = out.get("live_presentation_required")
    if isinstance(live, str) and live.strip().lower() in ("true", "false"):
        out["live_presentation_required"] = live.strip().lower() == "true"

    deadline = out.get("deadline_iso")
    if isinstance(deadline, str) and len(deadline) > 10:
        out["deadline_iso"] = deadline[:10]

    return out


def repair_entry(raw_text: str) -> ListingEntry | None:
    data = extract_json_object(raw_text)
    if data is None:
        return None
    for alias, canonical in _KEY_ALIASES.items():
        if canonical not in data and alias in data:
            data[canonical] = data.pop(alias)
    data = {k: v for k, v in data.items() if v is not None}
    try:
        return ListingEntry.model_validate(_coerce(data))
    except Exception:
        return None
