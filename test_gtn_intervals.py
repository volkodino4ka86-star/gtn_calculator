
from src.gtn.models import (
    WorkInterval,
    ExpansionOperation
)

from src.gtn.intervals import (
    validate_drilled_intervals,
    validate_expansion,
    validate_project_geometry
)

# Первоначальные интервалы
intervals = [
    WorkInterval(
        id="drill_001",
        operation_type="drilling",
        from_m=0,
        to_m=150,
        diameter_mm=295
    ),
    WorkInterval(
        id="drill_002",
        operation_type="drilling",
        from_m=150,
        to_m=300,
        diameter_mm=215
    )
]


# Тест 1. Соседние интервалы
assert validate_drilled_intervals(intervals)


# Тест 2. Расширение части второго интервала
expansion = ExpansionOperation(
    id="expansion_001",
    from_m=150,
    to_m=300,
    initial_diameter_mm=215,
    final_diameter_mm=250
)

assert validate_expansion(expansion, intervals)


# Тест 3. Расширение части интервала
partial_expansion = ExpansionOperation(
    id="expansion_002",
    from_m=200,
    to_m=250,
    initial_diameter_mm=215,
    final_diameter_mm=250
)

assert validate_expansion(partial_expansion, intervals)


# Тест 4. Попытка расширить непробуренный участок
invalid_expansion = ExpansionOperation(
    id="expansion_003",
    from_m=250,
    to_m=350,
    initial_diameter_mm=215,
    final_diameter_mm=250
)

try:
    validate_expansion(invalid_expansion, intervals)
    raise AssertionError("Расширение за пределами ствола не обнаружено.")
except ValueError:
    pass


# Тест 5. Повторное бурение с перекрытием
overlapping_intervals = [
    WorkInterval(
        id="drill_003",
        operation_type="drilling",
        from_m=0,
        to_m=150,
        diameter_mm=295
    ),
    WorkInterval(
        id="drill_004",
        operation_type="drilling",
        from_m=100,
        to_m=200,
        diameter_mm=215
    )
]

try:
    validate_drilled_intervals(overlapping_intervals)
    raise AssertionError("Пересечение интервалов не обнаружено.")
except ValueError:
    pass


# Тест 6. Неправильный исходный диаметр
wrong_diameter = ExpansionOperation(
    id="expansion_004",
    from_m=150,
    to_m=300,
    initial_diameter_mm=250,
    final_diameter_mm=295
)

try:
    validate_expansion(wrong_diameter, intervals)
    raise AssertionError("Несоответствие диаметра не обнаружено.")
except ValueError:
    pass


print("Все проверки интервалов успешно пройдены!")

# Тест 7. Допустимая телескопическая конструкция

assert validate_project_geometry(intervals)


# Тест 8. Допустимое расширение нижнего участка

valid_geometry_expansion = ExpansionOperation(
    id="expansion_005",
    from_m=150,
    to_m=300,
    initial_diameter_mm=215,
    final_diameter_mm=250,
    sequence=1
)

assert validate_project_geometry(
    intervals,
    [valid_geometry_expansion]
)


# Тест 9. Недопустимое расширение:
# нижний участок становится больше верхнего.

invalid_geometry_expansion = ExpansionOperation(
    id="expansion_006",
    from_m=150,
    to_m=300,
    initial_diameter_mm=215,
    final_diameter_mm=300,
    sequence=1
)

try:
    validate_project_geometry(
        intervals,
        [invalid_geometry_expansion]
    )
    raise AssertionError(
        "Нарушение телескопичности не обнаружено."
    )
except ValueError:
    pass


# Тест 10. Последовательные допустимые расширения

sequential_expansions = [
    ExpansionOperation(
        id="expansion_007",
        from_m=150,
        to_m=225,
        initial_diameter_mm=215,
        final_diameter_mm=240,
        sequence=1
    ),
    ExpansionOperation(
        id="expansion_008",
        from_m=225,
        to_m=300,
        initial_diameter_mm=215,
        final_diameter_mm=230,
        sequence=2
    )
]

assert validate_project_geometry(
    intervals,
    sequential_expansions
)


# Тест 11. Последовательные расширения,
# нарушающие телескопичность

invalid_sequential_expansions = [
    ExpansionOperation(
        id="expansion_009",
        from_m=150,
        to_m=225,
        initial_diameter_mm=215,
        final_diameter_mm=240,
        sequence=1
    ),
    ExpansionOperation(
        id="expansion_010",
        from_m=225,
        to_m=300,
        initial_diameter_mm=215,
        final_diameter_mm=250,
        sequence=2
    )
]

try:
    validate_project_geometry(
        intervals,
        invalid_sequential_expansions
    )
    raise AssertionError(
        "Нарушение телескопичности "
        "после последовательных расширений не обнаружено."
    )
except ValueError:
    pass


print("Все проверки геометрии проекта успешно пройдены!")
