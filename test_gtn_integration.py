
from src.gtn.project import ProjectOperation
from src.gtn.integration import (
    build_physical_events,
    calculate_project_schedule,
)
from src.gtn.models import PhysicalEvent


operations = [
    ProjectOperation(
        id="DR-001",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="drill_bit",
        tool_diameter_mm=295
    ),
    ProjectOperation(
        id="DR-002",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=250,
        tool_type="drill_bit",
        tool_diameter_mm=250
    )
]

# Проверяем преобразование событий.
events = build_physical_events(operations)

assert events
assert all(
    isinstance(event, PhysicalEvent)
    for event in events
)

assert all(
    event.linked_operations
    for event in events
)

assert len({
    event.id for event in events
}) == len(events)

# Проверяем формирование баланса.
result = calculate_project_schedule(
    operations,
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={
        "DR-001": 2.0,
        "DR-002": 3.0,
    },
    additional_time_hours=2.0
)

assert result["event_count"] == len(result["events"])

assert result["mechanical_time_hours"] == 5.0
assert result["balance"]["total_time_hours"] > 7.0

assert all(
    event.time_hours >= 0
    for event in result["events"]
)

print("Преобразование физических событий пройдено!")
print("Связи событий с операциями проверены!")
print("Формирование предварительного графика пройдено!")


# Время кернения задаётся отдельно от физических событий.
# СПО и работа с внутренним керноприёмником должны попасть в баланс
# ровно один раз, а итог дополнительно показывается в сутках.

conventional_coring = ProjectOperation(
    id="CORE-CONV",
    sequence=1,
    operation_type="coring",
    from_m=0,
    to_m=10,
    tool_type="coring_crown",
    tool_diameter_mm=70,
    coring_method="conventional",
    core_receiver_length_m=5,
    planned_run_length_m=5,
)

conventional_result = calculate_project_schedule(
    [conventional_coring],
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={"CORE-CONV": 2.0},
)

expected_conventional_events = (5 / 300) + (10 / 300) + (5 / 250)
assert abs(
    conventional_result["balance"]["event_time_hours"]
    - expected_conventional_events
) < 1e-9
assert abs(
    conventional_result["total_time_hours"]
    - (2.0 + expected_conventional_events)
) < 1e-9
assert abs(
    conventional_result["total_time_days"]
    - conventional_result["total_time_hours"] / 24
) < 1e-9

wireline_coring = ProjectOperation(
    id="CORE-WL",
    sequence=1,
    operation_type="coring",
    from_m=0,
    to_m=10,
    tool_type="wireline_coring_crown",
    tool_diameter_mm=70,
    coring_method="wireline",
    core_receiver_length_m=5,
    planned_run_length_m=5,
)

wireline_result = calculate_project_schedule(
    [wireline_coring],
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={"CORE-WL": 2.0},
    core_retrieval_time_hours=0.25,
    core_installation_time_hours=0.1,
)

expected_wireline_events = (2 * 0.25) + 0.1 + (10 / 300)
assert abs(
    wireline_result["balance"]["event_time_hours"]
    - expected_wireline_events
) < 1e-9
assert abs(
    wireline_result["total_time_hours"]
    - (2.0 + expected_wireline_events)
) < 1e-9

print("Раздельный учёт механического времени, СПО и Wireline проверен!")


# Механическое время может поступать непосредственно из ProjectOperation.
field_time_operation = ProjectOperation(
    id="FIELD-TIME",
    sequence=1,
    operation_type="expansion",
    from_m=100,
    to_m=120,
    tool_type="expander",
    tool_diameter_mm=200,
    borehole_diameter_before_mm=180,
    borehole_diameter_after_mm=220,
    mechanical_time_hours=4.5,
)
field_time_result = calculate_project_schedule(
    [field_time_operation],
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
)
assert field_time_result["mechanical_time_hours"] == 4.5
assert field_time_result["total_time_hours"] > 4.5
print("Механическое время из проектной операции проверено!")


# Ручная длительность расширения, разбуривания, обсадки и фильтра
# поступает из поля модели без отдельного словаря.
manual_duration_cases = [
    ProjectOperation(
        id="REAM-TIME", sequence=1, operation_type="reaming",
        from_m=100, to_m=120, tool_type="reamer",
        tool_diameter_mm=200, mechanical_time_hours=3.0,
    ),
    ProjectOperation(
        id="CASING-TIME", sequence=1, operation_type="casing",
        from_m=0, to_m=100, mechanical_time_hours=5.0,
    ),
    ProjectOperation(
        id="FILTER-TIME", sequence=1, operation_type="filter",
        from_m=80, to_m=100, tool_type="filter",
        tool_diameter_mm=100, mechanical_time_hours=2.5,
    ),
]
for manual_operation in manual_duration_cases:
    manual_result = calculate_project_schedule(
        [manual_operation],
        lifting_speed_m_h=300,
        lowering_speed_m_h=250,
    )
    assert manual_result["mechanical_time_hours"] == manual_operation.mechanical_time_hours
print("Ручное механическое время разбуривания, обсадки и фильтра проверено!")


# Непрерывная шкала должна совпадать с итоговым балансом.
for checked_result in (
    conventional_result,
    wireline_result,
    field_time_result,
):
    timeline_total = sum(
        row["Длительность, ч"] for row in checked_result["timeline"]
    )
    assert abs(timeline_total - checked_result["total_time_hours"]) < 1e-4

# ОФР располагается в хронологической последовательности между операциями.
schedule_with_ofr = [
    ProjectOperation(
        id="BEFORE-OFR", sequence=1, operation_type="drilling",
        from_m=0, to_m=100, tool_type="drill_bit",
        tool_diameter_mm=200, mechanical_time_hours=2.0,
    ),
    ProjectOperation(
        id="OFR-MIDDLE", sequence=2, operation_type="ofr",
        from_m=20, to_m=30, ofr_work_type="pumping",
        ofr_intervals=[{"from_m": 20, "to_m": 30}],
        ofr_pumping_method="pump", ofr_duration_hours=12.0,
    ),
    ProjectOperation(
        id="AFTER-OFR", sequence=3, operation_type="drilling",
        from_m=100, to_m=150, tool_type="drill_bit",
        tool_diameter_mm=200, mechanical_time_hours=1.0,
    ),
]
ofr_schedule_result = calculate_project_schedule(
    schedule_with_ofr,
    lifting_speed_m_h=300,
    lowering_speed_m_h=300,
)
ofr_timeline_row = next(
    row for row in ofr_schedule_result["timeline"]
    if row["Работа / событие"] == "ofr"
)
assert ofr_timeline_row["Операция"] == "OFR-MIDDLE"
assert ofr_timeline_row["Длительность, ч"] == 12.0
assert abs(
    sum(row["Длительность, ч"] for row in ofr_schedule_result["timeline"])
    - ofr_schedule_result["total_time_hours"]
) < 1e-4
assert ofr_timeline_row["Начало, ч"] > 0
print("Непрерывная шкала времени и положение ОФР проверены!")


# Параметры СПО и вспомогательных работ колонкового бурения
# учитываются по настройкам конкретной операции.
conventional_detailed_result = calculate_project_schedule(
    [conventional_coring],
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={"CORE-CONV": 2.0},
    lifting_speed_by_operation={"CORE-CONV": 150.0},
    lowering_speed_by_operation={"CORE-CONV": 125.0},
    auxiliary_time_by_operation={"CORE-CONV": 0.2},
)
expected_conventional_detailed_events = (
    (5 / 150) + (10 / 150) + (5 / 125) + (2 * 0.2)
)
assert abs(
    conventional_detailed_result["balance"]["event_time_hours"]
    - expected_conventional_detailed_events
) < 1e-9
assert abs(
    sum(row["Длительность, ч"] for row in conventional_detailed_result["timeline"])
    - conventional_detailed_result["total_time_hours"]
) < 1e-6

wireline_detailed_result = calculate_project_schedule(
    [wireline_coring],
    lifting_speed_m_h=300,
    lowering_speed_m_h=250,
    operation_time_hours={"CORE-WL": 2.0},
    core_retrieval_time_by_operation={"CORE-WL": 0.2},
    core_installation_time_by_operation={"CORE-WL": 0.05},
    auxiliary_time_by_operation={"CORE-WL": 0.1},
)
expected_wireline_detailed_events = (2 * 0.2) + 0.05 + (2 * 0.1) + (10 / 300)
assert abs(
    wireline_detailed_result["balance"]["event_time_hours"]
    - expected_wireline_detailed_events
) < 1e-9
assert abs(
    sum(row["Длительность, ч"] for row in wireline_detailed_result["timeline"])
    - wireline_detailed_result["total_time_hours"]
) < 1e-6
print("Индивидуальные скорости СПО и вспомогательное время керновых рейсов проверены!")


zero_duration_operation = ProjectOperation(
    id="ZERO-DURATION", sequence=1, operation_type="drilling",
    from_m=0, to_m=10, tool_type="drill_bit",
    tool_diameter_mm=100, mechanical_time_hours=0.0,
)
try:
    calculate_project_schedule(
        [zero_duration_operation],
        lifting_speed_m_h=300,
        lowering_speed_m_h=300,
    )
except ValueError:
    pass
else:
    raise AssertionError("Нулевая длительность технологической операции должна отклоняться.")
print("Проверка обязательной положительной длительности пройдена!")


# Перфорация учитывает механическое время отдельно от спуска и подъёма перфоратора.
perforation_operation = ProjectOperation(
    id="PERF-TIME",
    sequence=1,
    operation_type="perforation",
    from_m=350,
    to_m=370,
    tool_type="Кумулятивный перфоратор",
    mechanical_time_hours=1.5,
)
perforation_result = calculate_project_schedule(
    [perforation_operation],
    lifting_speed_m_h=300,
    lowering_speed_m_h=300,
)
expected_perforator_trips = (370 / 300) + (370 / 300)
assert abs(
    perforation_result["balance"]["event_time_hours"]
    - expected_perforator_trips
) < 1e-9
assert abs(
    perforation_result["mechanical_time_hours"] - 1.5
) < 1e-9
assert abs(
    perforation_result["total_time_hours"]
    - (1.5 + expected_perforator_trips)
) < 1e-9
assert [row["Работа / событие"] for row in perforation_result["timeline"]] == [
    "run_in", "perforation", "trip_out"
]
print("Раздельный учёт перфорации и СПО перфоратора проверен!")


# ГИС учитывается отдельной строкой графика с заданной длительностью.
gis_operation = ProjectOperation(
    id="GIS-TIME", sequence=1, operation_type="gis",
    from_m=100, to_m=200, mechanical_time_hours=2.5,
    gis_methods=["Инклинометрия", "Кавернометрия"],
)
gis_result = calculate_project_schedule(
    [gis_operation], lifting_speed_m_h=300, lowering_speed_m_h=300,
)
assert gis_result["mechanical_time_hours"] == 2.5
assert gis_result["total_time_hours"] == 2.5
assert len(gis_result["timeline"]) == 1
assert gis_result["timeline"][0]["Работа / событие"] == "gis"
assert gis_result["timeline"][0]["Длительность, ч"] == 2.5
assert gis_result["timeline"][0]["Глубина, м"] == "100–200"
print("Учёт ГИС в непрерывном графике проверен!")
