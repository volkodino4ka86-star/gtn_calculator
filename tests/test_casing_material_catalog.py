import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core import Casing, CasingMaterialCatalog, CasingString, CasingWeightCalculator, WellFilter



class TestCasingMaterialCatalog(unittest.TestCase):

    def test_casing_keeps_steel_grade_separate_from_strength_group(self):
        casing = Casing(
            type="Эксплуатационная",
            from_m=0,
            to_m=100,
            od_mm=168,
            wall_mm=8,
            steel_grade="32Г2У",
            strength_group="Л"
        )
        self.assertEqual(casing.steel_grade, "32Г2У")
        self.assertEqual(casing.strength_group, "Л")
        self.assertEqual(casing.to_dict()["steel_grade"], "32Г2У")
        self.assertEqual(casing.to_dict()["strength_group"], "Л")

    def test_legacy_casing_catalog_includes_additional_gost_632_sizes(self):
        with (ROOT / "config.json").open(encoding="utf-8") as file:
            config = json.load(file)
        diameters = config["casing_standards"]["diameters"]
        for diameter in ("340", "351", "377", "406", "426", "473", "508"):
            self.assertIn(diameter, diameters)
            self.assertTrue(diameters[diameter])
        self.assertEqual(
            next(row["weight_kg_m"] for row in diameters["508"]
                 if row["wall_mm"] == 16.1),
            195.6
        )
        self.assertEqual(
            next(row["weight_kg_m"] for row in diameters["351"]
                 if row["wall_mm"] == 10.0),
            81.4
        )
        self.assertEqual(
            next(row["weight_kg_m"] for row in diameters["508"]
                 if row["wall_mm"] == 12.7),
            153.1
        )


    @classmethod
    def setUpClass(cls):
        cls.catalog = CasingMaterialCatalog.load(
            ROOT / "data" / "casing_material_catalog.json"
        )

    def test_expected_standards_are_available(self):
        standards = {item["id"] for item in self.catalog.get_standards()}
        self.assertIn("gost-r-71495-2024", standards)
        self.assertIn("gost-31446-2017", standards)
        self.assertIn("gost-9940-81", standards)
        self.assertIn("gost-9941-2022", standards)

    def test_stainless_standard_exposes_grades_and_table_dimensions(self):
        standard = self.catalog.get_standard("gost-9940-81")
        self.assertEqual(standard["material_id"], "stainless_steel")
        self.assertIn(57, standard["nominal_od_mm"])
        self.assertIn(325, standard["nominal_od_mm"])
        self.assertIn(3.5, standard["nominal_wall_mm"])
        self.assertIn(32, standard["nominal_wall_mm"])
        grades = {item["designation"]: item["density_g_cm3"]
                  for item in standard["steel_grades"]}
        self.assertEqual(grades["08Х18Н10"], 7.90)
        self.assertEqual(grades["08Х17Н15М3Т"], 8.10)

    def test_stainless_exact_dimension_pairs_follow_gost_table_1(self):
        walls_76 = self.catalog.get_stainless_wall_thicknesses(
            "gost-9940-81", 76
        )
        self.assertIn(3.5, walls_76)
        self.assertIn(4.0, walls_76)
        self.assertNotIn(11.0, walls_76)

        # Для диаметра 95 мм таблица не содержит стенок 3,5 и 4 мм.
        walls_95 = self.catalog.get_stainless_wall_thicknesses(
            "gost-9940-81", 95
        )
        self.assertNotIn(3.5, walls_95)
        self.assertNotIn(4.0, walls_95)
        self.assertIn(5.0, walls_95)

    def test_stainless_pairs_include_table_length_and_equipment_note(self):
        pairs = self.catalog.get_stainless_pairs("gost-9940-81", 76)
        pair_35 = next(
            item for item in pairs
            if abs(float(item["wall_mm"]) - 3.5) < 0.001
        )
        self.assertEqual(pair_35["max_measured_length_m"], 7)
        self.assertEqual(
            pair_35["availability_status"],
            "after_equipment_mastering"
        )

    def test_stainless_grade_limits_from_table_1_notes(self):
        grades_245 = {
            item["designation"]
            for item in self.catalog.get_stainless_grades(
                "gost-9940-81", 245, 12
            )
        }
        self.assertNotIn("08Х17Т", grades_245)
        self.assertNotIn("08Х18Н12Б", grades_245)
        self.assertIn("08Х18Н10", grades_245)

        grades_159 = {
            item["designation"]
            for item in self.catalog.get_stainless_grades(
                "gost-9940-81", 159, 9
            )
        }
        self.assertIn("08Х17Н15М3Т", grades_159)

    def test_gost_9941_2022_has_all_24_grades_and_density_values(self):
        standard = self.catalog.get_standard("gost-9941-2022")
        self.assertEqual(standard["material_id"], "stainless_steel")
        self.assertEqual(len(standard["steel_grades"]), 24)
        grades = {
            item["designation"]: item["density_g_cm3"]
            for item in standard["steel_grades"]
        }
        self.assertEqual(grades["03Х18Н11"], 8.12)
        self.assertEqual(grades["06ХН28МДТ"], 7.96)
        self.assertEqual(grades["08Х17Н15М3Т"], 8.10)
        self.assertEqual(grades["15Х25Т"], 7.60)
        large_od_grades = self.catalog.get_stainless_grades(
            "gost-9941-2022", 426, 10.0
        )
        self.assertEqual(len(large_od_grades), 24)

    def test_gost_9941_2022_preserves_non_half_step_wall_sizes(self):
        walls_48 = self.catalog.get_stainless_wall_thicknesses(
            "gost-9941-2022", 48
        )
        self.assertIn(0.6, walls_48)
        self.assertIn(0.8, walls_48)
        self.assertIn(1.2, walls_48)
        self.assertNotIn(0.7, walls_48)

        pair_48_03 = next(
            item for item in self.catalog.get_stainless_pairs(
                "gost-9941-2022", 48
            )
            if abs(float(item["wall_mm"]) - 0.3) < 0.001
        )
        self.assertEqual(pair_48_03["max_measured_length_m"], 6.0)

    def test_gost_9941_2022_exact_pairs_and_table_lengths(self):
        walls_76 = self.catalog.get_stainless_wall_thicknesses(
            "gost-9941-2022", 76
        )
        self.assertIn(1.5, walls_76)
        self.assertIn(8.0, walls_76)
        self.assertIn(10.0, walls_76)
        self.assertNotIn(11.0, walls_76)

        pair_273_11 = next(
            item for item in self.catalog.get_stainless_pairs(
                "gost-9941-2022", 273
            )
            if abs(float(item["wall_mm"]) - 11.0) < 0.001
        )
        self.assertEqual(pair_273_11["max_measured_length_m"], 4.0)

        pair_325_16 = next(
            item for item in self.catalog.get_stainless_pairs(
                "gost-9941-2022", 325
            )
            if abs(float(item["wall_mm"]) - 16.0) < 0.001
        )
        self.assertEqual(pair_325_16["max_measured_length_m"], 11.0)

    def test_gost_9941_2022_pairs_are_unique_and_exclude_agreement_sizes(self):
        pairs = self.catalog.get_stainless_pairs("gost-9941-2022")
        keys = {
            (float(item["od_mm"]), float(item["wall_mm"]))
            for item in pairs
        }
        self.assertEqual(len(pairs), len(keys))
        self.assertGreater(len(pairs), 700)
        self.assertNotIn((426.0, 8.0), keys)
        self.assertIn((426.0, 10.0), keys)

    def test_gost_9941_2022_mass_formula_uses_selected_grade_density(self):
        density = next(
            item["density_g_cm3"]
            for item in self.catalog.get_standard(
                "gost-9941-2022"
            )["steel_grades"]
            if item["designation"] == "08Х18Н10"
        )
        mass = 3.141592653589793 / 1000 * (76 - 5) * 5 * density
        self.assertAlmostEqual(mass, 8.8106, places=3)

    def test_stainless_pipe_mass_formula(self):
        # ГОСТ 9940-81: pi/1000 * (D - s) * s * rho.
        mass = 3.141592653589793 / 1000 * (76 - 5) * 5 * 7.90
        self.assertAlmostEqual(mass, 8.8106, places=3)

    def test_casing_preserves_stainless_connection_description(self):
        casing = Casing(
            type="Эксплуатационная",
            from_m=0,
            to_m=100,
            od_mm=76,
            wall_mm=5,
            material_id="stainless_steel",
            standard_id="gost-9940-81",
            strength_group=None,
            steel_grade="08Х18Н10",
            connection_type_display="Сварное",
            connection_execution="стыковая сварка по ТУ изготовителя"
        )
        saved = casing.to_dict()
        self.assertIsNone(saved["strength_group"])
        self.assertEqual(saved["steel_grade"], "08Х18Н10")
        self.assertEqual(saved["connection_type_display"], "Сварное")
        self.assertEqual(
            saved["connection_execution"],
            "стыковая сварка по ТУ изготовителя"
        )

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
                    if row.get("slot_width_mm"):
                        unavailable = set(row.get("unavailable_slot_width_mm", []))
                        self.assertTrue(unavailable.issubset(set(row["slot_width_mm"])))
                        self.assertTrue(set(row["slot_width_mm"]) - unavailable)




    def test_upvc_trapezoidal_table_reference_masses(self):
        rows = self.catalog.get_rows(
            "gost-r-71495-2024", "casing_pipe", 165
        )
        row = next(
            item for item in rows
            if item["table_id"] == "table-3"
            and float(item["wall_mm"]) == 7.5
        )
        self.assertEqual(
            row["mass_by_length_kg"],
            [5.9, 11.4, 16.9, 22.4]
        )

        rows_450 = self.catalog.get_rows(
            "gost-r-71495-2024", "casing_pipe", 450
        )
        row_450 = next(
            item for item in rows_450
            if item["table_id"] == "table-3"
            and float(item["wall_mm"]) == 23.5
        )
        self.assertEqual(
            row_450["mass_by_length_kg"],
            [50.3, 97.2, 143.6, 190.0]
        )

    def test_upvc_suspicious_table3_mass_rows_remain_excluded(self):
        for od_mm, wall_mm in ((165, 9.5), (195, 13.0)):
            rows = self.catalog.get_rows(
                "gost-r-71495-2024", "casing_pipe", od_mm
            )
            row = next(
                item for item in rows
                if item["table_id"] == "table-3"
                and float(item["wall_mm"]) == wall_mm
            )
            self.assertIsNone(row.get("mass_by_length_kg"))
            self.assertEqual(
                self.catalog.get_mass_options(
                    "gost-r-71495-2024", "casing_pipe", od_mm, wall_mm
                ),
                []
            )

    def test_upvc_k_thread_reference_mass(self):
        rows = self.catalog.get_rows(
            "gost-r-71495-2024", "casing_pipe", 113
        )
        row = next(
            item for item in rows
            if item["table_id"] == "table-5"
            and float(item["wall_mm"]) == 10.0
        )
        self.assertEqual(
            row["mass_by_length_kg"],
            [4.9, 9.7, 14.5, 19.3]
        )

    def test_steel_casing_reference_mass_from_table_c1(self):
        rows = self.catalog.get_rows(
            "gost-31446-2017", "casing_pipe", 168.28
        )
        row = next(
            item for item in rows
            if float(item["wall_mm"]) == 8.94
        )
        self.assertEqual(row["weight_kg_m"], 35.72)
        self.assertEqual(
            row["end_finish_by_strength"]["J55"],
            "PSLBMT"
        )

    def test_upvc_slotted_filter_catalog_fields_round_trip(self):
        filter_item = WellFilter(
            filter_types=["slotted"],
            from_m=100,
            to_m=120,
            catalog_standard_id="gost-r-71495-2024",
            catalog_table_id="table-4",
            catalog_od_mm=88,
            catalog_wall_mm=4,
            slot_width_mm=0.75,
            min_flow_section_mm2=78,
            min_slots_per_plane=3,
            total_slot_length_mm=168,
            effective_area_percent=9.1
        )
        saved = filter_item.to_dict()
        self.assertEqual(saved["catalog_standard_id"], "gost-r-71495-2024")
        self.assertEqual(saved["catalog_table_id"], "table-4")
        self.assertEqual(saved["catalog_od_mm"], 88.0)
        self.assertEqual(saved["slot_width_mm"], 0.75)
        self.assertEqual(saved["effective_area_percent"], 9.1)

    def test_upvc_filter_area_values_follow_explicit_cells_and_ditto_marks(self):
        table2 = self.catalog.get_rows(
            "gost-r-71495-2024", "slotted_filter", table_id="table-2"
        )
        self.assertEqual(len(table2), 10)
        row_48 = next(
            row for row in table2
            if float(row["od_mm"]) == 48 and float(row["wall_mm"]) == 3.5
        )
        self.assertTrue(all(
            value is None
            for value in row_48["effective_area_by_slot_width_percent"]
        ))
        self.assertEqual(row_48["unavailable_slot_width_mm"], [])

        table4 = self.catalog.get_rows(
            "gost-r-71495-2024", "slotted_filter", table_id="table-4"
        )
        row_90 = next(
            row for row in table4
            if float(row["od_mm"]) == 90 and float(row["wall_mm"]) == 4
        )
        self.assertTrue(all(
            value is None
            for value in row_90["effective_area_by_slot_width_percent"]
        ))
        row_140 = next(
            row for row in table4
            if float(row["od_mm"]) == 140 and float(row["wall_mm"]) == 5.5
        )
        self.assertEqual(row_140["unavailable_slot_width_mm"], [0.2])
        self.assertEqual(
            row_140["effective_area_by_slot_width_percent"],
            [None, 4.7, 5.6, 8.2, 8.5, 8.8, 11.0, 13.5]
        )

        table6 = self.catalog.get_rows(
            "gost-r-71495-2024", "slotted_filter", table_id="table-6"
        )
        row_195 = next(
            row for row in table6
            if float(row["od_mm"]) == 195 and float(row["wall_mm"]) == 14
        )
        self.assertEqual(
            row_195["effective_area_by_slot_width_percent"],
            [None, None, None, 8.3, 8.5, 8.8, 11.0, 13.5]
        )
        self.assertEqual(row_195["unavailable_slot_width_mm"], [0.2, 0.3, 0.5])

    def test_upvc_filter_with_unpublished_area_remains_valid(self):
        filter_item = WellFilter(
            filter_types=["slotted"],
            from_m=100,
            to_m=120,
            catalog_standard_id="gost-r-71495-2024",
            catalog_table_id="table-2",
            catalog_od_mm=48,
            catalog_wall_mm=3.5,
            slot_width_mm=0.75,
            min_flow_section_mm2=39,
            min_slots_per_plane=3,
            total_slot_length_mm=85,
            effective_area_percent=None
        )
        self.assertIsNone(filter_item.to_dict()["effective_area_percent"])

    def test_legacy_filter_without_catalog_remains_compatible(self):
        filter_item = WellFilter(
            filter_types=["screen"],
            from_m=100,
            to_m=120
        )
        saved = filter_item.to_dict()
        self.assertIsNone(saved["catalog_standard_id"])
        self.assertIsNone(saved["catalog_od_mm"])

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
