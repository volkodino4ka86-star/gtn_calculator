
from src.gtn.tools import (
    calculate_tool_count,
    calculate_tool_replacements,
    calculate_tool_demand
)


# Тест 1. Расчёт только по проходке
assert calculate_tool_count(
    length_m=300,
    resource_m=100
) == 3


# Тест 2. Расчёт только по моточасам
assert calculate_tool_count(
    length_m=300,
    mechanical_time_hours=30,
    resource_hours=10
) == 3


# Тест 3. Одновременный учёт двух ограничений
assert calculate_tool_count(
    length_m=300,
    resource_m=100,
    mechanical_time_hours=40,
    resource_hours=10
) == 4


# Тест 4. Количество замен
assert calculate_tool_replacements(3) == 2


# Тест 5. Первоначальный спуск
result = calculate_tool_demand(
    length_m=300,
    resource_m=100
)

assert result["tool_count"] == 3
assert result["replacements"] == 2
assert result["initial_tool"] == 1


# Тест 6. Небольшая проходка
assert calculate_tool_count(
    length_m=50,
    resource_m=100
) == 1


# Тест 7. Нулевая проходка
assert calculate_tool_count(
    length_m=0,
    resource_m=100
) == 0


print("Все проверки расхода инструмента успешно пройдены!")
