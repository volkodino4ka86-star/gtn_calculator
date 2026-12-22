"""Configurable GTN document builder UI and template helpers."""

from __future__ import annotations

import json
from copy import deepcopy

import streamlit as st


PAGE_FORMATS = {
    "A4": ("А4", 210, 297),
    "A3": ("А3", 297, 420),
    "A2": ("А2", 420, 594),
    "A1": ("А1", 594, 841),
}

PAGE_ORIENTATIONS = {
    "portrait": "Книжная",
    "landscape": "Альбомная",
}

PARTS = {
    "main": "Основной ГТН",
    "technology": "Технологическая карта",
    "calculations": "Расчётные ведомости",
    "notes": "Пояснения",
}

FIELD_CATALOG = {
    "well_name": ("Название скважины", "Исходные данные"),
    "well_depth": ("Проектная глубина, м", "Исходные данные"),
    "drilling_method": ("Способ бурения", "Исходные данные"),
    "rig_type": ("Тип бурового станка", "Исходные данные"),
    "well_address": ("Местоположение", "Исходные данные"),
    "wellhead_x": ("Координата X", "Исходные данные"),
    "wellhead_y": ("Координата Y", "Исходные данные"),
    "coordinate_system": ("Система координат", "Исходные данные"),
    "latitude": ("Широта WGS 84", "Исходные данные"),
    "longitude": ("Долгота WGS 84", "Исходные данные"),
    "wellhead_elevation": ("Абсолютная отметка устья, м", "Исходные данные"),
    "geology_intervals": ("Геологические интервалы", "Геология"),
    "casing_summary": ("Обсадные колонны", "Конструкция"),
    "filter_summary": ("Фильтровые интервалы", "Конструкция"),
    "operations": ("Последовательность операций", "Технологические операции"),
    "schedule": ("Продолжительность работ", "Технологические операции"),
    "cementing": ("Цементирование", "Расчёты"),
    "casing_mass": ("Масса обсадных колонн", "Расчёты"),
}

DEFAULT_BLOCKS = [
    {
        "id": "gtn_general",
        "title": "Общие сведения о скважине",
        "kind": "table",
        "part": "main",
        "fields": ["well_name", "well_depth", "drilling_method", "rig_type", "well_address"],
    },
    {
        "id": "gtn_geology",
        "title": "Геологическая характеристика",
        "kind": "table",
        "part": "main",
        "fields": ["geology_intervals"],
    },
    {
        "id": "gtn_construction",
        "title": "Проектная конструкция скважины",
        "kind": "table",
        "part": "main",
        "fields": ["casing_summary", "filter_summary"],
    },
    {
        "id": "gtn_operations",
        "title": "Технологическая последовательность работ",
        "kind": "table",
        "part": "technology",
        "fields": ["operations", "schedule"],
    },
    {
        "id": "gtn_calculations",
        "title": "Расчётные ведомости",
        "kind": "table",
        "part": "calculations",
        "fields": ["casing_mass", "cementing"],
    },
    {
        "id": "gtn_notes",
        "title": "Пояснения и особые требования",
        "kind": "text",
        "part": "notes",
        "fields": [],
        "text": "",
    },
]


def _initial_state():
    st.session_state.setdefault("gtn_builder_blocks", deepcopy(DEFAULT_BLOCKS))
    st.session_state.setdefault("gtn_builder_selected_part", "main")
    st.session_state.setdefault("gtn_builder_selected_block", "gtn_general")
    st.session_state.setdefault("gtn_builder_mode", "Готовые блоки + свободная сборка")
    st.session_state.setdefault("gtn_builder_page_format", "A4")
    st.session_state.setdefault("gtn_builder_page_orientation", "portrait")


def _field_label(field_id: str) -> str:
    return FIELD_CATALOG.get(field_id, (field_id, "Пользовательское поле"))[0]


def _resolve_field(field_id: str):
    """Return only values already present in the active project session."""
    state = st.session_state
    if field_id == "well_name":
        return state.get("well_name") or state.get("project_name") or "—"
    if field_id == "well_depth":
        value = state.get("total_depth")
        return f"{value:g} м" if isinstance(value, (int, float)) else "—"
    if field_id in {"drilling_method", "rig_type", "well_address", "wellhead_x", "wellhead_y", "coordinate_system"}:
        return state.get(field_id) or "—"
    if field_id == "latitude":
        value = state.get("geographic_latitude_decimal")
        return value if value not in (None, "") else "—"
    if field_id == "longitude":
        value = state.get("geographic_longitude_decimal")
        return value if value not in (None, "") else "—"
    if field_id == "wellhead_elevation":
        value = state.get("wellhead_elevation")
        enabled = state.get("use_absolute_marks", False)
        return f"{value} м" if enabled and value is not None else "—"
    if field_id == "operations":
        operations = state.get("gtn_user_operations", [])
        return [
            {
                "№": index,
                "Операция": item.get("name") or item.get("operation_type", "Работа"),
                "Интервал, м": f'{item.get("from_m", "—")}–{item.get("to_m", "—")}',
            }
            for index, item in enumerate(operations, 1)
        ] or []
    if field_id == "schedule":
        result = state.get("gtn_schedule_result")
        if isinstance(result, dict):
            return result
        return "Расчёт продолжительности ещё не сформирован."
    if field_id == "geology_intervals":
        layers = state.get("geology_layers") or state.get("gtn_geology_layers")
        if isinstance(layers, list):
            return [
                {
                    "Интервал, м": f'{layer.get("from_m", "—")}–{layer.get("to_m", "—")}',
                    "Описание": layer.get("description") or layer.get("lithology", "—"),
                }
                for layer in layers
            ]
        return "Геологические слои будут подключены к источнику данных."
    if field_id in {"casing_summary", "filter_summary", "cementing", "casing_mass"}:
        return "Источник данных будет подключён к соответствующему расчётному блоку."
    return "—"


def _move(items, index, direction):
    target = index + direction
    if 0 <= target < len(items):
        items[index], items[target] = items[target], items[index]


def _new_id():
    return f"custom_{len(st.session_state['gtn_builder_blocks']) + 1}_{st.session_state.get('gtn_builder_counter', 0)}"


def _render_preview(block):
    st.markdown(f"**{block['title']}**")
    if block["kind"] == "text":
        st.write(block.get("text") or "Текстовый блок пока не заполнен.")
        return
    if block["kind"] == "graphic":
        st.info("Графический источник будет выведен здесь после подключения выбранной схемы.")
        return
    row = {}
    labels = block.get("field_labels", {})
    custom_values = block.get("custom_values", {})
    for field_id in block.get("fields", []):
        value = custom_values.get(field_id, _resolve_field(field_id))
        if block.get("hide_empty", True) and (value is None or value == "" or value == "—" or value == []):
            continue
        field_label = labels.get(field_id) or _field_label(field_id)
        if isinstance(value, list):
            if value and isinstance(value[0], dict):
                st.markdown(f"_{field_label}_")
                st.dataframe(value, use_container_width=True, hide_index=True)
            elif value:
                row[field_label] = ", ".join(str(item) for item in value)
        elif isinstance(value, dict):
            st.markdown(f"_{field_label}_")
            st.json(value)
        else:
            row[field_label] = value
    if row:
        st.dataframe([row], use_container_width=True, hide_index=True)


def render_gtn_builder():
    _initial_state()
    st.header("Конструктор ГТН")
    st.caption(
        "Соберите собственную структуру документа из готовых инженерных блоков "
        "и пользовательских разделов. Настройки не изменяют исходные данные скважины."
    )

    left, right = st.columns([1.05, 1.65], gap="large")
    with left:
        st.subheader("Состав документа")
        builder_mode = st.radio(
            "Режим сборки",
            ["Готовые блоки + свободная сборка", "Только свободная сборка"],
            index=0 if st.session_state["gtn_builder_mode"] == "Готовые блоки + свободная сборка" else 1,
            key="gtn_builder_mode",
            help="В обоих режимах можно добавлять собственные разделы. Первый режим дополнительно предлагает готовые блоки.",
        )
        part_options = list(PARTS)
        part_labels = [PARTS[key] for key in part_options]
        current_part = st.session_state["gtn_builder_selected_part"]
        selected_index = part_options.index(current_part) if current_part in part_options else 0
        selected_label = st.selectbox("Часть документа", part_labels, index=selected_index)
        part_id = part_options[part_labels.index(selected_label)]
        st.session_state["gtn_builder_selected_part"] = part_id

        blocks = st.session_state["gtn_builder_blocks"]
        visible_blocks = [(i, b) for i, b in enumerate(blocks) if b["part"] == part_id]
        if not visible_blocks:
            st.caption("В этой части пока нет разделов.")
        for local_index, (global_index, block) in enumerate(visible_blocks):
            c1, c2, c3 = st.columns([6, 1, 1])
            with c1:
                if st.button(block["title"], key=f"gtn_select_{block['id']}", use_container_width=True, type="primary" if st.session_state["gtn_builder_selected_block"] == block["id"] else "secondary"):
                    st.session_state["gtn_builder_selected_block"] = block["id"]
                    st.rerun()
            with c2:
                if st.button("↑", key=f"gtn_up_{block['id']}", disabled=local_index == 0):
                    target_index = visible_blocks[local_index - 1][0]
                    blocks[global_index], blocks[target_index] = blocks[target_index], blocks[global_index]
                    st.rerun()
            with c3:
                if st.button("↓", key=f"gtn_down_{block['id']}", disabled=local_index == len(visible_blocks) - 1):
                    target_index = visible_blocks[local_index + 1][0]
                    blocks[global_index], blocks[target_index] = blocks[target_index], blocks[global_index]
                    st.rerun()

        st.divider()
        if builder_mode == "Готовые блоки + свободная сборка":
            ready_options = {
                "Общие сведения": ("table", ["well_name", "well_depth", "drilling_method", "rig_type", "well_address"], "main"),
                "Геологическая характеристика": ("table", ["geology_intervals"], "main"),
                "Конструкция скважины": ("table", ["casing_summary", "filter_summary"], "main"),
                "Технологическая карта": ("table", ["operations", "schedule"], "technology"),
                "Расчётные ведомости": ("table", ["casing_mass", "cementing"], "calculations"),
                "Графическая схема": ("graphic", [], part_id),
                "Пояснения": ("text", [], "notes"),
            }
            ready_name = st.selectbox("Добавить готовый блок", list(ready_options))
            if st.button("＋ Добавить готовый блок", use_container_width=True):
                kind, fields, target_part = ready_options[ready_name]
                counter = st.session_state.get("gtn_builder_counter", 0) + 1
                st.session_state["gtn_builder_counter"] = counter
                block_id = f"preset_{counter}"
                blocks.append({"id": block_id, "title": ready_name, "kind": kind, "part": target_part, "fields": list(fields), "text": ""})
                st.session_state["gtn_builder_selected_block"] = block_id
                st.rerun()

        custom_title = st.text_input("Название собственного раздела", key="gtn_builder_new_title")
        custom_part_label = st.selectbox("Разместить в части", list(PARTS.values()), key="gtn_builder_new_part")
        custom_kind = st.selectbox("Тип блока", ["Таблица", "Текст", "Графическая схема"], key="gtn_builder_new_kind")
        if st.button("＋ Создать собственный раздел", use_container_width=True):
            if not custom_title.strip():
                st.warning("Укажите название раздела.")
            else:
                counter = st.session_state.get("gtn_builder_counter", 0) + 1
                st.session_state["gtn_builder_counter"] = counter
                kind = {"Таблица": "table", "Текст": "text", "Графическая схема": "graphic"}[custom_kind]
                block_id = f"custom_{counter}"
                blocks.append({"id": block_id, "title": custom_title.strip(), "kind": kind, "part": list(PARTS)[list(PARTS.values()).index(custom_part_label)], "fields": [], "text": ""})
                st.session_state["gtn_builder_selected_block"] = block_id
                st.rerun()

    with right:
        st.subheader("Настройка раздела")
        blocks = st.session_state["gtn_builder_blocks"]
        selected_id = st.session_state.get("gtn_builder_selected_block")
        block = next((item for item in blocks if item["id"] == selected_id), None)
        if block is None and blocks:
            block = blocks[0]
            st.session_state["gtn_builder_selected_block"] = block["id"]
        if block is None:
            st.info("Добавьте готовый или собственный раздел, чтобы начать настройку.")
        else:
            block["title"] = st.text_input("Заголовок раздела", value=block["title"], key=f"gtn_title_{block['id']}")
            part_labels = list(PARTS.values())
            block["part"] = list(PARTS)[part_labels.index(st.selectbox("Часть документа", part_labels, index=list(PARTS).index(block["part"]), key=f"gtn_part_{block['id']}"))]
            kind_labels = {"table": "Таблица", "text": "Текст", "graphic": "Графическая схема"}
            chosen_kind = st.selectbox("Тип содержимого", list(kind_labels.values()), index=list(kind_labels).index(block["kind"]), key=f"gtn_kind_{block['id']}")
            block["kind"] = {v: k for k, v in kind_labels.items()}[chosen_kind]

            if block["kind"] == "table":
                st.markdown("**Столбцы и источники данных**")
                current_fields = block.setdefault("fields", [])
                labels = block.setdefault("field_labels", {})
                for idx, field_id in enumerate(list(current_fields)):
                    col_a, col_b, col_c, col_d = st.columns([6, 1, 1, 1])
                    with col_a:
                        default_label = labels.get(field_id) or _field_label(field_id)
                        labels[field_id] = st.text_input(
                            f"Название столбца: {default_label}",
                            value=default_label,
                            key=f"gtn_field_label_{block['id']}_{field_id}",
                        )
                        if field_id.startswith("manual_"):
                            block.setdefault("custom_values", {})[field_id] = st.text_input(
                                "Содержимое собственного столбца",
                                value=block.get("custom_values", {}).get(field_id, ""),
                                key=f"gtn_custom_value_{block['id']}_{field_id}",
                            )
                    with col_b:
                        if st.button("↑", key=f"gtn_field_up_{block['id']}_{idx}", disabled=idx == 0):
                            _move(current_fields, idx, -1)
                            st.rerun()
                    with col_c:
                        if st.button("↓", key=f"gtn_field_down_{block['id']}_{idx}", disabled=idx == len(current_fields) - 1):
                            _move(current_fields, idx, 1)
                            st.rerun()
                    with col_d:
                        if st.button("×", key=f"gtn_field_del_{block['id']}_{idx}"):
                            current_fields.pop(idx)
                            labels.pop(field_id, None)
                            st.rerun()
                block["hide_empty"] = st.checkbox(
                    "Не выводить пустые поля и столбцы",
                    value=block.get("hide_empty", True),
                    key=f"gtn_hide_empty_{block['id']}",
                )
                available = [key for key in FIELD_CATALOG if key not in current_fields]
                if available:
                    chosen_field = st.selectbox("Добавить столбец из данных конструктора", available, format_func=lambda key: f"{_field_label(key)} · {FIELD_CATALOG[key][1]}", key=f"gtn_add_field_{block['id']}")
                    if st.button("＋ Добавить источник данных", key=f"gtn_add_field_button_{block['id']}"):
                        current_fields.append(chosen_field)
                        st.rerun()
                custom_title = st.text_input("Название собственного столбца", key=f"gtn_custom_col_title_{block['id']}")
                custom_value = st.text_input("Постоянное значение / текст столбца", key=f"gtn_custom_col_value_{block['id']}")
                if st.button("＋ Добавить собственный столбец", key=f"gtn_custom_col_add_{block['id']}"):
                    if not custom_title.strip():
                        st.warning("Укажите название собственного столбца.")
                    else:
                        custom_id = f"manual_{len(current_fields) + 1}_{len(block.get('custom_values', {})) + 1}"
                        current_fields.append(custom_id)
                        block.setdefault("field_labels", {})[custom_id] = custom_title.strip()
                        block.setdefault("custom_values", {})[custom_id] = custom_value
                        st.rerun()
                st.caption("Каждое выбранное поле формирует отдельный столбец. Порядок задаётся списком выше; заголовки можно переименовывать, а пустые поля исключать из вывода.")
            elif block["kind"] == "text":
                block["text"] = st.text_area("Текст и пояснения", value=block.get("text", ""), height=140, key=f"gtn_text_{block['id']}")
            else:
                block["graphic_source"] = st.selectbox("Графический источник", ["Геологический разрез", "Конструкция скважины", "Геометрический профиль", "Схема технологической последовательности"], key=f"gtn_graphic_{block['id']}")

            if st.button("Удалить раздел", key=f"gtn_remove_{block['id']}", type="secondary"):
                blocks.remove(block)
                st.session_state["gtn_builder_selected_block"] = blocks[0]["id"] if blocks else ""
                st.rerun()

    
    st.divider()
    st.subheader("Параметры печатного документа")
    format_col, orientation_col, size_col = st.columns([1, 1, 2])
    with format_col:
        selected_format = st.selectbox(
            "Формат листа",
            list(PAGE_FORMATS),
            format_func=lambda key: PAGE_FORMATS[key][0],
            key="gtn_builder_page_format",
            help="Формат применяется ко всему документу. Для разных частей документа индивидуальные форматы можно будет задать отдельно.",
        )
    with orientation_col:
        selected_orientation = st.selectbox(
            "Ориентация",
            list(PAGE_ORIENTATIONS),
            format_func=lambda key: PAGE_ORIENTATIONS[key],
            key="gtn_builder_page_orientation",
        )
    format_label, page_width, page_height = PAGE_FORMATS[selected_format]
    if selected_orientation == "landscape":
        page_width, page_height = page_height, page_width
    with size_col:
        st.caption(f"Размер печатного листа: {page_width} × {page_height} мм")

    st.subheader("Предпросмотр печатного документа")
    st.caption(
        "Выбранный формат и ориентация будут использоваться при формировании страниц для печати. "
        "Следующий этап — точная раскладка содержимого по листам с реальными полями и разрывами страниц."
    )
    with st.container(border=True):
        st.markdown(
            f"<div style='text-align:center; font-size:12px; color:#64748b;'>"
            f"ПРОЕКТНАЯ ДОКУМЕНТАЦИЯ · {format_label} · {PAGE_ORIENTATIONS[selected_orientation].upper()}</div>",
            unsafe_allow_html=True,
        )
        for part_id, part_title in PARTS.items():
            part_blocks = [item for item in st.session_state["gtn_builder_blocks"] if item["part"] == part_id]
            if not part_blocks:
                continue
            st.markdown(f"## {part_title}")
            for item in part_blocks:
                with st.container(border=True):
                    _render_preview(item)

    template = {
        "schema_version": 1,
        "parts": PARTS,
        "page_format": st.session_state["gtn_builder_page_format"],
        "page_orientation": st.session_state["gtn_builder_page_orientation"],
        "blocks": st.session_state["gtn_builder_blocks"],
    }
    st.divider()
    st.subheader("Шаблоны ГТН")
    export_col, import_col = st.columns(2)
    with export_col:
        st.download_button(
            "Скачать настройки шаблона",
            data=json.dumps(template, ensure_ascii=False, indent=2),
            file_name="gtn_template.json",
            mime="application/json",
            use_container_width=True,
        )
    with import_col:
        uploaded = st.file_uploader("Загрузить шаблон JSON", type=["json"], key="gtn_template_upload")
        if uploaded is not None:
            try:
                upload_bytes = uploaded.getvalue()
                import hashlib
                upload_signature = hashlib.sha256(upload_bytes).hexdigest()
                if st.session_state.get("gtn_template_upload_signature") == upload_signature:
                    loaded = None
                else:
                    loaded = json.loads(upload_bytes.decode("utf-8"))
                if loaded is None:
                    pass
                elif loaded.get("schema_version") != 1 or not isinstance(loaded.get("blocks"), list):
                    raise ValueError("Неизвестный формат шаблона.")
                if loaded is not None:
                    valid = []
                    for item in loaded["blocks"]:
                        if not isinstance(item, dict) or not item.get("id") or not item.get("title"):
                            continue
                        item.setdefault("kind", "table")
                        item.setdefault("part", "main")
                        item.setdefault("fields", [])
                        item.setdefault("text", "")
                        if item["part"] in PARTS and item["kind"] in {"table", "text", "graphic"}:
                            valid.append(item)
                    st.session_state["gtn_builder_blocks"] = valid
                    if loaded.get("page_format") in PAGE_FORMATS:
                        st.session_state["gtn_builder_page_format"] = loaded["page_format"]
                    if loaded.get("page_orientation") in PAGE_ORIENTATIONS:
                        st.session_state["gtn_builder_page_orientation"] = loaded["page_orientation"]
                    st.session_state["gtn_builder_selected_block"] = valid[0]["id"] if valid else ""
                    st.session_state["gtn_template_upload_signature"] = upload_signature
                    st.session_state["gtn_template_loaded_notice"] = f"Шаблон загружен: разделов {len(valid)}."
                    st.success(st.session_state["gtn_template_loaded_notice"])
            except Exception as error:
                st.error(f"Не удалось загрузить шаблон: {error}")
