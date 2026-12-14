
from src.gtn.tools import calculate_expansion_tool_demand


# Тест 1. Расширение 150 метров.
result = calculate_expansion_tool_demand(
    from_m=150,
    to_m=300,
    resource_m=100
)

assert result["tool_count"] == 2
assert result["replacements"] == 1


# Тест 2. Ограничение по моточасам.
result = calculate_expansion_tool_demand(
    from_m=150,
    to_m=300,
    resource_m=100,
    mechanical_time_hours=30,
    resource_hours=10
)

assert result["tool_count"] == 3
assert result["replacements"] == 2


# Тест 3. Некорректный интервал.
try:
    calculate_expansion_tool_demand(
        from_m=300,
        to_m=150,
        resource_m=100
    )

    raise AssertionError(
        "Некорректный интервал не обнаружен."
    )

except ValueError:
    pass


print("Все проверки расхода расширительного инструмента пройдены!")
