
def validate_drilled_intervals(intervals):
    """
    Проверка первоначальных интервалов бурения.

    Интервалы могут соприкасаться границами,
    но не должны перекрываться.
    """

    if not intervals:
        raise ValueError("Не заданы интервалы бурения.")

    sorted_intervals = sorted(
        intervals,
        key=lambda item: item.from_m
    )

    previous_end = None

    for interval in sorted_intervals:
        if interval.from_m < 0:
            raise ValueError(
                "Начальная глубина не может быть отрицательной."
            )

        if interval.to_m <= interval.from_m:
            raise ValueError(
                "Некорректная длина интервала бурения."
            )

        if interval.diameter_mm is None or interval.diameter_mm <= 0:
            raise ValueError(
                "Необходимо указать корректный диаметр ствола."
            )

        if previous_end is not None:
            if interval.from_m < previous_end:
                raise ValueError(
                    "Обнаружено пересечение интервалов бурения."
                )

        previous_end = interval.to_m

    return True


def validate_expansion(
    expansion,
    drilled_intervals,
    tolerance=0.000001
):
    """
    Проверка возможности расширения существующего ствола.

    Расширяемый интервал должен полностью находиться
    внутри совокупности существующих интервалов бурения.

    Новый диаметр должен превышать диаметр каждого
    участка, попавшего в интервал расширения.
    """

    if expansion.from_m < 0:
        raise ValueError(
            "Начальная глубина расширения некорректна."
        )

    if expansion.to_m <= expansion.from_m:
        raise ValueError(
            "Конечная глубина должна быть больше начальной."
        )

    if expansion.initial_diameter_mm <= 0:
        raise ValueError(
            "Исходный диаметр должен быть больше нуля."
        )

    if expansion.final_diameter_mm <= expansion.initial_diameter_mm:
        raise ValueError(
            "Диаметр расширения должен быть больше исходного."
        )

    validate_drilled_intervals(drilled_intervals)

    sorted_intervals = sorted(
        drilled_intervals,
        key=lambda item: item.from_m
    )

    current_position = expansion.from_m
    covered_diameters = []

    for interval in sorted_intervals:

        # Интервал находится до начала расширения.
        if interval.to_m <= current_position + tolerance:
            continue

        # Найден разрыв в существующем стволе.
        if interval.from_m > current_position + tolerance:
            break

        # Проверяем диаметр исходного ствола.
        if abs(
            interval.diameter_mm - expansion.initial_diameter_mm
        ) > tolerance:
            raise ValueError(
                "Исходный диаметр расширения "
                "не соответствует диаметру существующего ствола."
            )

        covered_diameters.append(interval.diameter_mm)

        current_position = min(
            expansion.to_m,
            interval.to_m
        )

        if current_position >= expansion.to_m - tolerance:
            break

    if current_position < expansion.to_m - tolerance:
        raise ValueError(
            "Расширение выходит за пределы существующего "
            "или непрерывного ствола скважины."
        )

    if expansion.final_diameter_mm <= max(covered_diameters):
        raise ValueError(
            "Новый диаметр должен превышать диаметры "
            "всех расширяемых участков."
        )

    return True
