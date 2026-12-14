
def validate_physical_events(events, operations):
    """
    Проверка физических событий и связанных с ними операций.

    Проверяет:
    - уникальность ID событий;
    - наличие ID операций;
    - существование связанных операций;
    - отсутствие повторных связей внутри события.
    """

    event_ids = set()
    operation_ids = {
        operation.id for operation in operations
    }

    for event in events:
        if not event.id:
            raise ValueError(
                "У физического события отсутствует ID."
            )

        if event.id in event_ids:
            raise ValueError(
                f"Повторный ID события: {event.id}"
            )

        event_ids.add(event.id)

        if event.time_hours < 0:
            raise ValueError(
                f"Отрицательное время события {event.id}."
            )

        linked_ids = event.linked_operations

        if len(linked_ids) != len(set(linked_ids)):
            raise ValueError(
                f"Повторная связь операции в событии {event.id}."
            )

        for operation_id in linked_ids:
            if operation_id not in operation_ids:
                raise ValueError(
                    f"Событие {event.id} связано "
                    f"с неизвестной операцией {operation_id}."
                )

    return True


def calculate_event_time(events):
    """
    Суммирование времени физических событий.

    Каждое событие учитывается один раз.
    """

    event_ids = set()
    total_time = 0.0

    for event in events:
        if event.id in event_ids:
            raise ValueError(
                f"Повторный учёт события {event.id}."
            )

        event_ids.add(event.id)

        if event.time_hours < 0:
            raise ValueError(
                f"Некорректное время события {event.id}."
            )

        total_time += event.time_hours

    return {
        "event_count": len(events),
        "total_time_hours": total_time
    }


def attach_operation_to_event(
    event,
    operation_id
):
    """
    Привязка технологической задачи
    к существующему физическому событию.

    Повторная привязка одной задачи запрещена.
    """

    if not operation_id:
        raise ValueError(
            "Необходимо указать ID операции."
        )

    if operation_id in event.linked_operations:
        raise ValueError(
            f"Операция {operation_id} уже связана "
            f"с событием {event.id}."
        )

    event.linked_operations.append(operation_id)

    return event


def calculate_schedule_balance(
    mechanical_time_hours,
    events,
    additional_time_hours=0.0
):
    """
    Формирование предварительного баланса времени.

    mechanical_time_hours — механическое время бурения.
    events — физические события.
    additional_time_hours — дополнительные работы,
    не включённые в физические события.
    """

    if mechanical_time_hours < 0:
        raise ValueError(
            "Механическое время не может быть отрицательным."
        )

    if additional_time_hours < 0:
        raise ValueError(
            "Дополнительное время не может быть отрицательным."
        )

    event_result = calculate_event_time(events)

    total_time = (
        mechanical_time_hours
        + event_result["total_time_hours"]
        + additional_time_hours
    )

    return {
        "mechanical_time_hours": mechanical_time_hours,
        "event_time_hours": event_result["total_time_hours"],
        "additional_time_hours": additional_time_hours,
        "total_time_hours": total_time
    }
