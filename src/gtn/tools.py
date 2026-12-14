
import math


def calculate_tool_count(
    length_m,
    resource_m=None,
    mechanical_time_hours=None,
    resource_hours=None
):
    """
    Расчёт необходимого количества единиц инструмента.

    length_m — общая проходка, м.
    resource_m — ресурс одного инструмента, м.
    mechanical_time_hours — механическое время, ч.
    resource_hours — ресурс одного инструмента, ч.

    Если заданы оба ограничения, используется большее
    из двух расчётных значений.
    """

    if length_m < 0:
        raise ValueError("Проходка не может быть отрицательной.")

    if mechanical_time_hours is not None:
        if mechanical_time_hours < 0:
            raise ValueError(
                "Механическое время не может быть отрицательным."
            )

    if resource_m is not None and resource_m <= 0:
        raise ValueError(
            "Ресурс инструмента в метрах должен быть больше нуля."
        )

    if resource_hours is not None and resource_hours <= 0:
        raise ValueError(
            "Ресурс инструмента в моточасах должен быть больше нуля."
        )

    if resource_m is None and resource_hours is None:
        raise ValueError(
            "Необходимо задать ресурс инструмента "
            "хотя бы в метрах или моточасах."
        )

    count_by_meters = 0
    count_by_hours = 0

    if resource_m is not None:
        count_by_meters = math.ceil(length_m / resource_m)

    if resource_hours is not None:
        if mechanical_time_hours is None:
            raise ValueError(
                "Для расчёта по моточасам необходимо "
                "указать механическое время."
            )

        count_by_hours = math.ceil(
            mechanical_time_hours / resource_hours
        )

    return max(count_by_meters, count_by_hours)


def calculate_tool_replacements(tool_count):
    """
    Количество замен инструмента.

    Первоначальный инструмент учитывается отдельно.
    """

    if tool_count < 0:
        raise ValueError(
            "Количество инструмента не может быть отрицательным."
        )

    return max(0, tool_count - 1)


def calculate_tool_demand(
    length_m,
    resource_m=None,
    mechanical_time_hours=None,
    resource_hours=None
):
    """
    Полный расчёт потребности в инструменте.
    """

    tool_count = calculate_tool_count(
        length_m=length_m,
        resource_m=resource_m,
        mechanical_time_hours=mechanical_time_hours,
        resource_hours=resource_hours
    )

    replacements = calculate_tool_replacements(tool_count)

    return {
        "tool_count": tool_count,
        "replacements": replacements,
        "initial_tool": 1 if tool_count > 0 else 0
    }

def calculate_expansion_tool_demand(
    from_m,
    to_m,
    resource_m=None,
    mechanical_time_hours=None,
    resource_hours=None
):
    """
    Расчёт потребности в расширительном инструменте.

    from_m — начало интервала расширения.
    to_m — конец интервала расширения.
    resource_m — ресурс инструмента в метрах.
    mechanical_time_hours — механическое время расширения.
    resource_hours — ресурс инструмента в моточасах.
    """

    if from_m < 0:
        raise ValueError(
            "Начальная глубина не может быть отрицательной."
        )

    if to_m <= from_m:
        raise ValueError(
            "Конечная глубина должна быть больше начальной."
        )

    expansion_length = to_m - from_m

    return calculate_tool_demand(
        length_m=expansion_length,
        resource_m=resource_m,
        mechanical_time_hours=mechanical_time_hours,
        resource_hours=resource_hours
    )
