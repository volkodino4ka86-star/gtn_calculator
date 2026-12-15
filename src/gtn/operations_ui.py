import json
from pathlib import Path

import streamlit as st
from src.gtn.drilling import calculate_drilling_time
from src.gtn.coring import (
    calculate_core_runs,
    calculate_conventional_coring,
    calculate_wireline_coring,
)

from src.gtn.project import (
    ProjectOperation,
    OPERATION_TYPES,
    validate_project_operation,
    validate_project_operations,
)

OPERATION_LABELS = {
    "drilling": "Бурение",
    "coring": "Колонковое бурение",
    "expansion": "Расширение",
    "reaming": "Разбуривание",
    "casing": "Спуск обсадной колонны",
    "filter": "Установка фильтра",
}


def render_operations_constructor():
    st.header("Технологические операции")
    config_path = (
        Path(__file__).resolve().parents[2] / "config.json"
    )

    with open(config_path, "r", encoding="utf-8") as file:
        cfg = json.load(file)

    tool_catalog = cfg.get("tool_catalog", {})
    bit_sizes = cfg.get("bit_sizes", {})
    state_key = "gtn_user_operations"

    if state_key not in st.session_state:
        st.session_state[state_key] = []

    operations = st.session_state[state_key]

    st.caption(
        "Операции выполняются в заданном порядке. "
        "Несколько операций могут относиться к одному интервалу."
    )

    if st.button("➕ Добавить технологическую операцию",
                 key="gtn_add_operation",
                 use_container_width=True):

        number = st.session_state.get("gtn_next_operation_id", 1)
        st.session_state["gtn_next_operation_id"] = number + 1

        operations.append({
            "id": f"op-{number:04d}",
            "sequence": len(operations) + 1,
            "operation_type": "drilling",
            "from_m": 0.0,
            "to_m": 100.0,
            "tool_type": "",
            "tool_diameter_mm": 0.0,
            "borehole_diameter_before_mm": 0.0,
            "borehole_diameter_after_mm": 0.0,
            "coring_method": "conventional",
            "core_receiver_length_m": 0.0,
            "planned_run_length_m": 0.0,
        })

        st.rerun()

    for index, item in enumerate(operations):
        op_id = item["id"]

        label = OPERATION_LABELS.get(
            item["operation_type"], item["operation_type"]
        )

        with st.expander(
            f"Операция №{index + 1}: {label} ({op_id})",
            expanded=True
        ):
            with st.form(f"gtn_operation_form_{op_id}"):

                operation_type = st.selectbox(
                    "Тип операции",
                    options=sorted(OPERATION_TYPES),
                    index=sorted(OPERATION_TYPES).index(
                        item["operation_type"]
                    ),
                    format_func=lambda x: OPERATION_LABELS[x],
                    key=f"op_type_{op_id}",
                )

                col1, col2 = st.columns(2)

                with col1:
                    from_m = st.number_input(
                        "Начальная глубина, м",
                        min_value=0.0,
                        value=float(item["from_m"]),
                        step=1.0,
                        key=f"op_from_{op_id}",
                    )

                with col2:
                    to_m = st.number_input(
                        "Конечная глубина, м",
                        min_value=0.0,
                        value=float(item["to_m"]),
                        step=1.0,
                        key=f"op_to_{op_id}",
                    )

                st.markdown("**Инструмент и оборудование**")

                tool_options = tool_catalog.get(
                    operation_type, []
                )

                tool_names = [
                    item["name"] for item in tool_options
                ]

                OTHER_TOOL = "Другой инструмент"

                tool_choices = tool_names + [OTHER_TOOL]

                old_tool = item.get("tool_type") or ""

                selected_tool = (
                    old_tool
                    if old_tool in tool_names
                    else OTHER_TOOL
                )

                selected_tool = st.selectbox(
                    "Тип инструмента",
                    options=tool_choices,
                    index=tool_choices.index(selected_tool),
                    key=f"op_tool_select_{op_id}",
                )

                if selected_tool == OTHER_TOOL:

                    tool_type = OTHER_TOOL

                    tool_diameter = st.number_input(
                        "Диаметр инструмента, мм",
                        min_value=0.0,
                        value=float(
                            item.get("tool_diameter_mm") or 0.0
                        ),
                        step=1.0,
                        key=f"op_diameter_custom_{op_id}",
                    )

                else:

                    selected_data = next(
                        x for x in tool_options
                        if x["name"] == selected_tool
                    )

                    tool_type = selected_tool

                    if selected_data.get("sizes_from") == "bit_sizes":

                        sizes = sorted({
                            float(size)
                            for values in bit_sizes.values()
                            for size in values
                        })

                    else:

                        sizes = sorted({
                            float(size)
                            for size in selected_data.get(
                                "sizes_mm", []
                            )
                        })

                    if sizes:

                        size_choices = [
                            "Указать вручную"
                        ] + sizes

                        old_diameter = float(
                            item.get("tool_diameter_mm") or 0.0
                        )

                        default_size = (
                            old_diameter
                            if old_diameter in sizes
                            else "Указать вручную"
                        )

                        selected_size = st.selectbox(
                            "Диаметр инструмента, мм",
                            options=size_choices,
                            index=size_choices.index(default_size),
                            format_func=lambda x: (
                                x if isinstance(x, str)
                                else f"{x:g} мм"
                            ),
                            key=f"op_diameter_select_{op_id}",
                        )

                        if selected_size == "Указать вручную":

                            tool_diameter = st.number_input(
                                "Диаметр инструмента, мм",
                                min_value=0.0,
                                value=old_diameter,
                                step=1.0,
                                key=f"op_diameter_manual_{op_id}",
                            )

                        else:
                            tool_diameter = float(selected_size)

                    else:

                        st.info(
                            "Типоразмеры пока не внесены "
                            "в справочник. Укажите диаметр вручную."
                        )

                        tool_diameter = st.number_input(
                            "Диаметр инструмента, мм",
                            min_value=0.0,
                            value=float(
                                item.get("tool_diameter_mm") or 0.0
                            ),
                            step=1.0,
                            key=f"op_diameter_manual_{op_id}",
                        )

                mechanical_speed_m_h = 0.0

                if operation_type == "drilling":
                    st.markdown("**Параметры бурения**")
                    mechanical_speed_m_h = st.number_input(
                        "Механическая скорость, м/ч",
                        min_value=0.1,
                        value=max(
                            0.1,
                            float(item.get("mechanical_speed_m_h") or 5.0)
                        ),
                        step=0.5,
                        key=f"op_speed_{op_id}",
                    )

                before_diameter = 0.0
                after_diameter = 0.0
                coring_method = None
                receiver_length = 0.0
                run_length = 0.0

                if operation_type == "expansion":
                    st.markdown("**Параметры расширения**")

                    before_diameter = st.number_input(
                        "Исходный диаметр ствола, мм",
                        min_value=0.0,
                        value=float(
                            item.get("borehole_diameter_before_mm") or 0.0
                        ),
                        key=f"op_before_{op_id}",
                    )

                    after_diameter = st.number_input(
                        "Конечный диаметр ствола, мм",
                        min_value=0.0,
                        value=float(
                            item.get("borehole_diameter_after_mm") or 0.0
                        ),
                        key=f"op_after_{op_id}",
                    )

                if operation_type == "coring":
                    st.markdown("**Параметры колонкового бурения**")

                    coring_method = st.selectbox(
                        "Способ подъёма керна",
                        ["conventional", "wireline"],
                        format_func=lambda x: {
                            "conventional": "Обычный",
                            "wireline": "Съёмный керноприёмник",
                        }[x],
                        index=(
                            0 if item.get("coring_method") == "conventional"
                            else 1
                        ),
                        key=f"op_coring_{op_id}",
                    )

                    receiver_length = st.number_input(
                        "Длина керноприёмника, м",
                        min_value=0.0,
                        value=float(
                            item.get("core_receiver_length_m") or 0.0
                        ),
                        key=f"op_receiver_{op_id}",
                    )

                    run_length = st.number_input(
                        "Планируемая проходка за рейс, м",
                        min_value=0.0,
                        value=float(
                            item.get("planned_run_length_m") or 0.0
                        ),
                        key=f"op_run_{op_id}",
                    )

                    continue_after = st.checkbox(
                        "После кернения продолжаются работы",
                        value=bool(item.get("continue_after_interval", False)),
                        key=f"op_continue_{op_id}",
                    )

                    if coring_method == "conventional":
                        st.markdown("**Параметры СПО**")

                        lifting_speed = st.number_input(
                            "Скорость подъёма, м/ч",
                            min_value=0.1,
                            value=float(item.get("lifting_speed_m_h") or 300.0),
                            key=f"op_lift_{op_id}",
                        )

                        lowering_speed = st.number_input(
                            "Скорость спуска, м/ч",
                            min_value=0.1,
                            value=float(item.get("lowering_speed_m_h") or 300.0),
                            key=f"op_lower_{op_id}",
                        )

                        auxiliary_time = st.number_input(
                            "Вспомогательное время на рейс, ч",
                            min_value=0.0,
                            value=float(item.get("auxiliary_time_per_run_hours") or 0.25),
                            key=f"op_aux_{op_id}",
                        )

                    else:
                        st.markdown("**Параметры Wireline**")

                        retrieval_time = st.number_input(
                            "Время извлечения керноприёмника, ч",
                            min_value=0.0,
                            value=float(item.get("retrieval_time_per_run_hours") or 0.15),
                            key=f"op_retrieval_{op_id}",
                        )

                        installation_time = st.number_input(
                            "Время установки керноприёмника, ч",
                            min_value=0.0,
                            value=float(item.get("installation_time_per_run_hours") or 0.15),
                            key=f"op_installation_{op_id}",
                        )

                        auxiliary_time = st.number_input(
                            "Вспомогательное время на рейс, ч",
                            min_value=0.0,
                            value=float(item.get("auxiliary_time_per_run_hours") or 0.1),
                            key=f"op_aux_{op_id}",
                        )


                submitted = st.form_submit_button(
                    "Сохранить операцию",
                    use_container_width=True,
                )

                if submitted:
                    operation = ProjectOperation(
                        id=op_id,
                        sequence=index + 1,
                        operation_type=operation_type,
                        from_m=float(from_m),
                        to_m=float(to_m),
                        tool_type=tool_type.strip() or None,
                        tool_diameter_mm=(
                            float(tool_diameter) if tool_diameter > 0 else None
                        ),
                        borehole_diameter_before_mm=(
                            float(before_diameter)
                            if before_diameter > 0 else None
                        ),
                        borehole_diameter_after_mm=(
                            float(after_diameter)
                            if after_diameter > 0 else None
                        ),
                        coring_method=coring_method,
                        core_receiver_length_m=(
                            float(receiver_length)
                            if receiver_length > 0 else None
                        ),
                        planned_run_length_m=(
                            float(run_length)
                            if run_length > 0 else None
                        ),
                    )

                    try:
                        validate_project_operation(operation)

                        updated = [
                            ProjectOperation(**{
                                key: value
                                for key, value in x.items()
                                if key in ProjectOperation.__dataclass_fields__
                            })
                            if isinstance(x, dict) else x
                            for x in operations
                        ]
                        updated[index] = operation
                        validate_project_operations(updated)

                        saved_operation = operation.__dict__.copy()

                        if operation_type == "drilling":
                            mechanical_time = calculate_drilling_time(
                                to_m - from_m,
                                mechanical_speed_m_h
                            )
                            saved_operation["mechanical_speed_m_h"] = (
                                mechanical_speed_m_h
                            )
                            saved_operation["mechanical_time_hours"] = (
                                mechanical_time
                            )

                        if operation_type == "coring":
                            interval_length = to_m - from_m

                            run_count = calculate_core_runs(
                                interval_length,
                                run_length
                            )

                            saved_operation["continue_after_interval"] = (
                                continue_after
                            )
                            saved_operation["auxiliary_time_per_run_hours"] = (
                                auxiliary_time
                            )

                            if coring_method == "conventional":
                                coring_result = calculate_conventional_coring(
                                    from_m=from_m,
                                    to_m=to_m,
                                    planned_run_length_m=run_length,
                                    lifting_speed_m_h=lifting_speed,
                                    lowering_speed_m_h=lowering_speed,
                                    auxiliary_time_per_run_hours=auxiliary_time,
                                    continue_after_interval=continue_after,
                                )

                                saved_operation["lifting_speed_m_h"] = lifting_speed
                                saved_operation["lowering_speed_m_h"] = lowering_speed

                            else:
                                coring_result = calculate_wireline_coring(
                                    interval_length_m=interval_length,
                                    planned_run_length_m=run_length,
                                    retrieval_time_per_run_hours=retrieval_time,
                                    installation_time_per_run_hours=installation_time,
                                    auxiliary_time_per_run_hours=auxiliary_time,
                                    continue_after_interval=continue_after,
                                )

                                saved_operation["retrieval_time_per_run_hours"] = retrieval_time
                                saved_operation["installation_time_per_run_hours"] = installation_time

                            saved_operation["coring_result"] = coring_result
                            saved_operation["coring_time_hours"] = (
                                coring_result["total_time_hours"]
                            )

                        operations[index] = saved_operation
                        st.session_state[state_key] = operations

                        if operation_type == "drilling":
                            st.success(
                                f"Операция сохранена. "
                                f"Механическое время: {mechanical_time:.2f} ч."
                            )
                        elif operation_type == "coring":
                            st.success(
                                f"Операция сохранена. Рейсов: {run_count}. "
                                f"Общее время: "
                                f"{coring_result['total_time_hours']:.2f} ч."
                            )

                            st.write(
                                f"Время подъёма: "
                                f"{coring_result.get('lifting_time_hours', 0):.2f} ч."
                            )
                            st.write(
                                f"Время спуска: "
                                f"{coring_result.get('lowering_time_hours', 0):.2f} ч."
                            )
                            st.write(
                                f"Вспомогательное время: "
                                f"{coring_result['auxiliary_time_hours']:.2f} ч."
                            )

                        else:
                            st.success("Операция сохранена.")

                    except (ValueError, TypeError) as error:
                        st.error(str(error))

            col_up, col_down, col_delete = st.columns(3)

            with col_up:
                if st.button(
                    "⬆ Вверх",
                    key=f"op_up_{op_id}",
                    disabled=index == 0,
                    use_container_width=True,
                ):
                    operations[index - 1], operations[index] = (
                        operations[index], operations[index - 1]
                    )
                    for n, op in enumerate(operations, 1):
                        op["sequence"] = n
                    st.rerun()

            with col_down:
                if st.button(
                    "⬇ Вниз",
                    key=f"op_down_{op_id}",
                    disabled=index == len(operations) - 1,
                    use_container_width=True,
                ):
                    operations[index + 1], operations[index] = (
                        operations[index], operations[index + 1]
                    )
                    for n, op in enumerate(operations, 1):
                        op["sequence"] = n
                    st.rerun()

            with col_delete:
                if st.button(
                    "🗑 Удалить",
                    key=f"op_delete_{op_id}",
                    use_container_width=True,
                ):
                    operations.pop(index)
                    for n, op in enumerate(operations, 1):
                        op["sequence"] = n
                    st.rerun()

    if operations:
        st.divider()
        st.subheader("Последовательность операций")

        for index, item in enumerate(operations, 1):
            st.write(
                f"{index}. {OPERATION_LABELS[item['operation_type']]}: "
                f"{item['from_m']:g}–{item['to_m']:g} м"
            )

    else:
        st.info("Технологические операции пока не добавлены.")

