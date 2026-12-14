
from src.gtn.geometry import (
    convert_drilling_intervals,
    convert_expansion_operations,
    validate_geometry,
    validate_project_operations_geometry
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
