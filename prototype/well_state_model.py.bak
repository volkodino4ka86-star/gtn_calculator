"""Изолированная модель состояния скважины и непрерывного времени.

Не подключена к приложению. Предназначена для проверки технологической логики
до переноса в рабочие модули.
"""
from dataclasses import dataclass, field
from typing import Optional


DRILLING_KINDS = {"drilling", "expansion", "reaming", "coring"}
NON_DRILLING_KINDS = {
    "casing", "filter", "ofr", "casing_removal",
    "filter_replacement", "tamponage",
}


@dataclass(frozen=True)
class PlannedStep:
    operation_id: str
    label: str
    kind: str
    from_m: float
    to_m: float
    duration_hours: float
    tool_id: Optional[str] = None
    component_id: Optional[str] = None
    component_role: str = "permanent"
    filter_intervals: tuple = ()
    ofr_intervals: tuple = ()
    target_component_id: Optional[str] = None


@dataclass
class WellComponent:
    component_id: str
    kind: str
    from_m: float
    to_m: float
    role: str = "permanent"
    filter_intervals: tuple = ()
    blanked_filter: bool = False


@dataclass
class WellState:
    drilled_depth_m: float = 0.0
    drill_string_depth_m: Optional[float] = None
    drill_string_id: Optional[str] = None
    components: list = field(default_factory=list)
    tamponed_intervals: list = field(default_factory=list)

    @property
    def uncased_intervals(self):
        """Пробурённые участки, не перекрытые установленными колоннами."""
        covered = sorted(
            (max(0.0, c.from_m), min(self.drilled_depth_m, c.to_m))
            for c in self.components
            if c.from_m < self.drilled_depth_m and c.to_m > 0
        )
        merged = []
        for start, end in covered:
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)

        intervals = []
        cursor = 0.0
        for start, end in merged:
            if start > cursor:
                intervals.append((cursor, start))
            cursor = max(cursor, end)
        if cursor < self.drilled_depth_m:
            intervals.append((cursor, self.drilled_depth_m))
        return tuple(intervals)

    @property
    def open_hole_intervals(self):
        """Незакреплённые и ещё не затампонированные участки ствола."""
        result = []
        for start, end in self.uncased_intervals:
            cuts = sorted(
                (max(start, a), min(end, b))
                for a, b in self.tamponed_intervals
                if _overlaps(start, end, a, b)
            )
            cursor = start
            for cut_start, cut_end in cuts:
                if cut_start > cursor:
                    result.append((cursor, cut_start))
                cursor = max(cursor, cut_end)
            if cursor < end:
                result.append((cursor, end))
        return tuple(result)


@dataclass(frozen=True)
class TimelineEntry:
    number: int
    operation_id: str
    label: str
    depth_m: Optional[float]
    duration_hours: float
    entry_type: str


def _validate_interval(start, end, label):
    if start < 0 or end <= start:
        raise ValueError(f"{label}: некорректный интервал глубин.")


def _overlaps(a0, a1, b0, b1):
    return max(a0, b0) < min(a1, b1)


def build_well_timeline(steps, lifting_speed_m_h, lowering_speed_m_h,
                        initial_state=None, final_pullout=True):
    """Построить последовательность работ, переходов и конечное состояние.

    Время работы каждой операции задаётся один раз. Подъём/спуск бурильной
    колонны рассчитывается от фактической глубины её текущего положения.
    """
    if lifting_speed_m_h <= 0 or lowering_speed_m_h <= 0:
        raise ValueError("Скорости подъёма и спуска должны быть больше нуля.")
    if not steps:
        raise ValueError("Не задано ни одной операции.")

    ids = [step.operation_id for step in steps]
    if len(ids) != len(set(ids)):
        raise ValueError("ID операций должны быть уникальными.")

    state = initial_state or WellState()
    rows = []
    operation_total = 0.0
    movement_total = 0.0

    def add(operation_id, label, depth, duration, entry_type):
        rows.append(TimelineEntry(
            len(rows) + 1, operation_id, label, depth,
            float(duration), entry_type
        ))

    def pull_out(step):
        nonlocal movement_total
        if state.drill_string_depth_m is not None:
            depth = state.drill_string_depth_m
            duration = depth / lifting_speed_m_h
            add(step.operation_id, "Извлечение бурового инструмента",
                depth, duration, "movement")
            movement_total += duration
            state.drill_string_depth_m = None
            state.drill_string_id = None

    def run_in(step):
        nonlocal movement_total
        depth = step.from_m
        duration = depth / lowering_speed_m_h
        if duration > 0:
            add(step.operation_id, "Спуск бурового инструмента",
                depth, duration, "movement")
            movement_total += duration
        state.drill_string_depth_m = depth
        state.drill_string_id = step.tool_id or "default-drill-string"

    for step in steps:
        _validate_interval(step.from_m, step.to_m, step.operation_id)
        if step.duration_hours <= 0:
            raise ValueError(
                f"{step.operation_id}: длительность должна быть больше нуля."
            )
        if step.kind not in DRILLING_KINDS | NON_DRILLING_KINDS:
            raise ValueError(f"{step.operation_id}: неизвестный тип операции {step.kind}.")

        if step.kind in DRILLING_KINDS:
            if step.from_m > state.drilled_depth_m + 1e-6:
                raise ValueError(
                    f"{step.operation_id}: нельзя начать работы с {step.from_m} м; "
                    f"пробуренная глубина составляет {state.drilled_depth_m} м."
                )
            desired_tool = step.tool_id or "default-drill-string"
            if state.drill_string_depth_m is not None:
                if state.drill_string_id != desired_tool:
                    pull_out(step)
                    run_in(step)
                elif abs(state.drill_string_depth_m - step.from_m) > 1e-6:
                    raise ValueError(
                        f"{step.operation_id}: инструмент находится на глубине "
                        f"{state.drill_string_depth_m} м, а операция начинается "
                        f"с {step.from_m} м. Нужен явный переход."
                    )
            else:
                run_in(step)
            state.drill_string_depth_m = step.to_m
            state.drilled_depth_m = max(state.drilled_depth_m, step.to_m)

        else:
            # Перед любой небуровой операцией бурильная колонна должна быть извлечена.
            pull_out(step)

            if step.kind in {"casing", "filter"}:
                if step.to_m > state.drilled_depth_m + 1e-6:
                    raise ValueError("Глубина установки колонны превышает пробуренную глубину.")
                component_id = step.component_id or step.operation_id
                if any(c.component_id == component_id for c in state.components):
                    raise ValueError(f"Компонент {component_id} уже существует.")
                for start, end in step.filter_intervals:
                    _validate_interval(start, end, "Интервал фильтра")
                    if start < step.from_m or end > step.to_m:
                        raise ValueError("Фильтровый интервал выходит за границы колонны.")
                state.components.append(WellComponent(
                    component_id, step.kind, step.from_m, step.to_m,
                    step.component_role, tuple(step.filter_intervals)
                ))

            elif step.kind == "casing_removal":
                target = step.target_component_id or step.component_id
                component = next(
                    (c for c in state.components if c.component_id == target), None
                )
                if component is None:
                    raise ValueError(f"Не найдена обсадка для извлечения: {target}.")
                if component.role != "temporary":
                    raise ValueError("Извлечение разрешено только для временной обсадки.")
                state.components.remove(component)

            elif step.kind == "filter_replacement":
                target = step.target_component_id or step.component_id
                component = next(
                    (c for c in state.components if c.component_id == target), None
                )
                if component is None or component.kind != "filter":
                    raise ValueError(f"Не найден фильтр для замены: {target}.")
                component.filter_intervals = ()
                component.blanked_filter = True

            elif step.kind == "tamponage":
                if step.to_m > state.drilled_depth_m + 1e-6:
                    raise ValueError("Глубина тампонирования превышает пробуренную глубину.")
                state.tamponed_intervals.append((step.from_m, step.to_m))

            elif step.kind == "ofr":
                if not step.ofr_intervals:
                    raise ValueError("Для ОФР необходимо задать хотя бы один интервал.")
                if step.to_m > state.drilled_depth_m + 1e-6:
                    raise ValueError("Интервал ОФР глубже фактически пробуренной скважины.")
                for start, end in step.ofr_intervals:
                    _validate_interval(start, end, "Интервал ОФР")
                    if start < step.from_m or end > step.to_m:
                        raise ValueError("Интервал ОФР выходит за границы операции.")
                    if end > state.drilled_depth_m + 1e-6:
                        raise ValueError("Интервал ОФР выходит за пробуренную глубину.")
                    if any(_overlaps(start, end, a, b)
                           for a, b in state.tamponed_intervals):
                        raise ValueError("ОФР задана на затампонированном интервале.")

        add(step.operation_id, step.label, None, step.duration_hours, "operation")
        operation_total += step.duration_hours

    if final_pullout and steps:
        pull_out(steps[-1])

    total = operation_total + movement_total
    return {
        "entries": rows,
        "state": state,
        "operation_time_hours": operation_total,
        "movement_time_hours": movement_total,
        "total_time_hours": total,
        "total_time_days": total / 24.0,
    }


def example_simple_steps():
    return [
        PlannedStep("d1", "Бурение 0–100 м", "drilling", 0, 100, 20, "bit-1"),
        PlannedStep("c1", "Обсадка 0–100 м", "casing", 0, 100, 8),
        PlannedStep("d2", "Бурение 100–150 м", "drilling", 100, 150, 10, "bit-1"),
        PlannedStep("o1", "ОФР: два интервала", "ofr", 100, 150, 168,
                    ofr_intervals=((110, 120), (130, 145))),
        PlannedStep("d3", "Бурение 150–180 м", "drilling", 150, 180, 6, "bit-1"),
    ]


def example_extended_steps():
    return [
        PlannedStep("d1", "Бурение 0–100 м", "drilling", 0, 100, 20, "bit-1"),
        PlannedStep("c1", "Временная обсадка 0–100 м", "casing", 0, 100, 8,
                    component_id="temp-100", component_role="temporary"),
        PlannedStep("d2", "Бурение 100–150 м", "drilling", 100, 150, 10, "bit-1"),
        PlannedStep("f1", "Обсадка с фильтром 0–150 м", "filter", 0, 150, 12,
                    component_id="screen-150", filter_intervals=((130, 150),)),
        PlannedStep("o1", "ОФР: опытная откачка", "ofr", 130, 150, 168,
                    ofr_intervals=((130, 150),)),
        PlannedStep("r1", "Извлечение временной обсадки", "casing_removal",
                    0, 100, 6, target_component_id="temp-100"),
        PlannedStep("fr1", "Замена фильтровой части глухой трубой",
                    "filter_replacement", 130, 150, 5,
                    target_component_id="screen-150"),
        PlannedStep("c2", "Повторная обсадка 0–150 м", "casing", 0, 150, 10,
                    component_id="final-150"),
        PlannedStep("d3", "Бурение 150–300 м", "drilling", 150, 300, 30, "bit-1"),
        PlannedStep("c3", "Обсадка 0–280 м", "casing", 0, 280, 15,
                    component_id="upper-280"),
        PlannedStep("o2", "ОФР в открытом стволе 280–300 м", "ofr",
                    280, 300, 168, ofr_intervals=((280, 300),)),
        PlannedStep("t1", "Тампонирование 280–300 м", "tamponage",
                    280, 300, 4),
    ]


if __name__ == "__main__":
    for title, steps in (
        ("ПРОСТАЯ МОДЕЛЬ", example_simple_steps()),
        ("РАСШИРЕННАЯ МОДЕЛЬ", example_extended_steps()),
    ):
        result = build_well_timeline(steps, 300, 300)
        print("\\n" + title)
        for row in result["entries"]:
            depth = "—" if row.depth_m is None else f"{row.depth_m:.1f} м"
            print(f"{row.number:>2}. {row.label:<48} {depth:>10} {row.duration_hours:>9.3f} ч")
        print(f"Операции: {result['operation_time_hours']:.3f} ч")
        print(f"Переходы: {result['movement_time_hours']:.3f} ч")
        print(f"ИТОГО: {result['total_time_hours']:.3f} ч "
              f"({result['total_time_days']:.3f} суток)")
        print("Состояние компонентов:",
              [(c.component_id, c.kind, c.role, c.blanked_filter)
               for c in result["state"].components])
        print("Затампонированные интервалы:", result["state"].tamponed_intervals)
