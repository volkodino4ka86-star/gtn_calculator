import math
import unittest

from src.gtn.cementing import (
    _segment_key,
    calculate_adjusted_cement_volumes,
)


class CementingAdjustmentTests(unittest.TestCase):
    def setUp(self):
        self.geometry = [{
            "col": "Эксплуатационная",
            "from_m": 0.0,
            "to_m": 10.0,
            "open_hole_volume_m3": 0.0,
            "annular_volume_m3": 0.0,
            "total_volume_m3": 0.0,
            "sections": [{
                "from_m": 0.0,
                "to_m": 10.0,
                "length_m": 10.0,
                "space_type": "open_hole",
                "outer_diameter_mm": 300.0,
                "inner_diameter_mm": 200.0,
                "previous_casing": None,
                "bit_mm": 300.0,
            }],
        }]

    def test_splits_open_hole_by_geology_and_applies_cavernosity(self):
        layers = [
            {"id": "L1", "from_m": 0, "to_m": 5, "cavernosity": 1.2,
             "fracture": {"degree": "weak"}, "hydrogeological_role": "aquifer"},
            {"id": "L2", "from_m": 5, "to_m": 10, "cavernosity": 1.5,
             "fracture": {"degree": "medium"}, "hydrogeological_role": "aquitard"},
        ]
        result = calculate_adjusted_cement_volumes(self.geometry, layers)["results"][0]
        base = math.pi / 4 * (300 ** 2 - 200 ** 2) * 10 / 1_000_000
        self.assertEqual(len(result["sections"]), 2)
        self.assertAlmostEqual(result["geometric_volume_m3"], base)
        self.assertAlmostEqual(result["cavernosity_addition_m3"], base * 0.35 / 2)
        self.assertAlmostEqual(result["required_volume_m3"], base * 1.35)

    def test_percent_and_actual_losses_are_additive_and_separate(self):
        layers = [
            {"id": "L1", "from_m": 0, "to_m": 5, "cavernosity": 1.0,
             "fracture": {"degree": "weak"}, "hydrogeological_role": "aquifer"},
            {"id": "L2", "from_m": 5, "to_m": 10, "cavernosity": 1.0,
             "fracture": {"degree": "medium"}, "hydrogeological_role": "aquitard"},
        ]
        first_key = _segment_key("Эксплуатационная", 0.0, 5.0, "open_hole")
        second_key = _segment_key("Эксплуатационная", 5.0, 10.0, "open_hole")
        adjustments = {
            first_key: {"mode": "percent", "value": 10},
            second_key: {"mode": "volume", "value": 0.1},
        }
        result = calculate_adjusted_cement_volumes(
            self.geometry, layers, adjustments
        )["results"][0]
        base = math.pi / 4 * (300 ** 2 - 200 ** 2) * 10 / 1_000_000
        self.assertAlmostEqual(result["additional_losses_m3"], base * 0.05 + 0.1)
        self.assertAlmostEqual(result["required_volume_m3"], base + base * 0.05 + 0.1)

    def test_annular_space_does_not_use_geological_cavernosity(self):
        geometry = [{
            "col": "Кондуктор",
            "from_m": 0,
            "to_m": 10,
            "sections": [{
                "from_m": 0, "to_m": 10, "length_m": 10,
                "space_type": "annular", "outer_diameter_mm": 300,
                "inner_diameter_mm": 200, "previous_casing": "Направление",
                "bit_mm": None,
            }],
        }]
        layers = [{"id": "L1", "from_m": 0, "to_m": 10, "cavernosity": 2.0}]
        result = calculate_adjusted_cement_volumes(geometry, layers)["results"][0]
        self.assertAlmostEqual(result["cavernosity_addition_m3"], 0.0)
        self.assertAlmostEqual(
            result["required_volume_m3"], result["geometric_volume_m3"]
        )

    def test_missing_geology_data_produces_warnings_without_blocking(self):
        layers = [{
            "id": "L1", "from_m": 0, "to_m": 10, "cavernosity": None,
            "fracture": {"degree": "unknown"},
            "hydrogeological_role": "unknown",
        }]
        result = calculate_adjusted_cement_volumes(self.geometry, layers)
        self.assertTrue(result["results"])
        self.assertGreaterEqual(len(result["warnings"]), 3)


if __name__ == "__main__":
    unittest.main()
