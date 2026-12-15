"""Проверка текущей генерации событий на переходе бурение -> обсадка -> ОФР.

Скрипт ничего не изменяет. Он печатает события, которые сейчас создаёт
рабочий генератор sequence.py, чтобы можно было сравнить с ожидаемой схемой.
"""
from src.gtn.project import ProjectOperation
from src.gtn.sequence import generate_project_sequence


operations = [
    ProjectOperation(
        id="drill-01",
        sequence=1,
        operation_type="drilling",
        from_m=0.0,
        to_m=100.0,
        tool_type="Буровое долото",
        tool_diameter_mm=120.0,
    ),
    ProjectOperation(
        id="casing-01",
        sequence=2,
        operation_type="casing",
        from_m=0.0,
        to_m=100.0,
        tool_type="Обсадная колонна",
        tool_diameter_mm=146.0,
    ),
    ProjectOperation(
        id="ofr-01",
        sequence=3,
        operation_type="ofr",
        from_m=0.0,
        to_m=100.0,
        ofr_work_type="pumping",
        ofr_intervals=[{"from_m": 80.0, "to_m": 100.0}],
        ofr_pumping_method="pump",
        ofr_duration_hours=168.0,
    ),
]

if __name__ == "__main__":
    for event in generate_project_sequence(operations):
        print(
            f"{event['event_type']:<18} "
            f"depth={event['depth_m']} m  "
            f"operation={event['operation_id']}"
        )
