import json
from pathlib import Path

import streamlit as st
import pandas as pd
from src.gtn.integration import calculate_project_schedule
from src.gtn.drilling import calculate_drilling_time
from src.gtn.coring import (
    calculate_core_runs,
    calculate_conventional_coring,
    calculate_wireline_coring,
)

from src.gtn.project import (
    ProjectOperation,
    OPERATION_TYPES,
    GIS_METHODS,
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
    "perforation": "Перфорация колонны",
    "gis": "Геофизические исследования (ГИС)",
    "ofr": "Опытно-фильтрационные работы",
    "custom": "Сопутствующие работы",
}



def _reset_operation_tool(op_id):
    """Сбрасывает инструмент и диаметр при смене типа операции."""
    for suffix in (
        "op_tool_select_",
        "op_perforator_",
        "op_diameter_select_",
        "op_diameter_manual_",
        "op_diameter_custom_",
    ):
        st.session_state.pop(f"{suffix}{op_id}", None)

    for operation in st.session_state.get("gtn_user_operations", []):
        if operation.get("id") == op_id:
            operation["tool_type"] = ""
            operation["tool_diameter_mm"] = 0.0
            break


def _reset_operation_diameter(op_id):
    """Сбрасывает диаметр при смене типа инструмента."""
    for suffix in (
        "op_diameter_select_",
        "op_diameter_manual_",
        "op_diameter_custom_",
    ):
        st.session_state.pop(f"{suffix}{op_id}", None)

    for operation in st.session_state.get("gtn_user_operations", []):
        if operation.get("id") == op_id:
            operation["tool_diameter_mm"] = 0.0
            break


def _confirm_operation_delete(key, label, button_label="🗑 Удалить"):
    pending_key = "_pending_delete_confirmation"
    if st.session_state.get(pending_key) == key:
        st.warning(f"Удалить {label}? Это действие нельзя отменить.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button("Да, удалить", key=f"{key}_confirm", use_container_width=True, type="primary"):
                st.session_state[pending_key] = None
                return True
        with cancel_col:
            if st.button("Отмена", key=f"{key}_cancel", use_container_width=True):
                st.session_state[pending_key] = None
                st.rerun()
        return False
    if st.button(button_label, key=key, use_container_width=True):
        st.session_state[pending_key] = key
        st.rerun()
    return False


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
    # Не показываем устаревший график после изменения любого поля конструктора.
    st.session_state.pop("gtn_schedule_result", None)

    if state_key not in st.session_state:
        st.session_state[state_key] = []

    operations = st.session_state[state_key]

    # Старые проекты или повторное добавление операции могут содержать
    # одинаковые идентификаторы. Streamlit требует уникальный key для каждого
    # виджета, поэтому исправляем такие ID до создания карточек.
    used_operation_ids = set()
    next_operation_number = int(st.session_state.get("gtn_next_operation_id", 1) or 1)
    for operation in operations:
        current_id = str(operation.get("id") or "").strip()
        if not current_id or current_id in used_operation_ids:
            while f"op-{next_operation_number:04d}" in used_operation_ids:
                next_operation_number += 1
            current_id = f"op-{next_operation_number:04d}"
            next_operation_number += 1
            operation["id"] = current_id
        used_operation_ids.add(current_id)
        if current_id.startswith("op-") and current_id[3:].isdigit():
            next_operation_number = max(
                next_operation_number, int(current_id[3:]) + 1
            )

    st.session_state["gtn_next_operation_id"] = next_operation_number

    st.caption(
        "Операции выполняются в заданном порядке. "
        "Несколько операций могут относиться к одному интервалу. Изменения сохраняются автоматически."
    )

    for index, item in enumerate(operations):
        # Переводим старые типы в актуальные без потери интервала и длительности.
        if item.get("operation_type") == "filter":
            st.session_state.pop(f"op_type_{item['id']}", None)
            old_default_name = f"Установка фильтра №{index + 1}"
            item["operation_type"] = "perforation"
            item["tool_type"] = "Кумулятивный перфоратор"
            item["tool_diameter_mm"] = 0.0
            if item.get("name") in (None, old_default_name):
                item["name"] = f"Перфорация колонны №{index + 1}"
                st.session_state.pop(f"op_name_{item['id']}", None)
        elif item.get("operation_type") == "reaming":
            st.session_state.pop(f"op_type_{item['id']}", None)
            old_default_name = f"Разбуривание №{index + 1}"
            item["operation_type"] = "drilling"
            item["tool_type"] = ""
            item["tool_diameter_mm"] = 0.0
            if item.get("name") in (None, old_default_name):
                item["name"] = f"Бурение №{index + 1}"
                st.session_state.pop(f"op_name_{item['id']}", None)

        op_id = item["id"]

        label = OPERATION_LABELS.get(
            item["operation_type"], item["operation_type"]
        )
        name_key = f"op_name_{op_id}"
        color_key = f"op_color_{op_id}"
        st.session_state.setdefault(name_key, item.get("name") or f"{label} №{index + 1}")
        st.session_state.setdefault(color_key, item.get("color") or "#DCE6F1")
        card_name = st.session_state[name_key]
        card_color = st.session_state[color_key]

        st.markdown(
            f'<div style="display:flex; align-items:center; gap:10px; '
            f'margin: 8px 0 4px 0;">'
            f'<span style="display:inline-block; width:14px; height:14px; '
            f'flex:0 0 14px; border-radius:50%; background:{card_color}; '
            f'border:1px solid rgba(0,0,0,0.18);"></span>'
            f'<strong>Операция №{index + 1}: {card_name} ({label})</strong>'
            f'</div>',
            unsafe_allow_html=True,
        )
        with st.expander(
            "Параметры операции",
            expanded=False
        ):
            st.text_input(
                "Название операции",
                key=name_key,
                placeholder="Например: Бурение под направление",
            )
            st.color_picker(
                "Цвет карточки и операции на графике",
                key=color_key,
            )

            available_operation_types = sorted(
                OPERATION_TYPES - {"reaming", "filter"}
            )
            operation_type = st.selectbox(
                "Тип операции",
                options=available_operation_types,
                index=available_operation_types.index(
                    item["operation_type"]
                ),
                format_func=lambda x: OPERATION_LABELS[x],
                key=f"op_type_{op_id}",
                on_change=_reset_operation_tool,
                args=(op_id,),
            )

            if operation_type == "ofr":
                st.markdown("**Вид работ**")
                work_type_options = ["pumping", "injection"]
                saved_work_type = item.get("ofr_work_type") or "pumping"
                ofr_work_type = st.selectbox(
                    "Вид ОФР",
                    options=work_type_options,
                    index=work_type_options.index(saved_work_type)
                    if saved_work_type in work_type_options else 0,
                    format_func=lambda value: {
                        "pumping": "Опытная откачка",
                        "injection": "Налив",
                    }[value],
                    key=f"op_ofr_work_type_{op_id}",
                )

                st.markdown("**Интервалы проведения работ**")
                ofr_intervals = [
                    dict(interval)
                    for interval in item.get("ofr_intervals", [])
                ]
                if not ofr_intervals:
                    ofr_intervals = [{
                        "from_m": float(item.get("from_m") or 0.0),
                        "to_m": float(item.get("to_m") or 100.0),
                    }]

                for interval_index, interval in enumerate(ofr_intervals):
                    st.caption(f"Интервал №{interval_index + 1}")
                    interval_col1, interval_col2, interval_col3 = st.columns([1, 1, 0.25])
                    with interval_col1:
                        interval["from_m"] = st.number_input(
                            "От, м",
                            min_value=0.0,
                            value=float(interval.get("from_m") or 0.0),
                            step=1.0,
                            key=f"op_ofr_from_{op_id}_{interval_index}",
                        )
                    with interval_col2:
                        interval["to_m"] = st.number_input(
                            "До, м",
                            min_value=0.0,
                            value=float(interval.get("to_m") or 0.0),
                            step=1.0,
                            key=f"op_ofr_to_{op_id}_{interval_index}",
                        )
                    with interval_col3:
                        st.write("")
                        if len(ofr_intervals) > 1 and _confirm_operation_delete(
                            key=f"op_ofr_remove_{op_id}_{interval_index}",
                            label="интервал ОФР",
                            button_label="✕",
                        ):
                            item["ofr_intervals"] = [
                                value for number, value in enumerate(ofr_intervals)
                                if number != interval_index
                            ]
                            operations[index] = item
                            st.session_state[state_key] = operations
                            st.rerun()

                if st.button(
                    "➕ Добавить интервал",
                    key=f"op_ofr_add_interval_{op_id}",
                ):
                    item["ofr_intervals"] = ofr_intervals + [{
                        "from_m": float(ofr_intervals[-1]["to_m"]),
                        "to_m": float(ofr_intervals[-1]["to_m"]) + 10.0,
                    }]
                    operations[index] = item
                    st.session_state[state_key] = operations
                    st.rerun()

                if ofr_work_type == "pumping":
                    st.markdown("**Способ выполнения откачки**")
                    saved_method = item.get("ofr_pumping_method") or "pump"
                    ofr_pumping_method = st.selectbox(
                        "Способ откачки",
                        options=["pump", "airlift"],
                        index=0 if saved_method == "pump" else 1,
                        format_func=lambda value: {
                            "pump": "Насосом",
                            "airlift": "Эрлифтом",
                        }[value],
                        key=f"op_ofr_method_{op_id}",
                    )
                    equipment_depth_value = st.number_input(
                        "Глубина установки оборудования, м (если применимо)",
                        min_value=0.0,
                        value=float(item.get("ofr_equipment_depth_m") or 0.0),
                        step=1.0,
                        key=f"op_ofr_equipment_depth_{op_id}",
                    )
                    ofr_equipment_depth_m = (
                        float(equipment_depth_value)
                        if equipment_depth_value > 0 else None
                    )
                else:
                    ofr_pumping_method = None
                    ofr_equipment_depth_m = None

                st.markdown("**Продолжительность всей операции**")
                duration_days = st.number_input(
                    "Продолжительность, суток",
                    min_value=0.1,
                    value=max(
                        0.1,
                        float(item.get("ofr_duration_hours") or 24.0) / 24.0,
                    ),
                    step=1.0,
                    key=f"op_ofr_duration_{op_id}",
                )
                ofr_duration_hours = float(duration_days) * 24.0

                from_m = min(float(value["from_m"]) for value in ofr_intervals)
                to_m = max(float(value["to_m"]) for value in ofr_intervals)
                tool_type = ""
                tool_diameter = 0.0
                before_diameter = 0.0
                after_diameter = 0.0
                coring_method = None
                receiver_length = 0.0
                run_length = 0.0
                mechanical_speed_m_h = 0.0

            else:
                if operation_type == "custom":
                    from_m = 0.0
                    to_m = 0.0
                    st.caption(
                        "Для ручной операции глубинный интервал не обязателен. "
                        "При необходимости укажите глубины в названии или примечании."
                    )
                else:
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

                if operation_type == "custom":
                    tool_type = ""
                    tool_diameter = 0.0

                elif operation_type == "casing":
                    # Для спуска обсадной колонны не выбирается буровой инструмент.
                    tool_type = ""
                    tool_diameter = 0.0

                elif operation_type == "gis":
                    st.markdown("**Виды геофизических исследований**")
                    selected_gis_methods = st.multiselect(
                        "Методы ГИС (можно выбрать несколько)",
                        options=GIS_METHODS,
                        default=[
                            method for method in item.get("gis_methods", [])
                            if method in GIS_METHODS
                        ],
                        key=f"op_gis_methods_{op_id}",
                    )
                    tool_type = ""
                    tool_diameter = 0.0

                elif operation_type == "perforation":
                    st.markdown("**Тип перфоратора**")
                    perforator_options = tool_catalog.get("perforation", [])
                    perforator_names = [
                        option["name"] for option in perforator_options
                    ]
                    if not perforator_names:
                        raise ValueError("В справочнике не заданы типы перфораторов.")
                    old_perforator = item.get("tool_type")
                    selected_perforator = (
                        old_perforator
                        if old_perforator in perforator_names
                        else perforator_names[0]
                    )
                    tool_type = st.selectbox(
                        "Перфоратор",
                        options=perforator_names,
                        index=perforator_names.index(selected_perforator),
                        key=f"op_perforator_{op_id}",
                    )
                    tool_diameter = 0.0

                else:
                    st.markdown("**Инструмент и оборудование**")
                    tool_options = tool_catalog.get(operation_type, [])
                    tool_names = [option["name"] for option in tool_options]
                    other_tool = "Другой инструмент"
                    tool_choices = tool_names + [other_tool]
                    old_tool = item.get("tool_type") or ""
                    selected_tool = old_tool if old_tool in tool_names else other_tool

                    selected_tool = st.selectbox(
                        "Тип инструмента",
                        options=tool_choices,
                        index=tool_choices.index(selected_tool),
                        key=f"op_tool_select_{op_id}",
                        on_change=_reset_operation_diameter,
                        args=(op_id,),
                    )

                    if selected_tool == other_tool:
                        tool_type = other_tool
                        tool_diameter = st.number_input(
                            "Диаметр инструмента, мм",
                            min_value=0.0,
                            value=float(item.get("tool_diameter_mm") or 0.0),
                            step=1.0,
                            key=f"op_diameter_custom_{op_id}",
                        )
                    else:
                        selected_data = next(
                            option for option in tool_options
                            if option["name"] == selected_tool
                        )
                        tool_type = selected_tool

                        if selected_data.get("sizes_from") == "bit_sizes":
                            # Совместимость со старыми записями каталога.
                            sizes = sorted({
                                float(size)
                                for values in bit_sizes.values()
                                for size in values
                            })
                        else:
                            sizes = sorted({
                                float(size)
                                for size in selected_data.get("sizes_mm", [])
                            })

                        if sizes:
                            old_diameter = float(item.get("tool_diameter_mm") or 0.0)
                            default_size = old_diameter if old_diameter in sizes else sizes[0]
                            selected_size = st.selectbox(
                                "Диаметр инструмента, мм",
                                options=sizes,
                                index=sizes.index(default_size),
                                format_func=lambda value: f"{value:g} мм",
                                key=f"op_diameter_select_{op_id}",
                            )
                            tool_diameter = float(selected_size)
                        else:
                            st.info(
                                "Типоразмеры пока не внесены "
                                "в справочник. Укажите диаметр вручную."
                            )
                            tool_diameter = st.number_input(
                                "Диаметр инструмента, мм",
                                min_value=0.0,
                                value=float(item.get("tool_diameter_mm") or 0.0),
                                step=1.0,
                                key=f"op_diameter_manual_{op_id}",
                            )

                mechanical_speed_m_h = 0.0
                mechanical_time_hours = 0.0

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
                    calculated_drilling_time = (to_m - from_m) / mechanical_speed_m_h
                    manual_duration_enabled = st.checkbox(
                        "Задать продолжительность бурения вручную",
                        value=bool(item.get("manual_duration_enabled", False)),
                        key=f"op_manual_duration_enabled_{op_id}",
                    )
                    if manual_duration_enabled:
                        mechanical_time_hours = st.number_input(
                            "Продолжительность бурения, ч",
                            min_value=0.0,
                            value=float(
                                item.get("manual_duration_hours")
                                if item.get("manual_duration_hours") is not None
                                else calculated_drilling_time
                            ),
                            step=0.5,
                            key=f"op_manual_duration_{op_id}",
                        )
                    else:
                        mechanical_time_hours = calculated_drilling_time
                    st.caption(
                        f"Расчётное механическое время: {calculated_drilling_time:.2f} ч."
                        + (
                            f" Используется ручное значение: {mechanical_time_hours:.2f} ч."
                            if manual_duration_enabled else ""
                        )
                    )

                elif operation_type == "coring":
                    mechanical_time_hours = st.number_input(
                        "Механическое время проходки, ч",
                        min_value=0.0,
                        value=float(item.get("mechanical_time_hours") or 0.0),
                        step=0.5,
                        key=f"op_mechanical_time_{op_id}",
                    )
                    st.caption(f"Механическое время проходки: {mechanical_time_hours:.2f} ч.")

                else:
                    duration_label = (
                        "Продолжительность ГИС, ч"
                        if operation_type == "gis"
                        else "Продолжительность перфорации, ч"
                        if operation_type == "perforation"
                        else "Продолжительность спуска обсадной колонны, ч"
                        if operation_type == "casing"
                        else "Продолжительность технологической работы, ч"
                    )
                    mechanical_time_hours = st.number_input(
                        duration_label,
                        min_value=0.0,
                        value=float(item.get("mechanical_time_hours") or 0.0),
                        step=0.5,
                        key=f"op_mechanical_time_{op_id}",
                    )
                    st.caption(f"Механическое время операции: {mechanical_time_hours:.2f} ч.")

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


            # Все введённые значения сохраняются в черновик при каждом rerun.
            saved_operation = dict(item)
            saved_operation.update({
                "id": op_id,
                "sequence": index + 1,
                "name": st.session_state.get(name_key, "").strip() or f"{OPERATION_LABELS[operation_type]} №{index + 1}",
                "color": st.session_state.get(color_key, "#DCE6F1"),
                "operation_type": operation_type,
                "from_m": float(from_m),
                "to_m": float(to_m),
                "tool_type": tool_type.strip() or None,
                "tool_diameter_mm": (
                    float(tool_diameter) if tool_diameter > 0 else 0.0
                ),
                "borehole_diameter_before_mm": (
                    float(before_diameter) if before_diameter > 0 else 0.0
                ),
                "borehole_diameter_after_mm": (
                    float(after_diameter) if after_diameter > 0 else 0.0
                ),
                "coring_method": coring_method or item.get("coring_method"),
                "core_receiver_length_m": float(receiver_length),
                "planned_run_length_m": float(run_length),
            })

            if operation_type == "gis":
                saved_operation["gis_methods"] = list(selected_gis_methods)
            else:
                saved_operation.pop("gis_methods", None)

            if operation_type == "ofr":
                saved_operation.update({
                    "ofr_work_type": ofr_work_type,
                    "ofr_intervals": ofr_intervals,
                    "ofr_pumping_method": ofr_pumping_method,
                    "ofr_equipment_depth_m": ofr_equipment_depth_m,
                    "ofr_duration_hours": ofr_duration_hours,
                })
            else:
                saved_operation.pop("ofr_work_type", None)
                saved_operation.pop("ofr_intervals", None)
                saved_operation.pop("ofr_pumping_method", None)
                saved_operation.pop("ofr_equipment_depth_m", None)
                saved_operation.pop("ofr_duration_hours", None)

            # Не оставляем расчётные результаты от предыдущего типа операции.
            saved_operation.pop("coring_result", None)
            saved_operation.pop("coring_time_hours", None)

            if operation_type == "drilling":
                saved_operation["mechanical_speed_m_h"] = mechanical_speed_m_h
                saved_operation["manual_duration_enabled"] = manual_duration_enabled
                saved_operation["manual_duration_hours"] = (
                    float(mechanical_time_hours) if manual_duration_enabled else None
                )

            if operation_type != "ofr":
                saved_operation["mechanical_time_hours"] = float(mechanical_time_hours)

            if operation_type == "coring":
                saved_operation.update({
                    "continue_after_interval": continue_after,
                    "auxiliary_time_per_run_hours": auxiliary_time,
                })
                if coring_method == "conventional":
                    saved_operation["lifting_speed_m_h"] = lifting_speed
                    saved_operation["lowering_speed_m_h"] = lowering_speed
                else:
                    saved_operation["retrieval_time_per_run_hours"] = retrieval_time
                    saved_operation["installation_time_per_run_hours"] = installation_time

            operations[index] = saved_operation
            st.session_state[state_key] = operations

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
                    float(before_diameter) if before_diameter > 0 else None
                ),
                borehole_diameter_after_mm=(
                    float(after_diameter) if after_diameter > 0 else None
                ),
                coring_method=coring_method,
                core_receiver_length_m=(
                    float(receiver_length) if receiver_length > 0 else None
                ),
                planned_run_length_m=(
                    float(run_length) if run_length > 0 else None
                ),
                mechanical_time_hours=(
                    float(mechanical_time_hours) if operation_type != "ofr" else None
                ),
                ofr_work_type=(
                    ofr_work_type if operation_type == "ofr" else None
                ),
                ofr_intervals=(
                    ofr_intervals if operation_type == "ofr" else []
                ),
                ofr_pumping_method=(
                    ofr_pumping_method if operation_type == "ofr" else None
                ),
                ofr_equipment_depth_m=(
                    ofr_equipment_depth_m if operation_type == "ofr" else None
                ),
                ofr_duration_hours=(
                    ofr_duration_hours if operation_type == "ofr" else None
                ),
                gis_methods=(
                    list(selected_gis_methods) if operation_type == "gis" else []
                ),
            )

            try:
                validate_project_operation(operation)

                if operation_type == "ofr":
                    saved_operation["ofr_duration_hours"] = ofr_duration_hours
                    st.caption(
                        f"Продолжительность ОФР: {ofr_duration_hours:.2f} ч. "
                        f"({duration_days:g} суток). Время учитывается один раз на всю операцию."
                    )

                elif operation_type == "drilling":
                    calculated_mechanical_time = calculate_drilling_time(
                        to_m - from_m,
                        mechanical_speed_m_h
                    )
                    mechanical_time = (
                        float(mechanical_time_hours)
                        if manual_duration_enabled
                        else calculated_mechanical_time
                    )
                    saved_operation["mechanical_time_hours"] = mechanical_time
                    st.caption(
                        f"Черновик обновлён автоматически. "
                        f"Учитываемое механическое время: {mechanical_time:.2f} ч."
                    )

                elif operation_type == "coring":
                    interval_length = to_m - from_m
                    run_count = calculate_core_runs(interval_length, run_length)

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
                    else:
                        coring_result = calculate_wireline_coring(
                            interval_length_m=interval_length,
                            planned_run_length_m=run_length,
                            retrieval_time_per_run_hours=retrieval_time,
                            installation_time_per_run_hours=installation_time,
                            auxiliary_time_per_run_hours=auxiliary_time,
                            continue_after_interval=continue_after,
                        )

                    saved_operation["mechanical_time_hours"] = float(mechanical_time_hours)
                    saved_operation["coring_result"] = coring_result
                    saved_operation["coring_time_hours"] = (
                        coring_result["total_time_hours"]
                    )
                    st.caption(
                        f"Черновик обновлён автоматически. Рейсов: {run_count}. "
                        f"Время СПО и вспомогательных работ: "
                        f"{coring_result['total_time_hours']:.2f} ч. "
                        f"Механическое время проходки: {mechanical_time_hours:.2f} ч."
                    )

                else:
                    if operation_type != "ofr":
                        saved_operation["mechanical_time_hours"] = float(mechanical_time_hours)
                    st.caption("Изменения операции сохраняются автоматически.")

                operations[index] = saved_operation
                st.session_state[state_key] = operations

            except (ValueError, TypeError) as error:
                # Неполная операция остаётся в черновике; расчёт выполнится,
                # когда обязательные поля будут заполнены.
                st.caption(f"Черновик сохранён. Для расчёта: {error}")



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
                if _confirm_operation_delete(
                    key=f"op_delete_{op_id}",
                    label=f"технологическую операцию «{item.get('name', 'Без названия')}»",
                    button_label="🗑 Удалить",
                ):
                    operations.pop(index)
                    for n, op in enumerate(operations, 1):
                        op["sequence"] = n
                    st.rerun()

    if st.button(
        "➕ Добавить технологическую операцию",
        key="gtn_add_operation",
        use_container_width=True,
    ):
        number = st.session_state.get("gtn_next_operation_id", 1)
        st.session_state["gtn_next_operation_id"] = number + 1
        operations.append({
            "id": f"op-{number:04d}",
            "sequence": len(operations) + 1,
            "operation_type": "drilling",
            "name": f"Бурение №{len(operations) + 1}",
            "color": "#DCE6F1",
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

    if operations:
        st.divider()
        st.subheader("Непрерывный технологический график")
        st.session_state.setdefault("gtn_schedule_lifting_speed", 300.0)
        st.session_state.setdefault("gtn_schedule_lowering_speed", 300.0)
        st.session_state.setdefault("gtn_schedule_additional_time", 0.0)
        st.caption(
            "Расчёт ведётся непрерывно: 24 часа в сутках, без выходных и сменных пауз. "
            "СПО рассчитываются отдельно от механического времени."
        )

        speed_col1, speed_col2, extra_col = st.columns(3)
        with speed_col1:
            schedule_lifting_speed = st.number_input(
                "Общая скорость подъёма, м/ч",
                min_value=0.1,
                step=10.0,
                key="gtn_schedule_lifting_speed",
            )
        with speed_col2:
            schedule_lowering_speed = st.number_input(
                "Общая скорость спуска, м/ч",
                min_value=0.1,
                step=10.0,
                key="gtn_schedule_lowering_speed",
            )
        with extra_col:
            schedule_additional_time = st.number_input(
                "Дополнительное время, ч",
                min_value=0.0,
                step=0.5,
                key="gtn_schedule_additional_time",
            )

        if st.button("Рассчитать непрерывный график", key="gtn_calculate_schedule"):
            try:
                project_operations = []
                lifting_by_operation = {}
                lowering_by_operation = {}
                retrieval_by_operation = {}
                installation_by_operation = {}
                auxiliary_by_operation = {}

                for item in operations:
                    operation_type = item["operation_type"]
                    project_operation = ProjectOperation(
                        id=item["id"],
                        sequence=int(item["sequence"]),
                        operation_type=operation_type,
                        from_m=float(item["from_m"]),
                        to_m=float(item["to_m"]),
                        tool_type=item.get("tool_type") or None,
                        tool_diameter_mm=(
                            float(item["tool_diameter_mm"])
                            if item.get("tool_diameter_mm") else None
                        ),
                        borehole_diameter_before_mm=(
                            float(item["borehole_diameter_before_mm"])
                            if item.get("borehole_diameter_before_mm") else None
                        ),
                        borehole_diameter_after_mm=(
                            float(item["borehole_diameter_after_mm"])
                            if item.get("borehole_diameter_after_mm") else None
                        ),
                        coring_method=item.get("coring_method") if operation_type == "coring" else None,
                        core_receiver_length_m=(
                            float(item["core_receiver_length_m"])
                            if operation_type == "coring" and item.get("core_receiver_length_m") else None
                        ),
                        planned_run_length_m=(
                            float(item["planned_run_length_m"])
                            if operation_type == "coring" and item.get("planned_run_length_m") else None
                        ),
                        mechanical_time_hours=(
                            float(item["mechanical_time_hours"])
                            if operation_type != "ofr" and item.get("mechanical_time_hours") is not None
                            else None
                        ),
                        ofr_work_type=item.get("ofr_work_type") if operation_type == "ofr" else None,
                        ofr_intervals=item.get("ofr_intervals", []) if operation_type == "ofr" else [],
                        ofr_pumping_method=item.get("ofr_pumping_method") if operation_type == "ofr" else None,
                        ofr_equipment_depth_m=item.get("ofr_equipment_depth_m") if operation_type == "ofr" else None,
                        ofr_duration_hours=(
                            float(item["ofr_duration_hours"])
                            if operation_type == "ofr" and item.get("ofr_duration_hours") is not None
                            else None
                        ),
                        gis_methods=(
                            list(item.get("gis_methods", [])) if operation_type == "gis" else []
                        ),
                    )
                    project_operations.append(project_operation)

                    if operation_type == "coring":
                        if item.get("coring_method") == "conventional":
                            lifting_by_operation[item["id"]] = float(
                                item.get("lifting_speed_m_h") or schedule_lifting_speed
                            )
                            lowering_by_operation[item["id"]] = float(
                                item.get("lowering_speed_m_h") or schedule_lowering_speed
                            )
                        else:
                            retrieval_by_operation[item["id"]] = float(
                                item.get("retrieval_time_per_run_hours") or 0.0
                            )
                            installation_by_operation[item["id"]] = float(
                                item.get("installation_time_per_run_hours") or 0.0
                            )
                        auxiliary_by_operation[item["id"]] = float(
                            item.get("auxiliary_time_per_run_hours") or 0.0
                        )

                result = calculate_project_schedule(
                    project_operations,
                    lifting_speed_m_h=schedule_lifting_speed,
                    lowering_speed_m_h=schedule_lowering_speed,
                    additional_time_hours=schedule_additional_time,
                    lifting_speed_by_operation=lifting_by_operation,
                    lowering_speed_by_operation=lowering_by_operation,
                    core_retrieval_time_by_operation=retrieval_by_operation,
                    core_installation_time_by_operation=installation_by_operation,
                    auxiliary_time_by_operation=auxiliary_by_operation,
                )

                st.session_state["gtn_schedule_result"] = result
                st.success("Непрерывный график рассчитан.")
            except (ValueError, TypeError, KeyError) as error:
                st.error(f"Не удалось рассчитать график: {error}")

        result = st.session_state.get("gtn_schedule_result")
        if result:
            metric1, metric2, metric3 = st.columns(3)
            metric1.metric(
                "Общее время",
                f'{result["total_time_hours"]:.2f} ч'
            )
            metric2.metric(
                "Непрерывные сутки",
                f'{result["total_time_days"]:.2f}'
            )
            metric3.metric(
                "Механическое время",
                f'{result["mechanical_time_hours"]:.2f} ч'
            )

            st.caption(
                f'ОФР: {result["ofr_time_hours"]:.2f} ч · '
                f'Физические события и вспомогательные работы: '
                f'{result["balance"]["event_time_hours"]:.2f} ч · '
                f'Дополнительное время: '
                f'{max(0.0, result["balance"]["additional_time_hours"] - result["ofr_time_hours"]):.2f} ч'
            )
            st.markdown("**Хронологическая шкала, часы от начала строительства**")
            event_labels = {
                "run_in": "Спуск инструмента",
                "trip_out": "Подъём инструмента",
                "drilling": "Бурение",
                "expansion": "Расширение",
                "reaming": "Разбуривание",
                "coring": "Колонковая проходка",
                "core_retrieval": "Извлечение керноприёмника",
                "core_installation": "Установка керноприёмника",
                "casing": "Спуск обсадной колонны",
                "filter": "Установка фильтра",
                "perforation": "Перфорация колонны",
                "gis": "Геофизические исследования",
                "custom": "Сопутствующие работы",
                "tool_change": "Смена инструмента",
                "ofr": "Опытно-фильтрационные работы",
                "additional": "Дополнительное время",
            }
            operation_details = {
                item["id"]: {
                    "name": item.get("name") or OPERATION_LABELS.get(item["operation_type"], item["operation_type"]),
                    "color": item.get("color") or "#DCE6F1",
                    "operation_type": item["operation_type"],
                }
                for item in operations
            }
            display_timeline = []
            for row in result["timeline"]:
                operation_id = row["Операция"]
                details = operation_details.get(operation_id, {
                    "name": operation_id,
                    "color": "#E5E7EB",
                })
                event_label = event_labels.get(
                    row["Работа / событие"],
                    row["Работа / событие"],
                )
                if details.get("operation_type") == "perforation":
                    event_label = {
                        "run_in": "Спуск перфоратора",
                        "perforation": "Перфорация колонны",
                        "trip_out": "Подъём перфоратора",
                    }.get(row["Работа / событие"], event_label)

                display_timeline.append({
                    **row,
                    "Операция": details["name"],
                    "Работа / событие": event_label,
                    "_color": details["color"],
                })

            timeline_df = pd.DataFrame(display_timeline)
            row_colors = timeline_df["_color"].tolist()
            timeline_df = timeline_df.drop(columns=["_color"])
            numeric_columns = timeline_df.select_dtypes(include="number").columns
            timeline_df[numeric_columns] = timeline_df[numeric_columns].round(2)
            styled_timeline = timeline_df.style.apply(
                lambda row: [
                    f"background-color: {row_colors[row.name]};"
                    for _ in row
                ],
                axis=1,
            )
            st.dataframe(
                styled_timeline,
                use_container_width=True,
                hide_index=True,
            )

