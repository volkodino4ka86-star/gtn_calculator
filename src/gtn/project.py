
from dataclasses import dataclass, field
import math
from typing import Optional


OPERATION_TYPES = {
    "drilling",
    "coring",
    "expansion",
    "reaming",
    "casing",
    "filter",
    "perforation",
    "gis",
    "ofr",
    "custom"
}

CORING_METHODS = {
    "conventional",
    "wireline"
}

OFR_WORK_TYPES = {"pumping", "injection"}
OFR_PUMPING_METHODS = {"pump", "airlift"}

GIS_METHODS = [
    "Инклинометрия",
    "Кавернометрия",
    "Гамма-каротаж",
    "Электрокаротаж",
    "Нейтронный каротаж",
    "Акустический каротаж",
    "Термометрия",
    "Расходометрия",
]


@dataclass
class ProjectOperation:
    """
    Проектная технологическая операция.

    Описывает запланированную работу,
    а не фактически выполненное действие.
    """

    id: str
    sequence: int
    operation_type: str

    from_m: float
    to_m: float

    tool_type: Optional[str] = None
    tool_diameter_mm: Optional[float] = None

    borehole_diameter_before_mm: Optional[float] = None
    borehole_diameter_after_mm: Optional[float] = None

    coring_method: Optional[str] = None
    core_receiver_length_m: Optional[float] = None
    planned_run_length_m: Optional[float] = None
    mechanical_time_hours: Optional[float] = None

    # Опытно-фильтрационные работы
    ofr_work_type: Optional[str] = None
    ofr_intervals: list = field(default_factory=list)
    ofr_pumping_method: Optional[str] = None
    ofr_equipment_depth_m: Optional[float] = None
    ofr_duration_hours: Optional[float] = None

    # Геофизические исследования
    gis_methods: list = field(default_factory=list)


def validate_project_operation(operation):
    """
    Проверка одной проектной операции.
    """

    if not operation.id:
        raise ValueError(
            "У операции отсутствует ID."
        )

    if operation.sequence < 1:
        raise ValueError(
            f"Некорректный порядок операции {operation.id}."
        )

    if operation.operation_type not in OPERATION_TYPES:
        raise ValueError(
            f"Неизвестный тип операции: "
            f"{operation.operation_type}."
        )

    if operation.operation_type == "custom":
        if operation.from_m < 0 or operation.to_m < 0:
            raise ValueError("Глубина ручной операции не может быть отрицательной.")
    else:
        if operation.from_m < 0:
            raise ValueError(
                "Начальная глубина не может быть отрицательной."
            )

        if operation.to_m <= operation.from_m:
            raise ValueError(
                "Конечная глубина должна быть больше начальной."
            )

    if operation.operation_type == "ofr":

        if operation.ofr_work_type not in OFR_WORK_TYPES:
            raise ValueError(
                "Для ОФР необходимо выбрать опытную откачку или налив."
            )

        if not operation.ofr_intervals:
            raise ValueError(
                "Для ОФР необходимо указать хотя бы один интервал."
            )

        for number, interval in enumerate(operation.ofr_intervals, start=1):
            try:
                interval_from = float(interval["from_m"])
                interval_to = float(interval["to_m"])
            except (KeyError, TypeError, ValueError):
                raise ValueError(
                    f"Некорректно задан интервал ОФР №{number}."
                )

            if interval_from < 0 or interval_to <= interval_from:
                raise ValueError(
                    f"В интервале ОФР №{number} конечная глубина "
                    "должна быть больше начальной, а начальная — неотрицательной."
                )

        if operation.ofr_duration_hours is None or operation.ofr_duration_hours <= 0:
            raise ValueError(
                "Продолжительность ОФР должна быть больше нуля."
            )

        if operation.ofr_work_type == "pumping":
            if operation.ofr_pumping_method not in OFR_PUMPING_METHODS:
                raise ValueError(
                    "Для опытной откачки выберите насос или эрлифт."
                )
            if operation.ofr_equipment_depth_m is not None:
                if operation.ofr_equipment_depth_m <= 0:
                    raise ValueError(
                        "Глубина установки оборудования должна быть больше нуля."
                    )
        else:
            if operation.ofr_pumping_method is not None:
                raise ValueError("Для налива способ откачки не задаётся.")
            if operation.ofr_equipment_depth_m is not None:
                raise ValueError("Для налива глубина оборудования не задаётся.")

    if operation.operation_type == "gis":
        if not operation.gis_methods:
            raise ValueError("Для ГИС необходимо выбрать хотя бы один метод исследования.")
        if any(not isinstance(method, str) or not method.strip() for method in operation.gis_methods):
            raise ValueError("Список методов ГИС содержит некорректное значение.")

    if operation.mechanical_time_hours is not None:
        try:
            mechanical_time = float(operation.mechanical_time_hours)
        except (TypeError, ValueError):
            raise ValueError("Механическое время операции задано некорректно.")
        if not math.isfinite(mechanical_time) or mechanical_time < 0:
            raise ValueError("Механическое время не может быть отрицательным или бесконечным.")

    if operation.tool_diameter_mm is not None:
        if operation.tool_diameter_mm <= 0:
            raise ValueError(
                "Диаметр инструмента должен быть больше нуля."
            )

    if operation.borehole_diameter_before_mm is not None:
        if operation.borehole_diameter_before_mm <= 0:
            raise ValueError(
                "Исходный диаметр ствола некорректен."
            )

    if operation.borehole_diameter_after_mm is not None:
        if operation.borehole_diameter_after_mm <= 0:
            raise ValueError(
                "Конечный диаметр ствола некорректен."
            )

    if operation.operation_type == "expansion":

        if operation.borehole_diameter_before_mm is None:
            raise ValueError(
                "Для расширения необходимо указать "
                "исходный диаметр ствола."
            )

        if operation.borehole_diameter_after_mm is None:
            raise ValueError(
                "Для расширения необходимо указать "
                "конечный диаметр ствола."
            )

        if (
            operation.borehole_diameter_after_mm
            <= operation.borehole_diameter_before_mm
        ):
            raise ValueError(
                "Диаметр после расширения должен быть больше."
            )

    if operation.operation_type == "coring":

        if operation.coring_method not in CORING_METHODS:
            raise ValueError(
                "Для колонкового бурения необходимо "
                "выбрать способ подъёма керна."
            )

        if operation.core_receiver_length_m is None:
            raise ValueError(
                "Не указана длина керноприёмника."
            )

        if operation.core_receiver_length_m <= 0:
            raise ValueError(
                "Длина керноприёмника должна быть больше нуля."
            )

        if operation.planned_run_length_m is None:
            raise ValueError(
                "Не указана планируемая проходка за рейс."
            )

        if operation.planned_run_length_m <= 0:
            raise ValueError(
                "Проходка за рейс должна быть больше нуля."
            )

    return True


def validate_project_operations(operations):
    """
    Проверка списка проектных операций.

    Допускает несколько операций на одном интервале
    и последовательные операции с перекрывающимися
    по глубине участками.

    Порядок задаётся полем sequence.
    """

    if not operations:
        raise ValueError(
            "Проект не содержит технологических операций."
        )

    operation_ids = set()
    sequences = set()

    for operation in operations:

        validate_project_operation(operation)

        if operation.id in operation_ids:
            raise ValueError(
                f"Повторный ID операции: {operation.id}."
            )

        if operation.sequence in sequences:
            raise ValueError(
                f"Повторный порядковый номер: "
                f"{operation.sequence}."
            )

        operation_ids.add(operation.id)
        sequences.add(operation.sequence)

    return True


def get_project_sequence(operations):
    """
    Возвращает проектные операции
    в порядке их выполнения.
    """

    validate_project_operations(operations)

    return sorted(
        operations,
        key=lambda operation: operation.sequence
    )
