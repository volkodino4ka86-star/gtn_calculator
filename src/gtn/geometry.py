
"""
Адаптер проектной геометрии GTN.

Преобразует данные конструктора скважины
в модели расчётного модуля и запускает
проверку телескопичности.
"""

from src.gtn.models import (
    WorkInterval,
    ExpansionOperation
)

from src.gtn.intervals import (
    validate_project_geometry
)


def convert_drilling_intervals(drilling_results):
    """
    Преобразование интервалов конструктора
    в модели WorkInterval.

    Ожидаемые поля исходных словарей:
    id, from_m, to_m, bit_mm.
    """

    if not drilling_results:
        raise ValueError(
            "Не заданы интервалы первоначального бурения."
        )

    intervals = []

    for item in drilling_results:

        diameter = item.get("bit_mm")

        if diameter is None:
            raise ValueError(
                f"Не указан диаметр инструмента "
                f"для интервала {item.get('id')}."
            )

        intervals.append(
            WorkInterval(
                id=str(item["id"]),
                operation_type="drilling",
                from_m=float(item["from_m"]),
                to_m=float(item["to_m"]),
                diameter_mm=float(diameter)
            )
        )

    return intervals


def convert_expansion_operations(expansions=None):
    """
    Преобразование расширений в расчётные модели.

    Допускает передачу готовых ExpansionOperation
    или словарей с соответствующими полями.
    """

    if not expansions:
        return []

    result = []

    for item in expansions:

        if isinstance(item, ExpansionOperation):
            result.append(item)
            continue

        result.append(
            ExpansionOperation(
                id=str(item["id"]),
                from_m=float(item["from_m"]),
                to_m=float(item["to_m"]),
                initial_diameter_mm=float(
                    item["initial_diameter_mm"]
                ),
                final_diameter_mm=float(
                    item["final_diameter_mm"]
                ),
                tool_id=item.get("tool_id"),
                mechanical_time_hours=float(
                    item.get("mechanical_time_hours", 0.0)
                ),
                sequence=int(item.get("sequence", 0)),
                description=item.get("description", "")
            )
        )

    return result


def validate_geometry(
    drilling_results,
    expansions=None
):
    """
    Проверка геометрии проектной скважины.

    1. Получает первоначальные интервалы бурения.
    2. Преобразует проектные расширения.
    3. Проверяет итоговую геометрию.
    """

    intervals = convert_drilling_intervals(
        drilling_results
    )

    expansion_operations = convert_expansion_operations(
        expansions
    )

    return validate_project_geometry(
        intervals,
        expansion_operations
    )

from src.gtn.models import WorkInterval, ExpansionOperation
from src.gtn.intervals import validate_project_geometry




def build_project_geometry_profile(operations):
    """
    Формирование итогового геометрического профиля скважины.

    Возвращает список участков:
    [
        {
            "from_m": float,
            "to_m": float,
            "diameter_mm": float
        }
    ]

    Операции обрабатываются строго по sequence.
    """

    if not operations:
        raise ValueError(
            "Проект не содержит технологических операций."
        )

    ordered_operations = sorted(
        operations,
        key=lambda item: item.sequence
    )

    sequences = [
        operation.sequence
        for operation in ordered_operations
    ]

    if len(sequences) != len(set(sequences)):
        raise ValueError(
            "Обнаружены повторяющиеся номера последовательности."
        )

    tolerance = 0.000001

    # Текущий профиль:
    # (начальная глубина, конечная глубина, диаметр).
    profile = []

    def validate_telescopic_profile():
        """Проверка телескопичности."""

        sorted_profile = sorted(
            profile,
            key=lambda item: item[0]
        )

        for index in range(len(sorted_profile) - 1):

            upper = sorted_profile[index]
            lower = sorted_profile[index + 1]

            if abs(upper[1] - lower[0]) > tolerance:
                continue

            if lower[2] > upper[2] + tolerance:
                raise ValueError(
                    "Нарушен телескопический принцип скважины: "
                    "диаметр нижележащего участка "
                    "превышает диаметр вышележащего."
                )

    def add_drilling_interval(operation):
        """Добавление нового участка бурения."""

        if operation.from_m < 0:
            raise ValueError(
                f"Некорректная начальная глубина "
                f"операции {operation.id}."
            )

        if operation.to_m <= operation.from_m:
            raise ValueError(
                f"Некорректная длина интервала "
                f"операции {operation.id}."
            )

        diameter = operation.tool_diameter_mm

        if diameter is None or diameter <= 0:
            raise ValueError(
                f"Для операции {operation.id} "
                "не указан корректный диаметр инструмента."
            )

        for start, end, existing_diameter in profile:

            overlap = (
                operation.from_m < end - tolerance
                and operation.to_m > start + tolerance
            )

            if overlap:
                raise ValueError(
                    f"Интервал операции {operation.id} "
                    "пересекается с уже сформированным "
                    "участком ствола."
                )

        profile.append(
            (
                float(operation.from_m),
                float(operation.to_m),
                float(diameter)
            )
        )

        profile.sort(key=lambda item: item[0])

        validate_telescopic_profile()

    def apply_expansion(operation):
        """Изменение диаметра существующего участка."""

        start_depth = float(operation.from_m)
        end_depth = float(operation.to_m)

        initial_diameter = operation.borehole_diameter_before_mm
        final_diameter = operation.borehole_diameter_after_mm

        if start_depth < 0:
            raise ValueError(
                "Начальная глубина расширения некорректна."
            )

        if end_depth <= start_depth:
            raise ValueError(
                "Некорректная длина интервала расширения."
            )

        if initial_diameter is None or final_diameter is None:
            raise ValueError(
                "Для расширения необходимо указать "
                "исходный и конечный диаметры."
            )

        if (
            initial_diameter <= 0
            or final_diameter <= initial_diameter
        ):
            raise ValueError(
                "Некорректные диаметры расширения."
            )

        if not profile:
            raise ValueError(
                "Невозможно выполнить расширение: "
                "ствол ещё не сформирован."
            )

        current_position = start_depth

        for segment_start, segment_end, diameter in sorted(
            profile,
            key=lambda item: item[0]
        ):

            if segment_end <= current_position + tolerance:
                continue

            if segment_start > current_position + tolerance:
                break

            if abs(diameter - initial_diameter) > tolerance:
                raise ValueError(
                    "Исходный диаметр расширения "
                    "не соответствует текущей геометрии ствола."
                )

            current_position = min(
                end_depth,
                segment_end
            )

            if current_position >= end_depth - tolerance:
                break

        if current_position < end_depth - tolerance:
            raise ValueError(
                "Расширение выходит за пределы "
                "существующего непрерывного ствола."
            )

        updated_profile = []

        for segment_start, segment_end, diameter in profile:

            if (
                segment_end <= start_depth + tolerance
                or segment_start >= end_depth - tolerance
            ):
                updated_profile.append(
                    (segment_start, segment_end, diameter)
                )
                continue

            if segment_start < start_depth - tolerance:
                updated_profile.append(
                    (
                        segment_start,
                        start_depth,
                        diameter
                    )
                )

            overlap_start = max(
                segment_start,
                start_depth
            )

            overlap_end = min(
                segment_end,
                end_depth
            )

            if overlap_end > overlap_start + tolerance:
                updated_profile.append(
                    (
                        overlap_start,
                        overlap_end,
                        float(final_diameter)
                    )
                )

            if segment_end > end_depth + tolerance:
                updated_profile.append(
                    (
                        end_depth,
                        segment_end,
                        diameter
                    )
                )

        profile[:] = sorted(
            updated_profile,
            key=lambda item: item[0]
        )

        validate_telescopic_profile()

    # Последовательное выполнение операций.
    for operation in ordered_operations:

        operation_type = operation.operation_type

        if operation_type in ("drilling", "coring"):
            add_drilling_interval(operation)

        elif operation_type == "expansion":
            apply_expansion(operation)

        elif operation_type == "reaming":
            raise ValueError(
                "Проверка геометрии для операции reaming "
                "пока не реализована."
            )

        elif operation_type in ("casing", "filter"):
            continue

        else:
            raise ValueError(
                f"Неизвестный тип геометрической операции: "
                f"{operation_type}."
            )

    if not profile:
        raise ValueError(
            "В проекте отсутствуют операции формирования ствола."
        )

    # Объединяем соприкасающиеся участки одинакового диаметра.
    merged_profile = []

    for start, end, diameter in sorted(
        profile,
        key=lambda item: item[0]
    ):

        if (
            merged_profile
            and abs(merged_profile[-1]["to_m"] - start) <= tolerance
            and abs(
                merged_profile[-1]["diameter_mm"] - diameter
            ) <= tolerance
        ):
            merged_profile[-1]["to_m"] = end

        else:
            merged_profile.append(
                {
                    "from_m": start,
                    "to_m": end,
                    "diameter_mm": diameter
                }
            )

    
    # Проверяем непрерывность сформированного ствола.
    for index in range(len(merged_profile) - 1):

        current_segment = merged_profile[index]
        next_segment = merged_profile[index + 1]

        if abs(
            current_segment["to_m"]
            - next_segment["from_m"]
        ) > tolerance:
            raise ValueError(
                "Обнаружен разрыв в геометрическом профиле "
                "скважины между интервалами "
                f"{current_segment['to_m']} м и "
                f"{next_segment['from_m']} м."
            )

    return merged_profile



def validate_project_operations_geometry(operations):
    """
    Проверка геометрии проектных операций.

    Использует единый алгоритм построения профиля.
    Возвращает True при успешной проверке.
    """

    build_project_geometry_profile(operations)

    return True


def validate_casing_compatibility(
    geometry_profile,
    from_m,
    to_m,
    casing_outer_diameter_mm,
    tolerance=0.000001
):
    """
    Проверка совместимости обсадной колонны
    с итоговой геометрией ствола.

    Проверяется:
    1. Корректность интервала установки.
    2. Непрерывность ствола на всём интервале.
    3. Превышение диаметра ствола над наружным
       диаметром обсадной колонны.

    Дополнительный радиальный зазор не учитывается.

    Возвращает True при успешной проверке.
    """

    if not geometry_profile:
        raise ValueError(
            "Не задан геометрический профиль скважины."
        )

    if from_m < 0:
        raise ValueError(
            "Начальная глубина установки колонны "
            "не может быть отрицательной."
        )

    if to_m <= from_m:
        raise ValueError(
            "Некорректный интервал установки колонны."
        )

    if (
        casing_outer_diameter_mm is None
        or casing_outer_diameter_mm <= 0
    ):
        raise ValueError(
            "Не указан корректный наружный диаметр колонны."
        )

    sorted_profile = sorted(
        geometry_profile,
        key=lambda item: item["from_m"]
    )

    current_position = float(from_m)

    for segment in sorted_profile:

        segment_start = float(segment["from_m"])
        segment_end = float(segment["to_m"])
        segment_diameter = float(segment["diameter_mm"])

        if (
            segment_start < 0
            or segment_end <= segment_start
            or segment_diameter <= 0
        ):
            raise ValueError(
                "Геометрический профиль содержит "
                "некорректный участок."
            )

        # Участок находится выше проверяемого интервала.
        if segment_end <= current_position + tolerance:
            continue

        # Проверяем отсутствие разрыва.
        if segment_start > current_position + tolerance:
            raise ValueError(
                "Отсутствует сформированный ствол "
                f"на глубине {current_position:.3f} м."
            )

        # Проверяем диаметр ствола.
        if (
            segment_diameter
            <= casing_outer_diameter_mm + tolerance
        ):
            raise ValueError(
                "Недостаточный диаметр ствола "
                f"на интервале {current_position:.3f}–"
                f"{min(segment_end, to_m):.3f} м. "
                f"Диаметр ствола: {segment_diameter:.2f} мм, "
                f"наружный диаметр колонны: "
                f"{casing_outer_diameter_mm:.2f} мм."
            )

        current_position = min(
            float(to_m),
            segment_end
        )

        if current_position >= to_m - tolerance:
            return True

    if current_position < to_m - tolerance:
        raise ValueError(
            "Интервал установки колонны выходит "
            "за пределы сформированного ствола."
        )

    return True
