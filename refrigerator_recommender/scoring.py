"""Scoring and match-rate generation for refrigerator recommendations."""

from __future__ import annotations

from typing import Any

import pandas as pd

from utils import feature_names, json_safe, safe_float


BUDGET_BOUNDS = {
    "under_100": (None, 1_000_000),
    "100_200": (1_000_000, 2_000_000),
    "200_300": (2_000_000, 3_000_000),
    "300_400": (3_000_000, 4_000_000),
    "over_400": (4_000_000, None),
}

CAPACITY_RANGES = {
    "one": (200, 400),
    "two": (400, 600),
    "three_four": (600, 800),
    "five_plus": (800, None),
}

FEATURE_WEIGHTS = {
    "stem": 1.5,
    "knock_on": 0.5,
    "fresh_zone": 1.0,
    "ai_saving": 0.5,
    "craft_ice": 1.2,
    "uv_clean_filter": 0.8,
}

DETAIL_KEYS = [
    "budget",
    "install_type",
    "space",
    "capacity",
    "energy",
    "features",
    "storage_context",
    "pain_point",
]


def score_products(df: pd.DataFrame, answers: dict[str, Any]) -> pd.DataFrame:
    """Return products with raw score, match rate, and detail metadata."""
    rows = []
    for _, row in df.iterrows():
        result = score_product(row, answers)
        enriched = row.to_dict()
        enriched.update(result)
        rows.append(enriched)

    columns = list(df.columns) + [
        "score",
        "raw_score",
        "max_possible_score",
        "match_rate",
        "match_label",
        "matched_reasons",
        "partial_reasons",
        "missed_reasons",
        "score_detail",
        "score_details",
        "recommendation_reasons",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)

    scored = pd.DataFrame(rows)
    return scored.sort_values(
        by=["match_rate", "raw_score", "price"],
        ascending=[False, False, True],
        na_position="last",
    ).reset_index(drop=True)


def score_product(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    """Score one product against only the conditions the user actually answered."""
    detail = {
        "budget": _score_budget(row, answers),
        "install_type": _score_install_type(row, answers),
        "space": _score_space(row, answers),
        "capacity": _score_capacity(row, answers),
        "energy": _score_energy(row, answers),
        "features": _score_features(row, answers),
        "storage_context": _score_storage_context(row, answers),
        "pain_point": _score_pain_point(row, answers),
    }

    active = [item for item in detail.values() if item["status"] != "skipped"]
    raw_score = sum(item["score"] for item in active)
    max_possible_score = sum(item["max_score"] for item in active)
    match_rate = (raw_score / max_possible_score * 100) if max_possible_score else None
    match_label = _match_label(match_rate)

    matched_reasons = [item["label"] for item in active if item["status"] == "match"]
    partial_reasons = [item["label"] for item in active if item["status"] == "partial"]
    missed_reasons = [item["label"] for item in active if item["status"] == "miss"]

    # Keep `score` and `score_details` as compatibility aliases for older UI and
    # simulation code. New code should prefer match_rate and score_detail.
    return {
        "score": round(match_rate or 0.0, 3),
        "raw_score": round(raw_score, 3),
        "max_possible_score": round(max_possible_score, 3),
        "match_rate": round(match_rate, 1) if match_rate is not None else None,
        "match_label": match_label,
        "matched_reasons": matched_reasons,
        "partial_reasons": partial_reasons,
        "missed_reasons": missed_reasons,
        "score_detail": _round_detail(detail),
        "score_details": _legacy_score_details(detail),
        "recommendation_reasons": (matched_reasons + partial_reasons + missed_reasons)[:3],
    }


def _detail(score: float, max_score: float, status: str, label: str) -> dict[str, Any]:
    return {
        "score": max(score, 0.0),
        "max_score": max(max_score, 0.0),
        "status": status,
        "label": label,
    }


def _skipped(label: str = "응답하지 않은 조건입니다.") -> dict[str, Any]:
    return _detail(0.0, 0.0, "skipped", label)


def _priority_multiplier(answers: dict[str, Any], category: str) -> float:
    priority = answers.get("primary_priority")
    if priority == "budget" and category == "budget":
        return 1.45
    if priority == "capacity" and category in {"capacity", "storage_context"}:
        return 1.45 if category == "capacity" else 1.15
    if priority == "feature" and category == "features":
        return 1.45
    return 1.0


def _budget_upper(answers: dict[str, Any]) -> float | None:
    budget = answers.get("budget")
    if isinstance(budget, dict):
        return budget.get("max")
    if isinstance(budget, (list, tuple)) and len(budget) >= 2:
        return budget[1]
    if budget == "unknown":
        return None
    return BUDGET_BOUNDS.get(budget, (None, None))[1]


def _budget_bounds(answers: dict[str, Any]) -> tuple[float | None, float | None]:
    budget = answers.get("budget")
    if isinstance(budget, dict):
        return (budget.get("min"), budget.get("max"))
    if isinstance(budget, (list, tuple)) and len(budget) >= 2:
        return (budget[0], budget[1])
    if budget == "unknown":
        return (None, None)
    return BUDGET_BOUNDS.get(budget, (None, None))


def _score_budget(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    lower, upper = _budget_bounds(answers)
    if lower is None and upper is None:
        return _skipped("예산을 정하지 않아 평가에서 제외했어요.")

    multiplier = _priority_multiplier(answers, "budget")
    max_score = 1.0 * multiplier
    price = safe_float(row.get("price"))
    if not price:
        return _detail(0.3 * multiplier, max_score, "partial", "가격 정보가 부족해 예산 적합도는 참고만 해주세요.")
    if lower is not None and price < lower:
        # Lower-priced products remain recommendable, but should not receive the
        # same budget fit as products in the user's selected price class.
        if price >= lower * 0.8:
            return _detail(0.7 * multiplier, max_score, "partial", "선택한 예산대보다 조금 저렴해요.")
        return _detail(0.45 * multiplier, max_score, "partial", "선택한 예산대보다 많이 저렴해 기대한 사양과 다를 수 있어요.")
    if upper is None or price <= upper:
        return _detail(max_score, max_score, "match", "예산 범위 안에 있어요.")
    if price <= upper * 1.2:
        return _detail(0.5 * multiplier, max_score, "partial", "예산을 조금 초과하지만 고려 가능한 범위예요.")
    return _detail(0.0, max_score, "miss", "예산 범위를 많이 벗어나요.")


def _score_install_type(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    selected = answers.get("install_type")
    if selected in {None, "unknown"}:
        return _skipped("설치 타입을 정하지 않아 평가에서 제외했어요.")
    if row.get("install_type") == selected:
        return _detail(1.0, 1.0, "match", "선택한 설치 타입과 맞아요.")
    return _detail(0.0, 1.0, "miss", "선택한 설치 타입과 달라요.")


def _score_space(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    width_choice = answers.get("width_choice")
    depth_choice = answers.get("depth_choice")
    active_width = width_choice not in {None, "unknown", "over_90"}
    active_depth = depth_choice not in {None, "unknown", "over_76"}
    if not active_width and not active_depth:
        return _skipped("설치 공간 조건을 정하지 않아 평가에서 제외했어요.")

    score = 0.0
    max_score = 0.0
    partial = False
    miss = False
    width = safe_float(row.get("width_mm"))
    depth = safe_float(row.get("depth_mm"))

    if active_width:
        max_score += 1.0
        limit = 600 if width_choice == "under_60" else 900
        if width and width <= limit:
            score += 1.0
        else:
            miss = True

    if active_depth:
        max_score += 1.0
        if depth_choice == "under_70":
            if depth and depth <= 760:
                score += 1.0
            else:
                miss = True
        elif depth_choice == "70_76":
            if depth and depth <= 760:
                score += 1.0
            elif depth:
                score += 0.5
                partial = True
            else:
                partial = True

    rate = score / max_score if max_score else 0
    if rate >= 0.99:
        return _detail(score, max_score, "match", "설치 공간 조건과 잘 맞아요.")
    if partial or rate >= 0.5:
        return _detail(score, max_score, "partial", "설치는 가능하지만 일부 공간 조건은 타협이 필요해요.")
    return _detail(score, max_score, "miss", "선택한 설치 공간 조건과는 거리가 있어요.")


def _score_capacity(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    if answers.get("install_type") != "freestanding":
        return _skipped("이 설치 경로에서는 용량 질문을 평가하지 않았어요.")
    household = answers.get("household_size")
    if household not in CAPACITY_RANGES:
        return _skipped("사용 인원을 정하지 않아 용량 평가는 제외했어요.")

    multiplier = _priority_multiplier(answers, "capacity")
    max_score = 1.0 * multiplier
    lower, upper = CAPACITY_RANGES[household]
    total = safe_float(row.get("total_capacity"))
    if not total:
        return _detail(0.0, max_score, "miss", "용량 정보가 부족해요.")
    if total >= lower and (upper is None or total <= upper):
        return _detail(max_score, max_score, "match", "사용 인원에 적합한 용량이에요.")
    if total >= lower * 0.85 and (upper is None or total <= upper * 1.15):
        return _detail(0.55 * multiplier, max_score, "partial", "용량은 다소 타협이 필요해요.")
    return _detail(0.15 * multiplier, max_score, "miss", "권장 용량 범위와는 거리가 있어요.")


def _energy_weight(answers: dict[str, Any]) -> float:
    concern = answers.get("energy_concern")
    return {"high": 1.5, "normal": 1.0, "low": 0.3}.get(concern, 1.0)


def _score_energy(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    if answers.get("energy_concern") in {None, "unknown"}:
        return _skipped("전기요금 중요도를 답하지 않아 평가에서 제외했어요.")

    weight = _energy_weight(answers)
    max_score = 1.0 * weight
    grade = safe_float(row.get("energy_grade"), default=0)
    ai_bonus = 0.1 * weight if bool(row.get("ai_saving")) else 0.0
    if grade == 1:
        score = min(max_score, 1.0 * weight + ai_bonus)
    elif grade == 2:
        score = min(max_score, 0.7 * weight + ai_bonus)
    elif grade == 3:
        score = min(max_score, 0.4 * weight + ai_bonus)
    else:
        score = min(max_score, 0.3 * weight + ai_bonus)

    rate = score / max_score if max_score else 0
    if rate >= 0.85:
        return _detail(score, max_score, "match", "전기요금을 중요하게 본 조건과 잘 맞아요.")
    if rate >= 0.55:
        return _detail(score, max_score, "partial", "에너지 조건은 일부만 만족해요.")
    return _detail(score, max_score, "miss", "전기요금 조건과는 다소 거리가 있어요.")


def _selected_features(answers: dict[str, Any]) -> set[str]:
    selected = set(answers.get("desired_features") or [])
    priority = answers.get("feature_priority")
    if isinstance(priority, list):
        selected.update(item for item in priority if item != "unknown")
    elif priority and priority != "unknown":
        selected.add(priority)
    if answers.get("built_in_knock_on") == "yes":
        selected.add("knock_on")
    selected.discard("none")
    return selected


def _score_features(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    selected = _selected_features(answers)
    if not selected:
        return _skipped("원하는 기능을 선택하지 않아 평가에서 제외했어요.")

    multiplier = _priority_multiplier(answers, "features")
    if "basic" in selected:
        max_score = 0.8 * multiplier
        has_premium = any(bool(row.get(col)) for col in ["stem", "knock_on", "fresh_zone", "craft_ice", "uv_clean_filter"])
        score = 0.8 * multiplier if not has_premium else 0.25 * multiplier
        status = "match" if not has_premium else "partial"
        label = "기본형 선호와 잘 맞아요." if not has_premium else "기본형 선호와는 일부 차이가 있어요."
        return _detail(score, max_score, status, label)

    max_score = sum(FEATURE_WEIGHTS.get(feature, 0.5) for feature in selected) * multiplier
    score = 0.0
    supported = 0
    for feature in selected:
        weight = FEATURE_WEIGHTS.get(feature, 0.5)
        if feature == "craft_ice" and answers.get("storage_style") != "drinks":
            weight *= 0.5
        if bool(row.get(feature)):
            score += weight * multiplier
            supported += 1

    if max_score <= 0:
        return _skipped("선택한 기능이 평가 대상에 없어요.")
    if supported == len(selected):
        return _detail(score, max_score, "match", "선택한 기능을 잘 갖추고 있어요.")
    if supported > 0:
        return _detail(score, max_score, "partial", "선택한 기능 중 일부만 지원해요.")
    return _detail(0.0, max_score, "miss", "선택한 기능과는 거리가 있어요.")


def _score_storage_context(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    if answers.get("install_type") != "freestanding":
        return _skipped("이 설치 경로에서는 보관 방식을 평가하지 않았어요.")
    storage = answers.get("storage_style")
    if storage in {None, "simple"}:
        return _skipped("명확한 보관 맥락이 없어 평가에서 제외했어요.")

    multiplier = _priority_multiplier(answers, "storage_context")
    max_score = 1.0 * multiplier
    total = safe_float(row.get("total_capacity"))
    fridge = safe_float(row.get("fridge_capacity"))
    freezer = safe_float(row.get("freezer_capacity"))

    if storage == "fresh":
        score = 0.0
        if bool(row.get("fresh_zone")):
            score += 0.55
        if fridge >= 450:
            score += 0.45
        score *= multiplier
        if score >= max_score * 0.85:
            return _detail(min(score, max_score), max_score, "match", "신선식품 보관 방식과 잘 맞아요.")
        if score > 0:
            return _detail(min(score, max_score), max_score, "partial", "신선식품 보관 조건은 일부만 맞아요.")
        return _detail(0.0, max_score, "miss", "신선식품 보관 조건과는 거리가 있어요.")

    if storage == "frozen":
        score = min(freezer / 300, 1.0) * multiplier if freezer else 0.0
        if score >= max_score * 0.85:
            return _detail(score, max_score, "match", "냉동식품 보관에 적합한 편이에요.")
        if score >= max_score * 0.5:
            return _detail(score, max_score, "partial", "냉동 보관은 다소 타협이 필요해요.")
        return _detail(score, max_score, "miss", "냉동 보관 조건과는 거리가 있어요.")

    if storage == "drinks":
        score = 0.0
        if bool(row.get("craft_ice")):
            score += 0.6
        if total >= 700:
            score += 0.4
        score *= multiplier
        if score >= max_score * 0.85:
            return _detail(min(score, max_score), max_score, "match", "음료와 주류 보관 맥락에 잘 맞아요.")
        if score > 0:
            return _detail(min(score, max_score), max_score, "partial", "음료 보관 조건은 일부만 맞아요.")
        return _detail(0.0, max_score, "miss", "음료 보관 조건과는 거리가 있어요.")

    return _skipped("명확한 보관 맥락이 없어 평가에서 제외했어요.")


def _score_pain_point(row: pd.Series, answers: dict[str, Any]) -> dict[str, Any]:
    pain = answers.get("pain_point")
    if pain in {None, "none", "design"}:
        return _skipped("불편한 점 조건은 평가에서 제외했어요.")

    if pain == "space":
        score = min(safe_float(row.get("total_capacity")) / 850, 1.0)
        return _status_from_rate(score, 1.0, "공간 부족 고민에 맞는 대용량 제품이에요.", "공간 부족 조건은 일부만 맞아요.", "공간 부족 고민과는 거리가 있어요.")
    if pain == "electricity":
        grade = safe_float(row.get("energy_grade"), default=0)
        score = 1.0 if grade == 1 or bool(row.get("ai_saving")) else 0.6 if grade == 2 else 0.2
        return _status_from_rate(score, 1.0, "전기요금 부담을 줄이는 조건과 잘 맞아요.", "전기요금 조건은 일부만 맞아요.", "전기요금 조건과는 거리가 있어요.")
    if pain == "freezer":
        score = min(safe_float(row.get("freezer_capacity")) / 300, 1.0)
        return _status_from_rate(score, 1.0, "냉동 공간 부족 고민에 잘 맞아요.", "냉동 공간 조건은 일부만 맞아요.", "냉동 공간 고민과는 거리가 있어요.")
    if pain == "odor":
        score = 1.0 if bool(row.get("pure_fresh")) or bool(row.get("uv_clean_filter")) else 0.0
        return _status_from_rate(score, 1.0, "냄새와 위생 관리 조건과 잘 맞아요.", "냄새 관리 조건은 일부만 맞아요.", "냄새 관리 조건과는 거리가 있어요.")
    return _skipped("불편한 점 조건은 평가에서 제외했어요.")


def _status_from_rate(score: float, max_score: float, match: str, partial: str, miss: str) -> dict[str, Any]:
    rate = score / max_score if max_score else 0
    if rate >= 0.85:
        return _detail(score, max_score, "match", match)
    if rate >= 0.45:
        return _detail(score, max_score, "partial", partial)
    return _detail(score, max_score, "miss", miss)


def _match_label(match_rate: float | None) -> str:
    if match_rate is None:
        return "조건을 더 선택해 주세요"
    if match_rate >= 85:
        return "매우 잘 맞아요"
    if match_rate >= 70:
        return "잘 맞아요"
    if match_rate >= 55:
        return "일부 조건이 맞아요"
    return "대안으로 볼 만해요"


def _round_detail(detail: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    rounded = {}
    for key, value in detail.items():
        rounded[key] = {
            "score": round(value["score"], 3),
            "max_score": round(value["max_score"], 3),
            "status": value["status"],
            "label": value["label"],
        }
    return rounded


def _legacy_score_details(detail: dict[str, dict[str, Any]]) -> dict[str, float]:
    return {key: round(value["score"], 3) for key, value in detail.items()}


def product_to_json(row: pd.Series | dict[str, Any]) -> dict[str, Any]:
    data = row.to_dict() if hasattr(row, "to_dict") else dict(row)
    keys = [
        "product_name",
        "model_code",
        "price",
        "total_capacity",
        "fridge_capacity",
        "freezer_capacity",
        "width_mm",
        "depth_mm",
        "height_mm",
        "energy_grade",
        "install_type",
        "door_count",
        "feature_signature",
        "ai_saving",
        "knock_on",
        "stem",
        "fresh_zone",
        "craft_ice",
        "pure_fresh",
        "uv_clean_filter",
        "color",
        "color_options",
        "door_material",
        "door_material_options",
        "door_materials_by_color",
        "model_code_options",
        "model_codes_by_color",
        "variant_count",
        "score",
        "raw_score",
        "max_possible_score",
        "match_rate",
        "match_label",
        "matched_reasons",
        "partial_reasons",
        "missed_reasons",
        "score_detail",
        "score_details",
        "recommendation_reasons",
    ]
    payload = {key: json_safe(data.get(key)) for key in keys}
    if not payload.get("color_options"):
        payload["color_options"] = [payload["color"]] if payload.get("color") else []
    if not payload.get("door_material_options"):
        payload["door_material_options"] = [payload["door_material"]] if payload.get("door_material") else []
    if not payload.get("model_code_options"):
        payload["model_code_options"] = [payload["model_code"]] if payload.get("model_code") else []
    if payload.get("variant_count") is None:
        payload["variant_count"] = 1
    payload["features"] = feature_names(data)
    return payload
