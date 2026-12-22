"""Проверки полноты и работоспособности библиотеки литологических узоров."""

import json
import sys
import unittest
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

from gtn.lithology_patterns import (
    LITHOLOGY_PATTERN_IDS,
    calculate_pattern_tile_size,
    render_lithology_pattern,
)


class LithologyPatternTests(unittest.TestCase):
    def test_every_catalog_lithology_has_a_pattern(self):
        catalog_path = ROOT / "data" / "geology" / "lithology_symbols.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        catalog_ids = {
            item["id"]
            for item in catalog.get("symbols", [])
            if item.get("type") == "lithology"
        }
        self.assertEqual(
            catalog_ids,
            set(LITHOLOGY_PATTERN_IDS),
            "Каждая основная порода должна иметь отдельный векторный узор.",
        )

    def test_pattern_grid_starts_at_its_own_percentage_zone(self):
        figure, ax = plt.subplots(figsize=(2, 4))
        try:
            first_zone = Rectangle((0.0, 20.0), 1.0, 30.0, facecolor="none")
            ax.add_patch(first_zone)
            self.assertTrue(
                render_lithology_pattern(
                    ax, first_zone, "sand", 20.0, 50.0, 100.0
                )
            )
            first_vertices = ax.patches[-1].get_path().vertices
            expected_first_y = 1.0 - 50.0 / 100.0
            self.assertGreaterEqual(
                float(first_vertices[:, 1].min()),
                expected_first_y,
            )

            second_zone = Rectangle((0.0, 60.0), 1.0, 20.0, facecolor="none")
            ax.add_patch(second_zone)
            self.assertTrue(
                render_lithology_pattern(
                    ax, second_zone, "sand", 60.0, 80.0, 100.0
                )
            )
            second_vertices = ax.patches[-1].get_path().vertices
            expected_second_y = 1.0 - 80.0 / 100.0
            self.assertGreaterEqual(
                float(second_vertices[:, 1].min()),
                expected_second_y,
            )
            self.assertNotEqual(
                float(first_vertices[:, 1].min()),
                float(second_vertices[:, 1].min()),
            )
        finally:
            plt.close(figure)

    def test_tile_size_adapts_to_zone_and_column(self):
        self.assertAlmostEqual(calculate_pattern_tile_size(10, 200), 7.8)
        self.assertAlmostEqual(calculate_pattern_tile_size(100, 200), 20.0)
        self.assertAlmostEqual(calculate_pattern_tile_size(100, 10), 7.8)
        self.assertEqual(calculate_pattern_tile_size(0, 200), 0.0)

    def test_rendered_motifs_fit_inside_percentage_zone(self):
        figure, ax = plt.subplots(figsize=(2, 4), dpi=120)
        try:
            figure.canvas.draw()
            for top, bottom in ((20.0, 50.0), (50.0, 51.0), (70.0, 90.0)):
                clip_rect = Rectangle(
                    (0.0, top), 1.0, bottom - top,
                    transform=ax.transData, facecolor="none"
                )
                ax.add_patch(clip_rect)
                rendered = render_lithology_pattern(
                    ax, clip_rect, "sand", top, bottom, 100.0
                )
                self.assertTrue(rendered)
                vertices = ax.patches[-1].get_path().vertices
                y_min = float(vertices[:, 1].min())
                y_max = float(vertices[:, 1].max())
                expected_low = 1.0 - bottom / 100.0
                expected_high = 1.0 - top / 100.0
                self.assertGreaterEqual(y_min, expected_low)
                self.assertLessEqual(y_max, expected_high)
                self.assertGreaterEqual(float(vertices[:, 0].min()), 0.0)
                self.assertLessEqual(float(vertices[:, 0].max()), 1.0)
        finally:
            plt.close(figure)

    def test_each_pattern_renders_and_is_clipped(self):
        figure, ax = plt.subplots(figsize=(2, 4))
        try:
            figure.canvas.draw()
            for pattern_id in sorted(LITHOLOGY_PATTERN_IDS):
                clip_rect = Rectangle(
                    (0.0, 20.0),
                    1.0,
                    30.0,
                    facecolor="none",
                    edgecolor="black",
                )
                ax.add_patch(clip_rect)
                patches_before = len(ax.patches)
                rendered = render_lithology_pattern(
                    ax,
                    clip_rect,
                    pattern_id,
                    20.0,
                    50.0,
                    100.0,
                )
                self.assertTrue(rendered, pattern_id)
                self.assertEqual(len(ax.patches), patches_before + 1, pattern_id)

                # Matplotlib оптимизирует прямоугольный clip path до clip box,
                # поэтому get_clip_path() в этом случае закономерно возвращает None.
                pattern_patch = ax.patches[-1]
                self.assertTrue(pattern_patch.get_clip_on(), pattern_id)
                self.assertIsNotNone(
                    pattern_patch.get_clip_box(),
                    f"Для узора {pattern_id} не задана область обрезки.",
                )
            figure.canvas.draw()
        finally:
            plt.close(figure)


if __name__ == "__main__":
    unittest.main()
