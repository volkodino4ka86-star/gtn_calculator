
from src.gtn.trips import (
    calculate_trip_time,
    calculate_lifting_time,
    calculate_lowering_time,
    calculate_multiple_trips
)


# Тест 1. Полный цикл СПО
result = calculate_trip_time(
    depth_m=300,
    lifting_speed_m_h=150,
    lowering_speed_m_h=200,
    auxiliary_time_hours=1
)

assert result["lifting_time_hours"] == 2
assert result["lowering_time_hours"] == 1.5
assert result["total_time_hours"] == 4.5


# Тест 2. Отдельный подъём
assert calculate_lifting_time(300, 150) == 2


# Тест 3. Отдельный спуск
assert calculate_lowering_time(300, 200) == 1.5


# Тест 4. Суммирование событий
result = calculate_multiple_trips([
    {"id": "event_001", "time_hours": 2.0},
    {"id": "event_002", "time_hours": 1.5},
    {"id": "event_003", "time_hours": 3.0}
])

assert result["trip_count"] == 3
assert result["total_time_hours"] == 6.5


# Тест 5. Защита от двойного учёта
try:
    calculate_multiple_trips([
        {"id": "event_001", "time_hours": 2.0},
        {"id": "event_001", "time_hours": 1.5}
    ])

    raise AssertionError(
        "Повторное событие не обнаружено."
    )

except ValueError:
    pass


print("Все проверки базового расчёта СПО успешно пройдены!")
