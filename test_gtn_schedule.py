
from src.gtn.models import (
    TechnologyOperation,
    PhysicalEvent
)

from src.gtn.schedule import (
    validate_physical_events,
    calculate_event_time,
    attach_operation_to_event,
    calculate_schedule_balance
)


# Создаём технологические задачи
operations = [
    TechnologyOperation(
        id="operation_001",
        operation_type="bit_replacement"
    ),
    TechnologyOperation(
        id="operation_002",
        operation_type="core_retrieval"
    ),
    TechnologyOperation(
        id="operation_003",
        operation_type="bha_replacement"
    )
]


# Создаём один физический подъём
event = PhysicalEvent(
    id="event_001",
    event_type="trip_out",
    depth_m=300,
    time_hours=2.0
)


# Привязываем три задачи к одному подъёму
attach_operation_to_event(event, "operation_001")
attach_operation_to_event(event, "operation_002")
attach_operation_to_event(event, "operation_003")


# Проверяем количество связанных задач
assert len(event.linked_operations) == 3


# Проверяем физические события
assert validate_physical_events(
    [event],
    operations
)


# Проверяем время подъёма
result = calculate_event_time([event])

assert result["event_count"] == 1
assert result["total_time_hours"] == 2.0


# Проверяем общий баланс
balance = calculate_schedule_balance(
    mechanical_time_hours=10.0,
    events=[event],
    additional_time_hours=1.5
)

assert balance["mechanical_time_hours"] == 10.0
assert balance["event_time_hours"] == 2.0
assert balance["additional_time_hours"] == 1.5
assert balance["total_time_hours"] == 13.5


# Проверяем защиту от повторной привязки
try:
    attach_operation_to_event(
        event,
        "operation_001"
    )

    raise AssertionError(
        "Повторная привязка не обнаружена."
    )

except ValueError:
    pass


# Проверяем защиту от неизвестной операции
invalid_event = PhysicalEvent(
    id="event_002",
    event_type="trip_in",
    time_hours=1.0,
    linked_operations=["unknown_operation"]
)

try:
    validate_physical_events(
        [invalid_event],
        operations
    )

    raise AssertionError(
        "Неизвестная операция не обнаружена."
    )

except ValueError:
    pass


print("Все проверки технологического графика успешно пройдены!")
