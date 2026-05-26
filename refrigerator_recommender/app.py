"""Streamlit prototype UI for the LG refrigerator question recommender."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from preprocessing import (
    build_summary,
    consolidate_color_variants,
    preprocess_products,
    standardize_columns,
)
from recommender import apply_hard_filters, budget_upper_for_ui, next_question_key, recommend
from utils import price_label


st.set_page_config(page_title="LG 냉장고 질문 기반 추천 모델", page_icon="LG", layout="wide")

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "LG닷컴 DB.xlsx"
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


OPTION_LABELS = {
    "primary_priority": {
        "budget": "예산",
        "capacity": "용량",
        "feature": "기능",
    },
    "budget": {
        "under_100": "100만 원 미만",
        "100_200": "100~200만 원",
        "200_300": "200~300만 원",
        "300_400": "300~400만 원",
        "over_400": "400만 원 이상",
        "unknown": "잘 모르겠어요",
    },
    "install_type": {
        "built_in": "주방 가구 안에 매립(빌트인)",
        "fit_max": "벽 사이에 딱 맞게 슬림 설치(Fit & Max)",
        "freestanding": "그냥 놓기(프리스탠딩)",
        "unknown": "잘 모르겠어요",
    },
    "width_choice": {
        "under_60": "60cm 이하",
        "60_90": "60~90cm",
        "over_90": "90cm 이상",
        "unknown": "잘 모르겠어요",
    },
    "depth_choice": {
        "under_70": "70cm 이하: 벽 밀착, 냉툭튀 없음",
        "70_76": "70~76cm: 조금 나와도 됨",
        "over_76": "76cm 이상도 괜찮아요",
        "unknown": "잘 모르겠어요",
    },
    "feature_priority": {
        "fresh_zone": "신선맞춤실",
        "knock_on": "노크온",
        "stem": "STEM 직수",
        "basic": "기능 없는 기본형",
        "unknown": "잘 모르겠어요",
    },
    "household_size": {
        "one": "1인",
        "two": "2인",
        "three_four": "3~4인",
        "five_plus": "5인 이상",
    },
    "storage_style": {
        "simple": "심플하게 기본 식재료 위주",
        "fresh": "신선식품을 많이 보관",
        "frozen": "냉동식품/밀키트를 많이 보관",
        "drinks": "음료/주류를 많이 보관",
    },
    "desired_features": {
        "knock_on": "노크온",
        "stem": "STEM 직수",
        "ai_saving": "AI 세이빙 모드",
        "fresh_zone": "신선맞춤실",
        "craft_ice": "구형 얼음(크래프트 아이스)",
        "uv_clean_filter": "UV 청정 필터",
        "none": "특별히 없음",
    },
    "energy_concern": {
        "high": "많이 신경 쓰여요",
        "normal": "보통이에요",
        "low": "별로 신경 안 써요",
    },
    "usage_years": {
        "two_three": "2~3년 정도",
        "five": "5년 정도",
        "ten_plus": "10년 이상",
    },
    "pain_point": {
        "space": "공간이 부족해요",
        "electricity": "전기요금이 부담돼요",
        "freezer": "냉동 공간이 부족해요",
        "odor": "냄새가 신경 쓰여요",
        "design": "디자인이 중요해요",
        "none": "특별히 없음",
    },
    "style_importance": {
        "high": "중요해요",
        "normal": "보통이에요",
        "low": "별로 중요하지 않아요",
    },
}

# User-facing wording override. Internal answer keys stay unchanged so the
# recommender and future API contract remain stable.
OPTION_LABELS["budget"] = {
    "under_100": "100만 원 이하",
    "100_200": "100~200만 원",
    "200_300": "200~300만 원",
    "300_400": "300~400만 원",
    "over_400": "400만 원 이상",
    "unknown": "아직 잘 모르겠어요",
}
OPTION_LABELS["install_type"] = {
    "built_in": "가구 안에 매립해서 딱 맞게 넣고 싶어요 (빌트인)",
    "fit_max": "벽이나 장 사이에 맞춰 슬림하게 놓고 싶어요 (Fit & Max)",
    "freestanding": "일반적인 주방에 놓을 예정이에요 (프리스탠딩)",
    "unknown": "아직 잘 모르겠어요",
}
OPTION_LABELS["width_choice"] = {
    "under_60": "아주 좁은 공간이에요 (너비 60cm 이하)",
    "60_90": "보통 주방 폭 정도예요 (너비 60~90cm)",
    "over_90": "넉넉한 편이에요 (너비 90cm 이상)",
    "unknown": "정확히 모르겠어요",
}
OPTION_LABELS["depth_choice"] = {
    "under_70": "앞으로 튀어나오지 않았으면 해요 (깊이 70cm 이하)",
    "70_76": "조금 나와도 괜찮아요 (깊이 70~76cm)",
    "over_76": "깊이는 크게 상관없어요 (깊이 76cm 이상도 가능)",
    "unknown": "정확히 모르겠어요",
}
OPTION_LABELS["feature_priority"] = {
    "fresh_zone": "김치나 반찬, 신선식품을 잘 보관하고 싶어요 (신선맞춤실)",
    "knock_on": "문을 열지 않고 안을 확인하고 싶어요 (노크온)",
    "stem": "얼음정수기나 직수 기능이 필요해요 (STEM 직수)",
    "uv_clean_filter": "냄새와 위생 관리가 잘 됐으면 좋겠어요 (UV 청정 필터)",
    "basic": "특별한 기능보다 기본형이면 충분해요 (기본형)",
    "unknown": "아직 잘 모르겠어요",
}
OPTION_LABELS["household_size"] = {
    "one": "1인 가구",
    "two": "신혼·2인 가구",
    "three_four": "3~4인 가족",
    "five_plus": "5인 이상 가족",
}
OPTION_LABELS["storage_style"] = {
    "simple": "기본 식재료 위주로 보관해요",
    "fresh": "채소, 과일, 반찬을 많이 보관해요",
    "frozen": "냉동식품이나 밀키트를 자주 먹어요",
    "drinks": "음료나 주류를 많이 보관해요",
}
OPTION_LABELS["desired_features"] = {
    "knock_on": "문을 열지 않고 안을 확인하고 싶어요 (노크온)",
    "stem": "얼음정수기나 직수 기능이 필요해요 (STEM 직수)",
    "ai_saving": "전기 사용량을 줄이는 데 도움을 받고 싶어요 (AI 세이빙)",
    "fresh_zone": "김치나 반찬, 신선식품을 잘 보관하고 싶어요 (신선맞춤실)",
    "craft_ice": "음료에 넣기 좋은 구형 얼음이 있으면 좋겠어요 (크래프트 아이스)",
    "uv_clean_filter": "냄새와 위생 관리가 잘 됐으면 좋겠어요 (UV 청정 필터)",
    "none": "특별한 기능보다 기본형이면 충분해요 (기본형)",
}


def init_state() -> None:
    defaults = {
        "raw_df": None,
        "products_df": None,
        "answers": {},
        "answer_steps": [],
        "editing_question": None,
        "mapping_done": False,
        "show_results": False,
        "default_db_loaded": False,
        "default_db_load_error": None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def app_style() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #f7f7f8;
        }
        .main .block-container {
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1180px;
        }
        [data-testid="stSidebar"] {
            background: #ffffff;
            border-right: 1px solid #eeeeee;
        }
        .lg-hero {
            background-color: white;
            padding: 32px;
            border-radius: 24px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.06);
            margin-bottom: 24px;
        }
        .lg-hero h1 {
            font-size: 2.15rem;
            margin-bottom: 0.45rem;
            letter-spacing: 0;
            color: #20263a;
        }
        .subtle {
            color: #6b7280;
            font-size: 0.98rem;
        }
        .question-card {
            background-color: white;
            padding: 32px;
            border-radius: 24px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.06);
            margin-bottom: 24px;
        }
        .metric-strip {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.75rem;
            margin: 1rem 0;
        }
        .soft-box {
            border: 1px solid #e5e5e8;
            border-radius: 24px;
            padding: 1.25rem;
            background: #fff;
            box-shadow: 0 4px 18px rgba(0,0,0,0.05);
        }
        .product-card {
            background-color: white;
            padding: 28px;
            border-radius: 24px;
            box-shadow: 0 4px 18px rgba(0,0,0,0.08);
            margin-bottom: 20px;
            border: 1px solid #eeeeee;
        }
        .score-badge {
            display: inline-block;
            padding: 6px 12px;
            border-radius: 999px;
            background-color: #a50034;
            color: white;
            font-size: 13px;
            font-weight: 700;
        }
        .badge {
            display: inline-block;
            padding: 6px 12px;
            border-radius: 999px;
            background-color: #f1f3f5;
            font-size: 13px;
            margin-right: 6px;
            color: #374151;
        }
        .score {
            font-size: 28px;
            font-weight: 700;
        }
        div[data-testid="stMetricValue"],
        div[data-testid="stMetricValue"] > div {
            font-size: 1.75rem !important;
            line-height: 1.25 !important;
            font-weight: 700 !important;
        }
        div[data-testid="stMetricLabel"] p {
            font-size: 0.95rem !important;
        }
        div[data-testid="stAlert"] {
            border-radius: 18px;
        }
        div[data-testid="stExpander"] {
            background-color: white;
            border-radius: 18px;
            border: 1px solid #eeeeee;
            box-shadow: 0 2px 10px rgba(0,0,0,0.04);
        }
        .stButton > button {
            border-radius: 14px;
            padding: 0.65rem 1.05rem;
            font-weight: 700;
        }
        .stRadio, .stMultiSelect, .stSelectbox {
            background-color: transparent;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def label_for(key: str, value: Any) -> str:
    if key == "budget" and isinstance(value, dict):
        lower = value.get("min")
        upper = value.get("max")
        lower_text = price_label(lower) if lower is not None else "제한 없음"
        upper_text = "500만 원 이상" if upper is None else price_label(upper)
        return f"{lower_text} ~ {upper_text}"
    if isinstance(value, list):
        return ", ".join(OPTION_LABELS.get(key, {}).get(item, str(item)) for item in value)
    return OPTION_LABELS.get(key, {}).get(value, str(value))


def main() -> None:
    init_state()
    app_style()
    load_default_db_if_available()
    render_header()
    render_sidebar()

    if st.session_state.products_df is None:
        render_default_db_error()
        return
    render_recommender()


def render_header() -> None:
    st.markdown(
        """
        <div class="lg-hero">
          <h1>LG 냉장고 질문 기반 추천 모델</h1>
          <div class="subtle">기본 LG닷컴 냉장고 DB를 기준으로 몇 가지 질문에 답하면, 조건 필터와 적합도 기반 추천을 함께 보여드립니다.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> None:
    with st.sidebar:
        st.subheader("현재 선택 조건")
        answers = st.session_state.answers
        if not answers:
            st.caption("아직 선택한 조건이 없습니다.")
        else:
            st.caption("선택한 조건을 누르면 해당 질문으로 돌아갑니다.")
            render_answer_edit_buttons()

        st.divider()
        if st.button("처음부터 다시 시작", use_container_width=True):
            st.session_state.answers = {}
            st.session_state.answer_steps = []
            st.session_state.editing_question = None
            st.session_state.show_results = False
            st.rerun()


def render_answer_edit_buttons() -> None:
    answers = st.session_state.answers
    steps = st.session_state.answer_steps or [[key] for key in answers if key != "must_have_stem"]
    rendered_any = False

    for idx, keys in enumerate(steps):
        visible_keys = [key for key in keys if key in answers and key != "must_have_stem"]
        if not visible_keys:
            continue
        rendered_any = True
        title = _step_title(visible_keys)
        value = _step_value(visible_keys)
        if st.button(f"{title}: {value}", key=f"edit_step_{idx}_{'_'.join(visible_keys)}", use_container_width=True):
            if st.session_state.answer_steps:
                edit_from_answer_step(idx)
            else:
                for key in visible_keys:
                    st.session_state.answers.pop(key, None)
                st.session_state.editing_question = _question_key_for_step(visible_keys)
                st.session_state.show_results = False
                st.rerun()

    if not rendered_any:
        for idx, (key, value) in enumerate(answers.items()):
            if key == "must_have_stem":
                continue
            if st.button(f"{_answer_title(key)}: {label_for(key, value)}", key=f"edit_answer_{idx}_{key}", use_container_width=True):
                st.session_state.answers.pop(key, None)
                st.session_state.editing_question = _question_key_for_step([key])
                st.session_state.show_results = False
                st.rerun()


def edit_from_answer_step(step_index: int) -> None:
    steps = st.session_state.answer_steps or []
    if not steps:
        return

    step_keys = steps[step_index]
    for key in step_keys:
        st.session_state.answers.pop(key, None)

    st.session_state.editing_question = _question_key_for_step(step_keys)
    st.session_state.show_results = False
    st.rerun()


def _question_key_for_step(keys: list[str]) -> str:
    key_set = set(keys)
    if key_set == {"width_choice", "depth_choice"}:
        return "space"
    if key_set == {"household_size", "storage_style"}:
        return "household_storage"
    mapping = {
        "primary_priority": "primary_priority",
        "budget": "budget",
        "install_type": "install_type",
        "built_in_knock_on": "built_in_knock_on",
        "feature_priority": "feature_priority",
        "desired_features": "desired_features",
        "energy_concern": "energy_concern",
        "usage_years": "usage_years",
        "pain_point": "pain_point",
        "style_importance": "style_importance",
    }
    return mapping.get(keys[0], keys[0])


def _step_title(keys: list[str]) -> str:
    if set(keys) == {"width_choice", "depth_choice"}:
        return "설치 공간"
    if set(keys) == {"household_size", "storage_style"}:
        return "사용 인원/보관 방식"
    return _answer_title(keys[0])


def _step_value(keys: list[str]) -> str:
    values = []
    for key in keys:
        if key in st.session_state.answers:
            values.append(label_for(key, st.session_state.answers[key]))
    return " / ".join(values)


def load_default_db_if_available() -> None:
    """Preload the provided LG.com DB so users can start classification directly."""
    if st.session_state.products_df is not None:
        return
    if not DEFAULT_DB_PATH.exists():
        st.session_state.default_db_load_error = f"기본 DB 파일을 찾을 수 없습니다: {DEFAULT_DB_PATH}"
        return

    try:
        raw_df = pd.read_excel(DEFAULT_DB_PATH, sheet_name=DEFAULT_DB_SHEET)
        mapping = {key: value for key, value in DEFAULT_DB_MAPPING.items() if value in raw_df.columns}
        standardized = standardize_columns(raw_df, mapping)
        products = consolidate_color_variants(preprocess_products(standardized))
    except Exception as exc:
        st.session_state.default_db_load_error = str(exc)
        return

    st.session_state.raw_df = raw_df
    st.session_state.products_df = products
    st.session_state.mapping_done = True
    st.session_state.default_db_loaded = True
    st.session_state.default_db_load_error = None


def render_default_db_error() -> None:
    st.error("기본 LG닷컴 DB를 불러오지 못했습니다.")
    st.caption("이 앱은 업로드 방식이 아니라 지정된 엑셀 DB를 반드시 사용하도록 설정되어 있습니다.")
    st.code(str(DEFAULT_DB_PATH))
    if st.session_state.default_db_load_error:
        st.warning(st.session_state.default_db_load_error)


def render_summary(products: pd.DataFrame) -> None:
    summary = build_summary(products)
    st.subheader("전처리 결과 요약")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("전체 제품 수", f"{summary.total_products:,}")
    c2.metric("설치타입 종류", f"{len(summary.install_type_counts)}")
    c3.metric("가격대 종류", f"{len(summary.price_band_counts)}")
    c4.metric("깊이 구간 종류", f"{len(summary.depth_band_counts)}")

    col1, col2 = st.columns(2)
    col1.write("설치타입별 제품 수")
    col1.dataframe(pd.Series(summary.install_type_counts, name="제품 수"), use_container_width=True)
    col2.write("주요 기능별 제품 수")
    col2.dataframe(pd.Series(summary.feature_counts, name="제품 수"), use_container_width=True)

    col3, col4 = st.columns(2)
    col3.write("가격대별 제품 수")
    col3.dataframe(pd.Series(summary.price_band_counts, name="제품 수"), use_container_width=True)
    col4.write("깊이 구간별 제품 수")
    col4.dataframe(pd.Series(summary.depth_band_counts, name="제품 수"), use_container_width=True)


def render_recommender() -> None:
    products = st.session_state.products_df
    answers = st.session_state.answers
    candidates, _ = apply_hard_filters(products, answers)

    if st.session_state.default_db_loaded and not answers and not st.session_state.show_results:
        st.success(f"기본 DB `{DEFAULT_DB_PATH.name}`가 이미 입력되었습니다. 바로 질문에 답하면서 분류를 진행할 수 있습니다.")
        with st.expander("기본 DB 전처리 요약 보기"):
            render_summary(products)

    if st.session_state.show_results:
        render_results(products, answers)
        return

    question_key = st.session_state.editing_question or next_question_key(answers, len(candidates))
    if question_key is None:
        st.session_state.show_results = True
        st.rerun()

    render_progress_status(products, candidates, answers)
    if len(candidates) == 0:
        render_no_candidates(products, answers)
        return

    render_question(question_key)


def render_progress_status(products: pd.DataFrame, candidates: pd.DataFrame, answers: dict[str, Any], complete: bool = False) -> None:
    total_steps = max(len(_expected_question_steps(answers)), 1)
    answered_steps = total_steps if complete else _answered_step_count(answers)
    progress = min(answered_steps / total_steps, 1.0)

    st.progress(progress)
    col1, col2, col3 = st.columns(3)
    col1.metric("진행률", f"{int(progress * 100)}%")
    col2.metric("현재 후보 제품", f"{len(candidates):,}개")
    col3.metric("전체 DB 제품", f"{len(products):,}개")
  


def _expected_question_steps(answers: dict[str, Any]) -> list[list[str]]:
    steps = [["primary_priority"], ["budget"], ["install_type"], ["width_choice", "depth_choice"]]
    path = answers.get("install_type")
    if path == "built_in":
        steps.append(["built_in_knock_on"])
    elif path == "fit_max":
        steps.extend([["feature_priority"], ["energy_concern"]])
    elif path == "freestanding":
        steps.extend([["household_size", "storage_style"], ["desired_features"], ["energy_concern"]])
    else:
        steps.append(["energy_concern"])
    return steps


def _answered_step_count(answers: dict[str, Any]) -> int:
    count = 0
    for step in _expected_question_steps(answers):
        if all(key in answers for key in step):
            count += 1
    return count


def render_question(question_key: str) -> None:
    renderers = {
        "primary_priority": question_primary_priority,
        "budget": question_budget,
        "install_type": question_install_type,
        "space": question_space,
        "built_in_knock_on": question_built_in_knock_on,
        "feature_priority": question_feature_priority,
        "household_storage": question_household_storage,
        "desired_features": question_desired_features,
        "energy_concern": question_energy_concern,
        "usage_years": question_usage_years,
        "pain_point": question_pain_point,
        "style_importance": question_style_importance,
    }
    st.markdown('<div class="question-card">', unsafe_allow_html=True)
    renderers[question_key]()
    render_question_back_button()
    render_stop_early_button()
    st.markdown("</div>", unsafe_allow_html=True)


def render_question_back_button() -> None:
    if not st.session_state.answer_steps:
        return
    if st.button("이전 질문으로 돌아가기", use_container_width=True):
        go_back_one_question()


def go_back_one_question() -> None:
    if not st.session_state.answer_steps:
        return
    last_step = st.session_state.answer_steps.pop()
    for key in last_step:
        st.session_state.answers.pop(key, None)
    st.session_state.show_results = False
    st.rerun()


def render_stop_early_button() -> None:
    st.divider()
    if st.button("여기서 그만하고 결과 보기", use_container_width=True):
        stop_early_warning_dialog()


@st.dialog("아직 질문이 남아 있어요")
def stop_early_warning_dialog() -> None:
    st.warning(
        "지금 결과를 보면 아직 반영되지 않은 조건이 있어 추천이 정확하지 않을 수 있습니다."
    )
    st.caption("그래도 현재까지 선택한 답변만으로 Top 5 추천 결과를 계산합니다.")
    col1, col2 = st.columns(2)
    if col1.button("계속 질문에 답하기", use_container_width=True):
        st.rerun()
    if col2.button("결과 보기", type="primary", use_container_width=True):
        st.session_state.show_results = True
        st.rerun()


def save_answers(**kwargs: Any) -> None:
    changed_keys = [key for key in kwargs if st.session_state.answers.get(key) != kwargs[key]]
    if changed_keys and not st.session_state.editing_question:
        st.session_state.answer_steps.append(changed_keys)
    elif changed_keys:
        _replace_answer_step(changed_keys)
    st.session_state.answers.update(kwargs)
    st.session_state.editing_question = None
    products = st.session_state.products_df
    candidates, _ = apply_hard_filters(products, st.session_state.answers)
    if len(candidates) <= 5 and {"budget", "install_type", "width_choice", "depth_choice"} <= set(st.session_state.answers):
        st.session_state.show_results = True
    st.rerun()


def _replace_answer_step(changed_keys: list[str]) -> None:
    changed_set = set(changed_keys)
    for idx, step in enumerate(st.session_state.answer_steps):
        if set(step) == changed_set:
            st.session_state.answer_steps[idx] = changed_keys
            return
    st.session_state.answer_steps.append(changed_keys)


def question_primary_priority() -> None:
    st.subheader("냉장고를 볼 때 가장 중요하게 보는 것은 무엇인가요?")
    choice = st.radio(
        "가장 중요한 기준",
        list(OPTION_LABELS["primary_priority"].keys()),
        format_func=lambda x: OPTION_LABELS["primary_priority"][x],
        label_visibility="collapsed",
    )
    st.caption("선택한 기준에 따라 이후 질문 순서와 추천 점수 가중치가 달라집니다.")
    if st.button("다음", type="primary"):
        save_answers(primary_priority=choice)


def question_budget() -> None:
    st.subheader("예산은 어느 정도로 생각하고 계신가요?")
    st.caption("(기존 키워드: 예산, 최소/최대 가격)")
    products = st.session_state.products_df
    min_budget_manwon = 0
    if products is not None and "price" in products:
        valid_prices = pd.to_numeric(products["price"], errors="coerce").dropna()
        if not valid_prices.empty:
            min_budget_manwon = int(valid_prices.min() // 200_000 * 20)
    slider_max_manwon = 500
    min_budget_manwon = max(0, min(min_budget_manwon, slider_max_manwon))

    current = st.session_state.answers.get("budget")
    if isinstance(current, dict):
        current_min = int((current.get("min") or min_budget_manwon * 10_000) // 10_000)
        current_max = int((current.get("max") or slider_max_manwon * 10_000) // 10_000)
    else:
        current_min, current_max = min_budget_manwon, slider_max_manwon
    current_min = max(min_budget_manwon, min(current_min, slider_max_manwon))
    current_max = max(current_min, min(current_max, slider_max_manwon))

    selected_min_manwon, selected_max_manwon = st.slider(
        "예산 범위",
        min_value=min_budget_manwon,
        max_value=slider_max_manwon,
        value=(current_min, current_max),
        step=20,
        format="%d만 원",
    )
    selected_min = selected_min_manwon * 10_000
    selected_max = selected_max_manwon * 10_000
    upper_text = "500만 원 이상" if selected_max_manwon >= slider_max_manwon else price_label(selected_max)
    st.markdown(
        f'<div class="subtle" style="display:flex;justify-content:space-between;margin-top:-4px;font-size:16px;font-weight:700;">'
        f'<span>최소 {price_label(selected_min)}</span><span>최대 {upper_text}</span></div>',
        unsafe_allow_html=True,
    )
    st.caption("최소 예산보다 낮은 제품은 제외하지 않고, 기대 가격대보다 낮은 제품으로 보아 적합도에서 낮게 반영합니다.")
    if st.button("다음", type="primary"):
        budget = {
            "min": int(selected_min),
            "max": None if selected_max_manwon >= slider_max_manwon else int(selected_max),
        }
        save_answers(budget=budget)


def question_install_type() -> None:
    st.subheader("주방 공간은 어떤 형태인가요?")
    st.caption("(기존 키워드: 설치 타입)")
    choice = st.radio("설치 타입", list(OPTION_LABELS["install_type"].keys()), format_func=lambda x: OPTION_LABELS["install_type"][x], label_visibility="collapsed")
    if st.button("다음", type="primary"):
        save_answers(install_type=choice)


def question_space() -> None:
    st.subheader("냉장고를 둘 공간은 여유가 있는 편인가요?")
    st.caption("(기존 키워드: 설치 공간, 너비, 깊이)")
    col1, col2 = st.columns(2)
    width = col1.radio("너비", list(OPTION_LABELS["width_choice"].keys()), format_func=lambda x: OPTION_LABELS["width_choice"][x])
    depth = col2.radio("깊이", list(OPTION_LABELS["depth_choice"].keys()), format_func=lambda x: OPTION_LABELS["depth_choice"][x])
    st.caption("70cm 이하를 선택하면 760mm 이하 제품만 남깁니다. 70~76cm는 깊은 제품에 패널티를 줍니다.")
    if st.button("다음", type="primary"):
        save_answers(width_choice=width, depth_choice=depth)


def question_built_in_knock_on() -> None:
    st.subheader("문을 열지 않고 안을 확인하는 기능이 필요하신가요?")
    st.caption("(기존 키워드: 노크온)")
    choice = st.radio("노크온", ["yes", "no", "unknown"], format_func=lambda x: {"yes": "필요해요", "no": "없어도 괜찮아요", "unknown": "잘 모르겠어요"}[x], label_visibility="collapsed")
    st.caption("빌트인 경로에서는 에너지 등급 질문과 용량 질문을 건너뜁니다.")
    if st.button("결과 보기", type="primary"):
        save_answers(built_in_knock_on=choice)


def question_feature_priority() -> None:
    st.subheader("냉장고에서 꼭 있었으면 하는 기능이 있나요?")
    st.caption("(기존 키워드: 신선맞춤실, 노크온, STEM 직수, UV 청정 필터, 기본형 / 중복 선택 가능)")
    answers = st.session_state.answers
    upper = budget_upper_for_ui(answers)
    options = list(OPTION_LABELS["feature_priority"].keys())
    captions = []
    if upper and upper < 1_870_000:
        options.remove("stem")
        captions.append("예산 187만 원 미만에서는 STEM 직수 선택지를 비활성화했습니다.")
    if upper and upper < 3_000_000:
        captions.append("예산 300만 원 미만에서는 노크온 선호를 약하게 반영합니다.")
    if upper and upper < 4_000_000:
        captions.append("STEM 직수는 예산을 초과할 수 있습니다.")

    selected = []
    basic_key = "feature_priority_basic"
    unknown_key = "feature_priority_unknown"
    basic_checked = bool(st.session_state.get(basic_key, False))
    unknown_checked = bool(st.session_state.get(unknown_key, False))
    other_checked = any(
        bool(st.session_state.get(f"feature_priority_{option}", False))
        for option in options
        if option not in {"basic", "unknown"}
    )
    for option in options:
        key = f"feature_priority_{option}"
        disabled = False
        if option == "basic":
            disabled = other_checked or unknown_checked
        elif option == "unknown":
            disabled = basic_checked or other_checked
        else:
            disabled = basic_checked or unknown_checked
        if st.checkbox(OPTION_LABELS["feature_priority"][option], key=key, disabled=disabled):
            selected.append(option)
    for caption in captions:
        st.warning(caption)
    if "stem" in selected:
        st.info("STEM 직수는 설치 환경에 따라 배관 가능 여부 확인이 필요합니다.")
    if st.button("다음", type="primary"):
        if "unknown" in selected:
            selected = []
        elif "basic" in selected:
            selected = ["basic"]
        save_answers(feature_priority=selected)


def question_household_storage() -> None:
    st.subheader("몇 명이 함께 쓰고, 어떤 음식을 주로 보관하시나요?")
    st.caption("(기존 키워드: 가구원 수, 보관 방식, 용량)")
    col1, col2 = st.columns(2)
    household = col1.radio("가구원 수", list(OPTION_LABELS["household_size"].keys()), format_func=lambda x: OPTION_LABELS["household_size"][x])
    storage = col2.radio("보관 방식", list(OPTION_LABELS["storage_style"].keys()), format_func=lambda x: OPTION_LABELS["storage_style"][x])
    if st.button("다음", type="primary"):
        save_answers(household_size=household, storage_style=storage)


def question_desired_features() -> None:
    st.subheader("추가로 있으면 좋은 기능이 있나요?")
    st.caption("(기존 키워드: 원하는 기능, 복수 선택)")
    options = list(OPTION_LABELS["desired_features"].keys())
    if st.session_state.answers.get("storage_style") != "drinks":
        st.caption("음료/주류 보관을 선택하지 않은 경우 크래프트 아이스는 낮은 우선순위로 처리됩니다.")
    selected = []
    none_key = "desired_feature_none"
    none_checked = bool(st.session_state.get(none_key, False))
    other_checked = any(
        bool(st.session_state.get(f"desired_feature_{option}", False))
        for option in options
        if option != "none"
    )
    for option in options:
        key = f"desired_feature_{option}"
        disabled = other_checked if option == "none" else none_checked
        if st.checkbox(OPTION_LABELS["desired_features"][option], key=key, disabled=disabled):
            selected.append(option)
    if "stem" in selected:
        st.info("STEM 직수 선택 시 배관 공사 가능 여부 확인이 필요합니다.")
    if st.button("다음", type="primary"):
        selected = [] if "none" in selected else selected
        save_answers(desired_features=selected)


def question_energy_concern() -> None:
    st.subheader("전기요금이 신경 쓰이나요?")
    st.caption("(기존 키워드: 에너지 등급, 전기요금)")
    choice = st.radio("전기요금", list(OPTION_LABELS["energy_concern"].keys()), format_func=lambda x: OPTION_LABELS["energy_concern"][x], label_visibility="collapsed")
    if st.button("다음", type="primary"):
        save_answers(energy_concern=choice)


def question_usage_years() -> None:
    st.subheader("얼마나 오래 쓸 계획인가요?")
    choice = st.radio("사용 기간", list(OPTION_LABELS["usage_years"].keys()), format_func=lambda x: OPTION_LABELS["usage_years"][x], label_visibility="collapsed")
    if st.button("다음", type="primary"):
        save_answers(usage_years=choice)


def question_pain_point() -> None:
    st.subheader("지금 냉장고에서 가장 불편한 게 뭐예요?")
    choice = st.radio("불편한 점", list(OPTION_LABELS["pain_point"].keys()), format_func=lambda x: OPTION_LABELS["pain_point"][x], label_visibility="collapsed")
    extra = {"energy_concern": "high"} if choice == "electricity" else {}
    if st.button("다음", type="primary"):
        save_answers(pain_point=choice, **extra)


def question_style_importance() -> None:
    st.subheader("외관 스타일이 중요한가요?")
    choice = st.radio("외관 스타일", list(OPTION_LABELS["style_importance"].keys()), format_func=lambda x: OPTION_LABELS["style_importance"][x], label_visibility="collapsed")
    if st.button("결과 보기", type="primary"):
        save_answers(style_importance=choice)


def render_results(products: pd.DataFrame, answers: dict[str, Any]) -> None:
    response = recommend(products, answers)
    if response["status"] == "no_candidates":
        render_no_candidates(products, answers)
        return

    candidates = pd.DataFrame(response["all_candidates"])
    render_progress_status(products, candidates, answers, complete=True)
    st.subheader("Top 5 추천 제품")
    st.caption(f"최종 후보 {response['candidate_count']:,}개 중 나와의 적합도가 높은 순서로 보여드립니다.")
    if "variant_count" in candidates.columns:
        variant_rows = int(candidates["variant_count"].fillna(1).sum())
        if variant_rows > len(candidates):
            st.caption(f"색상만 다른 제품 행을 통합했습니다. 원본 {variant_rows:,}개 색상 행이 {len(candidates):,}개 후보로 정리되었습니다.")

    filtered_candidates = render_style_filters(candidates, answers)

    for rank, item in enumerate(response["top_recommendations"], start=1):
        render_product_card(item, rank)

    render_top5_comparison(response["top_recommendations"])

    st.subheader("전체 후보군 테이블")
    st.dataframe(_table_view(filtered_candidates), use_container_width=True)

    with st.expander("점수 구성 상세보기"):
        details = []
        for item in response["top_recommendations"]:
            row = {
                "제품명": item["product_name"],
                "모델명": item["model_code"],
                "적합도": item.get("match_rate"),
                "raw_score": item.get("raw_score"),
                "max_possible_score": item.get("max_possible_score"),
                "match_label": item.get("match_label"),
            }
            for key, value in (item.get("score_detail") or {}).items():
                row[f"{key}_status"] = value.get("status")
                row[f"{key}_score"] = value.get("score")
                row[f"{key}_max"] = value.get("max_score")
            details.append(row)
        st.dataframe(pd.DataFrame(details), use_container_width=True)

    with st.expander("추천 결과 JSON"):
        st.code(json.dumps(response, ensure_ascii=False, indent=2), language="json")

    render_edit_buttons()


def render_product_card(item: dict[str, Any], rank: int) -> None:
    size = f"{item.get('width_mm') or '-'} x {item.get('depth_mm') or '-'} x {item.get('height_mm') or '-'} mm"
    features = ", ".join(item.get("features") or ["주요 기능 정보 없음"])
    match_rate = item.get("match_rate")
    match_rate_text = f"{match_rate:.0f}%" if isinstance(match_rate, (int, float)) else "-"
    matched_reasons = (item.get("matched_reasons") or [])[:5]
    partial_reasons = (item.get("partial_reasons") or [])[:3]
    missed_reasons = (item.get("missed_reasons") or [])[:1]
    compromise_reasons = partial_reasons + missed_reasons
    color_options = item.get("color_options") or ([item.get("color")] if item.get("color") else [])
    selected_color = color_options[0] if color_options else item.get("color")
    model_codes_by_color = item.get("model_codes_by_color") or {}
    door_materials_by_color = item.get("door_materials_by_color") or {}
    selected_model_codes = model_codes_by_color.get(selected_color) or item.get("model_code_options") or [item.get("model_code")]
    selected_model_code = selected_model_codes[0] if selected_model_codes else item.get("model_code")
    selected_materials = door_materials_by_color.get(selected_color) or item.get("door_material_options") or [item.get("door_material")]
    selected_material = selected_materials[0] if selected_materials else item.get("door_material")

    st.markdown(
        f"""
        <div class="product-card">
          <div style="display:flex;justify-content:space-between;gap:1rem;align-items:flex-start;">
            <div>
              <span class="badge">추천 {rank}위</span>
              <h3 style="margin:0.6rem 0 0.25rem 0;">{item.get('product_name') or '제품명 없음'}</h3>
              <div class="subtle">{item.get('model_code') or '모델명 없음'}</div>
            </div>
            <div style="text-align:right;">
              <div class="score">{match_rate_text}</div>
              <div class="subtle">나와의 적합도</div>
              <span class="score-badge">{item.get('match_label') or '-'}</span>
            </div>
          </div>
          <p><b>{price_label(item.get('price'))}</b> · 총 {item.get('total_capacity') or '-'}L · {size}</p>
          <p>에너지 {item.get('energy_grade') or '-'}등급 · 도어 재질 {selected_material or '-'} · {features}</p>
          {_feature_explanation_block(item)}
          {_reason_block('잘 맞는 조건', matched_reasons)}
          {_reason_block('타협된 조건', compromise_reasons)}
          {_condition_bars(item.get('score_detail') or {})}
        </div>
        """,
        unsafe_allow_html=True,
    )
    if len(color_options) > 1:
        widget_key_base = f"{item.get('model_code')}_{item.get('score')}_{abs(hash(item.get('product_name') or ''))}"
        col1, col2, col3 = st.columns([2, 2, 3])
        selected_color = col1.selectbox(
            "색상 옵션",
            color_options,
            key=f"color_{widget_key_base}",
        )
        selected_model_codes = model_codes_by_color.get(selected_color) or item.get("model_code_options") or [item.get("model_code")]
        selected_model_code = selected_model_codes[0] if selected_model_codes else item.get("model_code")
        selected_materials = door_materials_by_color.get(selected_color) or item.get("door_material_options") or [item.get("door_material")]
        selected_material = selected_materials[0] if selected_materials else item.get("door_material")
        col2.text_input("선택 도어 재질", value=selected_material or "", disabled=True, key=f"material_{widget_key_base}")
        col3.text_input("선택 색상 모델 코드", value=selected_model_code or "", disabled=True, key=f"model_{widget_key_base}")
    elif selected_color:
        st.caption(f"색상: {selected_color} · 도어 재질: {selected_material} · 모델 코드: {selected_model_code}")


FEATURE_EXPLANATIONS = {
    "Fit & Max": "가구장과의 틈을 줄여 주방 가구처럼 깔끔하게 맞춰 설치할 수 있고, 필요하면 프리스탠딩처럼도 배치할 수 있는 타입이에요.",
    "프리스탠딩": "용량 선택 폭이 넓고 다용도실이나 거실 등 원하는 위치에 비교적 자유롭게 둘 수 있는 타입이에요.",
    "노크온": "문을 열지 않고 두드리면 안쪽 조명이 켜져 내용물을 확인할 수 있어 냉기 손실을 줄이는 데 도움이 돼요.",
    "매직스페이스": "자주 꺼내는 음료나 소스를 별도 수납 공간에 넣어 문 전체를 열지 않고 간편하게 꺼낼 수 있어요.",
    "더블 매직스페이스": "양쪽 도어에 자주 쓰는 물건을 넣는 별도 공간이 있어 수납 편의성이 더 높은 구조예요.",
    "STEM": "직수와 제빙, 케어 시스템을 갖춘 프리미엄 기능으로 물과 얼음을 자주 쓰는 집에 잘 맞아요.",
    "UV 청정탈취필터+": "냉장고 안 공기를 순환시키며 UV와 필터로 냄새 원인균 번식을 억제하는 탈취 기능이에요.",
    "퓨어 프레시 필터": "냄새 유발 물질을 줄여 냉장고 안을 더 쾌적하게 유지하는 탈취 필터예요.",
    "AI 세이빙 모드": "사용 패턴을 고려해 냉장고가 스스로 에너지 소비를 줄이도록 돕는 절전 기능이에요.",
    "AI 신선케어 SYSTEM": "문을 자주 여는 시간대를 학습해 미리 냉기를 강화해 식재료를 더 안정적으로 보관하도록 도와줘요.",
    "인버터 리니어 컴프레서": "마찰을 줄인 컴프레서로 에너지 효율과 저소음, 내구성에 도움을 주는 핵심 냉각 부품이에요.",
    "자동정온": "냉장고 내부 온도 변화를 작게 유지해 식재료를 일정한 온도로 보관하도록 돕는 기능이에요.",
    "도어쿨링+": "문 쪽 선반까지 냉기를 고르게 보내 자주 여닫는 공간의 식재료도 신선하게 보관하도록 도와줘요.",
}


def _feature_explanation_block(item: dict[str, Any]) -> str:
    explanations = _feature_explanations_for_item(item)
    if not explanations:
        return ""
    rows = "".join(
        f"<div style=\"margin:0.45rem 0;\"><span class=\"badge\">{name}</span><span class=\"subtle\">{text}</span></div>"
        for name, text in explanations[:5]
    )
    return f"<div style=\"margin-top:0.9rem;\"><b>기능 쉽게 이해하기</b>{rows}</div>"


def _feature_explanations_for_item(item: dict[str, Any]) -> list[tuple[str, str]]:
    text = " ".join(
        str(value or "")
        for value in [
            item.get("product_name"),
            item.get("model_code"),
            item.get("feature_signature"),
            " ".join(item.get("features") or []),
        ]
    ).lower()
    output: list[tuple[str, str]] = []

    def add(name: str) -> None:
        if name in FEATURE_EXPLANATIONS and all(existing[0] != name for existing in output):
            output.append((name, FEATURE_EXPLANATIONS[name]))

    if item.get("install_type") == "fit_max":
        add("Fit & Max")
    elif item.get("install_type") == "freestanding":
        add("프리스탠딩")
    if bool(item.get("knock_on")) or "노크온" in text or "knock" in text:
        add("노크온")
    if "더블 매직스페이스" in text:
        add("더블 매직스페이스")
    elif "매직스페이스" in text:
        add("매직스페이스")
    if bool(item.get("stem")) or "stem" in text:
        add("STEM")
    if bool(item.get("uv_clean_filter")) or "uv청정" in text or "uv 청정" in text:
        add("UV 청정탈취필터+")
    if bool(item.get("pure_fresh")) or "퓨어" in text or "pure fresh" in text:
        add("퓨어 프레시 필터")
    if bool(item.get("ai_saving")) or "ai 세이빙" in text or "ai saving" in text:
        add("AI 세이빙 모드")
    if "ai 신선케어" in text:
        add("AI 신선케어 SYSTEM")
    if "인버터 리니어" in text:
        add("인버터 리니어 컴프레서")
    if "자동정온" in text:
        add("자동정온")
    if "도어쿨링" in text:
        add("도어쿨링+")
    return output


def _reason_block(title: str, reasons: list[str]) -> str:
    if not reasons:
        return ""
    items = "".join(f"<li>{reason}</li>" for reason in reasons)
    return f"<div style=\"margin-top:0.8rem;\"><b>{title}</b><ul style=\"margin-top:0.3rem;\">{items}</ul></div>"


def _condition_bars(score_detail: dict[str, Any]) -> str:
    label_map = {
        "budget": "예산",
        "install_type": "설치",
        "space": "공간",
        "capacity": "용량",
        "features": "기능",
        "energy": "에너지",
    }
    rows = []
    for key, label in label_map.items():
        detail = score_detail.get(key) or {}
        if detail.get("status") == "skipped" or not detail.get("max_score"):
            continue
        percent = max(0, min(100, round(detail.get("score", 0) / detail.get("max_score", 1) * 100)))
        color = "#1f9d55" if percent >= 85 else "#f59f00" if percent >= 55 else "#e03131"
        rows.append(
            f"<div style=\"display:grid;grid-template-columns:72px 1fr 44px;gap:10px;align-items:center;margin:7px 0;\">"
            f"<span class=\"subtle\">{label}</span>"
            f"<div style=\"height:9px;background:#edf0f2;border-radius:999px;overflow:hidden;\">"
            f"<div style=\"width:{percent}%;height:100%;background:{color};border-radius:999px;\"></div>"
            f"</div>"
            f"<span class=\"subtle\" style=\"text-align:right;\">{percent}%</span>"
            f"</div>"
        )
    if not rows:
        return ""
    return "<div style=\"margin-top:1rem;\"><b>조건별 적합도</b>" + "".join(rows) + "</div>"


def render_top5_comparison(top_items: list[dict[str, Any]]) -> None:
    if len(top_items) < 2:
        return

    st.subheader("Top 5 모델 비교하기")
    st.caption("추천된 Top 5 중 두 개를 차례로 선택하면, 다른 스펙을 강조해서 비교합니다.")

    labels = [_comparison_label(item, idx) for idx, item in enumerate(top_items)]
    col1, col2 = st.columns(2)
    first_label = col1.selectbox("첫 번째 냉장고", labels, index=0, key="compare_first")
    second_default = 1 if len(labels) > 1 else 0
    second_label = col2.selectbox("두 번째 냉장고", labels, index=second_default, key="compare_second")

    first = top_items[labels.index(first_label)]
    second = top_items[labels.index(second_label)]
    if first is second:
        st.info("서로 다른 두 제품을 선택하면 비교표가 표시됩니다.")
        return

    comparison = _build_comparison_table(first, second, first_label, second_label)
    styled = comparison.style.apply(_highlight_differences, axis=1)
    st.dataframe(styled, use_container_width=True, hide_index=True)


def _comparison_label(item: dict[str, Any], idx: int) -> str:
    name = item.get("product_name") or "제품명 없음"
    model = item.get("model_code") or "모델 코드 없음"
    return f"{idx + 1}. {name} ({model})"


def _build_comparison_table(first: dict[str, Any], second: dict[str, Any], first_label: str, second_label: str) -> pd.DataFrame:
    rows = [
        ("제품명", first.get("product_name"), second.get("product_name")),
        ("대표 모델 코드", first.get("model_code"), second.get("model_code")),
        ("가격", price_label(first.get("price")), price_label(second.get("price"))),
        ("나와의 적합도", _percent_text(first.get("match_rate")), _percent_text(second.get("match_rate"))),
        ("적합도 라벨", first.get("match_label"), second.get("match_label")),
        ("raw_score", first.get("raw_score"), second.get("raw_score")),
        ("max_possible_score", first.get("max_possible_score"), second.get("max_possible_score")),
        ("총 용량", _liters(first.get("total_capacity")), _liters(second.get("total_capacity"))),
        ("냉장 용량", _liters(first.get("fridge_capacity")), _liters(second.get("fridge_capacity"))),
        ("냉동 용량", _liters(first.get("freezer_capacity")), _liters(second.get("freezer_capacity"))),
        ("크기", _size_text(first), _size_text(second)),
        ("에너지 등급", _grade_text(first.get("energy_grade")), _grade_text(second.get("energy_grade"))),
        ("설치 타입", first.get("install_type"), second.get("install_type")),
        ("도어 수", _door_text(first.get("door_count")), _door_text(second.get("door_count"))),
        ("도어 재질 옵션", _join_options(first.get("door_material_options") or [first.get("door_material")]), _join_options(second.get("door_material_options") or [second.get("door_material")])),
        ("색상 옵션", _join_options(first.get("color_options") or [first.get("color")]), _join_options(second.get("color_options") or [second.get("color")])),
        ("주요 기능", _join_options(first.get("features")), _join_options(second.get("features"))),
        ("모델 코드 옵션", _join_options(first.get("model_code_options") or [first.get("model_code")]), _join_options(second.get("model_code_options") or [second.get("model_code")])),
    ]

    score_keys = sorted(set((first.get("score_detail") or {}).keys()) | set((second.get("score_detail") or {}).keys()))
    for key in score_keys:
        first_detail = (first.get("score_detail") or {}).get(key) or {}
        second_detail = (second.get("score_detail") or {}).get(key) or {}
        rows.append((f"조건 적합도: {key}", _detail_text(first_detail), _detail_text(second_detail)))

    return pd.DataFrame(rows, columns=["비교 항목", first_label, second_label])


def _highlight_differences(row: pd.Series) -> list[str]:
    first = row.iloc[1]
    second = row.iloc[2]
    is_different = str(first) != str(second)
    style = "background-color: #fff4cc; font-weight: 600;" if is_different else ""
    return ["", style, style]


def _join_options(value: Any) -> str:
    if isinstance(value, list):
        items = [str(item) for item in value if item not in [None, ""]]
        return ", ".join(items) if items else "-"
    return str(value) if value not in [None, ""] else "-"


def _percent_text(value: Any) -> str:
    return "-" if value in [None, ""] else f"{float(value):.0f}%"


def _detail_text(detail: dict[str, Any]) -> str:
    if not detail or detail.get("status") == "skipped":
        return "skipped"
    max_score = detail.get("max_score") or 0
    score = detail.get("score") or 0
    percent = score / max_score * 100 if max_score else 0
    return f"{percent:.0f}% / {detail.get('status')} / {detail.get('label')}"


def _liters(value: Any) -> str:
    return "-" if value in [None, ""] else f"{value}L"


def _grade_text(value: Any) -> str:
    return "-" if value in [None, ""] else f"{value}등급"


def _door_text(value: Any) -> str:
    return "-" if value in [None, ""] else f"{value}도어"


def _size_text(item: dict[str, Any]) -> str:
    return f"{item.get('width_mm') or '-'} x {item.get('depth_mm') or '-'} x {item.get('height_mm') or '-'} mm"


def render_style_filters(candidates: pd.DataFrame, answers: dict[str, Any]) -> pd.DataFrame:
    enable = answers.get("style_importance") == "high" or answers.get("pain_point") == "design"
    if not enable or candidates.empty:
        return candidates
    st.subheader("외관 필터")
    col1, col2 = st.columns(2)
    material_values: list[str] = []
    if "door_material_options" in candidates.columns:
        for options in candidates["door_material_options"].dropna():
            if isinstance(options, list):
                material_values.extend(options)
    material_values.extend([x for x in candidates["door_material"].dropna().unique() if str(x).strip()])
    materials = sorted(set(material_values))
    color_values: list[str] = []
    if "color_options" in candidates.columns:
        for options in candidates["color_options"].dropna():
            if isinstance(options, list):
                color_values.extend(options)
    color_values.extend([x for x in candidates["color"].dropna().unique() if str(x).strip()])
    colors = sorted(set(color_values))
    selected_materials = col1.multiselect("도어 재질", materials)
    selected_colors = col2.multiselect("색상 계열", colors)
    filtered = candidates.copy()
    if selected_materials:
        filtered = filtered[
            filtered.apply(
                lambda row: bool(set(row.get("door_material_options") or [row.get("door_material")]) & set(selected_materials)),
                axis=1,
            )
        ]
    if selected_colors:
        filtered = filtered[
            filtered.apply(
                lambda row: bool(set(row.get("color_options") or [row.get("color")]) & set(selected_colors)),
                axis=1,
            )
        ]
    return filtered


def render_no_candidates(products: pd.DataFrame, answers: dict[str, Any]) -> None:
    response = recommend(products, answers)
    st.warning("현재 조건을 모두 만족하는 후보가 없습니다. 조건을 조금 완화하면 다시 후보를 찾을 수 있습니다.")
    for strategy in response["recovery"]:
        col1, col2 = st.columns([3, 1])
        col1.write(f"**{strategy['label']}**")
        col1.caption(strategy["description"])
        col2.metric("후보 수", strategy["candidate_count"])
        if st.button(strategy["label"], key=f"recover_{strategy['key']}"):
            apply_recovery(strategy["key"])


def apply_recovery(key: str) -> None:
    if key == "restart":
        st.session_state.answers = {}
        st.session_state.answer_steps = []
        st.session_state.editing_question = None
    elif key == "budget":
        st.session_state.answers["budget"] = {"min": 0, "max": None}
    elif key == "space":
        st.session_state.answers["depth_choice"] = "unknown"
        st.session_state.answers["width_choice"] = st.session_state.answers.get("width_choice", "unknown")
    elif key == "install_type":
        st.session_state.answers["install_type"] = "unknown"
    elif key == "features":
        st.session_state.answers["must_have_stem"] = False
        st.session_state.answers["desired_features"] = []
        st.session_state.answers["feature_priority"] = "unknown"
    st.session_state.show_results = False
    st.rerun()


def render_edit_buttons() -> None:
    st.subheader("조건 수정하기")
    cols = st.columns(5)
    actions = [
        ("예산 수정", ["budget"]),
        ("설치 타입 수정", ["install_type"]),
        ("공간 조건 수정", ["width_choice", "depth_choice"]),
        ("기능 수정", ["built_in_knock_on", "feature_priority", "desired_features"]),
        ("처음부터 다시 시작", list(st.session_state.answers.keys())),
    ]
    for col, (label, keys) in zip(cols, actions):
        if col.button(label, use_container_width=True):
            is_restart = set(keys) == set(st.session_state.answers.keys())
            for key in keys:
                st.session_state.answers.pop(key, None)
            if is_restart:
                st.session_state.answer_steps = []
                st.session_state.editing_question = None
            else:
                st.session_state.editing_question = _question_key_for_step(keys)
            st.session_state.show_results = False
            st.rerun()


def _table_view(candidates: pd.DataFrame) -> pd.DataFrame:
    if candidates.empty:
        return candidates
    columns = [
        "product_name",
        "model_code",
        "price",
        "total_capacity",
        "width_mm",
        "depth_mm",
        "height_mm",
        "energy_grade",
        "install_type",
        "color",
        "color_options",
        "door_material",
        "door_material_options",
        "variant_count",
        "match_rate",
        "match_label",
        "raw_score",
        "max_possible_score",
    ]
    available_columns = [col for col in columns if col in candidates.columns]
    renamed = candidates[available_columns].copy()
    renamed["price"] = renamed["price"].apply(price_label)
    if "color_options" in renamed.columns:
        renamed["color_options"] = renamed["color_options"].apply(lambda value: ", ".join(value) if isinstance(value, list) else value)
    if "door_material_options" in renamed.columns:
        renamed["door_material_options"] = renamed["door_material_options"].apply(lambda value: ", ".join(value) if isinstance(value, list) else value)
    if "match_rate" in renamed.columns:
        renamed["match_rate"] = renamed["match_rate"].apply(lambda value: f"{value:.0f}%" if pd.notna(value) else "-")
    return renamed.rename(
        columns={
            "product_name": "제품명",
            "model_code": "모델명",
            "price": "가격",
            "total_capacity": "총용량",
            "width_mm": "너비(mm)",
            "depth_mm": "깊이(mm)",
            "height_mm": "높이(mm)",
            "energy_grade": "에너지등급",
            "install_type": "설치타입",
            "color": "색상",
            "color_options": "색상 옵션",
            "door_material": "도어재질",
            "door_material_options": "도어 재질 옵션",
            "variant_count": "통합 행 수",
            "match_rate": "나와의 적합도",
            "match_label": "적합도 라벨",
            "raw_score": "획득 점수",
            "max_possible_score": "가능 점수",
        }
    )


def _answer_title(key: str) -> str:
    titles = {
        "budget": "예산",
        "primary_priority": "가장 중요한 기준",
        "install_type": "설치 타입",
        "width_choice": "너비",
        "depth_choice": "깊이",
        "built_in_knock_on": "노크온",
        "feature_priority": "중요 기능",
        "household_size": "가구원 수",
        "storage_style": "보관 방식",
        "desired_features": "원하는 기능",
        "energy_concern": "전기요금",
        "usage_years": "사용 기간",
        "pain_point": "불편한 점",
        "style_importance": "외관 스타일",
    }
    return titles.get(key, key)


if __name__ == "__main__":
    main()
