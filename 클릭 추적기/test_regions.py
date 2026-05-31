import unittest

from regions import ClickRegion, RegionMatcher


class RegionMatcherTests(unittest.TestCase):
    def test_matches_inside_region(self):
        matcher = RegionMatcher([ClickRegion("cta", 10, 20, 110, 120)])

        self.assertEqual(matcher.match(50, 60).name, "cta")

    def test_unmapped_outside_region(self):
        matcher = RegionMatcher([ClickRegion("cta", 10, 20, 110, 120)])

        self.assertIsNone(matcher.match(5, 60))

    def test_first_region_wins_when_overlapping(self):
        matcher = RegionMatcher(
            [
                ClickRegion("first", 0, 0, 100, 100),
                ClickRegion("second", 50, 50, 150, 150),
            ]
        )

        self.assertEqual(matcher.match(75, 75).name, "first")

    def test_reversed_coordinates_are_normalized(self):
        region = ClickRegion("reversed", 100, 100, 0, 0)

        self.assertTrue(region.contains(50, 50))


if __name__ == "__main__":
    unittest.main()
