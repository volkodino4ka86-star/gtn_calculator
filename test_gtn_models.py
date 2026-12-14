
from src.gtn.models import (
    WorkInterval,
    DrillingTool,
    ToolUsage,
    TechnologyOperation,
    PhysicalEvent,
    GTNCalculation
)


# Проверка интервала
interval = WorkInterval(
    id="work_001",
    operation_type="drilling",
    from_m=0,
    to_m=150,
    diameter_mm=295.3
)

assert interval.length_m == 150


# Проверка инструмента
tool = DrillingTool(
    id="tool_001",
    tool_type="bit",
    diameter_mm=295.3,
    resource_m=100,
    resource_hours=20,
    used_m=30,
    used_hours=5
)

assert tool.remaining_m == 70
assert tool.remaining_hours == 15


# Проверка истории использования
usage = ToolUsage(
    id="usage_001",
    tool_id="tool_001",
    operation_id="operation_001",
    used_m=30,
    used_hours=5
)


# Проверка технологической операции
operation = TechnologyOperation(
    id="operation_001",
    operation_type="drilling",
    from_m=0,
    to_m=150,
    tool_id="tool_001",
    mechanical_time_hours=15,
    sequence=1
)


# Проверка физического события
event = PhysicalEvent(
    id="event_001",
    event_type="trip_out",
    depth_m=150,
    time_hours=2.5,
    linked_operations=["operation_001"]
)


# Проверка общей модели
calculation = GTNCalculation(
    tools=[tool],
    tool_usage=[usage],
    operations=[operation],
    physical_events=[event]
)

assert len(calculation.tools) == 1
assert len(calculation.operations) == 1
assert calculation.version == 1

print("Все проверки GTN-моделей успешно пройдены!")
