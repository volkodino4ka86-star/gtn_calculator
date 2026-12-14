
import math


def calculate_core_runs(
    interval_length_m,
    planned_run_length_m
):
    """
    Расчёт количества керновых рейсов.

    interval_length_m — длина интервала кернения, м.
    planned_run_length_m — планируемая длина одного рейса, м.
    """

    if interval_length_m <= 0:
        raise ValueError(
            "Длина интервала кернения должна быть больше нуля."
        )

    if planned_run_length_m <= 0:
        raise ValueError(
            "Длина кернового рейса должна быть больше нуля."
        )

    return math.ceil(
        interval_length_m / planned_run_length_m
    )


def calculate_conventional_coring(
    from_m,
    to_m,
    planned_run_length_m,
    lifting_speed_m_h,
    lowering_speed_m_h,
    auxiliary_time_per_run_hours=0.0,
    continue_after_interval=False
):
    """
    Расчёт СПО при обычном колонковом способе.

    Первоначальный спуск не учитывается.

    Каждый керновый рейс заканчивается подъёмом
    всей бурильной колонны.

    Между рейсами выполняется повторный спуск.
    Финальный повторный спуск учитывается только
    если после кернения продолжаются работы.
    """

    if from_m < 0:
        raise ValueError(
            "Начальная глубина не может быть отрицательной."
        )

    if to_m <= from_m:
        raise ValueError(
            "Конечная глубина должна быть больше начальной."
        )

    if lifting_speed_m_h <= 0:
        raise ValueError(
            "Скорость подъёма должна быть больше нуля."
        )

    if lowering_speed_m_h <= 0:
        raise ValueError(
            "Скорость спуска должна быть больше нуля."
        )

    if auxiliary_time_per_run_hours < 0:
        raise ValueError(
            "Вспомогательное время не может быть отрицательным."
        )

    interval_length = to_m - from_m

    run_count = calculate_core_runs(
        interval_length,
        planned_run_length_m
    )

    remaining_length = interval_length
    current_depth = from_m

    lifting_time = 0.0
    lowering_time = 0.0

    run_depths = []

    for run_number in range(1, run_count + 1):
        run_length = min(
            planned_run_length_m,
            remaining_length
        )

        current_depth += run_length

        run_depths.append({
            "run_number": run_number,
            "run_length_m": run_length,
            "end_depth_m": current_depth
        })

        # Подъём всей колонны после каждого рейса.
        lifting_time += current_depth / lifting_speed_m_h

        # Повторный спуск между рейсами.
        if run_number < run_count:
            lowering_time += (
                current_depth / lowering_speed_m_h
            )

        remaining_length -= run_length

    # Если после кернения продолжаются работы,
    # выполняется дополнительный спуск колонны.
    if continue_after_interval:
        lowering_time += to_m / lowering_speed_m_h

    auxiliary_time = (
        run_count * auxiliary_time_per_run_hours
    )

    return {
        "method": "conventional",
        "run_count": run_count,
        "full_column_lifts": run_count,
        "full_column_lowerings": (
            run_count - 1
            + int(continue_after_interval)
        ),
        "lifting_time_hours": lifting_time,
        "lowering_time_hours": lowering_time,
        "auxiliary_time_hours": auxiliary_time,
        "total_time_hours": (
            lifting_time
            + lowering_time
            + auxiliary_time
        ),
        "run_depths": run_depths
    }


def calculate_wireline_coring(
    interval_length_m,
    planned_run_length_m,
    retrieval_time_per_run_hours,
    installation_time_per_run_hours,
    auxiliary_time_per_run_hours=0.0,
    continue_after_interval=False
):
    """
    Расчёт керновых операций Wireline.

    Бурильная колонна остаётся в скважине.

    Извлекается и устанавливается только внутренний
    керноприёмник.

    Первоначальная установка не учитывается.
    """

    if retrieval_time_per_run_hours < 0:
        raise ValueError(
            "Время извлечения не может быть отрицательным."
        )

    if installation_time_per_run_hours < 0:
        raise ValueError(
            "Время установки не может быть отрицательным."
        )

    if auxiliary_time_per_run_hours < 0:
        raise ValueError(
            "Вспомогательное время не может быть отрицательным."
        )

    run_count = calculate_core_runs(
        interval_length_m,
        planned_run_length_m
    )

    retrieval_count = run_count

    installation_count = (
        run_count - 1
        + int(continue_after_interval)
    )

    retrieval_time = (
        retrieval_count * retrieval_time_per_run_hours
    )

    installation_time = (
        installation_count * installation_time_per_run_hours
    )

    auxiliary_time = (
        run_count * auxiliary_time_per_run_hours
    )

    total_time = (
        retrieval_time
        + installation_time
        + auxiliary_time
    )

    return {
        "method": "wireline",
        "run_count": run_count,
        "inner_barrel_retrievals": retrieval_count,
        "inner_barrel_installations": installation_count,
        "full_column_trips": 0,
        "retrieval_time_hours": retrieval_time,
        "installation_time_hours": installation_time,
        "auxiliary_time_hours": auxiliary_time,
        "total_time_hours": total_time
    }
