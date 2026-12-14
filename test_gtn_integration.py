
from src.gtn.project import ProjectOperation
from src.gtn.integration import (
    build_physical_events,
    calculate_project_schedule,
)
from src.gtn.models import PhysicalEvent


operations = [
    ProjectOperation(
        id="DR-001",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="drill_bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="DR-002",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=250,
        tool_type="drill_bit",
        tool_diameter_mm=250
    )
]

# Проверяем преобразование событий.
events = build_physical_events(operations)

assert events
assert all(
    isinstance(event, PhysicalEvent)
    for event in events
)

assert all(
    event.linked_operations
    for event in events
)

assert len({
    event.id for event in events
}) == len(events)

# Проверяем формирование баланса.
result = calculate_project_schedule(
    operations,
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={
        "DR-001": 2.0,
        "DR-002": 3.0,
    },
    additional_time_hours=2.0
)

assert result["event_count"] == len(result["events"])

assert result["mechanical_time_hours"] == 5.0
assert result["balance"]["total_time_hours"] > 7.0

assert all(
    event.time_hours >= 0
    for event in result["events"]
)

print("Преобразование физических событий пройдено!")
print("Связи событий с операциями проверены!")
print("Формирование предварительного графика пройдено!")
