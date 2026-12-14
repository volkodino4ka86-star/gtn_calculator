
import math


def calculate_drilling_time(length_m, mechanical_speed_m_h):
    """
    Расчёт механического времени по постоянной скорости бурения.

    length_m — длина проходки, м.
    mechanical_speed_m_h — механическая скорость, м/ч.
    """

    if length_m < 0:
        raise ValueError("Длина проходки не может быть отрицательной.")

    if mechanical_speed_m_h <= 0:
        raise ValueError("Механическая скорость должна быть больше нуля.")

    return length_m / mechanical_speed_m_h


def calculate_segmented_drilling_time(segments):
    """
    Расчёт механического времени по участкам
    с различной механической скоростью.

    segments — список словарей:
        length_m — длина участка, м.
        speed_m_h — механическая скорость, м/ч.
    """

    if not segments:
        raise ValueError("Необходимо указать хотя бы один участок.")

    total_time = 0.0

    for index, segment in enumerate(segments, start=1):
        length_m = segment.get("length_m")
        speed_m_h = segment.get("speed_m_h")

        if length_m is None or speed_m_h is None:
            raise ValueError(
                f"Участок {index}: не указана длина или скорость."
            )

        if length_m < 0:
            raise ValueError(
                f"Участок {index}: длина не может быть отрицательной."
            )

        if speed_m_h <= 0:
            raise ValueError(
                f"Участок {index}: скорость должна быть больше нуля."
            )

        total_time += length_m / speed_m_h

    return total_time


def calculate_manual_drilling_time(time_hours):
    """
    Проверка и возврат вручную заданного механического времени.
    """

    if time_hours < 0:
        raise ValueError("Время не может быть отрицательным.")

    return float(time_hours)


def calculate_drilling_time_by_mode(
    mode,
    length_m=None,
    speed_m_h=None,
    segments=None,
    manual_time_hours=None
):
    """
    Универсальный выбор способа расчёта механического времени.

    mode:
        constant_speed — постоянная скорость;
        segmented_speed — переменная скорость;
        manual — ручной ввод времени.
    """

    if mode == "constant_speed":
        if length_m is None or speed_m_h is None:
            raise ValueError(
                "Для расчёта по постоянной скорости "
                "необходимо указать длину и скорость."
            )

        return calculate_drilling_time(
            length_m,
            speed_m_h
        )

    elif mode == "segmented_speed":
        return calculate_segmented_drilling_time(segments)

    elif mode == "manual":
        if manual_time_hours is None:
            raise ValueError(
                "Необходимо указать механическое время."
            )

        return calculate_manual_drilling_time(
            manual_time_hours
        )

    else:
        raise ValueError(
            f"Неизвестный способ расчёта: {mode}"
        )
