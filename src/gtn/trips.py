
def calculate_trip_time(
    depth_m,
    lifting_speed_m_h,
    lowering_speed_m_h,
    auxiliary_time_hours=0.0
):
    """
    Расчёт полного цикла СПО.

    depth_m — глубина скважины, м.
    lifting_speed_m_h — скорость подъёма, м/ч.
    lowering_speed_m_h — скорость спуска, м/ч.
    auxiliary_time_hours — вспомогательное время, ч.
    """

    if depth_m < 0:
        raise ValueError("Глубина не может быть отрицательной.")

    if lifting_speed_m_h <= 0:
        raise ValueError(
            "Скорость подъёма должна быть больше нуля."
        )

    if lowering_speed_m_h <= 0:
        raise ValueError(
            "Скорость спуска должна быть больше нуля."
        )

    if auxiliary_time_hours < 0:
        raise ValueError(
            "Вспомогательное время не может быть отрицательным."
        )

    lifting_time = depth_m / lifting_speed_m_h

    lowering_time = depth_m / lowering_speed_m_h

    total_time = (
        lifting_time
        + lowering_time
        + auxiliary_time_hours
    )

    return {
        "lifting_time_hours": lifting_time,
        "lowering_time_hours": lowering_time,
        "auxiliary_time_hours": auxiliary_time_hours,
        "total_time_hours": total_time
    }


def calculate_lifting_time(
    depth_m,
    lifting_speed_m_h
):
    """Расчёт времени отдельного подъёма."""

    if depth_m < 0:
        raise ValueError("Глубина не может быть отрицательной.")

    if lifting_speed_m_h <= 0:
        raise ValueError(
            "Скорость подъёма должна быть больше нуля."
        )

    return depth_m / lifting_speed_m_h


def calculate_lowering_time(
    depth_m,
    lowering_speed_m_h
):
    """Расчёт времени отдельного спуска."""

    if depth_m < 0:
        raise ValueError("Глубина не может быть отрицательной.")

    if lowering_speed_m_h <= 0:
        raise ValueError(
            "Скорость спуска должна быть больше нуля."
        )

    return depth_m / lowering_speed_m_h


def calculate_multiple_trips(trips):
    """
    Суммирование нескольких физических событий СПО.

    Каждое событие передаётся отдельной записью.
    Повторяющиеся ID событий запрещены.
    """

    if not trips:
        return {
            "trip_count": 0,
            "total_time_hours": 0.0
        }

    event_ids = set()
    total_time = 0.0

    for index, trip in enumerate(trips, start=1):
        event_id = trip.get("id")

        if not event_id:
            raise ValueError(
                f"Событие {index}: отсутствует ID."
            )

        if event_id in event_ids:
            raise ValueError(
                f"Повторный ID физического события: {event_id}"
            )

        event_ids.add(event_id)

        time_hours = trip.get("time_hours")

        if time_hours is None or time_hours < 0:
            raise ValueError(
                f"Событие {event_id}: некорректное время."
            )

        total_time += time_hours

    return {
        "trip_count": len(trips),
        "total_time_hours": total_time
    }
