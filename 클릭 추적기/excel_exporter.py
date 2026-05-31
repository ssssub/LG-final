from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from tracker import ActivityEvent, ClickEvent, WindowTitleEvent
from lge_analysis import LgeMetricSummary, summarize_lge_payload


DETAIL_HEADERS = [
    "timestamp",
    "event_type",
    "x",
    "y",
    "button",
    "window_title",
    "previous_window_title",
    "element_name",
    "is_back_click",
    "variant",
    "session_name",
]


def export_session_to_excel(
    events: Iterable[ActivityEvent],
    output_path: str | Path,
    session_name: str,
    variant: str,
    started_at: datetime | None,
    ended_at: datetime | None,
) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    events = list(events)

    if output.exists():
        workbook = load_workbook(output)
    else:
        workbook = Workbook()
        default = workbook.active
        workbook.remove(default)

    sheet = workbook.create_sheet(_unique_sheet_name(workbook.sheetnames, session_name))
    _write_summary(sheet, events, session_name, variant, started_at, ended_at)
    _write_details(sheet, events)
    _autosize_columns(sheet)
    workbook.save(output)
    return output


def export_lge_payload_to_excel(payload: dict, output_path: str | Path) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = summarize_lge_payload(payload)
    events = payload.get("events") or []

    if output.exists():
        workbook = load_workbook(output)
    else:
        workbook = Workbook()
        default = workbook.active
        workbook.remove(default)

    sheet = workbook.create_sheet(_unique_sheet_name(workbook.sheetnames, summary.session_name))
    _write_lge_summary(sheet, summary)
    _write_lge_events(sheet, events)
    _autosize_columns(sheet)
    workbook.save(output)
    return output


def _write_summary(sheet, events, session_name, variant, started_at, ended_at) -> None:
    click_events = [event for event in events if isinstance(event, ClickEvent)]
    title_back_events = [event for event in events if isinstance(event, WindowTitleEvent) and event.is_back_navigation]
    explicit_back_clicks = sum(1 for event in click_events if event.is_back_click)
    total_clicks = len(click_events)
    back_clicks = len(title_back_events)
    element_counts = Counter(event.element_name for event in click_events)

    rows = [
        ("Session", session_name),
        ("Variant", variant),
        ("Started At", _format_datetime(started_at)),
        ("Ended At", _format_datetime(ended_at)),
        ("Total Clicks", total_clicks),
        ("Back Clicks", back_clicks),
        ("Explicit Back Button/Region Clicks", explicit_back_clicks),
        ("Back Definition", "window_title changed from any non-category page to 냉장고 | LG전자 | 공식몰 LGE.COM - Chrome"),
    ]
    for row_index, (label, value) in enumerate(rows, start=1):
        sheet.cell(row=row_index, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row_index, column=2, value=value)

    element_start = len(rows) + 2
    sheet.cell(row=element_start, column=1, value="Element").font = Font(bold=True)
    sheet.cell(row=element_start, column=2, value="Click Count").font = Font(bold=True)
    for offset, (name, count) in enumerate(element_counts.most_common(), start=1):
        sheet.cell(row=element_start + offset, column=1, value=name)
        sheet.cell(row=element_start + offset, column=2, value=count)


def _write_details(sheet, events) -> None:
    detail_start = max(12, sheet.max_row + 3)
    for column_index, header in enumerate(DETAIL_HEADERS, start=1):
        cell = sheet.cell(row=detail_start, column=column_index, value=header)
        cell.font = Font(bold=True)

    for row_offset, event in enumerate(events, start=1):
        if isinstance(event, ClickEvent):
            values = [
                _format_datetime(event.timestamp),
                "click",
                event.x,
                event.y,
                event.button,
                event.window_title,
                "",
                event.element_name,
                event.is_back_click,
                event.variant,
                event.session_name,
            ]
        else:
            values = [
                _format_datetime(event.timestamp),
                "window_title_change",
                "",
                "",
                "",
                event.window_title,
                event.previous_window_title,
                "back_navigation" if event.is_back_navigation else "window_title_change",
                event.is_back_navigation,
                event.variant,
                event.session_name,
            ]
        for column_index, value in enumerate(values, start=1):
            sheet.cell(row=detail_start + row_offset, column=column_index, value=value)


def _write_lge_summary(sheet, summary: LgeMetricSummary) -> None:
    rows = [
        ("Session", summary.session_name),
        ("Variant", summary.variant),
        ("Started At", summary.started_at),
        ("Ended At", summary.ended_at),
        ("Time To Selection Seconds", summary.time_to_selection_seconds),
        ("Click Count", summary.click_count),
        ("Detail Page Visits", summary.detail_visit_count),
        ("Back Count", summary.back_count),
        ("Condition Edit Count", summary.condition_edit_count),
        ("Final Product", summary.final_product_name),
        ("Final Product URL", summary.final_product_url),
        ("Selection Confidence", summary.confidence),
        ("Condition Fulfillment Rate (%)", summary.condition_fulfillment_rate),
        ("Matched Conditions", summary.matched_conditions),
        ("Missing Conditions", summary.missing_conditions),
    ]
    for row_index, (label, value) in enumerate(rows, start=1):
        sheet.cell(row=row_index, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row_index, column=2, value=value)


def _write_lge_events(sheet, events: list[dict]) -> None:
    headers = [
        "timestamp",
        "type",
        "url",
        "page_title",
        "text",
        "tag",
        "element_role",
        "selector",
        "product_name",
        "confidence",
        "matched_conditions",
    ]
    detail_start = 18
    for column_index, header in enumerate(headers, start=1):
        cell = sheet.cell(row=detail_start, column=column_index, value=header)
        cell.font = Font(bold=True)

    for row_offset, event in enumerate(events, start=1):
        product = event.get("product") or {}
        values = [
            event.get("timestamp"),
            event.get("type"),
            event.get("url"),
            event.get("title"),
            event.get("text"),
            event.get("tag"),
            event.get("role"),
            event.get("selector"),
            product.get("name"),
            product.get("confidence"),
            ", ".join(product.get("matchedConditions") or []),
        ]
        for column_index, value in enumerate(values, start=1):
            sheet.cell(row=detail_start + row_offset, column=column_index, value=value)


def _unique_sheet_name(existing_names: list[str], session_name: str) -> str:
    base = "".join(ch for ch in session_name if ch not in r'[]:*?/\\').strip() or "session"
    base = base[:31]
    if base not in existing_names:
        return base

    for number in range(2, 1000):
        suffix = f" ({number})"
        candidate = f"{base[:31 - len(suffix)]}{suffix}"
        if candidate not in existing_names:
            return candidate
    raise ValueError("Could not create a unique worksheet name.")


def _autosize_columns(sheet) -> None:
    for column_cells in sheet.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            value = "" if cell.value is None else str(cell.value)
            max_length = max(max_length, len(value))
        sheet.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 60)


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M:%S")
