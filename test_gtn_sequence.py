
from src.gtn.project import ProjectOperation
from src.gtn.sequence import generate_project_sequence


operations = [
    ProjectOperation(
        id="op_001",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=200
    ),

    ProjectOperation(
        id="op_002",
        sequence=2,
        operation_type="coring",
        from_m=100,
        to_m=110,
        tool_type="coring_crown",
        tool_diameter_mm=70,
        coring_method="conventional",
        core_receiver_length_m=3,
        planned_run_length_m=3
    ),

    ProjectOperation(
        id="op_003",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=110,
        tool_type="bit",
        tool_diameter_mm=150,
        borehole_diameter_before_mm=70,
        borehole_diameter_after_mm=150
    )
]


events = generate_project_sequence(operations)

event_types = [
    event["event_type"]
    for event in events
]


# Первоначальный спуск
assert event_types[0] == "run_in"

# Первоначальное бурение
assert "drilling" in event_types

# Колонковое бурение
assert "coring" in event_types

# Три керновых рейса
assert event_types.count("coring") == 4

# Подъёмы всей колонны:
# один после каждого кернового рейса
assert event_types.count("trip_out") == 6

# Замена инструмента
assert "tool_change" in event_types

# Расширение
assert "expansion" in event_types

# Финальный подъём
assert event_types[-1] == "trip_out"


# Проверка Wireline
wireline_operations = [
    ProjectOperation(
        id="op_004",
        sequence=1,
        operation_type="coring",
        from_m=0,
        to_m=9,
        tool_type="coring_crown",
        tool_diameter_mm=70,
        coring_method="wireline",
        core_receiver_length_m=3,
        planned_run_length_m=3
    )
]

wireline_events = generate_project_sequence(
    wireline_operations
)

wireline_types = [
    event["event_type"]
    for event in wireline_events
]

assert wireline_types.count("core_retrieval") == 3
assert wireline_types.count("core_installation") == 2

# Wireline не должен создавать полные СПО
assert wireline_types.count("trip_out") == 1

assert wireline_types[-1] == "trip_out"



# Проверка фактической глубины при смене инструмента.
# Предыдущая операция дошла до 150 м, хотя следующая начинается со 100 м.
depth_tracking_operations = [
    ProjectOperation(
        id="depth_001",
        sequence=1,
        operation_type="drilling",
        from_m=0,
        to_m=100,
        tool_type="bit",
        tool_diameter_mm=200
    ),
    ProjectOperation(
        id="depth_002",
        sequence=2,
        operation_type="drilling",
        from_m=100,
        to_m=150,
        tool_type="bit",
        tool_diameter_mm=200
    ),
    ProjectOperation(
        id="depth_003",
        sequence=3,
        operation_type="expansion",
        from_m=100,
        to_m=150,
        tool_type="reamer",
        tool_diameter_mm=150,
        borehole_diameter_before_mm=150,
        borehole_diameter_after_mm=180
    )
]

depth_tracking_events = generate_project_sequence(
    depth_tracking_operations
)

expansion_index = next(
    index for index, event in enumerate(depth_tracking_events)
    if event["event_type"] == "expansion"
)
assert depth_tracking_events[expansion_index - 3]["event_type"] == "trip_out"
assert depth_tracking_events[expansion_index - 3]["depth_m"] == 150
assert depth_tracking_events[expansion_index - 2]["event_type"] == "tool_change"
assert depth_tracking_events[expansion_index - 1]["event_type"] == "run_in"
assert depth_tracking_events[expansion_index - 1]["depth_m"] == 100
assert depth_tracking_events[expansion_index]["depth_m"] == 150
assert depth_tracking_events[expansion_index + 1]["event_type"] == "trip_out"
assert depth_tracking_events[expansion_index + 1]["depth_m"] == 150

print("Фактическая глубина бурильной колонны при смене инструмента проверена!")

print("Все проверки технологической последовательности успешно пройдены!")

# Проверка глубины первоначального спуска.

initial_run_in = next(
    event
    for event in generate_project_sequence(
        operations
    )
    if event["event_type"] == "run_in"
)

assert initial_run_in["depth_m"] == operations[0].from_m

print("Глубина первоначального спуска проверена!")

# Подъём перед сменой инструмента относится к предыдущей операции,
# поскольку извлекается именно её компоновка.
change_trip_out = next(
    event for event in depth_tracking_events
    if event["event_type"] == "trip_out"
    and event["depth_m"] == 150
    and event["operation_id"] == "depth_002"
)
assert change_trip_out["operation_id"] == "depth_002"
print("Привязка подъёма к извлекаемой компоновке проверена!")


# Перфорация: спуск до нижней границы интервала, работа и полный подъём.
perforation_operation = ProjectOperation(
    id="PERF-001",
    sequence=1,
    operation_type="perforation",
    from_m=350,
    to_m=370,
    tool_type="Кумулятивный перфоратор",
)
perforation_events = generate_project_sequence([perforation_operation])
perforation_types = [event["event_type"] for event in perforation_events]
assert perforation_types == ["run_in", "perforation", "trip_out"]
assert perforation_events[0]["depth_m"] == 370
assert perforation_events[1]["depth_m"] == 370
assert perforation_events[2]["depth_m"] == 370
assert perforation_events[0]["operation_id"] == "PERF-001"
assert perforation_events[2]["operation_id"] == "PERF-001"
print("Спуск и подъём перфоратора на заданную глубину проверены!")


# ГИС является самостоятельным событием и не создаёт автоматические СПО.
gis_operation = ProjectOperation(
    id="GIS-001", sequence=1, operation_type="gis",
    from_m=100, to_m=200, mechanical_time_hours=2.5,
    gis_methods=["Инклинометрия", "Кавернометрия"],
)
gis_events = generate_project_sequence([gis_operation])
assert [event["event_type"] for event in gis_events] == ["gis"]
assert gis_events[0]["operation_id"] == "GIS-001"
assert gis_events[0]["depth_m"] is None
print("ГИС формируется отдельным событием без автоматических СПО!")

# Перед ГИС бурильная колонна извлекается, но СПО геофизического прибора
# автоматически не добавляются.
drilling_before_gis = ProjectOperation(
    id="DR-BEFORE-GIS", sequence=1, operation_type="drilling",
    from_m=0, to_m=150, tool_type="drill_bit", tool_diameter_mm=200,
)
gis_after_drilling = ProjectOperation(
    id="GIS-AFTER-DR", sequence=2, operation_type="gis",
    from_m=100, to_m=150, mechanical_time_hours=1.0,
    gis_methods=["Инклинометрия"],
)
drilling_gis_events = generate_project_sequence([
    drilling_before_gis, gis_after_drilling,
])
gis_position = next(
    i for i, event in enumerate(drilling_gis_events)
    if event["event_type"] == "gis"
)
assert drilling_gis_events[gis_position - 1]["event_type"] == "trip_out"
assert drilling_gis_events[gis_position - 1]["operation_id"] == "DR-BEFORE-GIS"
assert drilling_gis_events[gis_position - 1]["depth_m"] == 150
assert gis_position == 2
print("Извлечение бурильной колонны перед ГИС проверено!")
