"""Utility helpers for the LG refrigerator recommender.

The helpers in this module intentionally avoid Streamlit dependencies so the
same recommendation core can later be reused from a FastAPI backend.
"""

from __future__ import annotations

import math
import re
from typing import Any


def parse_price(value: Any) -> float:
    """Convert Korean price strings into KRW numeric values.

    Examples:
    - "1,990,000원" -> 1990000
    - "199만원" -> 1990000
    - "350 만원" -> 3500000
    """
    if value is None:
        return math.nan
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "-"}:
        return math.nan

    is_manwon = "만원" in text or re.search(r"\b만\s*원\b", text)
    cleaned = re.sub(r"[^0-9.]", "", text)
    if not cleaned:
        return math.nan

    try:
        number = float(cleaned)
    except ValueError:
        return math.nan

    if is_manwon:
        return number * 10000

    # Product sheets sometimes store 199 as shorthand for 199만원.
    if number < 10000:
        return number * 10000
    return number


def parse_number(value: Any) -> float:
    """Extract the first numeric value from a mixed string."""
    if value is None:
        return math.nan
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value)
    match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group(0)) if match else math.nan


def cm_to_mm(value: Any) -> float:
    """Normalize a length value to millimeters.

    Values below 100 are treated as centimeters because refrigerator dimensions
    are commonly written as 91.4cm in product data.
    """
    number = parse_number(value)
    if math.isnan(number):
        return math.nan
    return number * 10 if number < 100 else number


def parse_bool(value: Any) -> bool:
    """Parse common Korean/English boolean-like values."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    if text in {"1", "true", "t", "y", "yes", "o", "있음", "유", "지원", "적용"}:
        return True
    if text in {"0", "false", "f", "n", "no", "x", "없음", "무", "미지원", ""}:
        return False
    return any(keyword in text for keyword in ["yes", "true", "있", "지원", "탑재"])


def normalize_text(value: Any) -> str:
    """Return a lowercase search string without crashing on missing values."""
    if value is None:
        return ""
    return str(value).strip().lower()


def contains_any(text: str, keywords: list[str]) -> bool:
    lowered = normalize_text(text)
    return any(keyword.lower() in lowered for keyword in keywords)


def price_label(value: Any) -> str:
    price = parse_price(value)
    if math.isnan(price):
        return "가격 정보 없음"
    return f"{price / 10000:,.0f}만 원"


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number) or math.isinf(number):
        return default
    return number


def feature_names(row: Any) -> list[str]:
    """Build a display list of enabled features from a pandas row/dict."""
    mapping = {
        "ai_saving": "AI 세이빙",
        "knock_on": "노크온",
        "stem": "STEM 직수",
        "fresh_zone": "신선맞춤실",
        "craft_ice": "크래프트 아이스",
        "pure_fresh": "퓨어프레시",
        "uv_clean_filter": "UV 청정 필터",
    }
    names: list[str] = []
    for key, label in mapping.items():
        try:
            enabled = bool(row.get(key, False))
        except AttributeError:
            enabled = False
        if enabled:
            names.append(label)
    return names


def json_safe(value: Any) -> Any:
    """Convert numpy/pandas scalar values into JSON-friendly Python values."""
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            pass
    if isinstance(value, float) and math.isnan(value):
        return None
    return value
