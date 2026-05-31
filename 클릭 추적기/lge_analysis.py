from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class LgeMetricSummary:
    session_name: str
    variant: str
    started_at: str
    ended_at: str
    time_to_selection_seconds: float | None
    click_count: int
    detail_visit_count: int
    back_count: int
    condition_edit_count: int
    final_product_name: str
    final_product_url: str
    confidence: int | None
    condition_fulfillment_rate: float | None
    matched_conditions: str
    missing_conditions: str


def summarize_lge_payload(payload: dict[str, Any]) -> LgeMetricSummary:
    events = payload.get("events") or []
    selected_product = payload.get("selectedProduct") or {}
    criteria = [str(item).strip() for item in payload.get("criteria") or [] if str(item).strip()]
    matched = [str(item).strip() for item in selected_product.get("matchedConditions") or [] if str(item).strip()]
    missing = [item for item in criteria if item not in matched]

    started_at = str(payload.get("startedAt") or "")
    ended_at = str(payload.get("endedAt") or "")
    selected_at = str(selected_product.get("selectedAt") or "")
    time_to_selection = _seconds_between(started_at, selected_at) if selected_at else None

    event_types = Counter(str(event.get("type")) for event in events)
    fulfillment_rate = None
    if criteria:
        fulfillment_rate = round((len(matched) / len(criteria)) * 100, 2)

    return LgeMetricSummary(
        session_name=str(payload.get("sessionName") or "lge_session"),
        variant=str(payload.get("variant") or ""),
        started_at=started_at,
        ended_at=ended_at,
        time_to_selection_seconds=time_to_selection,
        click_count=event_types["click"],
        detail_visit_count=event_types["detail_visit"],
        back_count=event_types["back"],
        condition_edit_count=event_types["condition_edit"],
        final_product_name=str(selected_product.get("name") or ""),
        final_product_url=str(selected_product.get("url") or ""),
        confidence=_safe_int(selected_product.get("confidence")),
        condition_fulfillment_rate=fulfillment_rate,
        matched_conditions=", ".join(matched),
        missing_conditions=", ".join(missing),
    )


def _seconds_between(start: str, end: str) -> float | None:
    try:
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((end_dt - start_dt).total_seconds(), 3)


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
