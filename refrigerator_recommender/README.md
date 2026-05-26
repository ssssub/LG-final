# LG 냉장고 질문 기반 추천 모델

Python/Streamlit 기반의 질문형 냉장고 추천 프로토타입입니다. 추천 로직은 Streamlit UI와 분리되어 있어 이후 React 프론트엔드와 FastAPI 백엔드 구조로 전환하기 쉽도록 구성했습니다.

## 실행 방법

```bash
cd refrigerator_recommender
pip install -r requirements.txt
streamlit run app.py
```

앱에서 CSV 또는 XLSX 제품 DB를 업로드한 뒤, 컬럼 매핑을 완료하면 질문형 추천 화면으로 이동합니다.

현재 프로젝트 상위 폴더에 `LG닷컴 DB.xlsx`가 있으면 앱이 이 파일의 `최종 시트`를 기본 DB로 자동 로드합니다. 이 경우 업로드/컬럼 매핑 없이 바로 추천 질문을 진행할 수 있습니다.

## 파일 구조

```text
refrigerator_recommender/
 ├─ app.py              # Streamlit UI, 업로드, 컬럼 매핑, 질문/결과 화면
 ├─ recommender.py      # 답변 JSON, 하드 필터, 질문 스킵, 후보 0개 복구 전략
 ├─ preprocessing.py    # 데이터 로딩, 표준 컬럼 변환, 숫자/기능/설치타입 전처리
 ├─ scoring.py          # 점수 계산, 추천 이유, JSON 결과 변환
 ├─ utils.py            # 가격/수치/Boolean 변환 보조 함수
 ├─ requirements.txt
 └─ README.md
```

## 필요한 데이터 컬럼

앱 초반의 컬럼 매핑 화면에서 실제 DB 컬럼을 아래 표준 컬럼에 연결합니다.

필수 컬럼:

- 제품명, 모델명, 판매가
- 총용량, 냉장용량, 냉동용량
- 너비, 깊이, 높이
- 에너지등급, 설치타입, 도어수
- 색상, 도어재질

선택 컬럼:

- AI세이빙모드
- 노크온
- STEM
- 신선맞춤실
- 크래프트아이스
- 퓨어프레시
- UV청정필터

내부 표준 컬럼명은 `product_name`, `model_code`, `price`, `total_capacity`, `fridge_capacity`, `freezer_capacity`, `width_mm`, `depth_mm`, `height_mm`, `energy_grade`, `install_type`, `door_count`, `color`, `door_material`, `ai_saving`, `knock_on`, `stem`, `fresh_zone`, `craft_ice`, `pure_fresh`, `uv_clean_filter`입니다.

## 전처리 로직

- 가격 문자열의 쉼표, 원, 만원 표기를 숫자 원 단위로 변환합니다.
- 용량, 크기, 에너지등급, 도어수는 숫자형으로 변환합니다.
- 크기 값이 100 미만이면 cm로 보고 mm로 변환합니다.
- 선택 기능 컬럼이 없거나 비어 있으면 제품명과 모델명 키워드에서 기능을 추정합니다.
- 설치 타입은 `built_in`, `fit_max`, `freestanding`으로 정규화합니다.
- 깊이는 `wall_fit`, `medium_depth`, `deep_depth` 구간으로 분류합니다.
- 색상/도어 재질/모델 코드만 다른 동일 사양 행은 하나의 추천 후보로 통합합니다. 가격, 파싱된 기능, 기능 원문 시그니처, 용량, 크기 등 나머지 모든 값이 같아야 통합됩니다. 색상/재질/모델 코드 정보는 `color_options`, `door_material_options`, `model_codes_by_color`, `door_materials_by_color`, `model_code_options`, `variant_count`에 보존합니다.

## 추천 로직 요약

사용자 답변은 `dict` 형태의 JSON 구조로 관리합니다. 추천 결과도 `recommend(df, answers)`가 JSON 직렬화 가능한 딕셔너리로 반환합니다.

하드 필터:

- 예산 상한의 1.2배 초과 제품 제거
- 설치 타입 선택 시 해당 타입만 유지
- 너비 조건 선택 시 기준 너비 이하만 유지
- 70cm 이하 깊이 조건 선택 시 760mm 이하만 유지

소프트 스코어링:

- 예산 범위 안 제품 가점, 20% 이내 초과 제품은 일부 가점과 패널티를 동시에 적용
- 가구원 수와 보관 방식에 따라 용량 점수 조정
- 깊이, 에너지등급, 기능 선호, 사용 기간, 현재 불편 사항을 점수에 반영
- 기능 선호는 대부분 하드 제거가 아니라 가산점으로 처리합니다.

질문 흐름:

- 공통: 가장 중요한 기준 → 예산/설치 타입/설치 공간
- 첫 질문에서 예산, 용량, 기능 중 무엇을 가장 중요하게 보는지 선택합니다.
- 이 선택에 따라 질문 순서가 바뀝니다. 예산은 예산 질문을 먼저, 용량은 가구원/보관 방식 질문을 먼저, 기능은 기능 선호 질문을 먼저 배치합니다.
- 빌트인: 노크온 질문 후 결과, 에너지/용량 질문 스킵
- Fit & Max: 중요 기능 질문 후 공통 후반 질문
- 프리스탠딩: 가구원/보관 방식 → 원하는 기능 → 공통 후반 질문
- 후보가 5개 이하로 줄면 이후 질문을 건너뛰고 결과를 보여줍니다.

첫 질문의 선택은 스코어링에도 반영됩니다. 예산은 가격 점수, 용량은 용량/보관 맥락 점수, 기능은 기능 점수의 가중치를 높입니다.

후보가 0개가 되면 예산, 깊이, 설치 타입, 기능 조건을 각각 완화했을 때 후보가 몇 개 생기는지 계산해 버튼으로 제공합니다.

## React/FastAPI 전환 방향

- `preprocessing.py`, `recommender.py`, `scoring.py`, `utils.py`는 Streamlit 의존성이 없습니다.
- FastAPI에서는 업로드 파일을 `load_product_file` 또는 별도 저장소 로더로 읽고, `preprocess_products` 후 세션/DB에 저장하면 됩니다.
- 색상 통합이 필요하면 `consolidate_color_variants(preprocess_products(df))` 순서로 호출하면 됩니다.
- React에서는 질문 답변을 같은 JSON 키로 관리하고 `/recommend` 같은 API에 전달하면 됩니다.
- 현재 Streamlit 결과 화면의 `추천 결과 JSON` expander에서 API 응답 형태를 바로 확인할 수 있습니다.

## 향후 개선 방향

- 실제 LG 제품 카테고리/시리즈명 기반 설치 타입 추정 규칙 보강
- 색상 계열 정규화와 도어 재질 표준화
- 가격 최신성, 품절 여부, 프로모션 정보 연동
- 사용자 세그먼트별 가중치 A/B 테스트
- FastAPI 백엔드와 React 질문 컴포넌트로 분리
