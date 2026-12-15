"""Изолированная демонстрационная модель непрерывного графика GTN.

Это НЕ часть рабочего расчёта приложения. Все длительности в сценариях
условные и служат только для проверки логики последовательности и суммы.
"""
from dataclasses import dataclass
from typing import Optional


DRILLING_KINDS = {"drilling", "coring", "expansion", "reaming"}


@dataclass(frozen=True)
class PlannedOperation:
    operation_id: str
    label: str
    kind: str
    from_m: float
    to_m: float
    duration_hours: float
    # Для ОФР и прочих операций с несколькими интервалами длительность
    # задаётся один раз на всю операцию.
    interval_count: int = 1


@dataclass(frozen=True)
class TimelineRow:
    number: int
    operation_id: str
    label: str
    depth_m: Optional[float]
    duration_hours: float
    row_type: str


def build_continuous_timeline(
    operations,
    lifting_speed_m_h,
    lowering_speed_m_h,
):
    """Собирает непрерывную последовательность работ и переходов.

    Правила демонстрационной модели:
    - буровые операции требуют бурильную колонну в скважине;
    - перед небуровой операцией бурильная колонна извлекается;
    - перед следующей буровой операцией колонна спускается до from_m;
    - длительность каждой технологической операции учитывается ровно раз;
    - ОФР не порождает фиктивных механических событий;
    - в конце проекта оставшаяся в скважине колонна извлекается.
    """
    if lifting_speed_m_h <= 0 or lowering_speed_m_h <= 0:
        raise ValueError("Скорости подъёма и спуска должны быть больше нуля.")
    if not operations:
        raise ValueError("Не задано ни одной операции.")

    ids = [op.operation_id for op in operations]
    if len(ids) != len(set(ids)):
        raise ValueError("ID операций должны быть уникальными.")

    rows = []
    drill_string_in_hole = False
    drill_string_depth = 0.0

    def add_row(operation_id, label, depth, duration, row_type):
        rows.append(TimelineRow(
            number=len(rows) + 1,
            operation_id=operation_id,
            label=label,
            depth_m=depth,
            duration_hours=float(duration),
            row_type=row_type,
        ))

    for op in operations:
        if op.to_m <= op.from_m or op.from_m < 0:
            raise ValueError(f"{op.operation_id}: некорректный интервал глубин.")
        if op.duration_hours <= 0:
            raise ValueError(f"{op.operation_id}: длительность должна быть больше нуля.")
        if op.interval_count < 1:
            raise ValueError(f"{op.operation_id}: число интервалов должно быть положительным.")

        needs_drill_string = op.kind in DRILLING_KINDS

        if needs_drill_string and not drill_string_in_hole:
            run_time = op.from_m / lowering_speed_m_h
            if run_time > 0:
                add_row(
                    op.operation_id,
                    "Спуск бурового инструмента",
                    op.from_m,
                    run_time,
                    "physical_event",
                )
            drill_string_in_hole = True

        elif not needs_drill_string and drill_string_in_hole:
            trip_time = drill_string_depth / lifting_speed_m_h
            add_row(
                op.operation_id,
                "Извлечение бурового инструмента",
                drill_string_depth,
                trip_time,
                "physical_event",
            )
            drill_string_in_hole = False

        # Вся длительность операции учитывается один раз,
        # даже если у ОФР несколько разобщённых интервалов.
        add_row(
            op.operation_id,
            op.label,
            None,
            op.duration_hours,
            "operation",
        )

        if needs_drill_string:
            drill_string_depth = op.to_m

    if drill_string_in_hole:
        trip_time = drill_string_depth / lifting_speed_m_h
        add_row(
            operations[-1].operation_id,
            "Заключительное извлечение бурового инструмента",
            drill_string_depth,
            trip_time,
            "physical_event",
        )

    total = sum(row.duration_hours for row in rows)
    operation_total = sum(
        row.duration_hours for row in rows if row.row_type == "operation"
    )
    movement_total = total - operation_total

    return {
        "rows": rows,
        "operation_time_hours": operation_total,
        "movement_time_hours": movement_total,
        "total_time_hours": total,
    }


def example_simple():
    """Бурение -> обсадка -> бурение -> ОФР -> бурение."""
    return [
        PlannedOperation("op-01", "Бурение 0–100 м", "drilling", 0, 100, 20),
        PlannedOperation("op-02", "Обсадка 0–100 м", "casing", 0, 100, 8),
        PlannedOperation("op-03", "Бурение 100–150 м", "drilling", 100, 150, 10),
        PlannedOperation("op-04", "ОФР: откачка, два интервала", "ofr", 100, 150, 168, 2),
        PlannedOperation("op-05", "Бурение 150–180 м", "drilling", 150, 180, 6),
    ]


def example_extended():
    """Условная расширенная схема по примеру пользователя.

    Типы извлечения обсадки, замены фильтровой части и тампонирования
    представлены как отдельные небуровые операции только в этом прототипе.
    """
    return [
        PlannedOperation("op-01", "Бурение 0–100 м", "drilling", 0, 100, 20),
        PlannedOperation("op-02", "Обсадка 0–100 м", "casing", 0, 100, 8),
        PlannedOperation("op-03", "Бурение 100–150 м", "drilling", 100, 150, 10),
        PlannedOperation("op-04", "Обсадка 0–150 м с фильтром 130–150 м", "casing", 0, 150, 12),
        PlannedOperation("op-05", "ОФР: опытная откачка", "ofr", 130, 150, 168, 1),
        PlannedOperation("op-06", "Извлечение временной обсадки", "casing_removal", 0, 150, 6),
        PlannedOperation("op-07", "Замена фильтровой части глухой трубой", "filter_replacement", 130, 150, 5),
        PlannedOperation("op-08", "Повторная обсадка 0–150 м", "casing", 0, 150, 10),
        PlannedOperation("op-09", "Бурение 150–300 м", "drilling", 150, 300, 30),
        PlannedOperation("op-10", "Обсадка 0–280 м", "casing", 0, 280, 15),
        PlannedOperation("op-11", "ОФР в открытом стволе 280–300 м", "ofr", 280, 300, 168, 1),
        PlannedOperation("op-12", "Тампонирование 280–300 м", "tamponage", 280, 300, 4),
    ]


def print_report(title, result):
    print(f"\n{title}")
    print("-" * 88)
    print(f"{'№':>2}  {'Событие / операция':<52} {'Глубина':>10} {'Время, ч':>12}")
    print("-" * 88)
    for row in result["rows"]:
        depth = "—" if row.depth_m is None else f"{row.depth_m:.1f} м"
        print(f"{row.number:>2}  {row.label:<52} {depth:>10} {row.duration_hours:>12.3f}")
    print("-" * 88)
    print(f"Технологические операции: {result['operation_time_hours']:.3f} ч")
    print(f"Переходы бурового инструмента: {result['movement_time_hours']:.3f} ч")
    print(f"ОБЩЕЕ НЕПРЕРЫВНОЕ ВРЕМЯ: {result['total_time_hours']:.3f} ч")
    print(f"В сутках непрерывной работы: {result['total_time_hours'] / 24:.3f}")


if __name__ == "__main__":
    print_report(
        "МОДЕЛЬ 1. ПРОСТАЯ ПОСЛЕДОВАТЕЛЬНОСТЬ",
        build_continuous_timeline(example_simple(), 300, 300),
    )
    print_report(
        "МОДЕЛЬ 2. РАСШИРЕННАЯ ПОСЛЕДОВАТЕЛЬНОСТЬ",
        build_continuous_timeline(example_extended(), 300, 300),
    )
