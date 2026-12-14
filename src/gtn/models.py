
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class WorkInterval:
    """Интервал технологических работ."""

    id: str
    operation_type: str
    from_m: float
    to_m: float
    diameter_mm: Optional[float] = None

    @property
    def length_m(self) -> float:
        return self.to_m - self.from_m


@dataclass
class DrillingTool:
    """Отдельная единица породоразрушающего инструмента."""

    id: str
    tool_type: str
    diameter_mm: float
    resource_m: Optional[float] = None
    resource_hours: Optional[float] = None
    used_m: float = 0.0
    used_hours: float = 0.0
    status: str = "available"

    @property
    def remaining_m(self) -> Optional[float]:
        if self.resource_m is None:
            return None
        return max(0.0, self.resource_m - self.used_m)

    @property
    def remaining_hours(self) -> Optional[float]:
        if self.resource_hours is None:
            return None
        return max(0.0, self.resource_hours - self.used_hours)


@dataclass
class ToolUsage:
    """История использования конкретного инструмента."""

    id: str
    tool_id: str
    operation_id: str
    used_m: float = 0.0
    used_hours: float = 0.0


@dataclass
class TechnologyOperation:
    """Технологическая операция."""

    id: str
    operation_type: str
    from_m: Optional[float] = None
    to_m: Optional[float] = None
    tool_id: Optional[str] = None
    time_mode: str = "manual"
    mechanical_time_hours: float = 0.0
    sequence: int = 0
    description: str = ""


@dataclass
class PhysicalEvent:
    """Физическое технологическое событие."""

    id: str
    event_type: str
    depth_m: Optional[float] = None
    time_hours: float = 0.0
    linked_operations: list = field(default_factory=list)
    run_number: Optional[int] = None


@dataclass
class GTNCalculation:
    """Корневая модель расчёта GTN."""

    version: int = 1
    tools: list = field(default_factory=list)
    tool_usage: list = field(default_factory=list)
    operations: list = field(default_factory=list)
    physical_events: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    schedule: dict = field(default_factory=lambda: {
        "manual_order": False,
        "items": []
    })
    results: dict = field(default_factory=dict)

@dataclass
class ExpansionOperation:
    """Операция расширения существующего интервала."""

    id: str
    from_m: float
    to_m: float
    initial_diameter_mm: float
    final_diameter_mm: float
    tool_id: Optional[str] = None
    mechanical_time_hours: float = 0.0
    sequence: int = 0
    description: str = ""

    @property
    def length_m(self) -> float:
        return self.to_m - self.from_m

    @property
    def diameter_increase_mm(self) -> float:
        return self.final_diameter_mm - self.initial_diameter_mm
