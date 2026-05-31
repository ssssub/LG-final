import json
import math
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "LG_냉장고_대표상품기준_통합DB.xlsx"
TARGET = ROOT / "products-db.js"

COLOR_HEX_MAP = {
    "에센스 화이트": "#F4F1EA",
    "베이지": "#D8C7B3",
    "프라임 실버": "#B8B8B3",
    "네이처 베이지": "#CDBBA7",
    "크림 화이트": "#F5F1E8",
    "크림 그레이": "#D8D5CD",
    "샤인": "#E8E2D6",
    "화이트": "#FFFFFF",
    "다크 그라파이트": "#3E4144",
    "슈퍼 화이트": "#FAFAF7",
    "퓨어": "#F7F7F4",
    "크림 스카이": "#C9DCE8",
    "핑크": "#E9B7C4",
    "크림 레몬": "#F3E9B5",
    "크림 라벤더": "#D8CDE6",
    "크림 피치": "#F3C9B8",
    "클레이 브라운": "#8B6F5C",
    "맨해튼 미드나잇": "#1F252B",
    "몽블랑 네이처": "#D7D0C4",
    "토프": "#A89583",
    "아몬드": "#D6C1A5",
    "그린": "#7F8F7A",
    "실버": "#B8B8B3",
    "네이비": "#1F2E3D",
    "클레이 핑크": "#D9A3A3",
    "클레이 민트": "#A7B8A8",
}


def clean(value, fallback=""):
    if value is None:
        return fallback
    if isinstance(value, float) and math.isnan(value):
        return fallback
    text = str(value).strip()
    return fallback if text in {"", "nan", "X"} else text


def number(value, fallback=0):
    if value is None:
        return fallback
    if isinstance(value, float) and math.isnan(value):
        return fallback
    try:
        return int(float(str(value).replace(",", "")))
    except ValueError:
        return fallback


def capacity_bucket(total_capacity):
    digits = "".join(ch for ch in str(total_capacity) if ch.isdigit())
    liters = int(digits) if digits else 0
    if liters >= 800:
        return "800~900L"
    if liters >= 600:
        return "600~800L"
    if liters >= 400:
        return "400~600L"
    if liters >= 300:
        return "300~400L"
    return "300L 이하"


def category(row):
    name = clean(row.get("제품명"))
    install = clean(row.get("설치 타입"))
    door = clean(row.get("도어 개수"))
    capacity = number(str(row.get("총 용량", "")).replace("L", ""))

    if "STEM" in name:
        return "STEM"
    if "키트" in name or "세트" in name:
        return "페어설치키트"
    if "일반" in name or capacity < 400:
        return "일반형"
    if "Fit & Max" in name or install in {"Fit & Max", "빌트인"} or door in {"2도어", "3도어"}:
        return "상냉장/하냉동"
    return "양문형"


def brand(name):
    if "SIGNATURE" in name:
        return "SIGNATURE"
    if "AI 오브제컬렉션" in name:
        return "AI Objet Collection"
    if "오브제컬렉션" in name:
        return "Objet Collection"
    return "LG"


def line(name):
    if "STEM" in name:
        return "STEM"
    if "Fit & Max" in name:
        return "Fit & Max"
    if "모던엣지" in name:
        return "모던엣지"
    if "SIGNATURE" in name:
        return "SIGNATURE"
    return "일반"


def color_options(color_text):
    options = []
    tokens = [token.strip() for token in str(color_text).split(",") if token.strip()]

    for token in tokens:
        if "/" in token:
            parts = [part.strip() for part in token.split("/", 1)]
            top_hex = color_hex(parts[0])
            bottom_hex = color_hex(parts[1])
            if top_hex and bottom_hex and not any(option["name"] == token for option in options):
                options.append({"name": token, "hex": top_hex, "topHex": top_hex, "bottomHex": bottom_hex})
                continue

        hex_value = COLOR_HEX_MAP.get(token)
        if not hex_value:
            for name, mapped_hex in sorted(COLOR_HEX_MAP.items(), key=lambda item: len(item[0]), reverse=True):
                if name in token:
                    hex_value = mapped_hex
                    break
        if hex_value and not any(option["name"] == token for option in options):
            options.append({"name": token, "hex": hex_value})

    if not options:
        options.append({"name": "베이지", "hex": COLOR_HEX_MAP["베이지"]})

    return options


def color_hex(color_name):
    if color_name in COLOR_HEX_MAP:
        return COLOR_HEX_MAP[color_name]
    normalized = color_name.replace(" ", "")
    for name, hex_value in sorted(COLOR_HEX_MAP.items(), key=lambda item: len(item[0]), reverse=True):
        if name in color_name or name.replace(" ", "") in normalized:
            return hex_value
    return None


def desc(row):
    parts = []
    for column in ["색상", "도어 재질", "주요 기능", "소비 전력", "냉동 용량", "냉장 용량"]:
        value = clean(row.get(column))
        if value:
            parts.append(f"{column.replace(' ', '')} {value}")
    return " ㅣ ".join(parts)


def tags(row):
    values = []
    for idx in range(1, 7):
        value = clean(row.get(f"홍보 태그 {idx}"))
        if value:
            values.append(value)
    return values


def main():
    df = pd.read_excel(SOURCE, sheet_name="대표 제품 통합DB")
    products = []

    for index, row in df.iterrows():
        name = clean(row.get("제품명"), "LG 냉장고")
        min_price = number(row.get("최저가"))
        max_price = number(row.get("최고가"), min_price)
        capacity = clean(row.get("총 용량"), "0L")
        energy = clean(row.get("에너지 등급"), "-")
        promo_tags = tags(row)
        code = clean(row.get("대표 제품 코드"), f"MODEL-{index + 1}")

        products.append(
            {
                "id": code,
                "name": name,
                "category": category(row),
                "brand": brand(name),
                "line": line(name),
                "capacity": capacity_bucket(capacity),
                "energy": energy,
                "install": clean(row.get("설치 타입"), "프리스탠딩"),
                "door": clean(row.get("도어 개수"), "-"),
                "doorMaterial": clean(row.get("도어 재질"), "-"),
                "features": clean(row.get("주요 기능"), ""),
                "colorText": clean(row.get("색상"), ""),
                "size": clean(row.get("제품 크기 (WxHxD)"), ""),
                "includedCodes": clean(row.get("포함 제품 코드"), code),
                "includedCount": number(row.get("포함 제품 개수"), 1),
                "price": min_price,
                "originalPrice": max(max_price, min_price),
                "benefitPrice": round(min_price * 0.86 / 100) * 100,
                "rating": round(4.6 + ((index % 5) * 0.1), 1),
                "reviews": f"{120 + index * 17}+",
                "popular": 100 - index,
                "newest": index + 1,
                "deal": number(row.get("포함 제품 개수"), 1) > 1,
                "delivery": index % 3 != 0,
                "specs": [capacity, energy],
                "desc": desc(row),
                "tags": promo_tags,
                "colorOptions": color_options(clean(row.get("색상"), "")),
                "swatches": [option["hex"] for option in color_options(clean(row.get("색상"), ""))],
            }
        )

    js = "window.PRODUCTS_DB = "
    js += json.dumps(products, ensure_ascii=False, indent=2)
    js += ";\n"
    TARGET.write_text(js, encoding="utf-8")
    print(f"Wrote {len(products)} products to {TARGET}")


if __name__ == "__main__":
    main()
