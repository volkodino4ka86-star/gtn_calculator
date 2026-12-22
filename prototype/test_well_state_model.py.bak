import unittest

from prototype.well_state_model import (
    PlannedStep, WellComponent, WellState,
    build_well_timeline, example_simple_steps, example_extended_steps,
)


class WellStateTimelineTests(unittest.TestCase):
    def test_actual_pullout_depth_and_following_run_in(self):
        steps = [
            PlannedStep("d1", "Бурение 0–100", "drilling", 0, 100, 10, "bit"),
            PlannedStep("c1", "Обсадка 0–100", "casing", 0, 100, 5),
            PlannedStep("d2", "Бурение 100–150", "drilling", 100, 150, 10, "bit"),
        ]
        result = build_well_timeline(steps, 100, 100)
        movements = [e for e in result["entries"] if e.entry_type == "movement"]
        self.assertEqual([(e.label, e.depth_m) for e in movements], [
            ("Извлечение бурового инструмента", 100),
            ("Спуск бурового инструмента", 100),
            ("Заключительное извлечение бурового инструмента", 150),
        ])
        self.assertAlmostEqual(result["movement_time_hours"], 3.5)

    def test_ofr_intervals_count_operation_once(self):
        result = build_well_timeline(example_simple_steps(), 300, 300)
        ofr = [e for e in result["entries"] if e.operation_id == "o1"]
        self.assertEqual(len(ofr), 1)
        self.assertEqual(ofr[0].duration_hours, 168)

    def test_temporary_casing_can_be_removed(self):
        result = build_well_timeline(example_extended_steps(), 300, 300)
        ids = [c.component_id for c in result["state"].components]
        self.assertNotIn("temp-100", ids)
        self.assertIn("screen-150", ids)

    def test_permanent_casing_cannot_be_removed(self):
        steps = [
            PlannedStep("d", "Бурение", "drilling", 0, 100, 10, "bit"),
            PlannedStep("c", "Постоянная обсадка", "casing", 0, 100, 5,
                        component_id="perm", component_role="permanent"),
            PlannedStep("r", "Извлечение", "casing_removal", 0, 100, 2,
                        target_component_id="perm"),
        ]
        with self.assertRaisesRegex(ValueError, "только для временной"):
            build_well_timeline(steps, 100, 100)

    def test_filter_replacement_changes_component_state(self):
        result = build_well_timeline(example_extended_steps(), 300, 300)
        screen = next(c for c in result["state"].components
                      if c.component_id == "screen-150")
        self.assertTrue(screen.blanked_filter)
        self.assertEqual(screen.filter_intervals, ())

    def test_tamponage_is_recorded_and_blocks_later_ofr(self):
        steps = [
            PlannedStep("d", "Бурение", "drilling", 0, 100, 10, "bit"),
            PlannedStep("o", "ОФР", "ofr", 80, 100, 10,
                        ofr_intervals=((80, 100),)),
            PlannedStep("t", "Тампонирование", "tamponage", 80, 100, 2),
            PlannedStep("o2", "ОФР после тампонажа", "ofr", 80, 100, 10,
                        ofr_intervals=((80, 100),)),
        ]
        with self.assertRaisesRegex(ValueError, "затампонированном"):
            build_well_timeline(steps, 100, 100)

    def test_missing_operation_duration_is_rejected(self):
        steps = [PlannedStep("d", "Бурение", "drilling", 0, 100, 0, "bit")]
        with self.assertRaisesRegex(ValueError, "длительность"):
            build_well_timeline(steps, 100, 100)

    def test_casing_cannot_be_set_deeper_than_drilled_hole(self):
        steps = [
            PlannedStep("d", "Бурение 0–100", "drilling", 0, 100, 10, "bit"),
            PlannedStep("c", "Обсадка до 120", "casing", 0, 120, 5),
        ]
        with self.assertRaisesRegex(ValueError, "пробуренную глубину"):
            build_well_timeline(steps, 100, 100)

    def test_ofr_requires_at_least_one_interval(self):
        steps = [
            PlannedStep("d", "Бурение", "drilling", 0, 100, 10, "bit"),
            PlannedStep("o", "ОФР без интервала", "ofr", 80, 100, 10),
        ]
        with self.assertRaisesRegex(ValueError, "хотя бы один интервал"):
            build_well_timeline(steps, 100, 100)

    def test_extended_total_is_continuous(self):
        result = build_well_timeline(example_extended_steps(), 300, 300)
        self.assertAlmostEqual(result["operation_time_hours"], 456)
        self.assertAlmostEqual(result["movement_time_hours"], 2.6666666667)
        self.assertAlmostEqual(result["total_time_hours"], 458.6666666667)
        self.assertAlmostEqual(result["total_time_days"], 19.1111111111)
        self.assertEqual(result["state"].uncased_intervals, ((280, 300),))
        self.assertEqual(result["state"].open_hole_intervals, ())
        self.assertEqual(result["state"].tamponed_intervals, [(280, 300)])

    def test_cannot_drill_ahead_of_existing_borehole(self):
        steps = [PlannedStep("d", "Бурение 100–150", "drilling", 100, 150, 10, "bit")]
        with self.assertRaisesRegex(ValueError, "пробуренная глубина"):
            build_well_timeline(steps, 100, 100)


if __name__ == "__main__":
    unittest.main()
