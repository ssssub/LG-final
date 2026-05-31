import unittest

from lge_analysis import summarize_lge_payload


class LgeAnalysisTests(unittest.TestCase):
    def test_summarizes_lge_selection_payload(self):
        payload = {
            "sessionName": "lge_a",
            "variant": "A",
            "startedAt": "2026-05-30T10:00:00+09:00",
            "endedAt": "2026-05-30T10:03:00+09:00",
            "criteria": ["양문형", "1등급", "800L"],
            "events": [
                {"type": "click"},
                {"type": "click"},
                {"type": "detail_visit", "url": "https://www.lge.co.kr/refrigerators/m876aaa231"},
                {"type": "detail_visit", "url": "https://www.lge.co.kr/refrigerators/m876aaa231"},
                {"type": "back"},
                {"type": "condition_edit"},
            ],
            "selectedProduct": {
                "selectedAt": "2026-05-30T10:02:00+09:00",
                "name": "LG 디오스 양문형 냉장고 1등급",
                "url": "https://www.lge.co.kr/refrigerators/m876aaa231",
                "confidence": 4,
                "matchedConditions": ["양문형", "1등급"],
            },
        }

        summary = summarize_lge_payload(payload)

        self.assertEqual(summary.time_to_selection_seconds, 120)
        self.assertEqual(summary.click_count, 2)
        self.assertEqual(summary.detail_visit_count, 2)
        self.assertEqual(summary.back_count, 1)
        self.assertEqual(summary.condition_edit_count, 1)
        self.assertEqual(summary.condition_fulfillment_rate, 66.67)
        self.assertEqual(summary.confidence, 4)


if __name__ == "__main__":
    unittest.main()
