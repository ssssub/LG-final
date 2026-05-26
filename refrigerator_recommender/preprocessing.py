"""Data loading and normalization for the refrigerator recommender."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

import pandas as pd

from utils import cm_to_mm, contains_any, parse_bool, parse_number, parse_price


STANDARD_COLUMNS = {
    "product_name": "제품명",
    "model_code": "모델명",
    "price": "판매가",
    "total_capacity": "총용량",
    "fridge_capacity": "냉장용량",
    "freezer_capacity": "냉동용량",
    "width_mm": "너비",
    "depth_mm": "깊이",
    "height_mm": "높이",
    "energy_grade": "에너지등급",
    "install_type": "설치타입",
    "door_count": "도어수",
    "color": "색상",
    "door_material": "도어재질",
    "ai_saving": "AI세이빙모드",
    "knock_on": "노크온",
    "stem": "STEM",
    "fresh_zone": "신선맞춤실",
    "craft_ice": "크래프트아이스",
    "pure_fresh": "퓨어프레시",
    "uv_clean_filter": "UV청정필터",
}

REQUIRED_COLUMNS = [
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
    "color",
    "door_material",
]

OPTIONAL_FEATURE_COLUMNS = [
    "ai_saving",
    "knock_on",
    "stem",
    "fresh_zone",
    "craft_ice",
    "pure_fresh",
    "uv_clean_filter",
]


@dataclass(frozen=True)
class PreprocessSummary:
    total_products: int
    install_type_counts: dict[str, int]
    price_band_counts: dict[str, int]
    depth_band_counts: dict[str, int]
    feature_counts: dict[str, int]


def load_product_file(file_or_path: Any) -> pd.DataFrame:
    """Load a CSV/XLSX product DB from a Streamlit upload or local path."""
    name = getattr(file_or_path, "name", str(file_or_path))
    suffix = Path(name).suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(file_or_path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(file_or_path)
    raise ValueError("csv 또는 xlsx 파일만 업로드할 수 있습니다.")


def standardize_columns(df: pd.DataFrame, column_mapping: dict[str, str | None]) -> pd.DataFrame:
    """Rename user-selected source columns to the internal standard schema."""
    standardized = pd.DataFrame(index=df.index)
    for standard_name in STANDARD_COLUMNS:
        source = column_mapping.get(standard_name)
        if source and source in df.columns:
            standardized[standard_name] = df[source]
        else:
            standardized[standard_name] = None
    return standardized


def preprocess_products(df: pd.DataFrame) -> pd.DataFrame:
    """Clean numeric fields and infer missing recommendation attributes."""
    cleaned = df.copy()

    for col in ["product_name", "model_code", "color", "door_material"]:
        cleaned[col] = cleaned[col].fillna("").astype(str)

    cleaned["price"] = cleaned["price"].apply(parse_price)
    for col in ["total_capacity", "fridge_capacity", "freezer_capacity", "energy_grade", "door_count"]:
        cleaned[col] = cleaned[col].apply(parse_number)
    for col in ["width_mm", "depth_mm", "height_mm"]:
        cleaned[col] = cleaned[col].apply(cm_to_mm)

    cleaned["feature_signature"] = cleaned.apply(_build_feature_signature, axis=1)

    feature_source_text = cleaned["product_name"].fillna("").astype(str) + " " + cleaned["model_code"].fillna("").astype(str)
    for source_col in OPTIONAL_FEATURE_COLUMNS:
        if source_col in cleaned:
            feature_source_text = feature_source_text + " " + cleaned[source_col].fillna("").astype(str)

    feature_rules = {
        "stem": ["stem"],
        "knock_on": ["노크온", "knock", "knockon"],
        "ai_saving": ["ai 세이빙", "ai saving", "aisaving"],
        "fresh_zone": ["신선맞춤실"],
        "craft_ice": ["크래프트", "craft ice", "craftice"],
        "pure_fresh": ["퓨어프레시", "퓨어 프레시", "pure fresh", "purefresh"],
        "uv_clean_filter": ["uv청정", "uv 청정", "uv청정탈취필터", "uv 청정 탈취 필터", "uv clean"],
    }
    for col in OPTIONAL_FEATURE_COLUMNS:
        existing = cleaned[col].apply(parse_bool) if col in cleaned else False
        inferred = feature_source_text.apply(lambda value, keys=feature_rules[col]: contains_any(value, keys))
        cleaned[col] = existing | inferred

    cleaned["install_type"] = cleaned.apply(_normalize_or_infer_install_type, axis=1)
    cleaned["depth_band"] = cleaned["depth_mm"].apply(_depth_band)
    cleaned["price_band"] = cleaned["price"].apply(_price_band)

    return cleaned.reset_index(drop=True)


def consolidate_color_variants(df: pd.DataFrame) -> pd.DataFrame:
    """Merge rows only when every field except color/material/model code matches.

    Price, parsed feature flags, feature signatures, dimensions, and all other
    product attributes remain part of the grouping key. Model codes are excluded
    because LG commonly uses color-specific model codes; they are preserved in
    color-specific option metadata for the result UI.
    """
    if df.empty or "color" not in df.columns:
        return df.copy()

    variant_columns = {
        "color",
        "door_material",
        "model_code",
        "color_options",
        "door_material_options",
        "door_materials_by_color",
        "model_code_options",
        "model_codes_by_color",
        "variant_count",
    }
    group_columns = [col for col in df.columns if col not in variant_columns]
    rows: list[dict] = []

    for _, group in df.groupby(group_columns, dropna=False, sort=False):
        representative = group.iloc[0].to_dict()
        colors = _unique_non_empty(group["color"].tolist())
        door_materials = _unique_non_empty(group["door_material"].tolist()) if "door_material" in group else []
        model_codes = _unique_non_empty(group["model_code"].tolist())
        model_codes_by_color: dict[str, list[str]] = {}
        door_materials_by_color: dict[str, list[str]] = {}

        for color, color_group in group.groupby("color", dropna=False, sort=False):
            color_label = str(color).strip() if pd.notna(color) and str(color).strip() else "색상 정보 없음"
            model_codes_by_color[color_label] = _unique_non_empty(color_group["model_code"].tolist())
            if "door_material" in color_group:
                door_materials_by_color[color_label] = _unique_non_empty(color_group["door_material"].tolist())

        representative["color"] = colors[0] if colors else ""
        representative["door_material"] = door_materials[0] if door_materials else representative.get("door_material", "")
        representative["color_options"] = colors
        representative["door_material_options"] = door_materials
        representative["model_code"] = model_codes[0] if model_codes else representative.get("model_code", "")
        representative["model_code_options"] = model_codes
        representative["model_codes_by_color"] = model_codes_by_color
        representative["door_materials_by_color"] = door_materials_by_color
        representative["variant_count"] = int(len(group))
        rows.append(representative)

    return pd.DataFrame(rows).reset_index(drop=True)


def _unique_non_empty(values: list) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        if pd.isna(value):
            continue
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        output.append(text)
    return output


def _build_feature_signature(row: pd.Series) -> str:
    """Create a strict comparable signature from parsed feature source columns."""
    parts: list[str] = []
    seen: set[str] = set()
    for col in OPTIONAL_FEATURE_COLUMNS:
        value = row.get(col)
        if value is None or pd.isna(value):
            continue
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        parts.extend(_normalize_feature_tokens(text))
    return "|".join(sorted(set(parts)))


def _normalize_feature_tokens(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    if not normalized or normalized in {"0", "false", "없음", "nan", "none"}:
        return []
    tokens = re.split(r"[,/|·]+", normalized)
    return [token.strip() for token in tokens if token.strip()]


def _normalize_or_infer_install_type(row: pd.Series) -> str:
    raw = str(row.get("install_type", "") or "").lower()
    name = f"{row.get('product_name', '')} {row.get('model_code', '')}".lower()
    combined = f"{raw} {name}"

    if any(key in combined for key in ["built", "빌트인", "매립"]):
        return "built_in"
    if any(key in combined for key in ["fit & max", "fit", "max", "맥스", "핏앤맥스"]):
        return "fit_max"
    if any(key in combined for key in ["free", "프리스탠딩", "스탠딩", "일반"]):
        return "freestanding"
    return "freestanding"


def _depth_band(depth_mm: float) -> str:
    if pd.isna(depth_mm):
        return "unknown"
    if depth_mm <= 700:
        return "wall_fit"
    if depth_mm <= 760:
        return "medium_depth"
    return "deep_depth"


def _price_band(price: float) -> str:
    if pd.isna(price):
        return "가격 정보 없음"
    if price < 1_000_000:
        return "100만 원 미만"
    if price < 2_000_000:
        return "100~200만 원"
    if price < 3_000_000:
        return "200~300만 원"
    if price < 4_000_000:
        return "300~400만 원"
    return "400만 원 이상"


def build_summary(df: pd.DataFrame) -> PreprocessSummary:
    feature_counts = {col: int(df[col].fillna(False).sum()) for col in OPTIONAL_FEATURE_COLUMNS}
    return PreprocessSummary(
        total_products=int(len(df)),
        install_type_counts=df["install_type"].value_counts(dropna=False).to_dict(),
        price_band_counts=df["price_band"].value_counts(dropna=False).to_dict(),
        depth_band_counts=df["depth_band"].value_counts(dropna=False).to_dict(),
        feature_counts=feature_counts,
    )
