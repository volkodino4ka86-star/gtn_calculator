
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

def validate_project_geometry(
    drilled_intervals,
    expansions=None,
    tolerance=0.000001
):
    """
    Проверка итоговой геометрии проектного ствола.

    Учитывает первоначальные интервалы бурения
    и последовательные операции расширения.

    Основное правило:
    диаметр нижележащего участка не может
    превышать диаметр вышележащего участка.
    """

    validate_drilled_intervals(drilled_intervals)

    if expansions is None:
        expansions = []

    # Представляем ствол набором участков:
    # (начальная глубина, конечная глубина, диаметр).

    profile = [
        (
            interval.from_m,
            interval.to_m,
            interval.diameter_mm
        )
        for interval in drilled_intervals
    ]

    profile.sort(key=lambda item: item[0])

    def validate_telescopic_profile():
        """Проверка телескопичности текущего профиля."""

        for index in range(len(profile) - 1):

            upper = profile[index]
            lower = profile[index + 1]

            # Сравниваем только соприкасающиеся участки.
            if abs(upper[1] - lower[0]) > tolerance:
                continue

            if lower[2] > upper[2] + tolerance:
                raise ValueError(
                    "Нарушен телескопический принцип скважины: "
                    "диаметр нижележащего участка "
                    "превышает диаметр вышележащего."
                )

    # Сначала проверяем первоначальную конструкцию.
    validate_telescopic_profile()

    # Расширения выполняются в проектной очередности.
    ordered_expansions = sorted(
        expansions,
        key=lambda item: item.sequence
    )

    for expansion in ordered_expansions:

        if expansion.from_m < 0:
            raise ValueError(
                "Начальная глубина расширения некорректна."
            )

        if expansion.to_m <= expansion.from_m:
            raise ValueError(
                "Некорректная длина интервала расширения."
            )

        if (
            expansion.initial_diameter_mm <= 0
            or expansion.final_diameter_mm
            <= expansion.initial_diameter_mm
        ):
            raise ValueError(
                "Некорректные диаметры расширения."
            )

        current_position = expansion.from_m
        covered_segments = []

        # Проверяем, что расширяемый интервал
        # существует и имеет ожидаемый диаметр.

        for start, end, diameter in profile:

            if end <= current_position + tolerance:
                continue

            if start > current_position + tolerance:
                break

            if abs(
                diameter - expansion.initial_diameter_mm
            ) > tolerance:
                raise ValueError(
                    "Исходный диаметр расширения "
                    "не соответствует текущей геометрии ствола."
                )

            covered_segments.append((start, end))

            current_position = min(
                expansion.to_m,
                end
            )

            if current_position >= expansion.to_m - tolerance:
                break

        if current_position < expansion.to_m - tolerance:
            raise ValueError(
                "Расширение выходит за пределы "
                "существующего непрерывного ствола."
            )

        # Формируем новый профиль, разделяя участки
        # по границам расширения.

        updated_profile = []

        for start, end, diameter in profile:

            if (
                end <= expansion.from_m + tolerance
                or start >= expansion.to_m - tolerance
            ):
                updated_profile.append(
                    (start, end, diameter)
                )
                continue

            if start < expansion.from_m - tolerance:
                updated_profile.append(
                    (
                        start,
                        expansion.from_m,
                        diameter
                    )
                )

            overlap_start = max(
                start,
                expansion.from_m
            )

            overlap_end = min(
                end,
                expansion.to_m
            )

            updated_profile.append(
                (
                    overlap_start,
                    overlap_end,
                    expansion.final_diameter_mm
                )
            )

            if end > expansion.to_m + tolerance:
                updated_profile.append(
                    (
                        expansion.to_m,
                        end,
                        diameter
                    )
                )

        profile = sorted(
            updated_profile,
            key=lambda item: item[0]
        )

        # После каждого расширения проверяем
        # телескопичность всей конструкции.

        validate_telescopic_profile()

    return True
