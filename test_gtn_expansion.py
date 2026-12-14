
from src.gtn.models import ExpansionOperation


# Создаём операцию расширения
expansion = ExpansionOperation(
    id="expansion_001",
    from_m=150,
    to_m=300,
    initial_diameter_mm=215,
    final_diameter_mm=250,
    tool_id="tool_expansion_001",
    mechanical_time_hours=10,
    sequence=1
)


# Проверяем длину интервала
assert expansion.length_m == 150


# Проверяем увеличение диаметра
assert expansion.diameter_increase_mm == 35


# Проверяем исходные данные
assert expansion.from_m == 150
assert expansion.to_m == 300
assert expansion.initial_diameter_mm == 215
assert expansion.final_diameter_mm == 250


# Проверяем некорректный интервал
invalid_expansion = ExpansionOperation(
    id="expansion_002",
    from_m=300,
    to_m=200,
    initial_diameter_mm=250,
    final_diameter_mm=300
)

assert invalid_expansion.length_m == -100


print("Модель расширения успешно проверена!")
