
"""
Интеграционный слой GTN.

Объединяет проектные операции, физическую
последовательность и расчёт технологического графика.
"""

import math

from src.gtn.sequence import generate_project_sequence
from src.gtn.models import PhysicalEvent
from src.gtn.schedule import (
    validate_physical_events,
    calculate_schedule_balance,
)
from src.gtn.trips import (
    calculate_lifting_time,
    calculate_lowering_time,
)


def build_physical_events(operations):
    raw_events = generate_project_sequence(operations)

    events = []

    for item in raw_events:
        operation_id = item.get("operation_id")

        if not operation_id:
            raise ValueError(
                f"Событие {item.get('id')} "
                "не связано с проектной операцией."
            )

        events.append(
            PhysicalEvent(
                id=item["id"],
                event_type=item["event_type"],
                depth_m=item.get("depth_m"),
                time_hours=0.0,
                linked_operations=[operation_id],
                run_number=item.get("run_number")
            )
        )

    validate_physical_events(events, operations)

    return events


def calculate_project_schedule(
    operations,
    lifting_speed_m_h,
    lowering_speed_m_h,
    operation_time_hours=None,
    core_retrieval_time_hours=0.0,
    core_installation_time_hours=0.0,
    auxiliary_time_by_event_type=None,
    additional_time_hours=0.0,
    lifting_speed_by_operation=None,
    lowering_speed_by_operation=None,
    core_retrieval_time_by_operation=None,
    core_installation_time_by_operation=None,
    auxiliary_time_by_operation=None,
):
    """
    Расчёт времени проектных операций и физических событий.

    operation_time_hours:
        необязательное переопределение {operation_id: время
        технологической работы, ч}. Если словарь не содержит
        операцию, используется operation.mechanical_time_hours.
        Время физических событий (СПО, извлечение и установка
        керноприёмника) сюда не включается: оно рассчитывается отдельно.

    Для колонкового бурения время технологической работы
    распределяется пропорционально длине каждого кернового рейса.
    Это правило исключает повторный учёт СПО и операций с керноприёмником.
    """

    if not math.isfinite(float(lifting_speed_m_h)) or lifting_speed_m_h <= 0:
        raise ValueError("Скорость подъёма должна быть больше нуля.")

    if not math.isfinite(float(lowering_speed_m_h)) or lowering_speed_m_h <= 0:
        raise ValueError("Скорость спуска должна быть больше нуля.")

    for value, label in (
        (core_retrieval_time_hours, "Время извлечения керна"),
        (core_installation_time_hours, "Время установки керноприёмника"),
        (additional_time_hours, "Дополнительное время"),
    ):
        if not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"{label} некорректно.")

    operation_time_hours = operation_time_hours or {}

    auxiliary_time_by_event_type = (
        auxiliary_time_by_event_type or {}
    )
    lifting_speed_by_operation = dict(lifting_speed_by_operation or {})
    lowering_speed_by_operation = dict(lowering_speed_by_operation or {})
    core_retrieval_time_by_operation = dict(core_retrieval_time_by_operation or {})
    core_installation_time_by_operation = dict(core_installation_time_by_operation or {})
    auxiliary_time_by_operation = dict(auxiliary_time_by_operation or {})

    for mapping, label, allow_zero in (
        (lifting_speed_by_operation, "Скорость подъёма", False),
        (lowering_speed_by_operation, "Скорость спуска", False),
        (core_retrieval_time_by_operation, "Время извлечения керна", True),
        (core_installation_time_by_operation, "Время установки керноприёмника", True),
        (auxiliary_time_by_operation, "Вспомогательное время рейса", True),
    ):
        for operation_id, value in mapping.items():
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{label} операции {operation_id} задано некорректно.")
            if not math.isfinite(numeric_value) or numeric_value < 0 or (not allow_zero and numeric_value == 0):
                raise ValueError(f"{label} операции {operation_id} задана некорректно.")
            mapping[operation_id] = numeric_value

    operations_by_id = {
        operation.id: operation
        for operation in operations
    }

    events = build_physical_events(operations)

    mechanical_time = 0.0
    mechanical_time_by_event = {}

    mechanical_event_types = {
        "drilling",
        "expansion",
        "reaming",
        "coring",
        "casing",
        "filter",
        "perforation",
        "gis",
        "custom",
    }

    for event in events:

        operation_id = event.linked_operations[0]
        operation = operations_by_id[operation_id]

        event_type = event.event_type

        if event_type in mechanical_event_types:

            supplied_time = operation_time_hours.get(
                operation_id,
                getattr(operation, "mechanical_time_hours", None),
            )
            if supplied_time is None:
                raise ValueError(
                    f"Не задано плановое механическое время операции "
                    f"{operation_id}."
                )

            total_operation_time = float(supplied_time)

            if not math.isfinite(total_operation_time) or total_operation_time <= 0:
                raise ValueError(
                    f"Механическое время операции {operation_id} должно быть больше нуля."
                )

            if event_type == "coring":

                run_number = event.run_number if hasattr(
                    event, "run_number"
                ) else None

                if run_number is None:
                    raise ValueError(
                        "Не указан номер кернового рейса."
                    )

                run_length = min(
                    operation.planned_run_length_m,
                    operation.to_m - operation.from_m
                    - (run_number - 1)
                    * operation.planned_run_length_m
                )

                interval_length = (
                    operation.to_m - operation.from_m
                )

                event_mechanical_time = (
                    total_operation_time
                    * run_length
                    / interval_length
                )

            else:
                event_mechanical_time = total_operation_time

            mechanical_time += event_mechanical_time
            mechanical_time_by_event[event.id] = event_mechanical_time
            if event_type == "coring":
                event.time_hours = float(auxiliary_time_by_operation.get(operation_id, 0.0))
                if not math.isfinite(event.time_hours) or event.time_hours < 0:
                    raise ValueError(f"Некорректное вспомогательное время кернового рейса {operation_id}.")

        elif event_type == "run_in":

            event.time_hours = calculate_lowering_time(
                event.depth_m,
                lowering_speed_by_operation.get(operation_id, lowering_speed_m_h)
            )

        elif event_type == "trip_out":

            event.time_hours = calculate_lifting_time(
                event.depth_m,
                lifting_speed_by_operation.get(operation_id, lifting_speed_m_h)
            )

        elif event_type == "core_retrieval":

            event.time_hours = float(core_retrieval_time_by_operation.get(operation_id, core_retrieval_time_hours))

        elif event_type == "core_installation":

            event.time_hours = float(core_installation_time_by_operation.get(operation_id, core_installation_time_hours))

        else:

            event.time_hours = float(
                auxiliary_time_by_event_type.get(
                    event_type, 0.0
                )
            )

            if not math.isfinite(event.time_hours) or event.time_hours < 0:
                raise ValueError(
                    f"Некорректное время события {event_type}."
                )

    # Продолжительность ОФР учитывается один раз на всю операцию,
    # независимо от числа интервалов, и не превращается в физические события.
    ofr_time_hours = sum(
        float(operation.ofr_duration_hours or 0.0)
        for operation in operations
        if operation.operation_type == "ofr"
    )

    balance = calculate_schedule_balance(
        mechanical_time_hours=mechanical_time,
        events=events,
        additional_time_hours=additional_time_hours + ofr_time_hours
    )

    total_time_hours = balance["total_time_hours"]

    # Хронологическая шкала: события сгруппированы по проектным операциям,
    # а механическое время распределено по соответствующим физическим этапам.
    timeline = []
    elapsed_hours = 0.0
    events_by_operation = {}
    for event in events:
        operation_id = event.linked_operations[0]
        events_by_operation.setdefault(operation_id, []).append(event)

    for operation in sorted(operations, key=lambda item: item.sequence):
        operation_events = events_by_operation.get(operation.id, [])
        if operation.operation_type == "ofr":
            rows = [{
                "event_type": "ofr",
                "depth_m": None,
                "duration_hours": float(operation.ofr_duration_hours or 0.0),
            }]
        else:
            rows = []
            for event in operation_events:
                duration = mechanical_time_by_event.get(event.id, 0.0) + event.time_hours
                rows.append({
                    "event_type": event.event_type,
                    "depth_m": (
                        f"{operation.from_m:g}–{operation.to_m:g}"
                        if event.event_type == "gis" else event.depth_m
                    ),
                    "duration_hours": duration,
                })

        for row in rows:
            duration = row["duration_hours"]
            start = elapsed_hours
            elapsed_hours += duration
            timeline.append({
                "№": len(timeline) + 1,
                "Операция": operation.id,
                "Работа / событие": row["event_type"],
                "Глубина, м": row["depth_m"],
                "Длительность, ч": duration,
                "Начало, ч": round(start, 4),
                "Окончание, ч": round(elapsed_hours, 4),
                "Начало, сутки": round(start / 24.0, 4),
                "Окончание, сутки": round(elapsed_hours / 24.0, 4),
            })

    if additional_time_hours > 0:
        start = elapsed_hours
        elapsed_hours += additional_time_hours
        timeline.append({
            "№": len(timeline) + 1,
            "Операция": "Дополнительное время",
            "Работа / событие": "additional",
            "Глубина, м": None,
            "Длительность, ч": additional_time_hours,
            "Начало, ч": round(start, 4),
            "Окончание, ч": round(elapsed_hours, 4),
            "Начало, сутки": round(start / 24.0, 4),
            "Окончание, сутки": round(elapsed_hours / 24.0, 4),
        })

    if not math.isclose(elapsed_hours, total_time_hours, rel_tol=1e-9, abs_tol=1e-6):
        raise RuntimeError(
            "Хронологическая шкала не совпадает с итоговым балансом времени."
        )

    return {
        "timeline": timeline,
        "events": events,
        "event_count": len(events),
        "mechanical_time_hours": mechanical_time,
        "ofr_time_hours": ofr_time_hours,
        "total_time_hours": total_time_hours,
        "total_time_days": total_time_hours / 24.0,
        "balance": balance,
    }
