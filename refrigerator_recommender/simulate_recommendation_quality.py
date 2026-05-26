"""Run randomized quality simulations for the refrigerator recommender.

Usage:
    python simulate_recommendation_quality.py --n-runs 100 --seed 42
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

import pandas as pd

from preprocessing import consolidate_color_variants, preprocess_products, standardize_columns
from recommender import recommend


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR.parent / "LG닷컴 DB.xlsx"
DEFAULT_DB_SHEET = "최종 시트"

DEFAULT_DB_MAPPING = {
    "product_name": "제품명",
    "model_code": "제품 코드",
    "price": "판매가",
    "total_capacity": "총 용량",
    "fridge_capacity": "냉장 용량",
    "freezer_capacity": "냉동 용량",
    "width_mm": "제품 너비",
    "depth_mm": "제품 깊이",
    "height_mm": "제품 높이",
    "energy_grade": "에너지 등급",
    "install_type": "설치 타입",
    "door_count": "도어 개수",
    "color": "색상",
    "door_material": "도어 재질",
    "ai_saving": "주요 기능",
    "knock_on": "주요 기능",
    "stem": "주요 기능",
    "fresh_zone": "주요 기능",
    "craft_ice": "주요 기능",
    "pure_fresh": "주요 기능",
    "uv_clean_filter": "주요 기능",
}

BUDGET_CHOICES = [
    {"min": 0, "max": 1_000_000},
    {"min": 1_000_000, "max": 2_000_000},
    {"min": 2_000_000, "max": 3_000_000},
    {"min": 3_000_000, "max": 4_000_000},
    {"min": 4_000_000, "max": None},
    {"min": 0, "max": None},
]
INSTALL_TYPE_CHOICES = ["built_in", "fit_max", "freestanding", "unknown"]
WIDTH_CHOICES = ["under_60", "60_90", "over_90", "unknown"]
DEPTH_CHOICES = ["under_70", "70_76", "over_76", "unknown"]
HOUSEHOLD_CHOICES = ["one", "two", "three_four", "five_plus"]
STORAGE_CHOICES = ["simple", "fresh", "frozen", "drinks"]
FEATURE_CHOICES = ["knock_on", "stem", "ai_saving", "fresh_zone", "craft_ice", "uv_clean_filter"]
FEATURE_PRIORITY_CHOICES = ["fresh_zone", "knock_on", "stem", "uv_clean_filter", "basic", "unknown"]
ENERGY_CHOICES = ["high", "normal", "low"]
PRIMARY_PRIORITY_CHOICES = ["budget", "capacity", "feature"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulate recommendation quality over random user scenarios.")
    parser.add_argument("--n-runs", type=int, default=100, help="Number of random scenarios to run.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH, help="Path to LG product DB xlsx/csv.")
    parser.add_argument("--sheet-name", default=DEFAULT_DB_SHEET, help="Excel sheet name to load.")
    parser.add_argument("--output-dir", type=Path, default=BASE_DIR, help="Directory for output CSV/PNG files.")
    return parser.parse_args()


def load_products(db_path: Path, sheet_name: str) -> pd.DataFrame:
    if not db_path.exists():
        raise FileNotFoundError(f"Product DB not found: {db_path}")

    if db_path.suffix.lower() == ".csv":
        raw = pd.read_csv(db_path)
    else:
        raw = pd.read_excel(db_path, sheet_name=sheet_name)

    mapping = {key: value for key, value in DEFAULT_DB_MAPPING.items() if value in raw.columns}
    standardized = standardize_columns(raw, mapping)
    return consolidate_color_variants(preprocess_products(standardized))


def random_answers(rng: random.Random) -> dict[str, Any]:
    install_type = rng.choice(INSTALL_TYPE_CHOICES)
    storage_context = rng.choice(STORAGE_CHOICES)
    selected_features = random_feature_subset(rng, storage_context)

    answers: dict[str, Any] = {
        "primary_priority": rng.choice(PRIMARY_PRIORITY_CHOICES),
        "budget": dict(rng.choice(BUDGET_CHOICES)),
        "install_type": install_type,
        "width_choice": rng.choice(WIDTH_CHOICES),
        "depth_choice": rng.choice(DEPTH_CHOICES),
        "household_size": rng.choice(HOUSEHOLD_CHOICES),
        "storage_style": storage_context,
        "desired_features": selected_features,
        "energy_concern": rng.choice(ENERGY_CHOICES),
    }

    if install_type == "built_in":
        answers["built_in_knock_on"] = rng.choice(["yes", "no", "unknown"])
    if install_type == "fit_max":
        answers["feature_priority"] = random_feature_priority_subset(rng)

    return answers


def random_feature_subset(rng: random.Random, storage_context: str) -> list[str]:
    choices = FEATURE_CHOICES.copy()
    if storage_context != "drinks" and "craft_ice" in choices:
        # Craft ice is intentionally rarer outside drink-heavy scenarios.
        choices.remove("craft_ice")

    if rng.random() < 0.2:
        return []

    max_count = min(3, len(choices))
    count = rng.randint(0, max_count)
    return rng.sample(choices, count) if count else []


def random_feature_priority_subset(rng: random.Random) -> list[str]:
    if rng.random() < 0.2:
        return []
    if rng.random() < 0.15:
        return ["basic"]
    choices = [choice for choice in FEATURE_PRIORITY_CHOICES if choice not in {"basic", "unknown"}]
    return rng.sample(choices, rng.randint(1, min(3, len(choices))))


def run_one(run_id: int, products: pd.DataFrame, answers: dict[str, Any]) -> dict[str, Any]:
    response = recommend(products, answers, top_n=5)
    top = response.get("top_recommendations") or []
    scores = [safe_float(item.get("raw_score")) for item in top]
    scores = [score for score in scores if score is not None]
    match_rates = [safe_float(item.get("match_rate")) for item in top]
    match_rates = [rate for rate in match_rates if rate is not None]
    match_labels = [item.get("match_label") for item in top if item.get("match_label")]

    return {
        "run_id": run_id,
        "budget": budget_label(answers.get("budget")),
        "install_type": answers.get("install_type"),
        "width_choice": answers.get("width_choice"),
        "depth_choice": answers.get("depth_choice"),
        "household_size": answers.get("household_size"),
        "storage_context": answers.get("storage_style"),
        "selected_features": ",".join(answers.get("desired_features") or []),
        "top1_score": scores[0] if scores else None,
        "top5_avg_score": sum(scores) / len(scores) if scores else None,
        "top5_min_score": min(scores) if scores else None,
        "top5_max_score": max(scores) if scores else None,
        "top1_match_rate": match_rates[0] if match_rates else None,
        "top5_avg_match_rate": sum(match_rates) / len(match_rates) if match_rates else None,
        "top5_min_match_rate": min(match_rates) if match_rates else None,
        "top5_max_match_rate": max(match_rates) if match_rates else None,
        "top1_match_label": match_labels[0] if match_labels else None,
        "number_of_candidates": response.get("candidate_count", 0),
        "number_of_recommended_products": len(top),
        "zero_result": response.get("status") == "no_candidates",
    }


def safe_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def budget_label(value: Any) -> str:
    if isinstance(value, dict):
        lower = value.get("min")
        upper = value.get("max")
        lower_text = f"{int(lower or 0) // 10000}만"
        upper_text = "500만+" if upper is None else f"{int(upper) // 10000}만"
        return f"{lower_text}~{upper_text}"
    return str(value)


def build_summary(results: pd.DataFrame) -> pd.DataFrame:
    non_zero = results[~results["zero_result"]].copy()
    summary = {
        "total_runs": len(results),
        "zero_result_count": int(results["zero_result"].sum()),
        "zero_result_rate": float(results["zero_result"].mean()) if len(results) else 0.0,
        "top1_avg_score": non_zero["top1_score"].mean(),
        "top5_avg_score": non_zero["top5_avg_score"].mean(),
        "top5_avg_score_std": non_zero["top5_avg_score"].std(),
        "top5_avg_score_min": non_zero["top5_avg_score"].min(),
        "top5_avg_score_max": non_zero["top5_avg_score"].max(),
        "top1_avg_match_rate": non_zero["top1_match_rate"].mean(),
        "top5_avg_match_rate": non_zero["top5_avg_match_rate"].mean(),
        "top5_match_rate_std": non_zero["top5_avg_match_rate"].std(),
        "top5_match_rate_min": non_zero["top5_avg_match_rate"].min(),
        "top5_match_rate_max": non_zero["top5_avg_match_rate"].max(),
        "under_55_match_rate": float((non_zero["top5_avg_match_rate"] < 55).mean()) if len(non_zero) else 0.0,
        "over_70_match_rate": float((non_zero["top5_avg_match_rate"] >= 70).mean()) if len(non_zero) else 0.0,
    }
    return pd.DataFrame([summary])


def print_groupby(results: pd.DataFrame, column: str) -> None:
    grouped = (
        results.groupby(column, dropna=False)["top5_avg_score"]
        .agg(["count", "mean", "std", "min", "max"])
        .sort_index()
    )
    print(f"\n[{column}별 Top 5 평균 점수]")
    print(grouped.to_string())

    match_grouped = (
        results.groupby(column, dropna=False)["top5_avg_match_rate"]
        .agg(["count", "mean", "std", "min", "max"])
        .sort_index()
    )
    print(f"\n[{column}별 Top 5 평균 match_rate]")
    print(match_grouped.to_string())


def save_histogram(results: pd.DataFrame, output_path: Path) -> None:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("\nmatplotlib is not installed. Skipping histogram.")
        return

    scores = results["top5_avg_match_rate"].dropna()
    if scores.empty:
        print("\nNo non-empty Top 5 scores. Skipping histogram.")
        return

    plt.figure(figsize=(9, 5))
    plt.hist(scores, bins=25, color="#a50034", alpha=0.82, edgecolor="white")
    plt.title("Top 5 Average Match Rate Distribution")
    plt.xlabel("Top 5 average match_rate")
    plt.ylabel("Frequency")
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()


def main() -> None:
    args = parse_args()
    if args.n_runs < 1:
        raise ValueError("--n-runs must be at least 1")

    rng = random.Random(args.seed)
    products = load_products(args.db_path, args.sheet_name)

    rows = []
    for run_id in range(1, args.n_runs + 1):
        answers = random_answers(rng)
        rows.append(run_one(run_id, products, answers))

    results = pd.DataFrame(rows)
    summary = build_summary(results)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    results_path = args.output_dir / "simulation_results.csv"
    summary_path = args.output_dir / "simulation_summary.csv"
    histogram_path = args.output_dir / "top5_score_distribution.png"

    results.to_csv(results_path, index=False, encoding="utf-8-sig")
    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")
    save_histogram(results, histogram_path)

    print("\n[전체 결과 요약]")
    print(summary.to_string(index=False))
    print("\n[match_label 분포]")
    print(results["top1_match_label"].value_counts(dropna=False).to_string())
    print_groupby(results, "install_type")
    print_groupby(results, "budget")
    print_groupby(results, "depth_choice")
    print(f"\nSaved: {results_path}")
    print(f"Saved: {summary_path}")
    if histogram_path.exists():
        print(f"Saved: {histogram_path}")


if __name__ == "__main__":
    main()
