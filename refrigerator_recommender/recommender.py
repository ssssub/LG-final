"""Recommendation orchestration: answer JSON, hard filters, recovery, output JSON."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from scoring import BUDGET_BOUNDS, score_products, product_to_json


QUESTION_FLOW = {
    "common_start": ["primary_priority", "budget", "install_type", "space"],
    "built_in": ["built_in_knock_on"],
    "fit_max": ["feature_priority"],
    "freestanding": ["household_storage", "desired_features"],
    "common_late": ["energy_concern"],
}


@dataclass
class RecommendationState:
    answers: dict[str, Any] = field(default_factory=dict)

    def update(self, **kwargs: Any) -> dict[str, Any]:
        self.answers.update({key: value for key, value in kwargs.items() if value is not None})
        return self.to_json()

    def to_json(self) -> dict[str, Any]:
        return dict(self.answers)


def apply_hard_filters(df: pd.DataFrame, answers: dict[str, Any], relax: set[str] | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Apply only hard filters and return the remaining candidates."""
    relax = relax or set()
    filtered = df.copy()
    applied: list[str] = []

    if "budget" not in relax:
        upper = _budget_upper(answers)
        if upper:
            before = len(filtered)
            filtered = filtered[(filtered["price"].isna()) | (filtered["price"] <= upper * 1.2)]
            applied.append(f"budget:{before}->{len(filtered)}")

    if "install_type" not in relax:
        install_type = answers.get("install_type")
        if install_type in {"built_in", "fit_max", "freestanding"}:
            before = len(filtered)
            filtered = filtered[filtered["install_type"] == install_type]
            applied.append(f"install_type:{before}->{len(filtered)}")

    if "space" not in relax:
        width_choice = answers.get("width_choice")
        if width_choice == "under_60":
            before = len(filtered)
            filtered = filtered[(filtered["width_mm"].isna()) | (filtered["width_mm"] <= 600)]
            applied.append(f"width:{before}->{len(filtered)}")
        elif width_choice == "60_90":
            before = len(filtered)
            filtered = filtered[(filtered["width_mm"].isna()) | (filtered["width_mm"] <= 900)]
            applied.append(f"width:{before}->{len(filtered)}")

        depth_choice = answers.get("depth_choice")
        if depth_choice == "under_70":
            before = len(filtered)
            filtered = filtered[(filtered["depth_mm"].isna()) | (filtered["depth_mm"] <= 760)]
            applied.append(f"depth:{before}->{len(filtered)}")

    if "features" not in relax:
        # STEM is the only selected feature that may require a real availability check.
        # Other feature preferences stay soft by design.
        if answers.get("must_have_stem") is True:
            before = len(filtered)
            filtered = filtered[filtered["stem"] == True]
            applied.append(f"stem:{before}->{len(filtered)}")

    return filtered.reset_index(drop=True), applied


def should_skip_to_results(candidates: pd.DataFrame) -> bool:
    return len(candidates) <= 5


def next_question_key(answers: dict[str, Any], candidate_count: int) -> str | None:
    """Return the next question id for a one-question-at-a-time UI."""
    if candidate_count <= 5 and {"budget", "install_type", "width_choice", "depth_choice"} <= set(answers):
        return None

    if "primary_priority" not in answers:
        return "primary_priority"

    priority = answers.get("primary_priority")

    if priority == "budget" and "budget" not in answers:
        return "budget"
    if "install_type" not in answers:
        return "install_type"

    path = answers.get("install_type")

    if priority == "capacity" and path == "freestanding":
        if "household_size" not in answers or "storage_style" not in answers:
            return "household_storage"

    if priority == "feature":
        if path == "built_in" and "built_in_knock_on" not in answers:
            return "built_in_knock_on"
        if path == "fit_max" and "feature_priority" not in answers:
            return "feature_priority"
        if path == "freestanding" and "desired_features" not in answers:
            return "desired_features"

    if "budget" not in answers:
        return "budget"
    if "width_choice" not in answers or "depth_choice" not in answers:
        return "space"

    if path == "built_in":
        if "built_in_knock_on" not in answers:
            return "built_in_knock_on"
        return None
    if path == "fit_max":
        if "feature_priority" not in answers:
            return "feature_priority"
    elif path == "freestanding":
        if "household_size" not in answers or "storage_style" not in answers:
            return "household_storage"
        if "desired_features" not in answers:
            return "desired_features"

    for key in _late_question_order(priority):
        if key not in answers:
            return key
    return None


def _late_question_order(priority: str | None) -> list[str]:
    if priority in {"budget", "capacity", "feature"}:
        return ["energy_concern"]
    return QUESTION_FLOW["common_late"]


def recommend(df: pd.DataFrame, answers: dict[str, Any], top_n: int = 5) -> dict[str, Any]:
    """Return a JSON-ready recommendation response."""
    candidates, applied_filters = apply_hard_filters(df, answers)
    if candidates.empty:
        return {
            "status": "no_candidates",
            "answers": answers,
            "applied_filters": applied_filters,
            "candidate_count": 0,
            "recovery": recovery_strategies(df, answers),
            "top_recommendations": [],
            "all_candidates": [],
        }

    scored = score_products(candidates, answers)
    return {
        "status": "ok",
        "answers": answers,
        "applied_filters": applied_filters,
        "candidate_count": int(len(scored)),
        "top_recommendations": [product_to_json(row) for _, row in scored.head(top_n).iterrows()],
        "all_candidates": [product_to_json(row) for _, row in scored.iterrows()],
    }


def recovery_strategies(df: pd.DataFrame, answers: dict[str, Any]) -> list[dict[str, Any]]:
    strategies = [
        ("budget", "예산 조건 완화하기", "예산 상한을 20% 초과해도 보이도록 완화합니다."),
        ("space", "깊이 조건 완화하기", "벽 밀착/공간 조건을 잠시 풀고 후보를 다시 봅니다."),
        ("install_type", "설치 타입 다시 선택하기", "설치 타입 필터를 풀면 나오는 후보 수를 확인합니다."),
        ("features", "기능 조건 완화하기", "필수 기능 조건을 소프트 선호로 낮춥니다."),
    ]
    output: list[dict[str, Any]] = []
    for key, label, description in strategies:
        recovered, _ = apply_hard_filters(df, answers, relax={key})
        output.append(
            {
                "key": key,
                "label": label,
                "description": description,
                "candidate_count": int(len(recovered)),
            }
        )
    output.append(
        {
            "key": "restart",
            "label": "처음부터 다시 하기",
            "description": "모든 답변을 초기화합니다.",
            "candidate_count": int(len(df)),
        }
    )
    return output


def _budget_upper(answers: dict[str, Any]) -> float | None:
    budget = answers.get("budget")
    if isinstance(budget, dict):
        return budget.get("max")
    if isinstance(budget, (list, tuple)) and len(budget) >= 2:
        return budget[1]
    if budget == "unknown":
        return None
    return BUDGET_BOUNDS.get(budget, (None, None))[1]


def budget_upper_for_ui(answers: dict[str, Any]) -> float | None:
    return _budget_upper(answers)
