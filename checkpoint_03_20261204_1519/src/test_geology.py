
from geology import (
    GeologyDatabase,
    GeologySection,
    GeologyLayer,
    GeologyError,
    GeologyValidationError,
    load_geology_project,
    validate_geology_project,
    save_geology_project,
    load_geology_json,
    import_geology_csv,
    export_geology_csv
)

from pathlib import Path
import tempfile


def run_tests():

    print("\n=== ТЕСТ GEOLOGY.PY ===")

    # 1. Загрузка справочников

    print("\n1. Загрузка базы данных")

    database = GeologyDatabase()

    print("OK: справочники загружены")

    # 2. Загрузка исходного проекта

    print("\n2. Загрузка исходного проекта")

    section = load_geology_project(
        database,
        "example_project_1500"
    )

    assert section.total_depth == 1500
    assert len(section.layers) == 7

    print("OK: проект загружен")
    print("Глубина:", section.total_depth)
    print("Количество слоёв:", len(section.layers))

    # 3. Проверка геологического разреза

    print("\n3. Проверка геологического разреза")

    assert section.validate()

    print("OK: разрез корректен")

    # 4. Проверка справочников

    print("\n4. Проверка связей")

    assert validate_geology_project(
        database,
        section
    )

    print("OK: связи справочников корректны")

    # 5. Проверка толщины слоёв

    print("\n5. Проверка толщин")

    expected_thickness = [
        70, 330, 200, 300, 300, 200, 100
    ]

    for layer, expected in zip(
        section.layers,
        expected_thickness
    ):

        assert layer.thickness_m == expected

        print(
            layer.id,
            layer.from_m,
            "-",
            layer.to_m,
            "=",
            layer.thickness_m,
            "м"
        )

    print("OK: толщины корректны")

    # 6. Проверка абсолютных отметок

    print("\n6. Проверка абсолютных отметок")

    section.set_wellhead_elevation(
        150.0,
        "БСВ"
    )

    assert section.depth_to_elevation(0) == 150.0
    assert section.depth_to_elevation(100) == 50.0
    assert section.depth_to_elevation(1500) == -1350.0

    assert section.elevation_to_depth(50) == 100.0

    print("OK: пересчёт отметок корректен")

    # 7. Проверка перекрытия слоёв

    print("\n7. Проверка перекрытия слоёв")

    try:

        bad_section = GeologySection(
            layers=[
                {
                    "id": "A",
                    "from_m": 0,
                    "to_m": 100
                },
                {
                    "id": "B",
                    "from_m": 90,
                    "to_m": 200
                }
            ],
            total_depth=200
        )

        bad_section.validate()

        raise AssertionError(
            "Перекрытие слоёв не обнаружено!"
        )

    except GeologyValidationError:

        print("OK: перекрытие обнаружено")

    # 8. Проверка разрыва

    print("\n8. Проверка разрыва между слоями")

    gap_section = GeologySection(
        layers=[
            {
                "id": "A",
                "from_m": 0,
                "to_m": 100
            },
            {
                "id": "B",
                "from_m": 110,
                "to_m": 200
            }
        ],
        total_depth=200
    )

    try:

        gap_section.validate()

        raise AssertionError(
            "Разрыв слоёв не обнаружен!"
        )

    except GeologyValidationError:

        print("OK: разрыв обнаружен")

    # 9. Проверка выхода за проектную глубину

    print("\n9. Проверка проектной глубины")

    depth_section = GeologySection(
        layers=[
            {
                "id": "A",
                "from_m": 0,
                "to_m": 250
            }
        ],
        total_depth=200
    )

    try:

        depth_section.validate()

        raise AssertionError(
            "Выход за проектную глубину не обнаружен!"
        )

    except GeologyValidationError:

        print("OK: превышение глубины обнаружено")

    # 10. Проверка отрицательной глубины

    print("\n10. Проверка отрицательной глубины")

    try:

        GeologyLayer(
            layer_id="BAD",
            from_m=-10,
            to_m=100
        )

        raise AssertionError(
            "Отрицательная глубина не обнаружена!"
        )

    except GeologyValidationError:

        print("OK: отрицательная глубина обнаружена")

    # 11. Проверка экспорта и импорта

    print("\n11. Проверка экспорта и импорта")

    with tempfile.TemporaryDirectory() as temp:

        json_path = Path(temp) / "test.json"
        csv_path = Path(temp) / "test.csv"

        save_geology_project(
            section,
            json_path
        )

        loaded_json = load_geology_json(
            json_path
        )

        assert len(loaded_json.layers) == 7

        assert (
            loaded_json.wellhead_elevation == 150.0
        )

        print(
            "JSON:",
            len(loaded_json.layers),
            "слоёв"
        )

        export_geology_csv(
            section,
            csv_path
        )

        loaded_csv = import_geology_csv(
            csv_path,
            total_depth=1500
        )

        assert len(loaded_csv.layers) == 7

        print(
            "CSV:",
            len(loaded_csv.layers),
            "слоёв"
        )

    # 12. Проверка полного сохранения данных CSV

    print("\n12. Проверка полного сохранения данных CSV")

    with tempfile.TemporaryDirectory() as temp:

        csv_path = Path(temp) / "full_test.csv"

        export_geology_csv(
            section,
            csv_path
        )

        restored = import_geology_csv(
            csv_path,
            total_depth=section.total_depth
        )

        assert len(restored.layers) == len(section.layers)

        for original, imported in zip(
            sorted(section.layers, key=lambda x: x.from_m),
            sorted(restored.layers, key=lambda x: x.from_m)
        ):

            assert original.id == imported.id
            assert original.from_m == imported.from_m
            assert original.to_m == imported.to_m
            assert original.stratigraphy_id == imported.stratigraphy_id
            assert original.lithology_ids == imported.lithology_ids
            assert original.drillability == imported.drillability
            assert original.rock_properties == imported.rock_properties
            assert original.reservoir_properties == imported.reservoir_properties
            assert original.water_bearing == imported.water_bearing
            assert original.fracture == imported.fracture
            assert original.cavernosity == imported.cavernosity
            assert original.complications == imported.complications
            assert original.notes == imported.notes

        print("OK: все проверенные свойства сохранены")

    print("\n=== ВСЕ ТЕСТЫ ЗАВЕРШЕНЫ ===")


if __name__ == "__main__":
    run_tests()
