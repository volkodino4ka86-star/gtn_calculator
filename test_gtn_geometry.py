
from src.gtn.geometry import (
    convert_drilling_intervals,
    convert_expansion_operations,
    validate_geometry,
    validate_project_operations_geometry,
    build_project_geometry_profile,
    validate_casing_compatibility
)

from src.gtn.models import (
    WorkInterval,
    ExpansionOperation
)

from src.gtn.project import ProjectOperation

# Тест 1. Преобразование интервалов бурения.

drilling_results = [
    {
        "id": "interval_1",
        "from_m": 0,
        "to_m": 150,
        "bit_mm": 295
    },
    {
        "id": "interval_2",
        "from_m": 150,
        "to_m": 300,
        "bit_mm": 215
    }
]

intervals = convert_drilling_intervals(
    drilling_results
)

assert len(intervals) == 2

assert isinstance(
    intervals[0],
    WorkInterval
)

assert intervals[0].diameter_mm == 295
assert intervals[1].diameter_mm == 215


# Тест 2. Преобразование расширения.

expansion_data = [
    {
        "id": "expansion_1",
        "from_m": 150,
        "to_m": 300,
        "initial_diameter_mm": 215,
        "final_diameter_mm": 250,
        "sequence": 1
    }
]

expansions = convert_expansion_operations(
    expansion_data
)

assert len(expansions) == 1

assert isinstance(
    expansions[0],
    ExpansionOperation
)


# Тест 3. Проверка допустимой геометрии.

assert validate_geometry(
    drilling_results,
    expansion_data
)


# Тест 4. Проверка недопустимой геометрии.

invalid_expansion = [
    {
        "id": "expansion_2",
        "from_m": 150,
        "to_m": 300,
        "initial_diameter_mm": 215,
        "final_diameter_mm": 300,
        "sequence": 1
    }
]

try:
    validate_geometry(
        drilling_results,
        invalid_expansion
    )

    raise AssertionError(
        "Недопустимая геометрия не обнаружена."
    )

except ValueError:
    pass


print(
    "Все проверки адаптера проектной геометрии успешно пройдены!"
)

# Тест 5. Проверка геометрии по проектным операциям.

project_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=150,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    )
]

assert validate_project_operations_geometry(
    project_operations
)


# Тест 6. Нарушение телескопичности.

invalid_project_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=150,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=300,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=300
    )
]

try:
    validate_project_operations_geometry(
        invalid_project_operations
    )

    raise AssertionError(
        "Нарушение телескопичности не обнаружено."
    )

except ValueError:
    pass


print(
    "Все проверки геометрии проектных операций успешно пройдены!"
)

# Тест 7. Последовательное бурение и расширение.

sequential_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="coring",
        from_m=150,
        to_m=300,
        tool_type="core_bit",
        tool_diameter_mm=215,
        coring_method="conventional",
        core_receiver_length_m=3.0,
        planned_run_length_m=3.0,
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="drill_3",
        sequence=4,
        operation_type="drilling",
        from_m=300,
        to_m=400,
        tool_type="bit",
        tool_diameter_mm=220
    )
]

assert validate_project_operations_geometry(
    sequential_operations
)


# Тест 8. Нарушение после расширения.

invalid_sequential_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=150,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="drill_3",
        sequence=4,
        operation_type="drilling",
        from_m=300,
        to_m=400,
        tool_type="bit",
        tool_diameter_mm=260
    )
]

try:
    validate_project_operations_geometry(
        invalid_sequential_operations
    )

    raise AssertionError(
        "Не обнаружено нарушение телескопичности после расширения."
    )

except ValueError as error:
    assert "телескоп" in str(error).lower()


# Тест 9. Расширение с неправильным исходным диаметром.

invalid_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=150,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=200,
        borehole_diameter_after_mm=250
    )
]

try:
    validate_project_operations_geometry(
        invalid_expansion_operations
    )

    raise AssertionError(
        "Не обнаружено несоответствие исходного диаметра."
    )

except ValueError:
    pass


# Тест 10. Повторное расширение.

double_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=150,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="expand_2",
        sequence=4,
        operation_type="expansion",
        from_m=150,
        to_m=300,
        tool_type="expansion_bit",
        tool_diameter_mm=270,
        borehole_diameter_before_mm=250,
        borehole_diameter_after_mm=270
    )
]

assert validate_project_operations_geometry(
    double_expansion_operations
)

print(
    "Все дополнительные проверки последовательной геометрии пройдены!"
)

# Тест 11. Расширение части интервала,
# состоящего из двух участков одинакового диаметра.

partial_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="drill_3",
        sequence=3,
        operation_type="drilling",
        from_m=200,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=4,
        operation_type="expansion",
        from_m=100,
        to_m=250,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    )
]

assert validate_project_operations_geometry(
    partial_expansion_operations
)

print(
    "Проверка частичного расширения успешно пройдена!"
)

# Тест 12. Получение итогового геометрического профиля.

profile_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="drill_3",
        sequence=3,
        operation_type="drilling",
        from_m=200,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=4,
        operation_type="expansion",
        from_m=100,
        to_m=250,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    )
]

result_profile = build_project_geometry_profile(
    profile_operations
)

assert len(result_profile) == 3

assert result_profile[0] == {
    "from_m": 0.0,
    "to_m": 100.0,
    "diameter_mm": 295.0
}

assert result_profile[1] == {
    "from_m": 100.0,
    "to_m": 250.0,
    "diameter_mm": 250.0
}

assert result_profile[2] == {
    "from_m": 250.0,
    "to_m": 300.0,
    "diameter_mm": 215.0
}

print(
    "Проверка итогового геометрического профиля успешно пройдена!"
)

# Тест 13. Разрыв между участками ствола.

gap_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=120,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    )
]

try:
    build_project_geometry_profile(gap_operations)

    raise AssertionError(
        "Разрыв между участками ствола не обнаружен."
    )

except ValueError:
    pass

print("Тест 13: проверка разрыва выполнена.")

# Тест 14. Повторное расширение с актуальным диаметром.

repeat_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="expand_2",
        sequence=4,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="expansion_bit",
        tool_diameter_mm=270,
        borehole_diameter_before_mm=250,
        borehole_diameter_after_mm=270
    )
]

repeat_profile = build_project_geometry_profile(
    repeat_expansion_operations
)

assert len(repeat_profile) == 2

assert repeat_profile[1]["diameter_mm"] == 270

assert repeat_profile[1]["from_m"] == 100
assert repeat_profile[1]["to_m"] == 200

print("Тест 14: повторное расширение выполнено.")

# Тест 15. Продолжение бурения ниже расширенного интервала.

continuation_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="drill_3",
        sequence=4,
        operation_type="drilling",
        from_m=200,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=220
    )
]

continuation_profile = build_project_geometry_profile(
    continuation_operations
)

assert len(continuation_profile) == 3

assert continuation_profile[0]["diameter_mm"] == 295
assert continuation_profile[1]["diameter_mm"] == 250
assert continuation_profile[2]["diameter_mm"] == 220

print("Тест 15: продолжение бурения выполнено.")

# Тест 16. Два последовательных расширения одного интервала.

double_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    ),
    ProjectOperation(
        id="expand_2",
        sequence=4,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="expansion_bit",
        tool_diameter_mm=270,
        borehole_diameter_before_mm=250,
        borehole_diameter_after_mm=270
    )
]

double_profile = build_project_geometry_profile(
    double_expansion_operations
)

assert len(double_profile) == 2

assert double_profile[0]["diameter_mm"] == 295
assert double_profile[1]["diameter_mm"] == 270

assert double_profile[1]["from_m"] == 100
assert double_profile[1]["to_m"] == 200

print("Тест 16: последовательные расширения пройдены.")


# Тест 17. Расширение пересекает границу двух интервалов.

boundary_expansion_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="drill_3",
        sequence=3,
        operation_type="drilling",
        from_m=200,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=215
    ),
    ProjectOperation(
        id="expand_1",
        sequence=4,
        operation_type="expansion",
        from_m=100,
        to_m=250,
        tool_type="expansion_bit",
        tool_diameter_mm=250,
        borehole_diameter_before_mm=215,
        borehole_diameter_after_mm=250
    )
]

boundary_profile = build_project_geometry_profile(
    boundary_expansion_operations
)

assert boundary_profile == [
    {
        "from_m": 0.0,
        "to_m": 100.0,
        "diameter_mm": 295.0
    },
    {
        "from_m": 100.0,
        "to_m": 250.0,
        "diameter_mm": 250.0
    },
    {
        "from_m": 250.0,
        "to_m": 300.0,
        "diameter_mm": 215.0
    }
]

print("Тест 17: расширение через границу интервалов пройдено.")

# Тест 18. Перекрытие существующего участка бурением.

overlap_operations = [
    ProjectOperation(
        id="drill_1",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="drill_2",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=215
    )
]

try:
    build_project_geometry_profile(
        overlap_operations
    )

    raise AssertionError(
        "Перекрытие интервалов не обнаружено."
    )

except ValueError:
    pass

print("Тест 18: повторное бурение обнаружено.")

# Общий геометрический профиль для тестов обсадных колонн.

casing_test_profile = [
    {
        "from_m": 0.0,
        "to_m": 100.0,
        "diameter_mm": 295.0
    },
    {
        "from_m": 100.0,
        "to_m": 250.0,
        "diameter_mm": 250.0
    },
    {
        "from_m": 250.0,
        "to_m": 300.0,
        "diameter_mm": 215.0
    }
]


# Тест 19. Допустимая установка колонны.

assert validate_casing_compatibility(
    casing_test_profile,
    from_m=0,
    to_m=250,
    casing_outer_diameter_mm=219
)

print("Тест 19: совместимость колонны подтверждена.")


# Тест 20. Недостаточный диаметр ствола.

try:
    validate_casing_compatibility(
        casing_test_profile,
        from_m=200,
        to_m=300,
        casing_outer_diameter_mm=230
    )

    raise AssertionError(
        "Недостаточный диаметр ствола не обнаружен."
    )

except ValueError:
    pass

print("Тест 20: недостаточный диаметр обнаружен.")


# Тест 21. Разрыв геометрического профиля.

gap_casing_profile = [
    {
        "from_m": 0.0,
        "to_m": 100.0,
        "diameter_mm": 295.0
    },
    {
        "from_m": 110.0,
        "to_m": 200.0,
        "diameter_mm": 250.0
    }
]

try:
    validate_casing_compatibility(
        gap_casing_profile,
        from_m=50,
        to_m=150,
        casing_outer_diameter_mm=219
    )

    raise AssertionError(
        "Разрыв геометрического профиля не обнаружен."
    )

except ValueError:
    pass

print("Тест 21: разрыв профиля обнаружен.")


# Тест 22. Колонна выходит за пределы сформированного ствола.

try:
    validate_casing_compatibility(
        casing_test_profile,
        from_m=200,
        to_m=350,
        casing_outer_diameter_mm=150
    )

    raise AssertionError(
        "Выход за пределы сформированного ствола не обнаружен."
    )

except ValueError:
    pass

print("Тест 22: выход за пределы ствола обнаружен.")

# Тест 23. Совместимость трех обсадных колонн.

multi_casing_profile = [
    {
        "from_m": 0.0,
        "to_m": 100.0,
        "diameter_mm": 295.0
    },
    {
        "from_m": 100.0,
        "to_m": 250.0,
        "diameter_mm": 250.0
    },
    {
        "from_m": 250.0,
        "to_m": 300.0,
        "diameter_mm": 215.0
    }
]

assert validate_casing_compatibility(
    multi_casing_profile,
    from_m=0,
    to_m=100,
    casing_outer_diameter_mm=245
)

assert validate_casing_compatibility(
    multi_casing_profile,
    from_m=100,
    to_m=250,
    casing_outer_diameter_mm=219
)

assert validate_casing_compatibility(
    multi_casing_profile,
    from_m=250,
    to_m=300,
    casing_outer_diameter_mm=178
)

print("Тест 23: три обсадные колонны проверены.")


# Тест 24. Конец колонны точно совпадает
# с границей двух участков профиля.

assert validate_casing_compatibility(
    multi_casing_profile,
    from_m=0,
    to_m=100,
    casing_outer_diameter_mm=219
)

print("Тест 24: совпадение с границей участков проверено.")


# Тест 25. Диаметр колонны равен диаметру ствола.

try:
    validate_casing_compatibility(
        multi_casing_profile,
        from_m=250,
        to_m=300,
        casing_outer_diameter_mm=215
    )

    raise AssertionError(
        "Равенство диаметров ошибочно признано допустимым."
    )

except ValueError:
    pass

print("Тест 25: равенство диаметров отклонено.")

