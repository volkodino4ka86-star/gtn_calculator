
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


def validate_project_operations_geometry(operations):
    """
    Проверка геометрии непосредственно по проектным операциям.

    Диаметры буровых инструментов используются
    как номинальные диаметры сформированного ствола.
    """

    if not operations:
        raise ValueError(
            "Проект не содержит технологических операций."
        )

    drilling_intervals = []
    expansions = []

    for operation in sorted(
        operations,
        key=lambda item: item.sequence
    ):

        if operation.operation_type in (
            "drilling",
            "coring"
        ):

            if operation.tool_diameter_mm is None:
                raise ValueError(
                    f"Для операции {operation.id} "
                    "не указан диаметр инструмента."
                )

            drilling_intervals.append(
                WorkInterval(
                    id=operation.id,
                    operation_type=operation.operation_type,
                    from_m=operation.from_m,
                    to_m=operation.to_m,
                    diameter_mm=operation.tool_diameter_mm
                )
            )

        elif operation.operation_type == "expansion":

            expansions.append(
                ExpansionOperation(
                    id=operation.id,
                    from_m=operation.from_m,
                    to_m=operation.to_m,
                    initial_diameter_mm=(
                        operation.borehole_diameter_before_mm
                    ),
                    final_diameter_mm=(
                        operation.borehole_diameter_after_mm
                    ),
                    sequence=operation.sequence,
                    description="Проектное расширение"
                )
            )

        elif operation.operation_type == "reaming":
            raise ValueError(
                "Проверка геометрии для операции reaming "
                "пока не реализована."
            )

    if not drilling_intervals:
        raise ValueError(
            "В проекте отсутствуют интервалы первоначального "
            "или колонкового бурения."
        )

    return validate_project_geometry(
        drilling_intervals,
        expansions
    )
