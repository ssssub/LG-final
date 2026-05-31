import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from excel_exporter import export_session_to_excel
from tracker import ClickEvent, TARGET_CATEGORY_WINDOW_TITLE, WindowTitleEvent


class ExcelExporterTests(unittest.TestCase):
    def test_exports_summary_and_details_to_session_sheet(self):
        event = ClickEvent(
            timestamp=datetime(2026, 5, 30, 12, 0, 0),
            x=10,
            y=20,
            button="Button.left",
            window_title="Experiment",
            element_name="cta",
            is_back_click=False,
            variant="A",
            session_name="session_a",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "results.xlsx"
            export_session_to_excel(
                events=[event],
                output_path=output,
                session_name="session_a",
                variant="A",
                started_at=datetime(2026, 5, 30, 11, 59, 0),
                ended_at=datetime(2026, 5, 30, 12, 1, 0),
            )

            workbook = load_workbook(output)
            sheet = workbook["session_a"]

            self.assertEqual(sheet["A1"].value, "Session")
            self.assertEqual(sheet["B1"].value, "session_a")
            self.assertEqual(sheet["B5"].value, 1)
            self.assertEqual(sheet["A14"].value, "timestamp")
            self.assertEqual(sheet["H15"].value, "cta")

    def test_title_transition_back_count_is_exported(self):
        events = [
            ClickEvent(
                timestamp=datetime(2026, 5, 30, 12, 0, 0),
                x=10,
                y=20,
                button="Button.left",
                window_title="LG refrigerator detail - Chrome",
                element_name="product_card",
                is_back_click=False,
                variant="A",
                session_name="session_a",
            ),
            WindowTitleEvent(
                timestamp=datetime(2026, 5, 30, 12, 1, 0),
                previous_window_title="LG refrigerator detail - Chrome",
                window_title=TARGET_CATEGORY_WINDOW_TITLE,
                is_back_navigation=True,
                variant="A",
                session_name="session_a",
            ),
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "results.xlsx"
            export_session_to_excel(
                events=events,
                output_path=output,
                session_name="session_a",
                variant="A",
                started_at=datetime(2026, 5, 30, 11, 59, 0),
                ended_at=datetime(2026, 5, 30, 12, 1, 0),
            )

            workbook = load_workbook(output)
            sheet = workbook["session_a"]

            self.assertEqual(sheet["B5"].value, 1)
            self.assertEqual(sheet["B6"].value, 1)
            self.assertEqual(sheet["B7"].value, 0)
            self.assertEqual(sheet["B16"].value, "window_title_change")
            self.assertEqual(sheet["I16"].value, True)

    def test_duplicate_session_names_create_unique_sheets(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "results.xlsx"
            for _ in range(2):
                export_session_to_excel(
                    events=[],
                    output_path=output,
                    session_name="session_a",
                    variant="A",
                    started_at=None,
                    ended_at=None,
                )

            workbook = load_workbook(output)
            self.assertIn("session_a", workbook.sheetnames)
            self.assertIn("session_a (2)", workbook.sheetnames)


if __name__ == "__main__":
    unittest.main()
