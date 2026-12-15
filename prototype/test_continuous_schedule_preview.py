import unittest

from prototype.continuous_schedule_preview import (
    build_continuous_timeline,
    example_simple,
    example_extended,
)


class ContinuousSchedulePreviewTests(unittest.TestCase):
    def test_simple_sequence_total(self):
        result = build_continuous_timeline(example_simple(), 300, 300)
        self.assertAlmostEqual(result["operation_time_hours"], 212.0)
        self.assertAlmostEqual(result["movement_time_hours"], 2.2666666667)
        self.assertAlmostEqual(result["total_time_hours"], 214.2666666667)

    def test_extended_sequence_total(self):
        result = build_continuous_timeline(example_extended(), 300, 300)
        self.assertAlmostEqual(result["operation_time_hours"], 456.0)
        self.assertAlmostEqual(result["movement_time_hours"], 2.6666666667)
        self.assertAlmostEqual(result["total_time_hours"], 458.6666666667)

    def test_ofr_with_multiple_intervals_is_counted_once(self):
        result = build_continuous_timeline(example_simple(), 300, 300)
        ofr_rows = [
            row for row in result["rows"]
            if row.operation_id == "op-04" and row.row_type == "operation"
        ]
        self.assertEqual(len(ofr_rows), 1)
        self.assertEqual(ofr_rows[0].duration_hours, 168.0)

    def test_tool_is_pulled_before_ofr_when_still_in_hole(self):
        result = build_continuous_timeline(example_simple(), 300, 300)
        labels = [row.label for row in result["rows"]]
        pullout_index = labels.index("Извлечение бурового инструмента")
        ofr_index = labels.index("ОФР: откачка, два интервала")
        self.assertLess(pullout_index, ofr_index)

    def test_no_drill_string_pullout_after_casing_before_ofr(self):
        result = build_continuous_timeline(example_extended(), 300, 300)
        rows_for_ofr = [
            row for row in result["rows"] if row.operation_id == "op-05"
        ]
        self.assertEqual(len(rows_for_ofr), 1)
        self.assertEqual(rows_for_ofr[0].label, "ОФР: опытная откачка")

    def test_missing_operation_time_is_rejected(self):
        operations = example_simple()
        operations[0] = type(operations[0])(
            operation_id="op-01",
            label="Бурение 0–100 м",
            kind="drilling",
            from_m=0,
            to_m=100,
            duration_hours=0,
        )
        with self.assertRaises(ValueError):
            build_continuous_timeline(operations, 300, 300)


if __name__ == "__main__":
    unittest.main()
