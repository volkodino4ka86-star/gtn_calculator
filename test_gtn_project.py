
from src.gtn.project import (
    ProjectOperation,
    validate_project_operation,
    validate_project_operations,
    get_project_sequence
)


# Создаём проект из четырёх операций
operations = [

    ProjectOperation(
        id="op_001",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=200
    ),

    ProjectOperation(
        id="op_002",
        sequence=2,
        operation_type="coring",
        from_m=100,
        to_m=200,
        tool_type="coring_crown",
        tool_diameter_mm=70,
        coring_method="conventional",
        core_receiver_length_m=3,
        planned_run_length_m=3
    ),

    ProjectOperation(
        id="op_003",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=200,
        tool_type="bit",
        tool_diameter_mm=150,
        borehole_diameter_before_mm=70,
        borehole_diameter_after_mm=150
    ),

    ProjectOperation(
        id="op_004",
        sequence=4,
        operation_type="drilling",
        from_m=200,
        to_m=300,
        tool_type="bit",
        tool_diameter_mm=100
    )
]


# Тест 1. Проверка операций
assert validate_project_operations(operations)


# Тест 2. Проверка последовательности
sequence = get_project_sequence(operations)

assert sequence[0].id == "op_001"
assert sequence[1].id == "op_002"
assert sequence[2].id == "op_003"
assert sequence[3].id == "op_004"


# Тест 3. Перекрывающиеся интервалы допустимы
assert sequence[1].from_m == sequence[2].from_m
assert sequence[1].to_m == sequence[2].to_m


# Тест 4. Wireline
wireline_operation = ProjectOperation(
    id="op_005",
    sequence=5,
    operation_type="coring",
    from_m=300,
    to_m=400,
    coring_method="wireline",
    core_receiver_length_m=3,
    planned_run_length_m=3
)

assert validate_project_operation(wireline_operation)


# Тест 5. Отсутствие способа подъёма керна
invalid_coring = ProjectOperation(
    id="op_006",
    sequence=6,
    operation_type="coring",
    from_m=400,
    to_m=500,
    core_receiver_length_m=3,
    planned_run_length_m=3
)

try:
    validate_project_operation(invalid_coring)
    raise AssertionError(
        "Отсутствие способа подъёма керна не обнаружено."
    )
except ValueError:
    pass


# Тест 6. Повторный ID
try:
    duplicate_operations = [
        operations[0],
        ProjectOperation(
            id="op_001",
            sequence=5,
            operation_type="drilling",
            from_m=300,
            to_m=400
        )
    ]

    validate_project_operations(duplicate_operations)

    raise AssertionError(
        "Повторный ID не обнаружен."
    )
except ValueError:
    pass


# Тест 7. Неправильный диаметр расширения
invalid_expansion = ProjectOperation(
    id="op_007",
    sequence=7,
    operation_type="expansion",
    from_m=100,
    to_m=200,
    borehole_diameter_before_mm=150,
    borehole_diameter_after_mm=100
)

try:
    validate_project_operation(invalid_expansion)

    raise AssertionError(
        "Некорректный диаметр расширения не обнаружен."
    )
except ValueError:
    pass


print("Все проверки проектных технологических операций успешно пройдены!")
