"""Configurable GTN document builder UI and template helpers."""

from __future__ import annotations

import base64
import json
from copy import deepcopy
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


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
    "well_name": ("Название проекта / скважины", "Исходные данные"),
    "well_depth": ("Проектная глубина, м", "Исходные данные"),
    "drilling_start_date": ("Дата начала бурения", "Исходные данные"),
    "drilling_method": ("Способы бурения по интервалам", "Технологические операции"),
    "rig_type": ("Тип бурового станка", "Исходные данные"),
    "well_address": ("Местоположение", "Исходные данные"),
    "wellhead_x": ("Координата X", "Исходные данные"),
    "wellhead_y": ("Координата Y", "Исходные данные"),
    "coordinate_system": ("Система координат", "Исходные данные"),
    "latitude": ("Широта", "Исходные данные"),
    "longitude": ("Долгота", "Исходные данные"),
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
        "fields": [
            "well_name", "well_depth", "drilling_start_date", "rig_type", "well_address",
            "wellhead_x", "wellhead_y", "coordinate_system",
            "latitude", "longitude", "wellhead_elevation",
        ],
    },
    {
        "id": "gtn_drilling_methods",
        "title": "Способы бурения",
        "kind": "table",
        "part": "main",
        "fields": ["drilling_method"],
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
    # Индивидуальные параметры листа для каждого печатного блока.
    for block in st.session_state["gtn_builder_blocks"]:
        block.setdefault("page_format", st.session_state["gtn_builder_page_format"])
        block.setdefault("page_orientation", st.session_state["gtn_builder_page_orientation"])

    # Миграция сохранённых шаблонов: способ бурения — отдельный блок
    # сразу после общих сведений, а не поле внутри общей таблицы.
    blocks = st.session_state["gtn_builder_blocks"]
    general = next((item for item in blocks if item.get("id") == "gtn_general"), None)
    if general is not None:
        fields = general.setdefault("fields", [])
        if "drilling_start_date" not in fields:
            insert_at = fields.index("well_depth") + 1 if "well_depth" in fields else len(fields)
            fields.insert(insert_at, "drilling_start_date")
        fields[:] = [field for field in fields if field != "drilling_method"]

    method_block = next(
        (item for item in blocks if item.get("id") == "gtn_drilling_methods"
         or "drilling_method" in item.get("fields", [])),
        None,
    )
    if method_block is None:
        method_block = {
            "id": "gtn_drilling_methods", "title": "Способы бурения",
            "kind": "table", "part": "main", "fields": ["drilling_method"],
        }
        blocks.append(method_block)
    else:
        method_block.update({
            "id": "gtn_drilling_methods", "title": "Способы бурения",
            "kind": "table", "part": "main", "fields": ["drilling_method"],
        })

    for item in blocks:
        if item is not method_block:
            item["fields"] = [
                field for field in item.get("fields", [])
                if field != "drilling_method"
            ]

    blocks.remove(method_block)
    insert_at = blocks.index(general) + 1 if general in blocks else 0
    blocks.insert(insert_at, method_block)

    # Миграция ранее созданных шаблонов: добавить ведомость цементирования
    # в уже существующий блок расчётных ведомостей.
    calculations_block = next(
        (item for item in blocks if item.get("id") == "gtn_calculations"),
        None,
    )
    if calculations_block is not None:
        calculation_fields = calculations_block.setdefault("fields", [])
        for field_id in ("casing_mass", "cementing"):
            if field_id not in calculation_fields:
                calculation_fields.append(field_id)
    else:
        blocks.append({
            "id": "gtn_calculations",
            "title": "Расчётные ведомости",
            "kind": "table",
            "part": "calculations",
            "fields": ["casing_mass", "cementing"],
        })


def _field_label(field_id: str) -> str:
    return FIELD_CATALOG.get(field_id, (field_id, "Пользовательское поле"))[0]


def _resolve_field(field_id: str):
    """Return only values already present in the active project session."""
    state = st.session_state
    if field_id == "well_name":
        return (
            state.get("gtn_project_name")
            or state.get("geology_project_name")
            or state.get("well_name")
            or state.get("project_name")
            or "—"
        )
    if field_id == "well_depth":
        value = state.get("total_depth")
        return f"{value:g} м" if isinstance(value, (int, float)) else "—"
    if field_id == "drilling_start_date":
        value = state.get("drilling_start_date")
        return value.strftime("%d.%m.%Y") if hasattr(value, "strftime") else (str(value) if value else "—")
    if field_id == "drilling_method":
        intervals = state.get("drilling_intervals", [])
        return [
            {
                "Интервал, м": f'{item.get("from_m", "—")}–{item.get("to_m", "—")}',
                "Способ бурения": item.get("drilling_method") or "Не указан",
                "Инструмент": (
                    "Коронка" if item.get("tool_type") == "crown" else "Долото"
                ),
                "Диаметр, мм": item.get("bit_mm") if item.get("bit_mm") is not None else "—",
            }
            for item in intervals
        ] or []
    if field_id in {"rig_type", "well_address", "wellhead_x", "wellhead_y", "coordinate_system"}:
        return state.get(field_id) or "—"
    if field_id in {"latitude", "longitude"}:
        prefix = "geographic_latitude" if field_id == "latitude" else "geographic_longitude"
        decimal_value = state.get(f"{prefix}_decimal")
        dms_value = state.get(f"{prefix}_dms")
        if not dms_value:
            degrees = state.get(f"{prefix}_degrees")
            minutes = state.get(f"{prefix}_minutes")
            seconds = state.get(f"{prefix}_seconds")
            direction = state.get(f"{prefix}_direction") or (
                "N" if field_id == "latitude" else "E"
            )
            if degrees not in (None, ""):
                dms_value = (
                    f"{degrees}° {minutes or '00'}′ "
                    f"{seconds or '00.00'}″ {direction}"
                )
        decimal_value = decimal_value if decimal_value not in (None, "") else "—"
        dms_value = dms_value if dms_value not in (None, "") else "—"
        if decimal_value == "—" and dms_value == "—":
            return "—"
        return {
            "Десятичные градусы": decimal_value,
            "ГМС": dms_value,
        }
    if field_id == "wellhead_elevation":
        value = state.get("wellhead_elevation")
        return f"{value} м" if value is not None else "—"
    if field_id == "operations":
        operations = state.get("gtn_user_operations", [])
        return [
            {
                "№": index,
                "Операция": item.get("name") or item.get("operation_type", "Работа"),
                "Интервал, м": (
                    "—" if item.get("operation_type") == "custom"
                    else f'{item.get("from_m", "—")}–{item.get("to_m", "—")}'
                ),
                "Продолжительность, ч": item.get(
                    "ofr_duration_hours",
                    item.get("mechanical_time_hours", item.get("duration_hours", item.get("duration", "—")))
                ),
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
            # Use the same Russian rock names as the geology reference catalog.
            lithology_names = {}
            reference_path = (
                Path(__file__).resolve().parents[2]
                / "data" / "geology" / "lithology.json"
            )
            try:
                with reference_path.open("r", encoding="utf-8") as reference_file:
                    reference_data = json.load(reference_file)
                for group in reference_data.get("groups", []):
                    for rock in group.get("rocks", []):
                        lithology_names[rock.get("id")] = rock.get("name", rock.get("id"))
            except (OSError, ValueError, TypeError):
                # Keep the document usable if the optional reference file is unavailable.
                lithology_names = {}

            hydro_labels = {
                "aquifer": "Водоносный",
                "weak_aquifer": "Слабоводоносный",
                "sporadic": "Спорадический",
                "aquitard": "Водоупорный",
                "relative_aquitard": "Относительный водоупор",
                "unknown": "Не определено",
            }
            rows = []
            for index, layer in enumerate(layers, 1):
                if not isinstance(layer, dict):
                    continue
                rock_ids = layer.get("lithology_ids") or []
                rock_names = [
                    lithology_names.get(rock_id, str(rock_id))
                    for rock_id in rock_ids
                ]
                description_parts = []
                if rock_names:
                    description_parts.append(", ".join(rock_names))
                if layer.get("notes"):
                    description_parts.append(str(layer["notes"]))
                description = "; ".join(description_parts) or "Описание не заполнено"

                hydro_role = layer.get("hydrogeological_role")
                hydro_flag = hydro_labels.get(hydro_role)
                if not hydro_flag:
                    hydro_flag = "Водоносный" if layer.get("water_bearing") else "Не определено"

                stratigraphic_index = (
                    layer.get("stratigraphic_index")
                    or layer.get("stratigraphy_id")
                    or "—"
                )
                rows.append({
                    "№": index,
                    "Индекс горизонта": stratigraphic_index,
                    "Интервал, м": f'{layer.get("from_m", "—")}–{layer.get("to_m", "—")}',
                    "Водоносность": hydro_flag,
                    "Мощность, м": (
                        round(float(layer["to_m"]) - float(layer["from_m"]), 2)
                        if layer.get("from_m") is not None and layer.get("to_m") is not None
                        else "—"
                    ),
                    "Литологическое описание": description,
                    "Буримость": (layer.get("drillability") or {}).get("display", "—"),
                })
            return rows
        return []
    if field_id == "casing_summary":
        casings = state.get("casing_rows", [])
        mass_results = [
            item for item in (state.get("gtn_mass_results", []) or [])
            if isinstance(item, dict)
        ]
        mass_by_casing = {
            (
                str(item.get("Колонна", "")),
                str(item.get("Интервал, м", "")),
            ): item
            for item in mass_results
        }
        rows = []
        for index, item in enumerate(casings, 1):
            interval = (
                f'{float(item.get("from_m")):.1f}–{float(item.get("to_m")):.1f}'
                if item.get("from_m") is not None and item.get("to_m") is not None
                else "—"
            )
            mass_item = mass_by_casing.get((str(item.get("type", "")), interval))
            mass_value = (
                round(float(mass_item["Общая масса, кг"]), 1)
                if mass_item and mass_item.get("Расчёт завершён") == "Да"
                and mass_item.get("Общая масса, кг") is not None
                else "Не рассчитана"
            )
            rows.append({
                "№": index,
                "Тип колонны": item.get("type", "—"),
                "Интервал, м": interval,
                "Наружный диаметр, мм": item.get("od_mm", "—"),
                "Толщина стенки, мм": item.get("wall_mm", "—"),
                "Материал / марка": item.get("material_designation") or item.get("steel_grade") or "—",
                "Группа прочности": item.get("strength_group") or item.get("strength_type") or "—",
                "Масса колонны, кг": mass_value,
                "Цементирование": (
                    f'до {item.get("cement_to")} м'
                    if item.get("cement_enabled", True) and item.get("cement_to") is not None
                    else ("Предусмотрено" if item.get("cement_enabled", True) else "Не предусмотрено")
                ),
            })
        complete_mass = [
            item for item in mass_results
            if item.get("Расчёт завершён") == "Да"
            and item.get("Общая масса, кг") is not None
        ]
        if complete_mass:
            total_mass = sum(float(item["Общая масса, кг"]) for item in complete_mass)
            total_label = (
                round(total_mass, 1)
                if len(complete_mass) == len(mass_results)
                else f'{round(total_mass, 1)} (неполный расчёт)'
            )
            rows.append({
                "№": "",
                "Тип колонны": "ИТОГО ПО СКВАЖИНЕ",
                "Интервал, м": "—",
                "Наружный диаметр, мм": "—",
                "Толщина стенки, мм": "—",
                "Материал / марка": "—",
                "Группа прочности": "—",
                "Масса колонны, кг": total_label,
                "Цементирование": "—",
                "__bold__": True,
            })
        return rows
    if field_id == "filter_summary":
        filters = state.get("well_filters", [])
        return [
            {
                "№": index,
                "Участок": "Отстойник" if item.get("section_type") == "sump" else "Фильтр",
                "Интервал, м": f'{item.get("from_m", "—")}–{item.get("to_m", "—")}',
                "Тип": ", ".join({
                    "perforated": "Дырчатый",
                    "screen": "Сетчатый",
                    "slotted": "Щелевой",
                    "open_hole": "Открытый ствол",
                }.get(str(value), str(value)) for value in (item.get("filter_types") or [])) or "—",
                "Способ перфорации": {
                    "cumulative": "Кумулятивная перфорация в скважине",
                    "mechanical": "Механическая перфорация",
                    "factory": "Заводская перфорация",
                    "none": "Не применяется",
                    "other": "Другой способ",
                }.get(item.get("perforation_method"), item.get("perforation_method") or "—"),
                "Тип сетки": item.get("mesh_type") or "—",
                "Размер ячейки, мм": item.get("mesh_cell_size_mm") or "—",
                "Отверстий на метр, шт.": item.get("perforation_holes_per_m") or "—",
                "Размер щели, мм": (
                    f'{item.get("slot_width_mm")} × {item.get("slot_length_mm")}'
                    if item.get("slot_width_mm") and item.get("slot_length_mm")
                    else "—"
                ),
                "Щелей на метр, шт.": item.get("slots_per_m") or "—",
                "Описание": item.get("description") or "—",
            }
            for index, item in enumerate(filters, 1)
        ] or []
    if field_id == "cementing":
        results = state.get("gtn_cement_results", [])
        rows = []
        for item in results:
            casing_name = item.get("col", "—")
            for section in item.get("sections", []):
                diameter_outer = float(section.get("outer_diameter_mm") or 0)
                diameter_inner = float(section.get("inner_diameter_mm") or 0)
                length = float(section.get("length_m") or 0)
                geometric_volume = float(
                    section.get("geometric_volume_m3")
                    if section.get("geometric_volume_m3") is not None
                    else (
                        3.141592653589793 / 4
                        * (diameter_outer ** 2 - diameter_inner ** 2)
                        / 1_000_000
                        * length
                    )
                )
                rows.append({
                    "Колонна": casing_name,
                    "Интервал участка, м": (
                        f'{section.get("from_m", "—")}–{section.get("to_m", "—")}'
                    ),
                    "Длина участка, м": round(length, 2),
                    "Пространство": (
                        "Затрубное" if section.get("space_type") == "open_hole"
                        else "Межтрубное"
                    ),
                    "Геологический слой": section.get("geology_layer_id") or "—",
                    "Коэффициент кавернозности": round(
                        float(section.get("cavernosity", 1.0)), 2
                    ),
                    "Предыдущая колонна": section.get("previous_casing") or "—",
                    "Диаметр инструмента, мм": (
                        round(float(section["bit_mm"]), 2)
                        if section.get("bit_mm") is not None else "—"
                    ),
                    "Геометрический объём, м³": round(geometric_volume, 3),
                    "Поправка по кавернозности, м³": round(
                        float(section.get("cavernosity_addition_m3", 0.0)), 3
                    ),
                    "Дополнительные потери, м³": round(
                        float(section.get("additional_losses_m3", 0.0)), 3
                    ),
                    "Итоговая потребность, м³": round(
                        float(section.get("required_volume_m3", geometric_volume)), 3
                    ),
                })
            rows.append({
                "Колонна": casing_name,
                "Интервал участка, м": (
                    f'{item.get("from_m", "—")}–{item.get("to_m", "—")}'
                ),
                "Длина участка, м": "—",
                "Пространство": "ИТОГО ПО КОЛОННЕ",
                "Геологический слой": "—",
                "Коэффициент кавернозности": "—",
                "Предыдущая колонна": "—",
                "Диаметр инструмента, мм": "—",
                "Геометрический объём, м³": round(
                    item.get("geometric_volume_m3", item.get("total_volume_m3", 0)), 3
                ),
                "Поправка по кавернозности, м³": round(
                    item.get("cavernosity_addition_m3", 0), 3
                ),
                "Дополнительные потери, м³": round(
                    item.get("additional_losses_m3", 0), 3
                ),
                "Итоговая потребность, м³": round(
                    item.get("required_volume_m3", item.get("total_volume_m3", 0)), 3
                ),
                "__bold__": True,
            })
        if rows:
            rows.append({
                "Колонна": "ИТОГО ПО СКВАЖИНЕ",
                "Интервал участка, м": "—",
                "Длина участка, м": "—",
                "Пространство": "—",
                "Геологический слой": "—",
                "Коэффициент кавернозности": "—",
                "Предыдущая колонна": "—",
                "Диаметр инструмента, мм": "—",
                "Геометрический объём, м³": round(
                    sum(item.get("geometric_volume_m3", 0) for item in results), 3
                ),
                "Поправка по кавернозности, м³": round(
                    sum(item.get("cavernosity_addition_m3", 0) for item in results), 3
                ),
                "Дополнительные потери, м³": round(
                    sum(item.get("additional_losses_m3", 0) for item in results), 3
                ),
                "Итоговая потребность, м³": round(
                    sum(item.get("required_volume_m3", 0) for item in results), 3
                ),
                "__bold__": True,
            })
        return rows
    if field_id == "casing_mass":
        # В печатной ведомости не нужен служебный статус завершённости расчёта.
        return [
            {key: value for key, value in item.items() if key != "Расчёт завершён"}
            for item in (state.get("gtn_mass_results", []) or [])
            if isinstance(item, dict)
        ]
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
        value = (
            custom_values.get(field_id, "")
            if field_id.startswith("manual_")
            else _resolve_field(field_id)
        )
        if block.get("hide_empty", True) and (value is None or value == "" or value == "—" or value == []):
            continue
        field_label = labels.get(field_id) or _field_label(field_id)
        if isinstance(value, list):
            if value and isinstance(value[0], dict):
                st.markdown(f"_{field_label}_")
                st.dataframe(
                    [
                        {key: cell for key, cell in item.items() if key != "__bold__"}
                        for item in value
                    ],
                    use_container_width=True,
                    hide_index=True
                )
            elif value:
                row[field_label] = ", ".join(str(item) for item in value)
        elif isinstance(value, dict):
            st.markdown(f"_{field_label}_")
            st.json(value)
        else:
            row[field_label] = value
    if row:
        st.dataframe([row], use_container_width=True, hide_index=True)



def _is_empty_print_value(value):
    return value is None or value == "" or value == "—" or value == []


def _print_value_html(value):
    if isinstance(value, list) and value and isinstance(value[0], dict):
        columns = list(dict.fromkeys(
            key for item in value for key in item if key != "__bold__"
        ))
        header = "".join(f"<th>{escape(str(column))}</th>" for column in columns)
        rows = []
        for item in value:
            cells = "".join(
                f"<td>{escape(str(item.get(column, '—')))}</td>"
                for column in columns
            )
            row_style = " style='font-weight:700;'" if item.get("__bold__") else ""
            rows.append(f"<tr{row_style}>{cells}</tr>")
        return f"<table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    if isinstance(value, dict):
        rows = "".join(
            f"<tr><th>{escape(str(key))}</th><td>{escape(str(item))}</td></tr>"
            for key, item in value.items()
        )
        return f"<table class='key-value'><tbody>{rows}</tbody></table>"
    if isinstance(value, list):
        return escape(", ".join(str(item) for item in value))
    return escape(str(value)).replace("\n", "<br>")


def _schedule_print_html(result):
    """Render the calculated project timeline as a human-readable print table."""
    timeline = result.get("timeline") or []
    if not timeline:
        return "<p>График работ не содержит событий.</p>"

    operation_labels = {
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
        item.get("id"): item
        for item in st.session_state.get("gtn_user_operations", [])
        if item.get("id")
    }

    def number(value):
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return "—"

    rows = []
    for row in timeline:
        operation_id = row.get("Операция")
        operation = operation_details.get(operation_id, {})
        operation_name = (
            operation.get("name")
            or operation_labels.get(operation.get("operation_type"))
            or ("Дополнительное время" if operation_id == "Дополнительное время" else operation_id)
            or "—"
        )
        event_type = row.get("Работа / событие")
        event_name = event_labels.get(event_type, str(event_type or "—"))
        if operation.get("operation_type") == "perforation":
            event_name = {
                "run_in": "Спуск перфоратора",
                "perforation": "Перфорация колонны",
                "trip_out": "Подъём перфоратора",
            }.get(event_type, event_name)

        depth = row.get("Глубина, м")
        depth_text = "—" if depth in (None, "") else str(depth)
        values = (
            row.get("№", ""),
            operation_name,
            event_name,
            depth_text,
            number(row.get("Длительность, ч")),
            number(row.get("Начало, ч")),
            number(row.get("Окончание, ч")),
            number(row.get("Начало, сутки")),
            number(row.get("Окончание, сутки")),
        )
        rows.append("<tr>" + "".join(
            f"<td>{escape(str(value))}</td>" for value in values
        ) + "</tr>")

    table = (
        "<table class='schedule-table'>"
        "<colgroup><col class='col-number'><col class='col-operation'>"
        "<col class='col-event'><col class='col-depth'><col class='col-duration'>"
        "<col><col><col><col></colgroup>"
        "<thead><tr><th>№</th><th>Операция</th><th>Работа / событие</th>"
        "<th>Глубина, м</th><th>Длительность, ч</th>"
        "<th>Начало, ч</th><th>Окончание, ч</th>"
        "<th>Начало, сутки</th><th>Окончание, сутки</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )
    total_hours = number(result.get("total_time_hours"))
    total_days = number(result.get("total_time_days"))
    summary = (
        "<table class='schedule-summary'><tbody><tr>"
        f"<th>Общая продолжительность строительства</th>"
        f"<td>{escape(total_hours)} ч</td>"
        f"<td>{escape(total_days)} сут.</td>"
        "</tr></tbody></table>"
    )
    return table + summary


def _build_print_document(blocks, page_format, orientation):
    emblem_path = Path(__file__).resolve().parents[2] / "assets" / "gtn-emblem.svg"
    emblem_data = base64.b64encode(emblem_path.read_bytes()).decode("ascii")
    emblem_data_uri = f"data:image/svg+xml;base64,{emblem_data}"

    format_label, page_width, page_height = PAGE_FORMATS[page_format]
    if orientation == "landscape":
        page_width, page_height = page_height, page_width
    page_size = f"{page_width}mm {page_height}mm"
    parts_html = []
    first_part = True
    for part_id, part_title in PARTS.items():
        part_blocks = [block for block in blocks if block.get("part") == part_id]
        if not part_blocks:
            continue
        part_content = [f"<h1>{escape(part_title)}</h1>"]
        for block in part_blocks:
            title = escape(str(block.get("title", "Раздел")))
            block_format = block.get("page_format", page_format)
            block_orientation = block.get("page_orientation", orientation)
            part_content.append(
                f"<section class='document-block' "
                f"data-page-format='{escape(str(block_format))}' "
                f"data-page-orientation='{escape(str(block_orientation))}'>"
                f"<h2>{title}</h2>"
            )
            kind = block.get("kind", "table")
            if kind == "text":
                text_value = escape(str(block.get("text") or "Текстовый блок пока не заполнен."))
                part_content.append(f"<div class='prose'>{text_value.replace(chr(10), '<br>')}</div>")
            elif kind == "graphic":
                source = escape(str(block.get("graphic_source") or "Графическая схема"))
                part_content.append(
                    f"<div class='placeholder'>Графический материал: {source}. "
                    "Источник схемы пока не подключён.</div>"
                )
            else:
                labels = block.get("field_labels", {})
                custom_values = block.get("custom_values", {})
                scalar_labels = []
                scalar_values = []

                def flush_scalar_fields():
                    if not scalar_labels:
                        return
                    rows = []
                    for label, value in zip(scalar_labels, scalar_values):
                        if isinstance(value, dict) and {
                            "Десятичные градусы", "ГМС"
                        }.issubset(value):
                            rows.append(
                                f"<tr><th>{escape(str(label))}</th>"
                                f"<td>{_print_value_html(value['Десятичные градусы'])}</td>"
                                f"<td>{_print_value_html(value['ГМС'])}</td></tr>"
                            )
                        else:
                            rows.append(
                                f"<tr><th>{escape(str(label))}</th>"
                                f"<td colspan='2'>{_print_value_html(value)}</td></tr>"
                            )
                    header = (
                        "<thead><tr><th>Параметр</th>"
                        "<th>Значение / десятичные градусы</th><th>ГМС</th></tr></thead>"
                    )
                    part_content.append(
                        f"<table class='source-fields key-value coordinate-fields'>"
                        f"{header}<tbody>{''.join(rows)}</tbody></table>"
                    )
                    scalar_labels.clear()
                    scalar_values.clear()

                for field_id in block.get("fields", []):
                    value = (
                        custom_values.get(field_id, "")
                        if field_id.startswith("manual_")
                        else _resolve_field(field_id)
                    )
                    if block.get("hide_empty", True) and _is_empty_print_value(value):
                        continue
                    label = labels.get(field_id) or _field_label(field_id)
                    if field_id == "schedule" and isinstance(value, dict):
                        flush_scalar_fields()
                        part_content.append(
                            f"<h3>{escape(str(label))}</h3>{_schedule_print_html(value)}"
                        )
                        continue
                    is_coordinate_value = (
                        isinstance(value, dict)
                        and {"Десятичные градусы", "ГМС"}.issubset(value)
                    )
                    if isinstance(value, list) or (
                        isinstance(value, dict) and not is_coordinate_value
                    ):
                        flush_scalar_fields()
                        part_content.append(
                            f"<h3>{escape(str(label))}</h3>{_print_value_html(value)}"
                        )
                        if field_id == "casing_mass":
                            part_content.append(
                                "<div class='calculation-note'>"
                                "<b>Нормативная и справочная база.</b> Для стальных обсадных труб "
                                "по соответствующему каталогу используются сортамент, размеры и массы "
                                "ГОСТ 632-80; для изделий, выбранных по нефтегазовому каталогу, — "
                                "ГОСТ 31446-2017. Для иных материалов применяются указанные в строке "
                                "каталог и документ изготовителя. "
                                "<br><b>Методика.</b> Масса труб: "
                                "M<sub>тр</sub> = Σ(m<sub>i</sub> · L<sub>i</sub> / L<sub>ном,i</sub>) "
                                "для изделий с массой по монтажной длине либо "
                                "M<sub>тр</sub> = q · L для погонной массы. "
                                "Количество муфт: N<sub>м</sub> = max(N<sub>тр</sub> − 1, 0) "
                                "для муфтового соединения. Масса муфт: "
                                "M<sub>м</sub> = N<sub>м</sub> · m<sub>м</sub>. "
                                "Итог: M<sub>общ</sub> = M<sub>тр</sub> + M<sub>м</sub>. "
                                "Если нормативная масса муфты не задана, итоговая масса отмечается "
                                "как незавершённая и не подменяется оценочным значением."
                                "</div>"
                            )
                        elif field_id == "cementing":
                            part_content.append(
                                "<div class='calculation-note'>"
                                "<b>Нормативная основа проектирования.</b> СП 31.13330.2021, "
                                "раздел 8 (водозаборные скважины); СП 129.13330.2019, "
                                "п. 8.2.4 (изоляция водоносных горизонтов затрубной и межтрубной "
                                "цементацией до проектных отметок). Эти документы задают требования "
                                "к проектному решению и изоляции горизонтов; приведённая ниже формула "
                                "является геометрической расчётной зависимостью, а не формулой, "
                                "приписываемой указанным СП. "
                                "<br><b>Формула объёма участка:</b> "
                                "V = π/4 · (D<sub>нар</sub><sup>2</sup> − "
                                "D<sub>вн</sub><sup>2</sup>) · L / 10<sup>6</sup>, "
                                "где диаметры заданы в мм, длина — в м, объём — в м³. "
                                "Для открытого ствола D<sub>нар</sub> — диаметр фактического "
                                "инструмента на участке, D<sub>вн</sub> — наружный диаметр "
                                "цементируемой колонны. Для межтрубного пространства используются "
                                "диаметры соответствующих соседних колонн. Общий геометрический "
                                "объём — сумма объёмов всех участков. "
                                "<br><b>Поправки к геометрическому объёму:</b> для участков открытого ствола "
                                "геометрический объём увеличивается на коэффициент кавернозности соответствующего "
                                "геологического слоя. Для межтрубного пространства эта поправка не применяется. "
                                "Дополнительные потери задаются отдельно — процентом от объёма после поправки "
                                "на кавернозность либо фактическим объёмом в м³. Итоговая потребность равна "
                                "геометрическому объёму плюс поправка на кавернозность и дополнительные потери. "
                                "<br><b>Ограничения текущей модели:</b> не моделируются гидравлический режим, "
                                "реальное распределение потерь по пласту, объём цемента внутри башмачного стакана, "
                                "плотность и рецептура раствора, продавочная жидкость и технологические условия "
                                "закачки. Это проектная оценка потребности, а не готовая программа цементирования; "
                                "окончательный запас и параметры уточняются проектом и планом работ."
                                "</div>"
                            )
                    else:
                        scalar_labels.append(label)
                        scalar_values.append(value)
                flush_scalar_fields()
            part_content.append("</section>")
        page_break_class = "" if first_part else " new-part"
        parts_html.append(f"<article class='part{page_break_class}'>{''.join(part_content)}</article>")
        first_part = False

    body = "".join(parts_html) or "<p>Документ пока не содержит разделов.</p>"
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Проектная документация — {format_label}</title>
<style>
@page {{ size: {page_size}; margin: 15mm 15mm 18mm 20mm; }}
@page A4portrait {{ size: 210mm 297mm; margin: 15mm 15mm 18mm 20mm; }}
@page A4landscape {{ size: 297mm 210mm; margin: 15mm 15mm 18mm 20mm; }}
@page A3portrait {{ size: 297mm 420mm; margin: 15mm 15mm 18mm 20mm; }}
@page A3landscape {{ size: 420mm 297mm; margin: 15mm 15mm 18mm 20mm; }}
@page A2portrait {{ size: 420mm 594mm; margin: 15mm 15mm 18mm 20mm; }}
@page A2landscape {{ size: 594mm 420mm; margin: 15mm 15mm 18mm 20mm; }}
@page A1portrait {{ size: 594mm 841mm; margin: 15mm 15mm 18mm 20mm; }}
@page A1landscape {{ size: 841mm 594mm; margin: 15mm 15mm 18mm 20mm; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: #e9edf2; color: #17212b;
    font-family: Arial, Helvetica, sans-serif; font-size: 10pt; line-height: 1.35; }}
body {{ overflow-x: auto; }}
.toolbar-note {{ width: max-content; min-width: 100%; margin: 12px 0; padding: 0 16px;
    color: #455468; font-size: 12px; }}
.sheet {{ width: {page_width}mm; height: {page_height}mm; min-height: {page_height}mm;
    margin: 16px auto; padding: 15mm 15mm 18mm 20mm; background: white;
    box-shadow: 0 2px 12px rgba(0,0,0,.14); overflow: hidden; position: relative; }}
.page-content {{ height: calc({page_height}mm - 33mm); overflow: hidden; }}
.doc-kicker {{ display: flex; align-items: center; justify-content: center; gap: 4mm;
    font-size: 8pt; color: #536273; letter-spacing: .04em;
    border-bottom: 1px solid #8793a0; padding-bottom: 5mm; margin-bottom: 8mm; }}
.doc-emblem {{ width: 13mm; height: 13mm; object-fit: contain; flex: 0 0 13mm; }}
.doc-kicker-title {{ text-align: left; line-height: 1.25; }}
.page-number {{ position: absolute; right: 15mm; bottom: 7mm; color: #536273; font-size: 8pt; }}
.source-document {{ display: none; }}
.pagination-warning {{ max-width: 1100px; margin: 8px auto; color: #7a4b00; font-size: 11px; }}

h1 {{ font-size: 16pt; text-align: center; margin: 0 0 8mm; }}
h2 {{ font-size: 12pt; margin: 7mm 0 3mm; }}
h3 {{ font-size: 10pt; margin: 4mm 0 2mm; }}
.document-block {{ margin: 0 0 6mm; break-inside: auto; page-break-inside: auto; }}
.document-block > h2, h3 {{ break-after: avoid-page; page-break-after: avoid; }}
table {{ width: 100%; border-collapse: collapse; table-layout: auto; margin: 2mm 0 4mm;
    font-size: 9pt; }}
th, td {{ border: 1px solid #596675; padding: 2mm; vertical-align: top;
    overflow-wrap: anywhere; }}
thead {{ display: table-header-group; }}
tfoot {{ display: table-footer-group; }}
tr {{ break-inside: avoid; page-break-inside: avoid; }}
.key-value tr {{ break-inside: avoid; page-break-inside: avoid; }}
th {{ background: #edf1f5; font-weight: 700; text-align: left; }}
.key-value th {{ width: 34%; }}
.schedule-table {{ table-layout: fixed; font-size: 7.2pt; margin-top: 2mm; }}
.schedule-table th, .schedule-table td {{ padding: 1.1mm 1mm; vertical-align: middle; }}
.schedule-table th {{ text-align: center; }}
.schedule-table td:first-child, .schedule-table td:nth-child(4),
.schedule-table td:nth-child(n+5) {{ text-align: center; white-space: nowrap; }}
.schedule-table .col-number {{ width: 4%; }}
.schedule-table .col-operation {{ width: 15%; }}
.schedule-table .col-event {{ width: 18%; }}
.schedule-table .col-depth {{ width: 9%; }}
.schedule-table .col-duration {{ width: 9%; }}
.schedule-summary {{ width: auto; margin: 3mm 0 5mm auto; font-size: 9pt; }}
.schedule-summary th {{ white-space: nowrap; }}
.schedule-summary td {{ min-width: 22mm; text-align: center; font-weight: 700; }}
.prose {{ white-space: normal; }}
.calculation-note {{ margin: 2mm 0 5mm; padding: 3mm 4mm; border-left: 2px solid #718096;
    background: #f5f7fa; color: #354252; font-size: 8.2pt; line-height: 1.4; }}
.document-block table {{ font-size: 7.2pt; }}
.document-block table th, .document-block table td {{ padding: 1.2mm 1.1mm; }}
.placeholder {{ border: 1px dashed #7b8794; padding: 5mm; color: #536273; }}
.new-part {{ break-before: page; page-break-before: always; }}
@media print {{
    html, body {{ background: white; overflow: visible; }}
    .toolbar-note, .pagination-warning {{ display: none; }}
    #pages {{ display: block; }}
     .sheet {{ width: auto; height: auto; min-height: 0;
        margin: 0; padding: 0; box-shadow: none; overflow: hidden;
        break-after: page; page-break-after: always; }}
    .sheet:last-child {{ break-after: auto; page-break-after: auto; }}
    .page-content {{ height: calc(var(--page-height) - 33mm); overflow: hidden; }}
    h1, h2, h3 {{ break-after: avoid-page; page-break-after: avoid; }}
    table {{ page-break-inside: auto; }}
    thead {{ display: table-header-group; }}
    tr {{ page-break-inside: avoid; }}
}}
</style>
</head>
<body>
<div class="toolbar-note">Предпросмотр печатного документа · {format_label} · {PAGE_ORIENTATIONS[orientation]}.
    Для печати используйте Ctrl+P и проверьте выбранный формат бумаги в настройках принтера.</div>
<div class="pagination-warning" id="pagination-warning">Подготавливаем постраничный макет…</div>
<div id="pages"></div>
<main class="source-document" id="source-document">
<div class="doc-kicker">ПРОЕКТНАЯ ДОКУМЕНТАЦИЯ · ГТН</div>
{body}
</main>
<script>
(function () {{
    const source = document.getElementById("source-document");
    const pages = document.getElementById("pages");
    const warning = document.getElementById("pagination-warning");
    if (!source || !pages) return;
    const formats = {{ A4:[210,297], A3:[297,420], A2:[420,594], A1:[594,841] }};
    let pageNumber = 0;
    let page, content, currentFormat = "{page_format}", currentOrientation = "{orientation}";
    function dimensions(format, orientation) {{
        let [w,h] = formats[format] || formats.A4;
        if (orientation === "landscape") [w,h] = [h,w];
        return [w,h];
    }}
    function newPage(format, orientation) {{
        currentFormat = format || currentFormat;
        currentOrientation = orientation || currentOrientation;
        const [pageWidthMm, pageHeightMm] = dimensions(currentFormat, currentOrientation);
        pageNumber += 1;
        page = document.createElement("section");
        page.className = "sheet";
        const pageName = currentFormat + currentOrientation;
        page.dataset.pageFormat = currentFormat;
        page.dataset.pageOrientation = currentOrientation;
        page.dataset.pageName = pageName;
        page.style.setProperty("--page-name", pageName);
        page.style.setProperty("page", pageName);
        page.style.setProperty("--page-height", pageHeightMm + "mm");
        page.style.width = pageWidthMm + "mm";
        page.style.height = pageHeightMm + "mm";
        page.style.minHeight = pageHeightMm + "mm";
        page.style.padding = "15mm 15mm 18mm 20mm";
        const header = document.createElement("div");
        header.className = "doc-kicker";
        const emblem = document.createElement("img");
        emblem.className = "doc-emblem";
        emblem.src = "${emblem_data_uri}";
        emblem.alt = "Эмблема GTN";
        const headerTitle = document.createElement("span");
        headerTitle.className = "doc-kicker-title";
        headerTitle.textContent = "ПРОЕКТНАЯ ДОКУМЕНТАЦИЯ · ГТН";
        header.append(emblem, headerTitle);
        content = document.createElement("div");
        content.className = "page-content";
        content.style.height = "calc(" + pageHeightMm + "mm - 33mm)";
        const number = document.createElement("div");
        number.className = "page-number";
        number.textContent = "Страница " + pageNumber;
        page.append(header, content, number);
        pages.appendChild(page);
    }}
    function overflows() {{
        return content.scrollHeight > content.clientHeight + 1;
    }}
    function addSimple(node) {{
        content.appendChild(node);
        if (overflows() && content.children.length > 1) {{
            content.removeChild(node);
            newPage();
            content.appendChild(node);
        }}
    }}
    function addTable(table) {{
        const rows = Array.from(table.querySelectorAll("tbody tr"));
        if (!rows.length) {{ addSimple(table); return; }}
        let currentTable = table.cloneNode(false);
        const head = table.querySelector("thead");
        if (head) currentTable.appendChild(head.cloneNode(true));
        let body = document.createElement("tbody");
        currentTable.appendChild(body);
        content.appendChild(currentTable);
        rows.forEach((row) => {{
            const copy = row.cloneNode(true);
            body.appendChild(copy);
            if (overflows() && body.children.length > 0) {{
                body.removeChild(copy);
                newPage();
                currentTable = table.cloneNode(false);
                if (head) currentTable.appendChild(head.cloneNode(true));
                body = document.createElement("tbody");
                currentTable.appendChild(body);
                content.appendChild(currentTable);
                body.appendChild(copy);
            }}
        }});
    }}
    function addSection(section, partHeading) {{
        const format = section.dataset.pageFormat || "{page_format}";
        const orientation = section.dataset.pageOrientation || "{orientation}";
        newPage(format, orientation);
        if (partHeading) addSimple(partHeading.cloneNode(true));
        const children = Array.from(section.children);
        let sectionTitle = children.shift();
        let titleCopy = sectionTitle ? sectionTitle.cloneNode(true) : null;
        if (titleCopy) addSimple(titleCopy);
        children.forEach((node) => {{
            if (node.tagName === "TABLE") {{
                addTable(node);
            }} else {{
                addSimple(node.cloneNode(true));
            }}
        }});
    }}
    Array.from(source.children).forEach((node) => {{
        if (node.classList.contains("doc-kicker")) return;
        if (node.classList.contains("part")) {{
            const partTitle = node.querySelector(":scope > h1");
            const sections = Array.from(node.querySelectorAll(":scope > .document-block"));
            sections.forEach((section, index) => addSection(section, index === 0 ? partTitle : null));
        }} else {{
            addSimple(node.cloneNode(true));
        }}
    }});
    if (warning) warning.textContent = "Постраничный предпросмотр · индивидуальные форматы страниц · " + pageNumber + " стр.";
}})();
</script>
</body>
</html>"""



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
                "Общие сведения": (
                    "table",
                    [
                        "well_name", "well_depth", "drilling_start_date", "rig_type",
                        "well_address", "wellhead_x", "wellhead_y",
                        "coordinate_system", "latitude", "longitude",
                        "wellhead_elevation",
                    ],
                    "main",
                ),
                "Способы бурения": ("table", ["drilling_method"], "main"),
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
            st.markdown("**Формат страницы этого раздела**")
            page_format_col, page_orientation_col = st.columns(2)
            with page_format_col:
                block["page_format"] = st.selectbox(
                    "Формат листа", list(PAGE_FORMATS),
                    format_func=lambda key: PAGE_FORMATS[key][0],
                    index=list(PAGE_FORMATS).index(block.get("page_format", "A4")),
                    key=f"gtn_page_format_{block['id']}",
                )
            with page_orientation_col:
                block["page_orientation"] = st.selectbox(
                    "Ориентация", list(PAGE_ORIENTATIONS),
                    format_func=lambda key: PAGE_ORIENTATIONS[key],
                    index=list(PAGE_ORIENTATIONS).index(block.get("page_orientation", "portrait")),
                    key=f"gtn_page_orientation_{block['id']}",
                )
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
                        else:
                            live_value = _resolve_field(field_id)
                            if isinstance(live_value, list):
                                if live_value and isinstance(live_value[0], dict):
                                    display_value = f"Сформировано записей: {len(live_value)}"
                                else:
                                    display_value = ", ".join(str(item) for item in live_value)
                            elif isinstance(live_value, dict):
                                display_value = json.dumps(live_value, ensure_ascii=False)
                            else:
                                display_value = str(live_value) if live_value not in (None, "") else ""
                            live_value_key = f"gtn_live_value_{block['id']}_{field_id}"
                            st.session_state[live_value_key] = display_value
                            st.text_input(
                                "Значение из проекта",
                                key=live_value_key,
                                disabled=True,
                                help="Значение автоматически берётся из исходных данных проекта и обновляется при их изменении.",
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
    st.subheader("Формат по умолчанию для новых разделов")
    format_col, orientation_col, size_col = st.columns([1, 1, 2])
    with format_col:
        selected_format = st.selectbox(
            "Формат листа",
            list(PAGE_FORMATS),
            format_func=lambda key: PAGE_FORMATS[key][0],
            key="gtn_builder_page_format",
            help="Начальный формат для новых и ранее не настроенных разделов. Для каждого раздела можно выбрать собственный размер и ориентацию.",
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
    print_html = _build_print_document(
        st.session_state["gtn_builder_blocks"],
        selected_format,
        selected_orientation,
    )
    st.caption(
        "Каждый раздел начинается с новой страницы в выбранном для него формате. "
        "Если содержимое не помещается, продолжение занимает дополнительные страницы того же формата. "
        "При печати браузер должен поддерживать смешанные размеры листов (A4–A1)."
    )
    components.html(print_html, height=850, scrolling=True)
    st.download_button(
        "Скачать печатный документ (HTML)",
        data=print_html.encode("utf-8"),
        file_name="gtn_print_preview.html",
        mime="text/html",
        use_container_width=True,
    )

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
