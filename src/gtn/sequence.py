
import math

from src.gtn.project import (
    validate_project_operations,
    get_project_sequence
)


def create_event(
    event_id,
    event_type,
    operation,
    depth_m=None,
    run_number=None
):
    """Создание физического события."""

    return {
        "id": event_id,
        "event_type": event_type,
        "operation_id": operation.id,
        "depth_m": depth_m,
        "run_number": run_number,
        "tool_type": operation.tool_type,
        "tool_diameter_mm": operation.tool_diameter_mm
    }


def get_tool_signature(operation):
    """Определение типа и диаметра инструмента."""

    return (
        operation.tool_type,
        operation.tool_diameter_mm
    )


def generate_project_sequence(operations):
    """
    Формирование проектной последовательности
    физических событий.

    Время операций здесь не рассчитывается.
    """

    validate_project_operations(operations)

    ordered = get_project_sequence(operations)

    events = []

    current_tool = None
    tool_in_hole = False
    tool_depth_m = None
    last_physical_operation = None
    event_number = 0

    def add_event(
        event_type,
        operation,
        depth_m=None,
        run_number=None
    ):
        nonlocal event_number

        event_number += 1

        events.append(
            create_event(
                event_id=f"event_{event_number:04d}",
                event_type=event_type,
                operation=operation,
                depth_m=depth_m,
                run_number=run_number
            )
        )

    for operation in ordered:

        # Ручная операция — отдельная технологическая работа без
        # автоматического спуска/подъёма бурового инструмента.
        if operation.operation_type == "custom":
            add_event("custom", operation)
            continue

        # Перед ГИС извлекаем оставшуюся в скважине бурильную компоновку.
        # Собственные спуск и подъём геофизического прибора здесь не моделируются.
        if operation.operation_type == "gis":
            if tool_in_hole and last_physical_operation is not None:
                add_event(
                    "trip_out",
                    last_physical_operation,
                    tool_depth_m
                )
                tool_in_hole = False
                tool_depth_m = None
            add_event("gis", operation)
            continue

        # Перед ОФР буровой инструмент должен быть извлечён из скважины.
        # Само оборудование для ОФР пока не моделируется как отдельное СПО.
        if operation.operation_type == "ofr":
            if tool_in_hole and last_physical_operation is not None:
                add_event(
                    "trip_out",
                    last_physical_operation,
                    tool_depth_m
                )
                tool_in_hole = False
                tool_depth_m = None
            continue

        new_tool = get_tool_signature(operation)

        # Если инструмент находится в скважине,
        # но требуется другой инструмент,
        # сначала выполняем полный подъём.

        if tool_in_hole and current_tool != new_tool:

            add_event(
                "trip_out",
                last_physical_operation,
                tool_depth_m
            )

            tool_in_hole = False
            tool_depth_m = None

        # Фиксируем замену инструмента.
        if current_tool is not None and current_tool != new_tool:

            add_event(
                "tool_change",
                operation
            )

        current_tool = new_tool
        last_physical_operation = operation

        # Если инструмента нет в скважине,
        # выполняем первоначальный или повторный спуск.

        if not tool_in_hole:

            run_in_depth = (
                operation.to_m
                if operation.operation_type == "perforation"
                else operation.from_m
            )
            add_event(
                "run_in",
                operation,
                run_in_depth
            )

            tool_in_hole = True
            tool_depth_m = run_in_depth

        # Обычное бурение и расширение.
        if operation.operation_type in (
            "drilling",
            "expansion",
            "reaming"
        ):

            add_event(
                operation.operation_type,
                operation,
                operation.to_m
            )
            tool_depth_m = operation.to_m

        # Колонковое бурение.
        elif operation.operation_type == "coring":

            run_count = math.ceil(
                (operation.to_m - operation.from_m)
                / operation.planned_run_length_m
            )

            current_depth = operation.from_m
            remaining_length = (
                operation.to_m - operation.from_m
            )

            for run_number in range(1, run_count + 1):

                run_length = min(
                    operation.planned_run_length_m,
                    remaining_length
                )

                current_depth += run_length
                remaining_length -= run_length

                add_event(
                    "coring",
                    operation,
                    current_depth,
                    run_number
                )
                tool_depth_m = current_depth

                if operation.coring_method == "conventional":

                    # Подъём всей колонны.
                    add_event(
                        "trip_out",
                        operation,
                        current_depth,
                        run_number
                    )

                    tool_in_hole = False
                    tool_depth_m = None

                    # Между рейсами выполняется повторный спуск.
                    if run_number < run_count:

                        add_event(
                            "run_in",
                            operation,
                            current_depth,
                            run_number
                        )

                        tool_in_hole = True
                        tool_depth_m = current_depth

                elif operation.coring_method == "wireline":

                    # Извлечение внутреннего керноприёмника.
                    add_event(
                        "core_retrieval",
                        operation,
                        current_depth,
                        run_number
                    )
                    tool_depth_m = current_depth

                    # Установка внутреннего керноприёмника.
                    if run_number < run_count:

                        add_event(
                            "core_installation",
                            operation,
                            current_depth,
                            run_number
                        )

        # Спуск обсадной колонны: после установки она остаётся в скважине.
        elif operation.operation_type in ("casing", "filter"):

            add_event(
                operation.operation_type,
                operation,
                operation.to_m
            )

            # После спуска колонны инструмент
            # не считается находящимся в скважине
            # как бурильная колонна.
            tool_in_hole = False
            tool_depth_m = None

        # Перфоратор спускается до нижней границы интервала,
        # выполняет перфорацию и затем полностью извлекается.
        elif operation.operation_type == "perforation":
            add_event(
                "perforation",
                operation,
                operation.to_m
            )
            add_event(
                "trip_out",
                operation,
                operation.to_m
            )
            tool_in_hole = False
            tool_depth_m = None

    # После завершения проекта выполняем
    # заключительный подъём, если инструмент
    # остался в скважине.

    if tool_in_hole and last_physical_operation is not None:

        add_event(
            "trip_out",
            last_physical_operation,
            tool_depth_m
        )

    return events
