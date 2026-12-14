
from src.gtn.drilling import (
    calculate_drilling_time,
    calculate_segmented_drilling_time,
    calculate_manual_drilling_time,
    calculate_drilling_time_by_mode
)


# Тест 1. Постоянная скорость
time_1 = calculate_drilling_time(100, 10)
assert time_1 == 10.0


# Тест 2. Переменная скорость
time_2 = calculate_segmented_drilling_time([
    {"length_m": 50, "speed_m_h": 10},
    {"length_m": 50, "speed_m_h": 5}
])

assert time_2 == 15.0


# Тест 3. Ручное время
time_3 = calculate_manual_drilling_time(12.5)
assert time_3 == 12.5


# Тест 4. Универсальный расчёт
time_4 = calculate_drilling_time_by_mode(
    mode="constant_speed",
    length_m=200,
    speed_m_h=20
)

assert time_4 == 10.0


# Тест 5. Проверка ошибок
try:
    calculate_drilling_time(100, 0)
    raise AssertionError("Ошибка: нулевая скорость не обнаружена.")
except ValueError:
    pass


try:
    calculate_manual_drilling_time(-5)
    raise AssertionError("Ошибка: отрицательное время не обнаружено.")
except ValueError:
    pass


print("Все проверки механического времени успешно пройдены!")
