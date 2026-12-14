
from src.gtn.coring import (
    calculate_core_runs,
    calculate_conventional_coring,
    calculate_wireline_coring
)


# Тест 1. Количество керновых рейсов
assert calculate_core_runs(150, 60) == 3
assert calculate_core_runs(150, 50) == 3
assert calculate_core_runs(150, 150) == 1


# Тест 2. Обычный колонковый способ
result = calculate_conventional_coring(
    from_m=150,
    to_m=300,
    planned_run_length_m=60,
    lifting_speed_m_h=150,
    lowering_speed_m_h=200,
    auxiliary_time_per_run_hours=0.25
)

assert result["run_count"] == 3
assert result["full_column_lifts"] == 3
assert result["full_column_lowerings"] == 2

assert len(result["run_depths"]) == 3

assert result["run_depths"][0]["end_depth_m"] == 210
assert result["run_depths"][1]["end_depth_m"] == 270
assert result["run_depths"][2]["end_depth_m"] == 300


# Тест 3. Продолжение работ после кернения
result = calculate_conventional_coring(
    from_m=150,
    to_m=300,
    planned_run_length_m=60,
    lifting_speed_m_h=150,
    lowering_speed_m_h=200,
    continue_after_interval=True
)

assert result["full_column_lifts"] == 3
assert result["full_column_lowerings"] == 3


# Тест 4. Wireline
result = calculate_wireline_coring(
    interval_length_m=150,
    planned_run_length_m=60,
    retrieval_time_per_run_hours=0.2,
    installation_time_per_run_hours=0.15
)

assert result["run_count"] == 3
assert result["inner_barrel_retrievals"] == 3
assert result["inner_barrel_installations"] == 2
assert result["full_column_trips"] == 0

assert abs(result["total_time_hours"] - 0.9) < 0.000001


# Тест 5. Wireline с продолжением работ
result = calculate_wireline_coring(
    interval_length_m=150,
    planned_run_length_m=60,
    retrieval_time_per_run_hours=0.2,
    installation_time_per_run_hours=0.15,
    continue_after_interval=True
)

assert result["inner_barrel_installations"] == 3


# Тест 6. Проверка некорректной глубины
try:
    calculate_conventional_coring(
        from_m=300,
        to_m=150,
        planned_run_length_m=50,
        lifting_speed_m_h=150,
        lowering_speed_m_h=200
    )
    raise AssertionError("Ошибка глубины не обнаружена.")
except ValueError:
    pass


# Тест 7. Проверка некорректной длины рейса
try:
    calculate_core_runs(150, 0)
    raise AssertionError("Ошибка длины рейса не обнаружена.")
except ValueError:
    pass


print("Все проверки расчёта керновых операций успешно пройдены!")
