import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core import Casing, CasingMaterialCatalog, CasingString, CasingWeightCalculator



class TestCasingMaterialCatalog(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.catalog = CasingMaterialCatalog.load(
            ROOT / "data" / "casing_material_catalog.json"
        )

    def test_expected_standards_are_available(self):
        standards = {item["id"] for item in self.catalog.get_standards()}
        self.assertIn("gost-r-71495-2024", standards)
        self.assertIn("gost-31446-2017", standards)

    def test_upvc_casing_dimensions_and_mass_basis(self):
        diameters = self.catalog.get_diameters(
            "gost-r-71495-2024", "casing_pipe"
        )
        self.assertIn(113.0, diameters)
        walls = self.catalog.get_wall_thicknesses(
            "gost-r-71495-2024", "casing_pipe", 113
        )
        self.assertIn(5.0, walls)
        options = self.catalog.get_mass_options(
            "gost-r-71495-2024", "casing_pipe", 113, 5.0
        )
        self.assertTrue(any(item.get("length_mm") == 4000 for item in options))

    def test_steel_casing_strength_and_end_finish_are_linked(self):
        groups = self.catalog.get_allowed_strength_groups(
            "gost-31446-2017", "casing_pipe", 168.28, 8.94
        )
        self.assertIn("J55", groups)
        finishes = self.catalog.get_allowed_end_finishes(
            "gost-31446-2017", "casing_pipe", 168.28, 8.94, "J55"
        )
        self.assertIn("PSLBMT", finishes)

    def test_steel_tubing_mass_is_selected_by_connection(self):
        options = self.catalog.get_mass_options(
            "gost-31446-2017", "tubing", 73.02, 5.51
        )
        self.assertTrue(any(
            item.get("connection") == "EU" and item["value"] == 9.67
            for item in options
        ))

    def test_catalog_rows_are_well_formed(self):
        for standard in self.catalog.get_standards():
            for table in standard.get("tables", []):
                self.assertIn(table["product_type"], {"casing_pipe", "tubing", "slotted_filter"})
                seen = set()
                for row in table.get("rows", []):
                    self.assertGreater(float(row["od_mm"]), 0)
                    self.assertGreater(float(row["wall_mm"]), 0)
                    self.assertLess(float(row["wall_mm"]) * 2, float(row["od_mm"]))
                    key = (float(row["od_mm"]), float(row["wall_mm"]))
                    self.assertNotIn(key, seen)
                    seen.add(key)
                    for finish in row.get("end_finish_by_strength", {}).values():
                        self.assertTrue(finish and finish != "-")
                    for mass in row.get("connection_masses_kg_m", {}).values():
                        self.assertGreater(float(mass), 0)
                    if row.get("weight_kg_m") is not None:
                        self.assertGreater(float(row["weight_kg_m"]), 0)




    def test_upvc_thread_table_limits_diameter_choices(self):
        pipe_thread = self.catalog.get_diameters(
            "gost-r-71495-2024", "casing_pipe", "table-1"
        )
        trapezoidal = self.catalog.get_diameters(
            "gost-r-71495-2024", "casing_pipe", "table-3"
        )
        self.assertIn(42.0, pipe_thread)
        self.assertNotIn(42.0, trapezoidal)
        self.assertIn(280.0, trapezoidal)
        self.assertNotIn(280.0, pipe_thread)

    def test_upvc_filter_slots_are_catalogued_separately(self):
        diameters = self.catalog.get_diameters(
            "gost-r-71495-2024", "slotted_filter"
        )
        self.assertIn(42.0, diameters)
        self.assertIn(195.0, diameters)
        rows = self.catalog.get_rows(
            "gost-r-71495-2024", "slotted_filter", 140
        )
        self.assertTrue(any(
            row.get("table_id") == "table-6"
            and row.get("min_slots_per_plane") == 5
            for row in rows
        ))

    def test_length_specific_pipe_mass_is_used(self):
        casing = CasingString(
            casing_type="НПВХ",
            od_mm=113,
            wall_mm=5.0,
            bit_mm=None,
            depth_m=2.5,
            connection_type="couplingless",
            pipe_lengths=[1.0, 2.0],
            weight_kg_m=0.9,
            pipe_mass_by_length_kg={1.0: 0.7, 2.0: 1.5}
        )
        result = CasingWeightCalculator(casing).calculate(
            distribution="longest"
        )
        self.assertEqual(result["pipe_layout_m"], [2.0, 0.5])
        self.assertAlmostEqual(result["pipe_mass_kg"], 1.9, places=1)
        self.assertEqual(result["coupling_count"], 0)


    def test_martensitic_steel_mass_correction_is_standard_driven(self):
        factor = self.catalog.get_mass_correction_factor(
            "gost-31446-2017", "L80", "13Cr"
        )
        self.assertAlmostEqual(factor, 0.989)
        self.assertEqual(
            self.catalog.get_mass_correction_factor(
                "gost-31446-2017", "J55", None
            ),
            1.0
        )



    def test_fractional_standard_diameter_is_not_truncated(self):
        casing = Casing(
            type="Стальная обсадная",
            from_m=0,
            to_m=100,
            od_mm=168.28,
            wall_mm=8.94,
            material_id="steel",
            standard_id="gost-31446-2017"
        )
        self.assertAlmostEqual(casing.od_mm, 168.28)
        self.assertAlmostEqual(casing.id_mm, 150.40)

    def test_legacy_casing_data_keeps_default_cementing_and_optional_catalog_fields(self):
        casing = Casing(
            type="Эксплуатационная",
            from_m=0,
            to_m=100,
            od_mm=168,
            wall_mm=8.0
        )
        saved = casing.to_dict()
        self.assertTrue(saved["cement_enabled"])
        self.assertIsNone(saved["material_id"])
        self.assertIsNone(saved["standard_id"])

    def test_unavailable_combination_returns_no_strength_groups(self):
        self.assertEqual(
            self.catalog.get_allowed_strength_groups(
                "gost-31446-2017", "casing_pipe", 168.28, 7.0
            ),
            []
        )


if __name__ == "__main__":
    unittest.main()
