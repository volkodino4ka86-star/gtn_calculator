
"""
gtn_calculator.app — интерфейс калькулятора ГТН
"""

import sys
import json
import math
import re
import textwrap
from pathlib import Path
from io import BytesIO
from datetime import date, datetime

import streamlit as st
import pandas as pd

# В начале файла app.py или в функции get_config_data
CASING_TYPES = [
    "Направление",
    "Кондуктор", 
    "Эксплуатационная",
    "Фильтровая"
]

# Собираем массы из config.json, чтобы они были актуальными для ваших данных
def get_mass_options(cfg):
    # Формируем список всех уникальных масс труб из справочника ГОСТ 632-80
    masses = set()
    standards = cfg.get("casing_standards", {}).get("diameters", {})
    
    for od, pipes in standards.items():
        for pipe in pipes:
            # Добавляем погонную массу (кг/м) к списку вариантов
            if pipe["weight_kg_m"] is not None:
                masses.add(pipe["weight_kg_m"])
    return sorted(masses)


# Масса муфты задаётся пользователем.
# Неподтверждённые нормативные значения не используются.

# -------------------------------------------------
# 1. Пути и импорты
# -------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR / "src"))

from core import (
    Well,
    WellFilter,
    GTNCalculator,
    CasingString,
    CasingWeightCalculator,
    CasingMaterialCatalog,
    load_config
)

from geology import (
    GeologyDatabase,
    GeologySection,
    GeologyError,
    HYDROGEOLOGICAL_ROLES,
    load_geology_project
)

from src.gtn.project import ProjectOperation
from src.gtn.operations_ui import render_operations_constructor
from src.gtn.document_builder import render_gtn_builder
from src.gtn.browser_storage import write_browser_project
from src.gtn.cementing import calculate_adjusted_cement_volumes

from src.gtn.geometry import (
    build_project_geometry_profile,
    validate_casing_compatibility
)
st.set_page_config(
    page_title="Геолого-технический конструктор скважин",
    page_icon=str(BASE_DIR / "assets" / "gtn-app-icon.svg"),
    layout="wide"
)

# Фирменная шапка приложения GTN.
st.image(
    str(BASE_DIR / "assets" / "gtn-logo-horizontal.svg"),
    width=460,
)
st.markdown(
    '<p style="color:#c1ccda; font-size:0.92rem; margin-top:-0.35rem; '
    'margin-bottom:1.4rem;">Расчёт конструкции, технологических операций, '
    'геологического разреза и цементации</p>',
    unsafe_allow_html=True,
)

# -------------------------------------------------
# 2. Загрузка конфигураций
# -------------------------------------------------

try:
    cfg = load_config(BASE_DIR / "config.json")
   
except Exception as e:
    st.error(f"Ошибка загрузки конфигурации: {e}")
    st.stop()

PIPE_MASS_OPTIONS = get_mass_options(cfg) # Legacy-каталог ГОСТ 632-80

try:
    casing_material_catalog = CasingMaterialCatalog.load(
        BASE_DIR / "data" / "casing_material_catalog.json"
    )
except Exception as e:
    casing_material_catalog = CasingMaterialCatalog({})
    st.warning(f"Новый нормативный каталог труб недоступен: {e}")

@st.cache_resource
def get_geology_database():
    return GeologyDatabase(BASE_DIR / "data" / "geology")


try:
    geo_db = get_geology_database()
except Exception as e:
    st.error(f"Ошибка загрузки геологической базы: {e}")
    st.stop()


# -------------------------------------------------
# 3. Вспомогательные функции
# -------------------------------------------------

def confirm_delete_button(key, label, button_label="🗑 Удалить", use_container_width=True):
    """Двухшаговое подтверждение удаления, чтобы исключить случайные нажатия."""
    pending_key = "_pending_delete_confirmation"
    if st.session_state.get(pending_key) == key:
        st.warning(f"Удалить {label}? Это действие нельзя отменить.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button(
                "Да, удалить",
                key=f"{key}_confirm",
                use_container_width=True,
                type="primary",
            ):
                st.session_state[pending_key] = None
                return True
        with cancel_col:
            if st.button(
                "Отмена",
                key=f"{key}_cancel",
                use_container_width=True,
            ):
                st.session_state[pending_key] = None
                st.rerun()
        return False

    if st.button(
        button_label,
        key=key,
        use_container_width=use_container_width,
    ):
        st.session_state[pending_key] = key
        st.rerun()
    return False


def save_casing_widget_state():
    """Сохраняет значения карточек обсадных колонн перед переключением вкладок."""
    for card in st.session_state.get("casing_cards", []):
        casing_id = card.get("id")
        if casing_id is None:
            continue

        prefix = f"casing_{casing_id}_"
        saved_values = card.setdefault("values", {})

        for key in list(st.session_state.keys()):
            if key.startswith(prefix):
                if _is_transient_project_key(key):
                    saved_values.pop(key, None)
                    continue
                saved_values[key] = st.session_state[key]


PROJECT_STATE_KEYS = {
    "gtn_project_name", "geology_project_name", "drilling_start_date",
    "total_depth", "rig_type", "well_address",
    "wellhead_x", "wellhead_y", "coordinate_system",
    "geographic_latitude_decimal", "geographic_longitude_decimal",
    "geographic_latitude_dms", "geographic_longitude_dms",
    "geographic_latitude_degrees", "geographic_latitude_minutes",
    "geographic_latitude_seconds", "geographic_longitude_degrees",
    "geographic_longitude_minutes", "geographic_longitude_seconds",
    "geographic_latitude_direction", "geographic_longitude_direction",
    "use_absolute_marks", "wellhead_elevation", "elevation_system",
    "geology_source", "geology_layers", "uploaded_geology_data",
    "loaded_geology_project",
    "casing_cards", "casing_rows", "next_casing_id",
    "drilling_intervals", "next_drilling_id",
    "well_filters", "next_filter_id",
    "gtn_user_operations", "gtn_next_operation_id", "gtn_schedule_result",
    "gtn_cement_adjustments",
    "gtn_builder_blocks", "gtn_builder_selected_part",
    "gtn_builder_selected_block", "gtn_builder_mode",
    "gtn_builder_page_format", "gtn_builder_page_orientation",
    "gtn_builder_counter",
}


def _is_transient_project_key(key):
    lowered = str(key).lower()
    return (
        lowered.endswith(("_delete", "_up", "_down"))
        or any(token in lowered for token in (
            "_delete_", "_up_", "_down_", "_button", "upload",
            "remove_", "add_", "convert_", "nav_"
        ))
    )


def _is_project_state_key(key):
    # Сохраняем канонические данные карточек, а не техническое состояние
    # отдельных виджетов: значения виджетов могут конфликтовать с их default/value.
    return key in PROJECT_STATE_KEYS


def _is_project_widget_key(key):
    if _is_transient_project_key(key):
        return False
    return str(key).startswith((
        "casing_", "filter_", "drill_", "geo_", "op_", "geographic_",
        "cement_adjust_", "gtn_builder_"
    ))


def _project_state_snapshot():
    """Собирает сериализуемые данные всех разделов в единый проект."""
    save_casing_widget_state()
    state_data = {}
    for key in list(st.session_state.keys()):
        if not _is_project_state_key(key):
            continue
        value = st.session_state[key]
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        try:
            json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            continue
        state_data[key] = value

    # Эти коллекции должны очищаться при загрузке другого проекта,
    # даже если в старом файле они отсутствовали.
    for key, default in (
        ("geology_layers", []),
        ("casing_cards", []),
        ("casing_rows", []),
        ("drilling_intervals", []),
        ("next_drilling_id", 1),
        ("well_filters", []),
        ("gtn_user_operations", []),
        ("gtn_next_operation_id", 1),
        ("gtn_cement_adjustments", {}),
    ):
        state_data.setdefault(key, default)

    return {
        "project_format": "gtn_calculator_project",
        "project_format_version": 1,
        "project_name": state_data.get("gtn_project_name", ""),
        "session_state": state_data,
    }


def _clear_project_state():
    for key in list(st.session_state.keys()):
        if (
            _is_project_state_key(key)
            or _is_project_widget_key(key)
            or str(key).startswith("_drilling_start_date_widget_")
        ):
            del st.session_state[key]

    # Новое поколение ключа не позволяет Streamlit восстановить
    # старое значение даты из состояния предыдущего проекта.
    st.session_state["_project_form_generation"] = (
        st.session_state.get("_project_form_generation", 0) + 1
    )


def _apply_project_data(project_data):
    """Загружает новый полный формат и поддерживает старые geology_project.json."""
    st.session_state.pop("pending_project_parameters", None)
    if (
        project_data.get("project_format") == "gtn_calculator_project"
        and isinstance(project_data.get("session_state"), dict)
    ):
        loaded_state = project_data["session_state"]
        legacy_drilling_method = loaded_state.get("drilling_method")
        _clear_project_state()
        for key, value in loaded_state.items():
            if _is_project_state_key(key):
                try:
                    json.dumps(value, ensure_ascii=False, allow_nan=False)
                except (TypeError, ValueError):
                    continue
                if key == "drilling_start_date" and isinstance(value, str):
                    try:
                        value = date.fromisoformat(value)
                    except ValueError:
                        continue
                st.session_state[key] = value

        for interval in st.session_state.get("drilling_intervals", []):
            interval_method = interval.get("drilling_method") or legacy_drilling_method
            if interval_method == "Вращательное бурение сплошным забоем с промывкой":
                interval_method = "Роторное бурение долотом"
            interval["drilling_method"] = interval_method or "Роторное бурение долотом"
            if interval["drilling_method"] == "Колонковое бурение":
                interval.setdefault("coring_tool_id", "diamond")

        for key, default in (
            ("geology_layers", []),
            ("casing_cards", []),
            ("casing_rows", []),
            ("drilling_intervals", []),
            ("next_drilling_id", 1),
            ("well_filters", []),
            ("gtn_user_operations", []),
            ("gtn_next_operation_id", 1),
            ("gtn_cement_adjustments", {}),
        ):
            st.session_state.setdefault(key, default)

        project_name = (
            st.session_state.get("gtn_project_name")
            or project_data.get("project_name")
            or "Мой проект"
        )
        st.session_state["gtn_project_name"] = project_name
        st.session_state["geology_project_name"] = project_name
        return

    # Совместимость с ранее сохранёнными файлами только геологического проекта.
    if "layers" not in project_data:
        raise ValueError("Файл не является проектом GTN Calculator.")

    loaded_section = GeologySection(
        layers=project_data["layers"],
        total_depth=project_data.get("total_depth_m"),
        wellhead_elevation=project_data.get("wellhead_elevation_m"),
        elevation_system=project_data.get("elevation_system"),
    )
    loaded_section.validate(allow_gaps=False)
    if (
        loaded_section.total_depth is not None
        and abs(loaded_section.depth_coverage - loaded_section.total_depth) > 0.1
    ):
        raise ValueError("Геологический разрез не соответствует проектной глубине.")
    for layer in project_data["layers"]:
        geo_db.validate_layer_references(layer)

    _clear_project_state()
    st.session_state["geology_layers"] = [
        layer.to_dict() for layer in loaded_section.layers
    ]
    st.session_state["total_depth"] = (
        loaded_section.total_depth
        if loaded_section.total_depth is not None
        else project_data.get("total_depth", 1500)
    )
    st.session_state["use_absolute_marks"] = project_data.get(
        "use_absolute_marks", loaded_section.wellhead_elevation is not None
    )
    st.session_state["wellhead_elevation"] = (
        loaded_section.wellhead_elevation
        if loaded_section.wellhead_elevation is not None else 185.0
    )
    st.session_state["elevation_system"] = (
        loaded_section.elevation_system or "Балтийская система высот (БСВ)"
    )
    for key in (
        "rig_type", "well_address", "wellhead_x",
        "wellhead_y", "coordinate_system",
        "geographic_latitude_decimal", "geographic_longitude_decimal",
        "geographic_latitude_dms", "geographic_longitude_dms",
        "geographic_latitude_degrees", "geographic_latitude_minutes",
        "geographic_latitude_seconds", "geographic_longitude_degrees",
        "geographic_longitude_minutes", "geographic_longitude_seconds",
        "geographic_latitude_direction", "geographic_longitude_direction",
    ):
        if key in project_data:
            st.session_state[key] = project_data[key]
    project_name = project_data.get("project_name", "Мой геологический проект")
    st.session_state["gtn_project_name"] = project_name
    st.session_state["geology_project_name"] = project_name
    st.session_state["casing_cards"] = []
    st.session_state["casing_rows"] = []
    st.session_state["well_filters"] = []
    st.session_state["gtn_user_operations"] = []


def make_layer_id(index):
    return f"layer_{index + 1:03d}"


def get_core_geology(layers):
    """
    Преобразует новый формат геологического слоя
    в формат, который ожидает существующий core.py.
    """

    stratigraphy = {
        item["id"]: item
        for item in geo_db.get_stratigraphy()
    }

    lithology = {
        item["id"]: item
        for item in geo_db.get_lithology()
    }

    result = []

    for layer in layers:

        strat_id = layer.get("stratigraphy_id")

        strat_item = stratigraphy.get(strat_id, {})

        formation = (
            layer.get("stratigraphic_index")
            or strat_item.get("code")
            or strat_item.get("name")
            or ""
        )

        rock_names = [
            lithology[rid]["name"]
            for rid in layer.get("lithology_ids", [])
            if rid in lithology
        ]

        drillability = layer.get("drillability", {})

        category = drillability.get("display", "")

        if not category:
            category_ids = drillability.get("category_ids", [])
            category = ", ".join(category_ids)

        result.append({
            "from_m": float(layer["from_m"]),
            "to_m": float(layer["to_m"]),
            "formation": formation,
            "lithology": ", ".join(rock_names),
            "category": category
        })

    return result


def validate_uploaded_geology(df, depth):
    """Проверка разреза, загруженного из CSV/Excel."""

    required = [
        "from_m",
        "to_m",
        "formation",
        "lithology",
        "category"
    ]

    missing = [col for col in required if col not in df.columns]

    if missing:
        raise ValueError(
            "В файле отсутствуют столбцы: "
            + ", ".join(missing)
        )

    if df.empty:
        raise ValueError("Геологический разрез пуст.")

    if df[["from_m", "to_m"]].isnull().any().any():
        raise ValueError("Не заполнены глубины геологических слоёв.")

    df = df.sort_values("from_m").reset_index(drop=True)

    for i, row in df.iterrows():

        start = float(row["from_m"])
        end = float(row["to_m"])

        if start < 0 or end <= start:
            raise ValueError(
                f"Некорректный интервал в строке {i + 1}."
            )

        if end > depth:
            raise ValueError(
                f"Слой в строке {i + 1} выходит за глубину скважины."
            )

        if i > 0:

            previous_end = float(df.iloc[i - 1]["to_m"])

            if start < previous_end - 0.001:
                raise ValueError(
                    f"Перекрытие слоёв около глубины {start} м."
                )

            if abs(start - previous_end) > 0.001:
                raise ValueError(
                    f"Разрыв между слоями: "
                    f"{previous_end}–{start} м."
                )

    if abs(float(df.iloc[-1]["to_m"]) - depth) > 0.1:
        raise ValueError(
            "Геологический разрез не доходит до проектной глубины."
        )

    return df


# -------------------------------------------------
# Управление единым проектом
# -------------------------------------------------

# Каждая новая сессия приложения начинается с пустого проекта.
# Автосохранение в браузере остаётся доступным, но старый проект
# автоматически не подгружается при новом запуске приложения.
st.session_state.setdefault("_project_form_generation", 0)
st.session_state.setdefault("_new_project_blank_inputs", True)

def _request_new_project():
    st.session_state["_confirm_new_project"] = True


def _confirm_start_new_project():
    _clear_project_state()

    # Явно сбрасываем ключи основных виджетов: Streamlit хранит их
    # отдельно от канонических данных проекта.
    st.session_state.update({
        "gtn_project_name": "Новый проект",
        "geology_project_name": "Новый проект",
        "_new_project_blank_inputs": True,
        "rig_type": "",
        "well_address": "",
        "wellhead_x": "",
        "wellhead_y": "",
        "coordinate_system": "",
        "geographic_latitude_decimal": "",
        "geographic_longitude_decimal": "",
        "geographic_latitude_dms": "",
        "geographic_longitude_dms": "",
        "geographic_latitude_degrees": "",
        "geographic_latitude_minutes": "",
        "geographic_latitude_seconds": "",
        "geographic_longitude_degrees": "",
        "geographic_longitude_minutes": "",
        "geographic_longitude_seconds": "",
        "geographic_latitude_direction": "N",
        "geographic_longitude_direction": "E",
        "use_absolute_marks": False,
        "elevation_system": "Балтийская система высот (БСВ)",
        "geology_source": "Справочники и ручной ввод",
        "geology_layers": [],
        "_confirm_new_project": False,
        "_project_upload_version": (
            st.session_state.get("_project_upload_version", 0) + 1
        ),
    })


def _cancel_start_new_project():
    st.session_state["_confirm_new_project"] = False


st.markdown("### Проект")
st.session_state.setdefault("gtn_project_name", "Мой геологический проект")
project_col, save_col, load_col = st.columns([2.4, 1, 1.15])

# Загрузку обрабатываем до создания остальных виджетов проекта:
# так значения из JSON можно безопасно восстановить в session_state.
with load_col:
    with st.popover("📂 Загрузить проект", use_container_width=True):
        upload_version = st.session_state.get("_project_upload_version", 0)
        uploaded_full_project = st.file_uploader(
            "Выберите файл проекта",
            type=["json"],
            key=f"global_project_upload_{upload_version}",
        )
        if st.button(
            "Загрузить выбранный файл",
            disabled=uploaded_full_project is None,
            use_container_width=True,
        ):
            try:
                loaded_project_data = json.loads(
                    uploaded_full_project.getvalue().decode("utf-8-sig")
                )
                if not isinstance(loaded_project_data, dict):
                    raise ValueError("Содержимое файла должно быть JSON-объектом.")
                _apply_project_data(loaded_project_data)
                st.session_state["_confirm_new_project"] = False
                st.rerun()
            except Exception as error:
                st.error(f"Не удалось загрузить проект: {error}")

with project_col:
    st.text_input(
        "Название проекта / скважины",
        key="gtn_project_name",
        placeholder="Введите название проекта или скважины",
    )

with save_col:
    project_snapshot = _project_state_snapshot()
    st.download_button(
        "💾 Сохранить проект",
        data=json.dumps(project_snapshot, ensure_ascii=False, indent=2),
        file_name="gtn_project.json",
        mime="application/json",
        use_container_width=True,
    )

if st.button(
    "＋ Начать новый проект",
    key="start_new_project",
    on_click=_request_new_project,
    use_container_width=True,
):
    pass

if st.session_state.get("_confirm_new_project", False):
    st.warning(
        "Создать новый пустой проект? Текущие данные будут очищены. "
        "Если они понадобятся позже, сначала сохраните проект."
    )
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        st.button(
            "Да, начать новый проект",
            key="confirm_start_new_project",
            type="primary",
            use_container_width=True,
            on_click=_confirm_start_new_project,
        )
    with cancel_col:
        st.button(
            "Отмена",
            key="cancel_start_new_project",
            use_container_width=True,
            on_click=_cancel_start_new_project,
        )

st.divider()


# -------------------------------------------------
# 4. Конструкция скважины
# -------------------------------------------------
# Восстановление параметров скважины
# после загрузки JSON-проекта

if "pending_project_parameters" in st.session_state:

    pending = st.session_state.pop(
        "pending_project_parameters"
    )

    st.session_state["total_depth"] = (
        pending["total_depth"]
    )

    st.session_state["use_absolute_marks"] = (
        pending["use_absolute_marks"]
    )

    if pending["wellhead_elevation"] is not None:
        st.session_state["wellhead_elevation"] = (
            pending["wellhead_elevation"]
        )
    else:
        st.session_state.pop(
            "wellhead_elevation",
            None
        )

    if pending["elevation_system"] is not None:
        st.session_state["elevation_system"] = (
            pending["elevation_system"]
        )
    else:
        st.session_state.pop(
            "elevation_system",
            None
        )

    st.session_state["rig_type"] = (
        pending["rig_type"]
    )

    st.session_state["well_address"] = (
        pending.get("well_address", "")
    )
    st.session_state["wellhead_x"] = (
        pending.get("wellhead_x", "")
    )
    st.session_state["wellhead_y"] = (
        pending.get("wellhead_y", "")
    )
    st.session_state["coordinate_system"] = (
        pending.get("coordinate_system", "")
    )
    st.session_state["geographic_latitude_decimal"] = pending.get("geographic_latitude_decimal", "")
    st.session_state["geographic_longitude_decimal"] = pending.get("geographic_longitude_decimal", "")
    st.session_state["geographic_latitude_dms"] = pending.get("geographic_latitude_dms", "")
    st.session_state["geographic_longitude_dms"] = pending.get("geographic_longitude_dms", "")
    for coordinate_key in (
        "geographic_latitude_degrees", "geographic_latitude_minutes", "geographic_latitude_seconds",
        "geographic_longitude_degrees", "geographic_longitude_minutes", "geographic_longitude_seconds",
    ):
        st.session_state[coordinate_key] = pending.get(coordinate_key, "")
    st.session_state["geographic_latitude_direction"] = pending.get("geographic_latitude_direction", "N")
    st.session_state["geographic_longitude_direction"] = pending.get("geographic_longitude_direction", "E")
    # Поддержка проектов, сохранённых со старым вводом DMS в одной строке.
    for prefix in ("geographic_latitude", "geographic_longitude"):
        legacy = pending.get(f"{prefix}_dms", "")
        if legacy and not st.session_state.get(f"{prefix}_degrees"):
            match = re.match(r"^\s*(\d+)°\s*(\d+)′\s*([0-9.,]+)″\s*([NSEW])\s*$", legacy)
            if match:
                st.session_state[f"{prefix}_degrees"] = match.group(1)
                st.session_state[f"{prefix}_minutes"] = match.group(2)
                st.session_state[f"{prefix}_seconds"] = match.group(3)
                st.session_state[f"{prefix}_direction"] = match.group(4)
    st.session_state["coordinate_conversion_error"] = ""

st.header("1. Исходные данные скважины")

# -------------------------------------------------
# Исходные параметры скважины
# -------------------------------------------------

with st.container():

    blank_new_project_inputs = st.session_state.get(
        "_new_project_blank_inputs", False
    )
    if not blank_new_project_inputs:
        st.session_state.setdefault("total_depth", 1500)
    total_depth = st.number_input(
        "Проектная глубина скважины, м",
        min_value=1,
        max_value=15000,
        step=1,
        value=None if blank_new_project_inputs else 1500,
        placeholder="Введите проектную глубину",
        key="total_depth"
    )

date_widget_key = (
    f"_drilling_start_date_widget_"
    f"{st.session_state.get('_project_form_generation', 0)}"
)
drilling_start_date = st.date_input(
    "Дата начала бурения",
    value=st.session_state.get("drilling_start_date"),
    key=date_widget_key,
    help="Плановая дата начала буровых работ по проекту.",
)
if drilling_start_date is None:
    st.session_state.pop("drilling_start_date", None)
else:
    st.session_state["drilling_start_date"] = drilling_start_date

rig_type = st.text_input(
    "Тип бурового станка",
    placeholder="Введите тип или марку бурового станка",
    key="rig_type"
)

# -------------------------------------------------

def parse_dms_coordinate(value, coordinate_kind):
    """Преобразует запись градусов, минут и секунд в десятичные градусы."""
    text = str(value or "").strip().upper()
    if not text:
        raise ValueError("Поле координаты пустое.")

    pattern = (
        r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*(?:°|D)?\s*"
        r"(?:(\d+(?:[.,]\d+)?)\s*(?:['′]|M)?\s*)?"
        r"(?:(\d+(?:[.,]\d+)?)\s*(?:[\"″]|S)?\s*)?"
        r"([NSEWСЮВЗ])?\s*$"
    )
    match = re.match(pattern, text)
    if not match:
        raise ValueError("Используйте формат, например: 55° 45′ 12″ N.")

    degrees = float(match.group(1).replace(",", "."))
    minutes = float((match.group(2) or "0").replace(",", "."))
    seconds = float((match.group(3) or "0").replace(",", "."))
    hemisphere = match.group(4)

    if minutes >= 60 or seconds >= 60:
        raise ValueError("Минуты и секунды должны быть меньше 60.")

    limit = 90 if coordinate_kind == "latitude" else 180
    if abs(degrees) > limit or (abs(degrees) == limit and (minutes or seconds)):
        raise ValueError(f"Допустимый диапазон градусов: от 0 до {limit}.")

    result = abs(degrees) + minutes / 60 + seconds / 3600
    negative = degrees < 0
    if hemisphere in ("S", "W", "Ю", "З"):
        negative = True
    elif hemisphere in ("N", "E", "С", "В"):
        negative = False
    return -result if negative else result


def decimal_to_dms(value, coordinate_kind):
    """Преобразует десятичные градусы в запись градусов, минут и секунд."""
    number = float(str(value).strip().replace(",", "."))
    limit = 90 if coordinate_kind == "latitude" else 180
    if not math.isfinite(number) or abs(number) > limit:
        raise ValueError(f"Допустимый диапазон: от {-limit} до {limit}.")

    hemisphere = (
        ("S" if number < 0 else "N") if coordinate_kind == "latitude"
        else ("W" if number < 0 else "E")
    )
    absolute = abs(number)
    degrees = int(absolute)
    minutes_full = (absolute - degrees) * 60
    minutes = int(minutes_full)
    seconds = round((minutes_full - minutes) * 60, 2)
    if seconds >= 60:
        seconds = 0
        minutes += 1
    if minutes >= 60:
        minutes = 0
        degrees += 1
    return f"{degrees}° {minutes:02d}′ {seconds:05.2f}″ {hemisphere}"


def _coordinate_component(key, default="0"):
    value = str(st.session_state.get(key, default) or default).strip().replace(",", ".")
    return float(value)


def convert_dms_to_decimal():
    try:
        for prefix, coordinate_kind, direction_key in (
            ("geographic_latitude", "latitude", "geographic_latitude_direction"),
            ("geographic_longitude", "longitude", "geographic_longitude_direction"),
        ):
            degrees = _coordinate_component(f"{prefix}_degrees")
            minutes = _coordinate_component(f"{prefix}_minutes")
            seconds = _coordinate_component(f"{prefix}_seconds")
            limit = 90 if coordinate_kind == "latitude" else 180
            if minutes < 0 or minutes >= 60 or seconds < 0 or seconds >= 60:
                raise ValueError("Минуты и секунды должны быть в диапазоне от 0 до 60.")
            if degrees < 0 or degrees > limit or (degrees == limit and (minutes or seconds)):
                raise ValueError(f"Допустимый диапазон градусов: от 0 до {limit}.")
            decimal_value = degrees + minutes / 60 + seconds / 3600
            if st.session_state.get(direction_key) in ("S", "W"):
                decimal_value = -decimal_value
            st.session_state[f"{prefix}_decimal"] = f"{decimal_value:.8f}"
        st.session_state["coordinate_conversion_error"] = ""
    except (ValueError, TypeError) as error:
        st.session_state["coordinate_conversion_error"] = str(error)


def convert_decimal_to_dms():
    try:
        for prefix, coordinate_kind, direction_key in (
            ("geographic_latitude", "latitude", "geographic_latitude_direction"),
            ("geographic_longitude", "longitude", "geographic_longitude_direction"),
        ):
            value = str(st.session_state.get(f"{prefix}_decimal", "")).strip()
            if not value:
                for part in ("degrees", "minutes", "seconds"):
                    st.session_state[f"{prefix}_{part}"] = ""
                continue
            number = float(value.replace(",", "."))
            limit = 90 if coordinate_kind == "latitude" else 180
            if not math.isfinite(number) or abs(number) > limit:
                raise ValueError(f"Допустимый диапазон: от {-limit} до {limit}.")
            st.session_state[direction_key] = (
                ("S" if number < 0 else "N") if coordinate_kind == "latitude"
                else ("W" if number < 0 else "E")
            )
            absolute = abs(number)
            degrees = int(absolute)
            minutes_full = (absolute - degrees) * 60
            minutes = int(minutes_full)
            seconds = round((minutes_full - minutes) * 60, 2)
            if seconds >= 60:
                seconds = 0
                minutes += 1
            if minutes >= 60:
                minutes = 0
                degrees += 1
            st.session_state[f"{prefix}_degrees"] = str(degrees)
            st.session_state[f"{prefix}_minutes"] = f"{minutes:02d}"
            st.session_state[f"{prefix}_seconds"] = f"{seconds:05.2f}"
        st.session_state["coordinate_conversion_error"] = ""
    except (ValueError, TypeError) as error:
        st.session_state["coordinate_conversion_error"] = str(error)

with st.expander("Местоположение и координаты скважины", expanded=False):
    # Адрес и координаты скважины
    # -------------------------------------------------

    well_address = st.text_input(
        "Адрес скважины",
        placeholder="Введите адрес или местоположение скважины",
        key="well_address"
    )

    st.markdown("**Координаты устья скважины**")

    coord_col1, coord_col2, coord_col3 = st.columns(3)

    with coord_col1:
        wellhead_x = st.text_input(
            "X",
            placeholder="Координата X",
            key="wellhead_x"
        )

    with coord_col2:
        wellhead_y = st.text_input(
            "Y",
            placeholder="Координата Y",
            key="wellhead_y"
        )

    with coord_col3:
        coordinate_system = st.text_input(
            "Система координат",
            placeholder="Например, МСК или WGS 84",
            key="coordinate_system"
        )

    st.markdown("**Географические координаты (WGS 84)**")
    st.caption(
        "Для удобства градусы, минуты и секунды вводятся в отдельные небольшие поля. "
        "Направление координаты выбирается отдельно."
    )

    geo_col1, geo_col2 = st.columns(2)

    with geo_col1:
        st.markdown("**Десятичные градусы**")
        st.text_input("Широта, °", placeholder="55.75583333", key="geographic_latitude_decimal")
        st.text_input("Долгота, °", placeholder="37.61730000", key="geographic_longitude_decimal")
        st.button("Десятичные → градусы, минуты, секунды", key="convert_decimal_to_dms", on_click=convert_decimal_to_dms)

    with geo_col2:
        st.markdown("**Градусы, минуты, секунды**")
        st.caption("Широта")
        lat_d, lat_m, lat_s, lat_dir = st.columns([1.2, 1, 1.2, 0.9])
        with lat_d:
            st.text_input("°", placeholder="55", key="geographic_latitude_degrees")
        with lat_m:
            st.text_input("′", placeholder="45", key="geographic_latitude_minutes")
        with lat_s:
            st.text_input("″", placeholder="21.00", key="geographic_latitude_seconds")
        with lat_dir:
            st.selectbox("N/S", ["N", "S"], key="geographic_latitude_direction")
        st.caption("Долгота")
        lon_d, lon_m, lon_s, lon_dir = st.columns([1.2, 1, 1.2, 0.9])
        with lon_d:
            st.text_input("°", placeholder="37", key="geographic_longitude_degrees")
        with lon_m:
            st.text_input("′", placeholder="37", key="geographic_longitude_minutes")
        with lon_s:
            st.text_input("″", placeholder="02.00", key="geographic_longitude_seconds")
        with lon_dir:
            st.selectbox("E/W", ["E", "W"], key="geographic_longitude_direction")
        st.button("Градусы, минуты, секунды → десятичные", key="convert_dms_to_decimal", on_click=convert_dms_to_decimal)

    if st.session_state.get("coordinate_conversion_error"):
        st.error(st.session_state["coordinate_conversion_error"])

# -------------------------------------------------
# Абсолютная отметка устья
# -------------------------------------------------

with st.expander(
    "Абсолютные отметки и система высот",
    expanded=False
):

    use_absolute_marks = st.checkbox(
        "Использовать абсолютную отметку устья",
        value=False,
        key="use_absolute_marks",
        help="Включите, когда потребуется пересчитать глубины в абсолютные отметки."
    )

    # Отметку устья можно заполнить заранее. Само наличие значения
    # не включает пересчёт — он выполняется только по флажку выше.
    col1, col2 = st.columns(2)

    with col1:

        blank_new_project_inputs = st.session_state.get(
            "_new_project_blank_inputs", False
        )
        wellhead_elevation = st.number_input(
            "Абсолютная отметка устья, м",
            value=None if blank_new_project_inputs else 185.0,
            placeholder="Введите отметку устья",
            step=0.1,
            format="%.2f",
            key="wellhead_elevation"
        )

    with col2:

        elevation_system = st.selectbox(
            "Система высот",
            [
                "Балтийская система высот (БСВ)",
                "Местная система высот",
                "Другая / не указана"
            ],
            key="elevation_system"
        )

st.divider()


# Навигация GTN Calculator — Metro UI

if "gtn_active_section" not in st.session_state:
    st.session_state["gtn_active_section"] = "geology"

st.markdown("""
<style>

/* Единый спокойный фон приложения с ненавязчивым геологическим паттерном. */
.stApp,
[data-testid="stAppViewContainer"] {
    background-color: var(--background-color);
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='190' height='190' viewBox='0 0 190 190'%3E%3Cg fill='none' stroke='%238b9b91' stroke-opacity='.105' stroke-width='1.35' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M18 28l9-13 9 13-9 13z M27 15v26 M18 28h18'/%3E%3Cpath d='M103 18c-8 12-13 18-13 25a13 13 0 0 0 26 0c0-7-5-13-13-25z'/%3E%3Cpath d='M23 111l25-9 19 8-24 10z M23 111v17l20 9v-17 M43 120l24-10v17l-24 10'/%3E%3Cpath d='M125 105l7-15 7 15-7 15z M132 90v30 M125 105h14 M153 111l8-17 8 17-8 17z'/%3E%3Cpath d='M91 157h35 M96 150h25 M101 143h15 M108 132v11 M103 132h10'/%3E%3Cpath d='M23 174l10-17 10 17 M28 166h10 M33 157v-8 M29 149h8'/%3E%3C/g%3E%3C/svg%3E");
    background-repeat: repeat;
    background-attachment: fixed;
}

/* Единый фон для всех рабочих карточек: интервалы, слои,
   фильтровые участки и другие раскрывающиеся блоки. */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: color-mix(in srgb, var(--secondary-background-color) 84%, white 16%) !important;
    border-color: color-mix(in srgb, var(--text-color) 16%, transparent) !important;
    border-radius: 12px !important;
}

[data-testid="stExpander"] {
    background: color-mix(in srgb, var(--secondary-background-color) 78%, white 22%) !important;
    border: 1px solid color-mix(in srgb, var(--text-color) 18%, transparent) !important;
    border-radius: 12px !important;
    overflow: hidden;
}

/* Важно окрашивать и внутреннюю область раскрытого блока,
   а не только его рамку и заголовок. */
[data-testid="stExpander"] > details,
[data-testid="stExpander"] > details[open],
[data-testid="stExpander"] > details > div,
[data-testid="stExpander"] > details > div > div,
[data-testid="stExpander"] [data-testid="stExpanderDetails"],
[data-testid="stExpander"] .stExpanderDetails {
    background-color: color-mix(in srgb, var(--secondary-background-color) 72%, white 28%) !important;
    background-image: none !important;
    border-radius: 10px;
}

/* Содержимое открытой карточки не должно просвечивать фоном приложения. */
[data-testid="stExpander"] [data-testid="stExpanderDetails"] > div,
[data-testid="stExpander"] [data-testid="stExpanderDetails"] [data-testid="stVerticalBlock"] {
    background-color: transparent !important;
}

[data-testid="stExpander"] details > summary {
    background: color-mix(in srgb, var(--secondary-background-color) 72%, white 28%) !important;
    border-radius: 10px;
}

[data-testid="stExpander"] details > summary:hover {
    background: color-mix(in srgb, var(--secondary-background-color) 64%, white 36%) !important;
}

/* Не закрашиваем таблицы, редакторы и печатные области сплошным фоном. */
[data-testid="stDataFrame"],
[data-testid="stTable"],
[data-testid="stPlotlyChart"] {
    background: transparent;
}

.gtn-tile-caption {
    text-align: center;
    color: #64748B;
    font-size: 14px;
    min-height: 42px;
    padding: 8px 4px;
}

/* Общие параметры плиток */
.st-key-nav_construction button,
.st-key-nav_operations button,
.st-key-nav_geology button,
.st-key-nav_gtn_builder button {
    height: 100px !important;
    min-height: 100px !important;
    width: 100% !important;
    padding: 12px !important;
    border-radius: 12px !important;
    font-size: 19px !important;
    font-weight: 700 !important;
    color: #263238 !important;
    white-space: normal !important;
    line-height: 1.3 !important;
}

/* Цвета */
.st-key-nav_construction button {
    background-color: #A8D5A2 !important;
    border: 2px solid #8FBE89 !important;
}

.st-key-nav_operations button {
    background-color: #A6A9AF !important;
    border: 2px solid #92969D !important;
}

.st-key-nav_geology button {
    background-color: #C8A989 !important;
    border: 2px solid #B99A79 !important;
}

.st-key-nav_gtn_builder button {
    background-color: #9BB8D3 !important;
    border: 2px solid #829FBA !important;
}

/* Наведение */
.st-key-nav_construction button:hover,
.st-key-nav_operations button:hover,
.st-key-nav_geology button:hover,
.st-key-nav_gtn_builder button:hover {
    filter: brightness(1.07);
    transform: translateY(-2px);
}

/* Тематические иконки внутри плиток */
.st-key-nav_construction button,
.st-key-nav_operations button,
.st-key-nav_geology button,
.st-key-nav_gtn_builder button {
    position: relative !important;
    padding-left: 62px !important;
    text-align: center !important;
}

.st-key-nav_construction button::before,
.st-key-nav_operations button::before,
.st-key-nav_geology button::before,
.st-key-nav_gtn_builder button::before {
    position: absolute;
    left: 18px;
    top: 50%;
    transform: translateY(-50%);
    font-size: 32px;
    line-height: 1;
}

.st-key-nav_construction button::before {
    content: "🏗️";
}

.st-key-nav_operations button::before {
    content: "⚙️";
}

.st-key-nav_geology button::before {
    content: "🪨";
}

.st-key-nav_gtn_builder button::before {
    content: "📄";
}
</style>
""", unsafe_allow_html=True)

tile1, tile2, tile3, tile4 = st.columns(4, gap="medium")

with tile1:
    if st.button(
        "Геология",
        key="nav_geology",
        use_container_width=True
    ):
        save_casing_widget_state()
        st.session_state["gtn_active_section"] = "geology"
        st.rerun()
    st.markdown(
        '<div class="gtn-tile-caption">Слои · Стратиграфия · Литология</div>',
        unsafe_allow_html=True
    )

with tile2:
    if st.button(
        "Конструкция скважины",
        key="nav_construction",
        use_container_width=True
    ):
        save_casing_widget_state()
        st.session_state["gtn_active_section"] = "construction"
        st.rerun()
    st.markdown(
        '<div class="gtn-tile-caption">Бурение · Колонны · Фильтры · Геометрия</div>',
        unsafe_allow_html=True
    )

with tile3:
    if st.button(
        "Технологические операции",
        key="nav_operations",
        use_container_width=True
    ):
        save_casing_widget_state()
        st.session_state["gtn_active_section"] = "operations"
        st.rerun()
    st.markdown(
        '<div class="gtn-tile-caption">Последовательность · Инструмент · Время</div>',
        unsafe_allow_html=True
    )

with tile4:
    if st.button(
        "Конструктор ГТН",
        key="nav_gtn_builder",
        use_container_width=True
    ):
        save_casing_widget_state()
        st.session_state["gtn_active_section"] = "gtn_builder"
        st.rerun()
    st.markdown(
        '<div class="gtn-tile-caption">Структура · Таблицы · Вывод документа</div>',
        unsafe_allow_html=True
    )

st.divider()

if st.session_state["gtn_active_section"] == "gtn_builder":
    render_gtn_builder()

if st.session_state["gtn_active_section"] == "construction":
    st.header("3. Конструкция скважины")
    # -------------------------------------------------
    # Независимый конструктор интервалов бурения
    # -------------------------------------------------

    st.markdown("""
    <style>
    /* Карточки раскрывающихся блоков */
    div[data-testid="stExpander"] {
        border: 1px solid color-mix(in srgb, var(--text-color) 18%, transparent);
        border-radius: 12px;
        overflow: hidden;
        margin-bottom: 12px;
        background: color-mix(in srgb, var(--secondary-background-color) 78%, white 22%) !important;
    }

    div[data-testid="stExpander"] details,
    div[data-testid="stExpander"] details[open],
    div[data-testid="stExpander"] div[data-testid="stExpanderDetails"],
    div[data-testid="stExpander"] .stExpanderDetails {
        background: color-mix(in srgb, var(--secondary-background-color) 78%, white 22%) !important;
    }

    div[data-testid="stExpander"] summary {
        padding: 14px 18px;
        font-size: 17px;
        font-weight: 700;
        background: color-mix(in srgb, var(--secondary-background-color) 76%, white 24%);
    }

    div[data-testid="stExpander"] summary:hover {
        background: color-mix(in srgb, var(--secondary-background-color) 68%, white 32%);
    }

    div[data-testid="stExpander"] div[data-testid="stExpanderDetails"] {
        padding: 12px 18px 16px;
    }

    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div style="
        padding: 16px 20px;
        border-left: 5px solid #A8D5A2;
        border-radius: 10px;
        background: rgba(168, 213, 162, 0.10);
        margin-bottom: 16px;
    ">
        <div style="font-size: 21px; font-weight: 700;">
            Интервалы бурения
        </div>
        <div style="font-size: 13px; opacity: 0.75; margin-top: 5px;">
            Способ бурения, инструмент и глубины каждого прохода
        </div>
    </div>
    """, unsafe_allow_html=True)

    drilling_methods = [
        "Роторное бурение долотом",
        "Колонковое бурение",
        "Ударно-канатное бурение",
        "Шнековое бурение",
        "Ударно-вращательное бурение",
        "Комбинированное бурение",
        "Другой способ",
    ]
    drilling_tools = cfg.get("tool_catalog", {}).get("drilling", [])
    coring_tools = cfg.get("tool_catalog", {}).get("coring", [])
    bit_sizes_catalog = cfg.get("bit_sizes", {})
    available_bit_sizes = sorted({
        *(
            float(bit)
            for sizes in bit_sizes_catalog.values()
            for bit in sizes
        ),
        *(
            float(bit)
            for tool in drilling_tools
            for bit in tool.get("sizes_mm", [])
        )
    })

    # Инициализация интервалов
    if "drilling_intervals" not in st.session_state:
        st.session_state["drilling_intervals"] = []

    if "next_drilling_id" not in st.session_state:
        st.session_state["next_drilling_id"] = 1



    # Формируем актуальные данные
    drilling_results = []

    for i, item in enumerate(
        st.session_state["drilling_intervals"]
    ):

        drill_id = item["id"]

        with st.expander(
            f"Интервал бурения №{i + 1}",
            expanded=False
        ):

            pass_name = st.text_input(
                "Название прохода",
                value=item["pass_name"],
                key=f"drill_name_{drill_id}"
            )


            col1, col2 = st.columns(2)

            with col1:
                drill_from = st.number_input(
                    "Начало бурения, м",
                    min_value=0.0,
                    max_value=15000.0,
                    value=float(item["from_m"]),
                    step=1.0,
                    key=f"drill_from_{drill_id}"
                )

            with col2:
                drill_to = st.number_input(
                    "Конец бурения, м",
                    min_value=0.0,
                    max_value=15000.0,
                    value=min(
                        float(item["to_m"]),
                        15000.0
                    ),
                    step=1.0,
                    key=f"drill_to_{drill_id}"
                )

            saved_method = item.get("drilling_method") or "Роторное бурение долотом"
            if saved_method == "Вращательное бурение сплошным забоем с промывкой":
                saved_method = "Роторное бурение долотом"
            method_index = drilling_methods.index(saved_method) if saved_method in drilling_methods else 0
            interval_method = st.selectbox(
                "Способ бурения",
                options=drilling_methods,
                index=method_index,
                key=f"drill_method_{drill_id}",
            )

            is_coring = interval_method == "Колонковое бурение"
            previous_method = item.get("drilling_method") or saved_method
            saved_bit = (
                item.get("bit_mm")
                if previous_method == interval_method
                or (previous_method == "Вращательное бурение сплошным забоем с промывкой" and interval_method == "Роторное бурение долотом")
                else None
            )
            bit_mm = None
            tool_type = "crown" if is_coring else "bit"
            tool_label = "коронки" if is_coring else "долота"

            if is_coring:
                crown_names = {tool["id"]: tool["name"] for tool in coring_tools}
                crown_ids = list(crown_names)
                saved_crown_id = item.get("coring_tool_id")
                if saved_crown_id not in crown_ids and crown_ids:
                    saved_crown_id = crown_ids[0]
                crown_index = crown_ids.index(saved_crown_id) if saved_crown_id in crown_ids else 0
                coring_tool_id = st.selectbox(
                    "Тип коронки",
                    options=crown_ids,
                    index=crown_index,
                    format_func=lambda value: crown_names.get(value, value),
                    key=f"drill_coring_tool_{drill_id}",
                )
                selected_coring_tool = next((tool for tool in coring_tools if tool["id"] == coring_tool_id), {})
                available_tool_sizes = sorted(float(size) for size in selected_coring_tool.get("sizes_mm", []))
            else:
                coring_tool_id = None
                available_tool_sizes = available_bit_sizes

            bit_options = ["Выбрать типоразмер"] + available_tool_sizes + ["Свой диаметр"]
            if saved_bit in available_tool_sizes:
                bit_default_index = bit_options.index(saved_bit)
            elif saved_bit is not None:
                bit_default_index = bit_options.index("Свой диаметр")
            else:
                bit_default_index = 0

            bit_selection = st.selectbox(
                f"Типоразмер {tool_label}, мм",
                options=bit_options,
                index=bit_default_index,
                format_func=lambda value: f"{value:g} мм" if isinstance(value, (int, float)) else value,
                key=f"drill_bit_{drill_id}_{'coring' if is_coring else 'drilling'}",
            )
            if bit_selection == "Свой диаметр":
                bit_mm = st.number_input(
                    f"Свой диаметр {tool_label}, мм",
                    min_value=0.0,
                    value=float(saved_bit or 0.0),
                    step=0.1,
                    key=f"drill_custom_bit_{drill_id}_{'coring' if is_coring else 'drilling'}",
                )
            elif isinstance(bit_selection, (int, float)):
                bit_mm = float(bit_selection)

            # Проверка интервала


            # Проверка интервала
            if drill_to <= drill_from:

                st.warning(
                    "Конец интервала должен быть больше начала."
                )

            elif total_depth is not None and drill_to > float(total_depth):

                st.warning(
                    "Интервал выходит за проектную глубину скважины."
                )

            elif bit_mm is None or bit_mm <= 0:

                st.warning(
                    f"Выберите типоразмер {tool_label} или введите свой."
                )

            else:

                st.success(
                    f"Интервал: {drill_from:g}–{drill_to:g} м. "
                    f"{'Коронка' if is_coring else 'Долото'}: {bit_mm:g} мм."
                )

            drilling_results.append({
                "id": drill_id,
                "pass_name": pass_name,
                "from_m": float(drill_from),
                "to_m": float(drill_to),
                "drilling_method": interval_method,
                "tool_type": tool_type,
                "coring_tool_id": coring_tool_id,
                "bit_mm": bit_mm
            })

            if confirm_delete_button(
                key=f"drill_delete_{drill_id}",
                label=f"интервал бурения {drill_from:g}–{drill_to:g} м",
                button_label="🗑 Удалить этот интервал",
            ):
                st.session_state["drilling_intervals"] = [
                    x for x in st.session_state["drilling_intervals"]
                    if x["id"] != drill_id
                ]
                st.rerun()

            st.divider()

    # Сохраняем актуальные данные
    st.session_state["drilling_intervals"] = drilling_results

    # -------------------------------------------------
    # ФОРМИРОВАНИЕ ПРОЕКТНОЙ ГЕОМЕТРИИ GTN
    # -------------------------------------------------

    project_operations = []
    geometry_profile = None

    valid_for_geometry = bool(drilling_results)

    for item in drilling_results:

        if (
            item["bit_mm"] is None
            or item["from_m"] < 0
            or item["to_m"] <= item["from_m"]
            or total_depth is None
            or item["to_m"] > float(total_depth)
        ):
            valid_for_geometry = False
            break

    ordered_drilling = sorted(
        drilling_results,
        key=lambda item: item["from_m"]
    )

    if valid_for_geometry:

        for index, item in enumerate(ordered_drilling):

            project_operations.append(
                ProjectOperation(
                    id=str(item["id"]),
                    sequence=index + 1,
                    operation_type="drilling",
                    from_m=float(item["from_m"]),
                    to_m=float(item["to_m"]),
                    tool_type=item.get("tool_type", "bit"),
                    tool_diameter_mm=float(item["bit_mm"])
                )
            )

        try:

            geometry_profile = build_project_geometry_profile(
                project_operations
            )

            st.session_state["gtn_project_operations"] = (
                project_operations
            )

            st.session_state["gtn_geometry_profile"] = (
                geometry_profile
            )

        except ValueError as error:

            geometry_profile = None

            st.session_state.pop(
                "gtn_geometry_profile",
                None
            )

            st.warning(
                f"Проектная геометрия пока не сформирована: {error}"
            )

    else:

        st.session_state.pop(
            "gtn_geometry_profile",
            None
        )

        st.session_state.pop(
            "gtn_project_operations",
            None
        )

    # Кнопка добавления нового интервала бурения
    st.divider()

    if st.button(
        "➕ Добавить интервал бурения",
        use_container_width=True
    ):
        intervals = st.session_state["drilling_intervals"]

        if intervals:
            last_id = intervals[-1]["id"]

            default_from = float(
                st.session_state.get(
                    f"drill_to_{last_id}",
                    intervals[-1]["to_m"]
                )
            )
        else:
            default_from = 0.0


        new_id = st.session_state["next_drilling_id"]

        existing_names = {
            str(item.get("pass_name", "")).strip()
            for item in intervals
        }

        pass_number = 1

        while f"Проход {pass_number}" in existing_names:
            pass_number += 1

        st.session_state["drilling_intervals"].append({
            "id": new_id,
            "pass_name": f"Проход {pass_number}",
            "from_m": default_from,
            "to_m": min(
                default_from + 100.0,
                float(total_depth)
            ) if total_depth is not None else default_from + 100.0,
            "drilling_method": "Роторное бурение долотом",
            "tool_type": "bit",
            "coring_tool_id": None,
            "bit_mm": None
        })


        st.session_state["next_drilling_id"] += 1

        st.rerun()

    # Проверка пересечений
    for i, first in enumerate(drilling_results):

        for second in drilling_results[i + 1:]:

            if (
                first["from_m"] < second["to_m"]
                and second["from_m"] < first["to_m"]
            ):
                st.warning(
                    f"Пересечение интервалов "
                    f"«{first['pass_name']}» и "
                    f"«{second['pass_name']}». "
                    "Проверьте, не являются ли они "
                    "повторными проходами."
                )

    st.divider()

    st.markdown("""
    <div style="
        padding: 16px 20px;
        border-left: 5px solid #A6A9AF;
        border-radius: 10px;
        background: rgba(166, 169, 175, 0.12);
        margin: 20px 0 16px 0;
    ">
        <div style="font-size: 21px; font-weight: 700;">
            Обсадные колонны
        </div>
        <div style="font-size: 13px; opacity: 0.75; margin-top: 5px;">
            Типоразмеры, соединения, интервалы установки и масса
        </div>
    </div>
    """, unsafe_allow_html=True)

    # -------------------------------------------------
    # ЕДИНЫЙ РАСЧЁТ И ПРОВЕРКА ГЕОМЕТРИЧЕСКОГО ПРОФИЛЯ СКВАЖИНЫ
    # -------------------------------------------------

    geometry_profile = None
    geometry_error = None

    if drilling_results:

        try:

            if any(
                item.get("bit_mm") is None
                for item in drilling_results
            ):
                raise ValueError(
                    "Не для всех интервалов выбраны диаметры инструмента."
                )

            ordered_drilling = sorted(
                drilling_results,
                key=lambda item: item["from_m"]
            )

            project_operations = []

            for sequence, item in enumerate(
                ordered_drilling,
                start=1
            ):

                project_operations.append(
                    ProjectOperation(
                        id=str(item["id"]),
                        sequence=sequence,
                        operation_type="drilling",
                        from_m=float(item["from_m"]),
                        to_m=float(item["to_m"]),
                        tool_type=item.get("tool_type", "bit"),
                        tool_diameter_mm=float(item["bit_mm"])
                    )
                )

            geometry_profile = build_project_geometry_profile(
                project_operations
            )

            st.success(
                "Проектная геометрия скважины проверена. "
                "Профиль сформирован успешно."
            )

            st.subheader("Итоговый геометрический профиль")

            geometry_df = pd.DataFrame([
                {
                    "Начало, м": item["from_m"],
                    "Конец, м": item["to_m"],
                    "Диаметр ствола, мм": item["diameter_mm"]
                }
                for item in geometry_profile
            ])

            st.dataframe(
                geometry_df,
                use_container_width=True,
                hide_index=True
            )

        except ValueError as e:

            geometry_error = str(e)

            st.error(
                f"Ошибка проектной геометрии: {geometry_error}"
            )

    # -------------------------------------------------
    # Карточный конструктор обсадных колонн
    # -------------------------------------------------

    st.caption("Каждая обсадная колонна настраивается отдельно.")

    # Инициализация списка колонн
    if "casing_cards" not in st.session_state:
        st.session_state["casing_cards"] = []

    if "next_casing_id" not in st.session_state:
        st.session_state["next_casing_id"] = 1


    # Список для передачи существующим расчётам
    casing_rows = []

    # Получаем типоразмеры из config.json
    casing_standards = cfg.get(
        "casing_standards", {}
    ).get("diameters", {})

    diameter_options = sorted(
        [int(x) for x in casing_standards.keys()],
        reverse=True
    )

    # Группы прочности получаем из config.json
    strength_group_options = cfg.get(
        "casing_catalog", {}
    ).get("strength_groups", [])


    # Доступные длины обсадных труб
    pipe_length_options = [
        float(length)
        for length in cfg.get(
            "pipe_lengths", {}
        ).get("available_m", [])
    ]

    # Предпочтительный порядок раскладки
    pipe_distribution = cfg.get(
        "pipe_lengths", {}
    ).get("default_distribution", "both")

    # Названия соединений для интерфейса
    # Типы соединений для интерфейса
    connection_type_options = [
        "Не выбрано",
        "Муфтовое",
        "Замковое",
        "Сварное",
        "Резьбовое"
    ]

    # Соответствие пользовательских типов
    # существующим внутренним типам расчётного ядра
    connection_type_mapping = {
        "Муфтовое": "coupling",
        "Замковое": "couplingless",
        "Сварное": "couplingless",
        "Резьбовое": "couplingless"
    }

    # Список типов колонн берём из config.json
    casing_type_options = cfg.get(
        "casing_types",
        CASING_TYPES
    )


    for index, casing in enumerate(
        st.session_state["casing_cards"]
    ):

        casing_id = casing["id"]
        prefix = f"casing_{casing_id}"

        # После перехода на другую вкладку Streamlit может очистить
        # состояние скрытых виджетов. Восстанавливаем его из данных карточки.
        for saved_key, saved_value in casing.get("values", {}).items():
            # Не восстанавливаем состояние кнопок действий: Streamlit
            # запрещает задавать значение widget-key для st.button.
            if saved_key.endswith("_delete"):
                continue
            if saved_key not in st.session_state:
                st.session_state[saved_key] = saved_value

        with st.expander(
            f"Обсадная колонна №{index + 1}",
            expanded=False
        ):

            st.markdown("""
            <div style="
                padding: 10px 14px;
                border-radius: 8px;
                background: rgba(166, 169, 175, 0.13);
                border-left: 4px solid #A6A9AF;
                font-weight: 700;
                margin-bottom: 12px;
            ">
                Основные параметры колонны
            </div>
            """ , unsafe_allow_html=True)
            col1, col2 = st.columns(2)

            # Левая колонка
            with col1:

                casing_type = st.selectbox(
                    "Тип колонны",
                    options=casing_type_options,
                    key=f"{prefix}_type"
                )

                st.session_state.setdefault(f"{prefix}_from", 0.0)
                from_m = st.number_input(
                    "Начало интервала, м",
                    min_value=0.0,
                    step=1.0,
                    key=f"{prefix}_from"
                )

                material_source = st.selectbox(
                    "Материал и нормативный каталог",
                    options=[
                        "Сталь — ГОСТ 632-80",
                        "НПВХ / НПВХ-М — ГОСТ Р 71495-2024",
                        "Сталь — ГОСТ 31446-2017",
                        "Нержавеющая сталь — ГОСТ 9940-81 / ГОСТ 9941-2022"
                    ],
                    key=f"{prefix}_material_source"
                )

                material_id = None
                standard_id = None
                product_type = "casing_pipe"
                catalog_table_id = None
                catalog_thread_label = None
                material_designation = None
                strength_type = None
                steel_grade = None
                strength_group = None

                if ("ГОСТ 632" in material_source):
                    diameter_choices = diameter_options
                    od_mm = st.selectbox(
                        "Наружный диаметр, мм",
                        options=diameter_choices,
                        format_func=lambda x: f"{x} мм",
                        key=f"{prefix}_od"
                    )
                    # Для legacy-каталога группа прочности выбирается
                    # в правой колонке вместе с параметрами соединения.
                    pipe_lengths_choices = pipe_length_options

                else:
                    if material_source.startswith("НПВХ"):
                        material_id = "upvc"
                    elif material_source.startswith("Нержавеющая"):
                        material_id = "stainless_steel"
                    else:
                        material_id = "steel"
                    standards = casing_material_catalog.get_standards(material_id)
                    standard_options = {item["designation"]: item["id"] for item in standards}
                    standard_label = st.selectbox(
                        "Нормативный документ",
                        options=list(standard_options.keys()),
                        key=f"{prefix}_standard"
                    )
                    standard_id = standard_options[standard_label]

                    if material_id == "steel":
                        product_label = st.selectbox(
                            "Тип изделия",
                            options=["Обсадная труба", "Насосно-компрессорная труба"],
                            key=f"{prefix}_product_type"
                        )
                        product_type = (
                            "casing_pipe"
                            if product_label == "Обсадная труба"
                            else "tubing"
                        )
                    elif material_id == "upvc":
                        product_type = "casing_pipe"
                        material_designation = st.selectbox(
                            "Исполнение материала",
                            options=["НПВХ", "НПВХ-М"],
                            key=f"{prefix}_material_designation"
                        )
                        thread_tables = {
                            "Трубная резьба": "table-1",
                            "Трапецеидальная резьба": "table-3",
                            "Коническая упорная резьба": "table-5"
                        }
                        catalog_thread_label = st.selectbox(
                            "Резьбовое исполнение",
                            options=list(thread_tables.keys()),
                            key=f"{prefix}_upvc_thread"
                        )
                        catalog_table_id = thread_tables[catalog_thread_label]
                    else:
                        product_type = "casing_pipe"

                    if material_id == "stainless_steel":
                        diameter_choices = sorted({
                            float(item["od_mm"])
                            for item in casing_material_catalog.get_stainless_pairs(
                                standard_id
                            )
                        })
                    else:
                        diameter_choices = casing_material_catalog.get_diameters(
                            standard_id, product_type, catalog_table_id
                        )
                    od_mm = st.selectbox(
                        "Наружный диаметр, мм",
                        options=diameter_choices,
                        format_func=lambda x: f"{x:g} мм",
                        key=f"{prefix}_od"
                    )
                    pipe_lengths_choices = (
                        [1.0, 2.0, 3.0, 4.0]
                        if material_id == "upvc"
                        else pipe_length_options
                    )

                if material_id in {"upvc", "stainless_steel"}:
                    # Для НПВХ и нержавеющей стали длины выбираются
                    # после выбора конкретного типоразмера.
                    pipe_lengths_m = []
                else:
                    st.session_state.setdefault(f"{prefix}_lengths", list(pipe_lengths_choices))
                    pipe_lengths_m = st.multiselect(
                        "Доступные длины труб, м",
                        options=pipe_lengths_choices,
                        format_func=lambda x: f"{x:g} м",
                        key=f"{prefix}_lengths"
                    )


            # Получаем допустимые толщины выбранного диаметра
            if ("ГОСТ 632" in material_source):
                pipe_options = casing_standards[str(int(od_mm))]
                wall_options = [
                    float(item["wall_mm"])
                    for item in pipe_options
                ]
            elif material_id == "stainless_steel":
                wall_options = casing_material_catalog.get_stainless_wall_thicknesses(
                    standard_id, od_mm
                )
            else:
                wall_options = casing_material_catalog.get_wall_thicknesses(
                    standard_id, product_type, od_mm, catalog_table_id
                )

            # Правая колонка
            with col2:

                st.session_state.setdefault(f"{prefix}_to", 0.0)
                to_m = st.number_input(
                    "Конец интервала, м",
                    min_value=0.0,
                    step=1.0,
                    key=f"{prefix}_to"
                )

                wall_mm = st.selectbox(
                    "Толщина стенки, мм",
                    options=wall_options,
                    format_func=lambda x: f"{x:.2f} мм",
                    key=f"{prefix}_wall"
                )

                coupling_weight_kg = None
                pipe_mass_by_length_kg = {}
                mass_basis = None
                weight_kg_m = None
                catalog_end_finish = None
                catalog_connection = None
                connection_execution = None

                if ("ГОСТ 632" in material_source):
                    strength_group = st.selectbox(
                        "Группа прочности",
                        options=strength_group_options,
                        key=f"{prefix}_steel"
                    )
                    steel_grade = st.text_input(
                        "Марка стали по сертификату (если указана)",
                        key=f"{prefix}_steel_grade_certificate",
                        help=(
                            "ГОСТ 632-80 задаёт требования к группе прочности, "
                            "но не устанавливает единственную марку стали. "
                            "Укажите марку из сертификата изготовителя; поле можно оставить пустым."
                        )
                    ).strip() or None
                    connection_type_display = st.selectbox(
                        "Тип соединения",
                        options=connection_type_options,
                        key=f"{prefix}_connection"
                    )
                    connection_type = connection_type_mapping.get(
                        connection_type_display
                    )
                else:
                    matching_catalog_rows = []
                    for table in casing_material_catalog.get_tables(
                        standard_id, product_type
                    ):
                        if catalog_table_id and table["id"] != catalog_table_id:
                            continue
                        for item in table.get("rows", []):
                            if (
                                float(item["od_mm"]) == float(od_mm)
                                and float(item["wall_mm"]) == float(wall_mm)
                            ):
                                matching_catalog_rows.append((table, item))

                    if material_id == "stainless_steel":
                        stainless_standard = casing_material_catalog.get_standard(
                            standard_id
                        )
                        grade_options = casing_material_catalog.get_stainless_grades(
                            standard_id, od_mm, wall_mm
                        )
                        grade_by_name = {
                            item["designation"]: item
                            for item in grade_options
                        }
                        steel_grade = st.selectbox(
                            "Марка нержавеющей стали",
                            options=list(grade_by_name.keys()),
                            key=f"{prefix}_stainless_grade"
                        )
                        density = float(
                            grade_by_name[steel_grade]["density_g_cm3"]
                        )
                        weight_kg_m = (
                            math.pi / 1000.0
                            * (float(od_mm) - float(wall_mm))
                            * float(wall_mm)
                            * density
                        )
                        mass_basis = (
                            f"{standard_label}: расчётная масса по геометрии "
                            "и плотности выбранной марки стали"
                        )
                        selected_pair = next(
                            (
                                item for item in casing_material_catalog.get_stainless_pairs(
                                    standard_id, od_mm
                                )
                                if math.isclose(
                                    float(item["wall_mm"]),
                                    float(wall_mm),
                                    abs_tol=0.001
                                )
                            ),
                            None
                        )
                        if selected_pair:
                            max_catalog_length = float(
                                selected_pair["max_measured_length_m"]
                            )
                            st.caption(
                                "Максимальная мерная длина по таблице 1: "
                                f"{max_catalog_length:g} м."
                            )
                            stainless_length_options = [
                                float(length)
                                for length in pipe_length_options
                                if float(length) <= max_catalog_length
                            ]
                            st.session_state.setdefault(f"{prefix}_lengths", list(stainless_length_options))
                            pipe_lengths_m = st.multiselect(
                                "Доступные длины труб, м",
                                options=stainless_length_options,
                                format_func=lambda x: f"{x:g} м",
                                key=f"{prefix}_lengths"
                            )
                            if selected_pair.get("availability_status") == "after_equipment_mastering":
                                st.warning(
                                    "Стандарт отмечает этот типоразмер как подлежащий "
                                    "изготовлению после освоения оборудования."
                                )
                        connection_type_options_stainless = [
                            "Резьбовое",
                            "Муфтовое",
                            "Сварное",
                            "Безмуфтовое",
                            "Специальное заводское",
                            "Другое"
                        ]
                        connection_type_display = st.selectbox(
                            "Тип соединения",
                            options=connection_type_options_stainless,
                            key=f"{prefix}_stainless_connection"
                        )
                        if connection_type_display == "Другое":
                            connection_execution = st.text_input(
                                "Уточнение типа соединения",
                                key=f"{prefix}_stainless_connection_other"
                            )
                        else:
                            connection_execution = st.text_input(
                                "Исполнение / обозначение соединения (если известно)",
                                key=f"{prefix}_stainless_connection_execution"
                            )
                        connection_type = (
                            "coupling"
                            if connection_type_display == "Муфтовое"
                            else "couplingless"
                        )
                        if connection_type == "coupling":
                            st.session_state.setdefault(f"{prefix}_stainless_coupling_mass", 0.0)
                            coupling_mass_input = st.number_input(
                                "Масса одной муфты, кг",
                                min_value=0.0,
                                step=0.1,
                                key=f"{prefix}_stainless_coupling_mass"
                            )
                            coupling_weight_kg = (
                                float(coupling_mass_input)
                                if coupling_mass_input > 0
                                else None
                            )
                            if coupling_weight_kg is None:
                                st.warning(
                                    "Для полного расчёта массы укажите массу муфты. "
                                    "Без неё масса соединений не будет учтена."
                                )
                        else:
                            st.caption(
                                "Масса соединения отдельно не добавляется. "
                                "Если у заводского исполнения есть значимая масса, "
                                "её следует учитывать по данным изготовителя."
                            )
                        st.info(
                            f"{standard_label} распространяется на трубы общего назначения, "
                            "а не устанавливает обсадное исполнение для водозаборных скважин. "
                            "Проверьте сочетание диаметра и стенки по таблице 1; "
                            "прочерки и промежуточные размеры требуют согласования изготовителя и потребителя."
                        )
                    elif material_id == "steel":
                        steel_grade_options = casing_material_catalog.get_allowed_strength_groups(
                            standard_id, product_type, od_mm, wall_mm
                        )
                        strength_group = st.selectbox(
                            "Группа прочности",
                            options=steel_grade_options,
                            key=f"{prefix}_steel"
                        )
                        steel_grade = st.text_input(
                            "Марка стали по сертификату (если указана)",
                            key=f"{prefix}_steel_grade_certificate",
                            help=(
                                "ГОСТ 31446-2017 нормирует химический состав "
                                "и механические свойства по группе прочности и типу, "
                                "но не задаёт универсальный список марок стали. "
                                "Укажите обозначение из документа изготовителя; поле можно оставить пустым."
                            )
                        ).strip() or None
                        if strength_group == "N80":
                            strength_type = st.selectbox(
                                "Тип группы N80",
                                options=["1", "Q"],
                                key=f"{prefix}_strength_type"
                            )
                        elif strength_group == "L80":
                            strength_type = st.selectbox(
                                "Тип группы L80",
                                options=["1", "9Cr", "13Cr"],
                                key=f"{prefix}_strength_type"
                            )
                        finish_options = casing_material_catalog.get_allowed_end_finishes(
                            standard_id, product_type, od_mm, wall_mm, strength_group
                        )
                        finish_code = finish_options[0] if finish_options else ""

                        row_for_mass = matching_catalog_rows[0][1] if matching_catalog_rows else {}
                        if product_type == "tubing":
                            mass_choices = row_for_mass.get("connection_masses_kg_m", {})
                            connection_letters = {
                                "NU": "N",
                                "EU": "U",
                                "НКТН": "K",
                                "НКТВ": "H",
                                "НКМ": "C"
                            }
                            allowed_mass_connections = [
                                name for name in mass_choices
                                if connection_letters.get(name) in finish_code
                            ]
                            connection_labels = {
                                "NU": "NU",
                                "EU": "EU",
                                "НКТН": "НКТН",
                                "НКТВ": "НКТВ",
                                "НКМ": "НКМ"
                            }
                            if "P" in finish_code:
                                connection_labels["Без резьбы"] = "P"
                            available_connections = allowed_mass_connections + (
                                ["Без резьбы"] if "P" in finish_code else []
                            )
                            if available_connections:
                                catalog_connection = st.selectbox(
                                    "Резьбовое исполнение",
                                    options=available_connections,
                                    key=f"{prefix}_catalog_connection"
                                )
                                catalog_end_finish = connection_labels[catalog_connection]
                                weight_kg_m = (
                                    float(mass_choices[catalog_connection])
                                    if catalog_connection in mass_choices
                                    else None
                                )
                            else:
                                weight_kg_m = None
                                st.warning(
                                    "Для выбранной группы прочности в таблице "
                                    "нет доступного исполнения соединения."
                                )
                        else:
                            casing_finish_labels = {
                                "P": "Без резьбы",
                                "S": "SC",
                                "L": "LC",
                                "B": "BC",
                                "M": "ОТТМ",
                                "T": "ОТТГ"
                            }
                            allowed_finish_letters = [
                                letter for letter in casing_finish_labels
                                if letter in finish_code
                            ]
                            catalog_end_finish = st.selectbox(
                                "Отделка концов по ГОСТ",
                                options=allowed_finish_letters,
                                format_func=lambda value: casing_finish_labels[value],
                                key=f"{prefix}_catalog_end_finish"
                            )
                            weight_kg_m = (
                                float(row_for_mass["weight_kg_m"])
                                if row_for_mass.get("weight_kg_m") is not None
                                and catalog_end_finish != "P"
                                else None
                            )
                        if weight_kg_m is not None:
                            weight_kg_m *= casing_material_catalog.get_mass_correction_factor(
                                standard_id, strength_group, strength_type
                            )
                        mass_basis = "ГОСТ 31446-2017: справочная масса трубы с резьбой и муфтой"
                    else:
                        selected_table, selected_catalog_row = matching_catalog_rows[0]
                        assembled_lengths = selected_catalog_row.get("assembled_length_mm", [])
                        mass_values = selected_catalog_row.get("mass_by_length_kg", [])
                        pipe_mass_by_length_kg = {
                            float(length_mm) / 1000.0: float(mass)
                            for length_mm, mass in zip(assembled_lengths, mass_values)
                            if mass is not None
                        }
                        allowed_lengths = sorted(pipe_mass_by_length_kg)
                        st.session_state.setdefault(f"{prefix}_upvc_lengths", list(allowed_lengths))
                        pipe_lengths_m = st.multiselect(
                            "Длины труб по ГОСТ, м",
                            options=allowed_lengths,
                            format_func=lambda x: f"{x:g} м",
                            key=f"{prefix}_upvc_lengths"
                        )
                        st.caption(
                            "Доступные длины ограничены типоразмерами "
                            "и справочными массами выбранной строки ГОСТ."
                        )
                        weight_kg_m = (
                            sum(
                                mass / length
                                for length, mass in pipe_mass_by_length_kg.items()
                            ) / len(pipe_mass_by_length_kg)
                            if pipe_mass_by_length_kg else None
                        )
                        catalog_end_finish = selected_table.get("thread_type")
                        mass_basis = "ГОСТ Р 71495-2024: масса изделия с резьбой по монтажной длине"
                    connection_type_display = "Нормативное резьбовое исполнение"
                    connection_type = "couplingless"
                    st.caption(
                        "Используется справочная масса изделия по выбранной таблице ГОСТ. "
                        "Отдельная масса муфты повторно не добавляется."
                    )

                # Получаем справочник соединений
                casing_catalog = cfg.get("casing_catalog", {})
                connection_designs = casing_catalog.get(
                    "connection_designs", []
                )
                coupling_catalog = casing_catalog.get(
                    "couplings", []
                )


                if ("ГОСТ 632" in material_source) and connection_type_display == "Резьбовое":

                    threaded_designs = []

                    for item in connection_designs:
                        if item.get("user_type_id") != "threaded":
                            continue

                        if not item.get("coupling_required"):
                            threaded_designs.append(item)
                            continue

                        has_coupling = any(
                            coupling.get("design_id") == item["id"]
                            and int(coupling.get("od_mm", 0)) == int(od_mm)
                            for coupling in coupling_catalog
                        )

                        if has_coupling:
                            threaded_designs.append(item)

                    if threaded_designs:
                        design_names = {
                            item["name"]: item
                            for item in threaded_designs
                        }

                        selected_design_name = st.selectbox(
                            "Исполнение резьбы",
                            options=list(design_names.keys()),
                            key=f"{prefix}_thread_design"
                        )

                        selected_design = design_names[selected_design_name]

                        connection_type = selected_design.get(
                            "internal_connection_type"
                        )


                        if selected_design.get("coupling_required"):

                            execution = st.selectbox(
                                "Исполнение муфты",
                                options=["А", "Б"],
                                key=f"{prefix}_coupling_execution"
                            )

                            matching_couplings = [
                                item for item in coupling_catalog
                                if item.get("design_id") == selected_design["id"]
                                and int(item.get("od_mm", 0)) == int(od_mm)
                            ]

                            if matching_couplings:
                                coupling_data = matching_couplings[0]

                                special_mass = coupling_data.get(
                                    "special_mass_a_kg"
                                )

                                if (
                                    execution == "А"
                                    and special_mass is not None
                                ):
                                    coupling_variant = st.selectbox(
                                        "Конструкция муфты",
                                        options=[
                                            "Обычная",
                                            "Специальная"
                                        ],
                                        key=f"{prefix}_coupling_variant"
                                    )

                                    if coupling_variant == "Специальная":
                                        coupling_weight_kg = float(
                                            special_mass
                                        )
                                    else:
                                        coupling_weight_kg = float(
                                            coupling_data["mass_a_kg"]
                                        )
                                else:
                                    mass_key = (
                                        "mass_a_kg"
                                        if execution == "А"
                                        else "mass_b_kg"
                                    )

                                    coupling_weight_kg = coupling_data.get(
                                        mass_key
                                    )

                                if coupling_weight_kg is not None:
                                    st.metric(
                                        "Масса одной муфты, кг",
                                        f"{coupling_weight_kg:.1f}"
                                    )
                                else:
                                    st.warning(
                                        "Масса выбранного исполнения отсутствует."
                                    )

                            else:
                                coupling_weight_kg = None
                                st.warning(
                                    "Нет данных о массе муфты для этого диаметра."
                                )


                        else:
                            coupling_weight_kg = None
                            st.info(
                                "ТБО: обычная муфта не применяется."
                            )

                    else:
                        st.warning(
                            f"Для диаметра {od_mm} мм "
                            "нет доступных резьбовых исполнений."
                        )


                elif ("ГОСТ 632" in material_source) and connection_type_display == "Муфтовое":

                    connection_type = "coupling"

                    st.session_state.setdefault(f"{prefix}_manual_coupling_mass", 0.0)
                    coupling_weight_input = st.number_input(
                        "Масса одной муфты, кг",
                        min_value=0.0,
                        step=0.1,
                        key=f"{prefix}_manual_coupling_mass"
                    )

                    if coupling_weight_input > 0:
                        coupling_weight_kg = float(
                            coupling_weight_input
                        )

                        st.caption(
                            "Используется введённая пользователем масса."
                        )
                    else:
                        coupling_weight_kg = None

                        st.warning(
                            "Введите массу муфты для расчёта "
                            "полной массы колонны."
                        )

                st.markdown("**Параметры цементирования**")
                st.session_state.setdefault(f"{prefix}_cement_enabled", True)
                cement_enabled = st.checkbox(
                    "Цементирование колонны",
                    key=f"{prefix}_cement_enabled"
                )

                if cement_enabled:
                    st.session_state.setdefault(f"{prefix}_cement", 0.0)
                    cement_to = st.number_input(
                        "Глубина подъёма цемента, м",
                        min_value=0.0,
                        step=1.0,
                        key=f"{prefix}_cement"
                    )
                    st.caption(
                        "Цементирование выполняется от башмака колонны вверх до заданной глубины."
                    )
                else:
                    cement_to = None
                    st.caption(
                        "Цементирование отключено. Колонна сохраняется в конструкции, "
                        "но объём цемента для неё не рассчитывается."
                    )

            # Проверка обсадной колонны относительно интервалов бурения

            drilling_check_errors = []
            valid_drilling_intervals = []
            overlap_parts = []
            tolerance = 0.001

            for drill in drilling_results:

                if (
                    drill["bit_mm"] is not None
                    and drill["to_m"] > drill["from_m"]
                    and drill["to_m"] <= float(total_depth) + tolerance
                ):
                    valid_drilling_intervals.append(drill)

            if to_m <= from_m:

                drilling_check_errors.append(
                    "Конец интервала колонны должен быть "
                    "глубже начала."
                )

            elif to_m > float(total_depth):

                drilling_check_errors.append(
                    "Колонна выходит за проектную глубину скважины."
                )

            else:

                # Определяем интервал бурения,
                # в котором находится башмак колонны

                shoe_sections = [
                    drill
                    for drill in valid_drilling_intervals
                    if (
                        drill["from_m"] < to_m - tolerance
                        and drill["to_m"] >= to_m - tolerance
                    )
                ]

                shoe_section = None

                if not shoe_sections:

                    drilling_check_errors.append(
                        f"Башмак колонны на глубине {to_m:g} м "
                        "не соответствует ни одному интервалу бурения."
                    )

                elif len(shoe_sections) > 1:

                    drilling_check_errors.append(
                        "Башмак колонны находится в зоне "
                        "пересекающихся интервалов бурения. "
                        "Необходимо уточнить конструкцию ствола."
                    )

                else:

                    shoe_section = shoe_sections[0]

                    # Проверяем положение начала колонны

                    if (
                        from_m >
                        shoe_section["from_m"] + tolerance
                    ):

                        drilling_check_errors.append(
                            f"Начало колонны {from_m:g} м "
                            f"глубже допустимой отметки "
                            f"{shoe_section['from_m']:g} м. "
                            "По принятому правилу колонна должна "
                            "перекрывать предыдущий интервал бурения."
                        )

                # Проверяем диаметр ствола
                # на всей длине обсадной колонны


                for drill in valid_drilling_intervals:

                    overlap_from = max(
                        from_m,
                        drill["from_m"]
                    )

                    overlap_to = min(
                        to_m,
                        drill["to_m"]
                    )

                    if overlap_to > overlap_from + tolerance:

                        overlap_parts.append({
                            "from_m": overlap_from,
                            "to_m": overlap_to,
                            "bit_mm": drill["bit_mm"],
                            "pass_name": drill["pass_name"]
                        })

                overlap_parts.sort(
                    key=lambda x: x["from_m"]
                )

                current_depth = from_m

                for part in overlap_parts:

                    if part["from_m"] > current_depth + tolerance:

                        drilling_check_errors.append(
                            f"Нет данных о бурении на участке "
                            f"{current_depth:g}–"
                            f"{part['from_m']:g} м."
                        )

                    elif part["from_m"] < current_depth - tolerance:

                        drilling_check_errors.append(
                            f"Перекрытие интервалов бурения "
                            f"на глубине около "
                            f"{part['from_m']:g} м. "
                            "Диаметр ствола неоднозначен."
                        )

                    if part["bit_mm"] <= float(od_mm):

                        drilling_check_errors.append(
                            f"На участке {part['from_m']:g}–"
                            f"{part['to_m']:g} м диаметр инструмента "
                            f"{part['bit_mm']:g} мм не больше "
                            f"наружного диаметра колонны "
                            f"{od_mm} мм."
                        )

                    current_depth = max(
                        current_depth,
                        part["to_m"]
                    )

                if current_depth < to_m - tolerance:

                    drilling_check_errors.append(
                        f"Нет данных о бурении на участке "
                        f"{current_depth:g}–{to_m:g} м."
                    )

                # Дополнительная проверка по единому геометрическому профилю

                if geometry_profile is not None:

                    try:
                        validate_casing_compatibility(
                            geometry_profile=geometry_profile,
                            from_m=float(from_m),
                            to_m=float(to_m),
                            casing_outer_diameter_mm=float(od_mm)
                        )

                    except ValueError as e:
                        drilling_check_errors.append(
                            f"Проверка проектной геометрии: {e}"
                        )

                else:
                    drilling_check_errors.append(
                        "Не сформирован корректный геометрический "
                        "профиль скважины."
                    )

                # Отображаем результат проверки

                if drilling_check_errors:

                    st.error(
                        "Обсадная колонна не прошла проверку "
                        "совместимости со стволом:"
                    )

                    for error in drilling_check_errors:
                        st.warning(error)

                else:

                    st.success(
                        "Проверка совместимости пройдена. "
                        "Диаметр ствола больше наружного диаметра "
                        "колонны на всей длине установки."
                    )

            if overlap_parts:
                st.caption("Участки бурения для этой колонны:")

                for part in overlap_parts:
                    st.write(
                        f"{part['from_m']:g}–{part['to_m']:g} м | "
                        f"Инструмент: {part['bit_mm']:g} мм | "
                        f"{part['pass_name']}"
                    )           

            # Получаем массу из выбранного нормативного каталога.
            # Legacy-справочник сохраняет прежний механизм.
            if ("ГОСТ 632" in material_source):
                selected_pipe = next(
                    item
                    for item in pipe_options
                    if float(item["wall_mm"]) == float(wall_mm)
                )
                weight_kg_m = float(selected_pipe["weight_kg_m"])

            if weight_kg_m is None and not pipe_mass_by_length_kg:
                st.warning(
                    "Для выбранного сочетания норматив не содержит "
                    "справочной массы. Геометрия будет доступна, "
                    "но расчёт массы этой колонны будет пропущен."
                )


            # Геометрический внутренний диаметр
            id_mm = float(od_mm) - 2 * float(wall_mm)

            st.markdown("""
            <div style="
                padding: 10px 14px;
                border-radius: 8px;
                background: rgba(168, 213, 162, 0.12);
                border-left: 4px solid #A8D5A2;
                font-weight: 700;
                margin: 18px 0 12px 0;
            ">
                Расчётные характеристики трубы
            </div>
            """, unsafe_allow_html=True)

            # Отображаем рассчитанные характеристики
            metric_col1, metric_col2 = st.columns(2)

            with metric_col1:
                mass_metric_label = (
                    "Средняя справочная масса, кг/м"
                    if pipe_mass_by_length_kg
                    else "Масса трубы, кг/м"
                )
                st.metric(
                    mass_metric_label,
                    f"{weight_kg_m:.2f}" if weight_kg_m is not None else "Нет данных"
                )
                if pipe_mass_by_length_kg:
                    st.caption(
                        "В расчёте массы учитывается отдельное нормативное значение "
                        "для каждой выбранной длины трубы."
                    )

            with metric_col2:
                st.metric(
                    "Расчётный внутренний диаметр, мм",
                    f"{id_mm:.1f}"
                )

            # Сохраняем параметры в прежнем формате

            # Сохраняем параметры колонны
            # и фактические участки бурения

            casing_rows.append({
                "id": casing_id,
                "type": casing_type,
                "from_m": from_m,
                "to_m": to_m,
                "od_mm": od_mm if od_mm > 0 else None,
                "wall_mm": wall_mm if wall_mm > 0 else None,
                "steel_grade": steel_grade or None,
                "material_id": material_id,
                "material_designation": material_designation,
                "standard_id": standard_id,
                "product_type": product_type,
                "strength_group": strength_group,
                "strength_type": strength_type,
                "end_finish": catalog_end_finish,
                "catalog_connection": catalog_connection,
                "mass_basis": mass_basis,
                "pipe_mass_by_length_kg": pipe_mass_by_length_kg,
                "connection_type_display": connection_type_display,
                "connection_execution": connection_execution,
                "connection_type": connection_type,
                "pipe_lengths_m": pipe_lengths_m,
                "weight_kg_m": weight_kg_m,
                "coupling_weight_kg": coupling_weight_kg,
                "cement_enabled": cement_enabled,
                "cement_to": cement_to,

                # Фактические участки ствола
                "drilling_sections": [
                    {
                        "from_m": part["from_m"],
                        "to_m": part["to_m"],
                        "bit_mm": part["bit_mm"],
                        "pass_name": part["pass_name"]
                    }
                    for part in overlap_parts
                ],

                # Результат проверки совместимости
                "drilling_check_valid": (
                    len(drilling_check_errors) == 0
                )
            })


            st.divider()

            if confirm_delete_button(
                key=f"{prefix}_delete",
                label="эту обсадную колонну",
                button_label="🗑 Удалить эту колонну",
            ):

                st.session_state["casing_cards"] = [
                    item
                    for item in st.session_state["casing_cards"]
                    if item["id"] != casing_id
                ]

                st.rerun()

    # Кнопка добавления новой обсадной колонны
    st.divider()

    if st.button(
        "➕ Добавить обсадную колонну",
        use_container_width=True
    ):
        new_id = st.session_state["next_casing_id"]

        st.session_state["casing_cards"].append({
            "id": new_id
        })

        st.session_state["next_casing_id"] += 1
        st.rerun()

    # -------------------------------------------------
    # ПРОВЕРКА ОБСАДНЫХ КОЛОНН ПО ИТОГОВОЙ ГЕОМЕТРИИ
    # -------------------------------------------------

    for casing in casing_rows:

        if geometry_error is not None:

            casing["drilling_check_valid"] = False
            casing["geometry_check_error"] = geometry_error

            continue

        if geometry_profile is None:

            casing["drilling_check_valid"] = False
            casing["geometry_check_error"] = (
                "Геометрический профиль не сформирован."
            )

            continue

        try:

            validate_casing_compatibility(
                geometry_profile=geometry_profile,
                from_m=float(casing["from_m"]),
                to_m=float(casing["to_m"]),
                casing_outer_diameter_mm=float(casing["od_mm"])
            )

            casing["geometry_check_error"] = None

        except ValueError as e:

            casing["drilling_check_valid"] = False
            casing["geometry_check_error"] = str(e)

            st.error(
                f"Ошибка геометрической совместимости "
                f"колонны «{casing['type']}»: {e}"
            )

    # Формируем DataFrame для старых расчётов
    casings_columns = [
        "type",
        "from_m",
        "to_m",
        "od_mm",
        "wall_mm",
        "steel_grade",
        "material_id",
        "material_designation",
        "standard_id",
        "product_type",
        "strength_group",
        "strength_type",
        "end_finish",
        "catalog_connection",
        "mass_basis",
        "pipe_mass_by_length_kg",
        "connection_type",
        "pipe_lengths_m",
        "weight_kg_m",
        "coupling_weight_kg",
        "cement_enabled",
        "cement_to",
        "drilling_sections",
        "drilling_check_valid"
    ]

    # Сохраняем конструкцию в общем состоянии приложения:
    # геологический разрез может строиться в другом разделе Streamlit,
    # где локальная переменная casing_rows недоступна.
    st.session_state["casing_rows"] = casing_rows

    casings_df = pd.DataFrame(
        casing_rows,
        columns=casings_columns
    )

    if not casing_rows:
        st.info(
            "Добавьте обсадную колонну, "
            "чтобы начать проектирование."
        )

    # -------------------------------------------------
    # Конструктор фильтров скважины
    # -------------------------------------------------

    st.markdown("""
<div style="
    border-left: 5px solid #35A853;
    padding: 10px 15px;
    margin: 20px 0 16px 0;
">
    <div style="font-size: 21px; font-weight: 700;">
        Фильтровая часть скважины
    </div>
    <div style="font-size: 13px; opacity: 0.75; margin-top: 5px;">
        Фильтры и отстойники, интервалы установки и способы выполнения работ
    </div>
</div>
""", unsafe_allow_html=True)

    FILTER_TYPES = {
        "perforated": "Дырчатый",
        "screen": "Сетчатый",
        "slotted": "Щелевой",
        "open_hole": "Открытый ствол"
    }

    SECTION_TYPES = {
        "filter": "Фильтр",
        "sump": "Отстойник"
    }

    PERFORATION_METHODS = {
        "cumulative": "Кумулятивная перфорация в скважине",
        "mechanical": "Механическая перфорация",
        "factory": "Заводская перфорация",
        "none": "Не применяется",
        "other": "Другой способ"
    }

    if "well_filters" not in st.session_state:
        st.session_state["well_filters"] = []

    if "next_filter_id" not in st.session_state:
        st.session_state["next_filter_id"] = 1

    for filter_item in st.session_state["well_filters"]:
        if "id" not in filter_item:
            filter_item["id"] = st.session_state["next_filter_id"]
            st.session_state["next_filter_id"] += 1
        else:
            st.session_state["next_filter_id"] = max(
                st.session_state["next_filter_id"],
                int(filter_item["id"]) + 1
            )

    filter_data = []

    st.caption(
        "Задайте интервалы установки фильтров и отстойников. "
        "Расположение относительно обсадных колонн "
        "определяется автоматически."
    )

    for i, filter_item in enumerate(
        st.session_state["well_filters"]
    ):
        filter_id = filter_item["id"]
        prefix = f"filter_{filter_id}"

        section_type_key = f"section_type_{filter_id}"

        # Стабильный заголовок: динамические глубины и тип участка
        # меняли идентификатор expander при rerun и сворачивали карточку.
        with st.expander(
            f"Фильтровый участок №{i + 1}",
            expanded=False
        ):

            # Назначение участка и глубины
            col_type, col_from, col_to = st.columns([1.2, 1, 1])

            with col_type:
                section_type = st.selectbox(
                    "Назначение участка",
                    options=list(SECTION_TYPES.keys()),
                    format_func=lambda x: SECTION_TYPES[x],
                    index=list(SECTION_TYPES.keys()).index(
                        filter_item.get("section_type", "filter")
                    ),
                    key=section_type_key
                )

            depth_limit = (
                float(total_depth) if total_depth is not None else None
            )

            with col_from:
                from_default = float(filter_item.get("from_m") or 0.0)
                if depth_limit is not None:
                    from_default = min(from_default, depth_limit)

                from_m = st.number_input(
                    "Начало, м",
                    min_value=0.0,
                    max_value=depth_limit,
                    value=from_default,
                    step=10.0,
                    key=f"filter_from_{filter_id}"
                )

            with col_to:
                to_default = float(filter_item.get("to_m") or 0.0)
                if depth_limit is not None:
                    to_default = min(to_default, depth_limit)

                to_m = st.number_input(
                    "Конец, м",
                    min_value=0.0,
                    max_value=depth_limit,
                    value=to_default,
                    step=10.0,
                    key=f"filter_to_{filter_id}"
                )

            selected_types = []
            perforation_method = "none"
            installation_method = ""
            catalog_standard_id = None
            catalog_table_id = None
            catalog_od_mm = None
            catalog_wall_mm = None
            slot_width_mm = None
            min_flow_section_mm2 = None
            min_slots_per_plane = None
            total_slot_length_mm = None
            effective_area_percent = None
            mesh_type = filter_item.get("mesh_type")
            mesh_cell_size_mm = filter_item.get("mesh_cell_size_mm")
            perforation_holes_per_m = filter_item.get("perforation_holes_per_m")
            slot_length_mm = filter_item.get("slot_length_mm")
            slots_per_m = filter_item.get("slots_per_m")
            slot_orientation = filter_item.get("slot_orientation", "vertical")

            if section_type == "filter":

                st.markdown("**Параметры конструкции**")

                col1, col2 = st.columns(2)

                with col1:
                    filter_types_key = f"filter_types_{filter_id}"

                    if filter_types_key not in st.session_state:
                        st.session_state[filter_types_key] = (
                            filter_item.get("filter_types", ["screen"])
                        )

                    selected_types = st.multiselect(
                        "Конструкция фильтра",
                        options=list(FILTER_TYPES.keys()),
                        format_func=lambda x: FILTER_TYPES[x],
                        key=filter_types_key
                    )

                with col2:
                    perforation_method = st.selectbox(
                        "Способ перфорации",
                        options=list(PERFORATION_METHODS.keys()),
                        format_func=lambda x: PERFORATION_METHODS[x],
                        index=list(PERFORATION_METHODS.keys()).index(
                            filter_item.get("perforation_method", "none")
                        ),
                        key=f"filter_perforation_{filter_id}"
                    )

                installation_method = st.text_input(
                    "Метод установки / выполнения работ",
                    value=filter_item.get("installation_method", ""),
                    key=f"filter_installation_{filter_id}",
                    placeholder="Например: перфорация после спуска колонны"
                )

                if "screen" in selected_types:
                    st.markdown("**Параметры сетчатого фильтра**")
                    mesh_type = st.text_input(
                        "Тип сетки",
                        value=filter_item.get("mesh_type") or "",
                        key=f"{prefix}_mesh_type",
                        placeholder="Например: галунного плетения"
                    )
                    mesh_cell_size_mm = st.number_input(
                        "Размер ячейки, мм",
                        min_value=0.0,
                        value=float(filter_item.get("mesh_cell_size_mm") or 0.0),
                        step=0.01,
                        format="%.3f",
                        key=f"{prefix}_mesh_cell_size_mm"
                    )
                    mesh_cell_size_mm = mesh_cell_size_mm or None
                    mesh_type = mesh_type.strip() or None

                if "perforated" in selected_types:
                    st.markdown("**Параметры дырчатого фильтра**")
                    perforation_holes_per_m = st.number_input(
                        "Количество отверстий на погонный метр, шт./м",
                        min_value=0,
                        value=int(filter_item.get("perforation_holes_per_m") or 0),
                        step=10,
                        key=f"{prefix}_perforation_holes_per_m"
                    )
                    perforation_holes_per_m = perforation_holes_per_m or None

                if "slotted" in selected_types:
                    slot_orientation = st.selectbox(
                        "Ориентация щелей на схеме",
                        options=["vertical", "horizontal"],
                        format_func=lambda value: "Вертикальные" if value == "vertical" else "Горизонтальные",
                        index=0 if filter_item.get("slot_orientation", "vertical") == "vertical" else 1,
                        key=f"{prefix}_slot_orientation"
                    )
                    st.markdown("**Нормативные параметры щелевого фильтра**")
                    catalog_options = [
                        "Не использовать нормативный каталог",
                        "НПВХ / НПВХ-М — ГОСТ Р 71495-2024"
                    ]
                    catalog_key = f"{prefix}_catalog_source"
                    if catalog_key not in st.session_state:
                        st.session_state[catalog_key] = (
                            catalog_options[1]
                            if filter_item.get("catalog_standard_id") == "gost-r-71495-2024"
                            else catalog_options[0]
                        )
                    catalog_choice = st.selectbox(
                        "Материал и норматив",
                        options=catalog_options,
                        key=catalog_key
                    )

                    if catalog_choice == catalog_options[1]:
                        catalog_standard_id = "gost-r-71495-2024"
                        thread_tables = {
                            "Трубная резьба R/Rp": "table-2",
                            "Трапецеидальная резьба TR": "table-4",
                            "Упорная коническая резьба K": "table-6"
                        }
                        saved_table = filter_item.get("catalog_table_id")
                        saved_thread = next(
                            (
                                label for label, table_id in thread_tables.items()
                                if table_id == saved_table
                            ),
                            next(iter(thread_tables))
                        )
                        thread_key = f"{prefix}_catalog_thread"
                        if thread_key not in st.session_state:
                            st.session_state[thread_key] = saved_thread
                        thread_label = st.selectbox(
                            "Резьбовое исполнение",
                            options=list(thread_tables.keys()),
                            key=thread_key
                        )
                        catalog_table_id = thread_tables[thread_label]

                        table_rows = casing_material_catalog.get_rows(
                            catalog_standard_id,
                            "slotted_filter",
                            table_id=catalog_table_id
                        )
                        diameter_options = sorted({
                            float(row["od_mm"]) for row in table_rows
                        })

                        if not diameter_options:
                            st.warning(
                                "Для выбранной резьбы нет типоразмеров "
                                "в нормативной таблице."
                            )
                            catalog_standard_id = None
                            catalog_table_id = None
                        else:
                            od_key = f"{prefix}_catalog_od_{catalog_table_id}"
                            if od_key not in st.session_state:
                                saved_od = filter_item.get("catalog_od_mm")
                                st.session_state[od_key] = (
                                    float(saved_od)
                                    if saved_od is not None and float(saved_od) in diameter_options
                                    else diameter_options[0]
                                )
                            catalog_od_mm = st.selectbox(
                                "Наружный диаметр фильтра, мм",
                                options=diameter_options,
                                format_func=lambda value: f"{value:g} мм",
                                key=od_key
                            )

                            matching_diameter_rows = [
                                row for row in table_rows
                                if float(row["od_mm"]) == float(catalog_od_mm)
                            ]
                            wall_options = sorted({
                                float(row["wall_mm"])
                                for row in matching_diameter_rows
                            })
                            wall_key = (
                                f"{prefix}_catalog_wall_{catalog_table_id}_"
                                f"{catalog_od_mm:g}"
                            )
                            if wall_key not in st.session_state:
                                saved_wall = filter_item.get("catalog_wall_mm")
                                st.session_state[wall_key] = (
                                    float(saved_wall)
                                    if saved_wall is not None and float(saved_wall) in wall_options
                                    else wall_options[0]
                                )
                            catalog_wall_mm = st.selectbox(
                                "Толщина стенки фильтра, мм",
                                options=wall_options,
                                format_func=lambda value: f"{value:g} мм",
                                key=wall_key
                            )

                            selected_row = next(
                                row for row in matching_diameter_rows
                                if float(row["wall_mm"]) == float(catalog_wall_mm)
                            )
                            unavailable_slot_widths = {
                                float(width)
                                for width in selected_row.get("unavailable_slot_width_mm", [])
                            }
                            area_by_width = {
                                float(width): (
                                    float(area) if area is not None else None
                                )
                                for width, area in zip(
                                    selected_row.get("slot_width_mm", []),
                                    selected_row.get("effective_area_by_slot_width_percent", [])
                                )
                            }
                            slot_options = [
                                (width, area)
                                for width, area in area_by_width.items()
                                if width not in unavailable_slot_widths
                            ]
                            slot_width_options = [item[0] for item in slot_options]
                            slot_key = (
                                f"{prefix}_catalog_slot_{catalog_table_id}_"
                                f"{catalog_od_mm:g}_{catalog_wall_mm:g}"
                            )
                            if slot_key not in st.session_state:
                                saved_slot = filter_item.get("slot_width_mm")
                                st.session_state[slot_key] = (
                                    float(saved_slot)
                                    if saved_slot is not None and float(saved_slot) in slot_width_options
                                    else slot_width_options[0]
                                )
                            slot_width_mm = st.selectbox(
                                "Ширина щели, мм",
                                options=slot_width_options,
                                format_func=lambda value: f"{value:g} мм",
                                key=slot_key
                            )
                            effective_area_percent = next(
                                area for width, area in slot_options
                                if width == float(slot_width_mm)
                            )
                            min_flow_section_mm2 = float(
                                selected_row["min_flow_section_mm2"]
                            )
                            min_slots_per_plane = int(
                                selected_row["min_slots_per_plane"]
                            )
                            total_slot_length_mm = (
                                float(selected_row["total_slot_length_mm"])
                                if selected_row.get("total_slot_length_mm") is not None
                                else None
                            )
                            slot_length_label = (
                                f"{total_slot_length_mm:g} мм"
                                if total_slot_length_mm is not None
                                else "не указана в таблице"
                            )
                            effective_area_label = (
                                f"{effective_area_percent:g}%"
                                if effective_area_percent is not None
                                else "не указана для этого сочетания в таблице"
                            )
                            st.caption(
                                f"По ГОСТ: минимальное проходное сечение — "
                                f"{min_flow_section_mm2:g} мм²; минимум щелей "
                                f"в одной плоскости — {min_slots_per_plane}; "
                                f"суммарная длина щелей в одной плоскости — {slot_length_label}; "
                                f"эффективная площадь — {effective_area_label}."
                            )

                    if catalog_standard_id is None:
                        slot_width_mm = st.number_input(
                            "Ширина щели, мм",
                            min_value=0.0,
                            value=float(filter_item.get("slot_width_mm") or 0.0),
                            step=0.1,
                            format="%.3f",
                            key=f"{prefix}_manual_slot_width_mm"
                        )
                        slot_width_mm = slot_width_mm or None

                    slot_length_mm = st.number_input(
                        "Длина щели, мм",
                        min_value=0.0,
                        value=float(filter_item.get("slot_length_mm") or 0.0),
                        step=1.0,
                        key=f"{prefix}_slot_length_mm"
                    )
                    slot_length_mm = slot_length_mm or None

                    slots_per_m = st.number_input(
                        "Количество щелей на погонный метр, шт./м",
                        min_value=0,
                        value=int(filter_item.get("slots_per_m") or 0),
                        step=10,
                        key=f"{prefix}_slots_per_m"
                    )
                    slots_per_m = slots_per_m or None

                    if slot_width_mm and slot_length_mm and slots_per_m:
                        open_area_cm2 = (
                            float(slot_width_mm)
                            * float(slot_length_mm)
                            * int(slots_per_m)
                            / 100.0
                        )
                        st.caption(
                            f"Суммарная площадь щелей на 1 пог. м: "
                            f"{open_area_cm2:.2f} см²."
                        )

            else:
                st.info(
                    "Отстойник не требует выбора конструкции фильтра."
                )

            description = st.text_area(
                "Примечания",
                value=filter_item.get("description", ""),
                key=f"filter_description_{filter_id}",
                height=80
            )

            # Краткая информация об интервале
            if to_m > from_m:
                st.caption(
                    f"Длина участка: {to_m - from_m:g} м"
                )
            else:
                st.warning(
                    "Конец участка должен быть глубже его начала."
                )

            st.markdown("---")

            if confirm_delete_button(
                key=f"filter_delete_{filter_id}",
                label=f"фильтровый участок {from_m:g}–{to_m:g} м",
                button_label="🗑 Удалить участок",
            ):
                st.session_state["well_filters"] = [
                    item
                    for item in st.session_state["well_filters"]
                    if item["id"] != filter_id
                ]
                st.rerun()

            filter_data.append({
                "id": filter_id,
                "section_type": section_type,
                "filter_types": selected_types,
                "from_m": from_m,
                "to_m": to_m,
                "perforation_method": perforation_method,
                "installation_method": installation_method,
                "description": description,
                "catalog_standard_id": catalog_standard_id,
                "catalog_table_id": catalog_table_id,
                "catalog_od_mm": catalog_od_mm,
                "catalog_wall_mm": catalog_wall_mm,
                "slot_width_mm": slot_width_mm,
                "min_flow_section_mm2": min_flow_section_mm2,
                "min_slots_per_plane": min_slots_per_plane,
                "total_slot_length_mm": total_slot_length_mm,
                "effective_area_percent": effective_area_percent,
                "mesh_type": mesh_type,
                "mesh_cell_size_mm": mesh_cell_size_mm,
                "perforation_holes_per_m": perforation_holes_per_m,
                "slot_length_mm": slot_length_mm,
                "slots_per_m": slots_per_m,
                "slot_orientation": slot_orientation
            })

    # Сохраняем актуальные значения
    st.session_state["well_filters"] = filter_data

    st.markdown("")

    if st.button(
        "➕ Добавить фильтровый участок",
        use_container_width=True,
    ):
        new_id = st.session_state["next_filter_id"]

        st.session_state["well_filters"].append({
            "id": new_id,
            "section_type": "filter",
            "filter_types": ["screen"],
            "from_m": 0.0,
            "to_m": 100.0,
            "perforation_method": "none",
            "installation_method": "",
            "description": "",
            "mesh_type": "",
            "mesh_cell_size_mm": None,
            "perforation_holes_per_m": None,
            "slot_length_mm": None,
            "slots_per_m": None,
            "slot_orientation": "vertical"
        })

        st.session_state["next_filter_id"] += 1
        st.rerun()

    # Проверка введённых участков
    valid_filters = []

    for i, item in enumerate(filter_data):
        try:
            filter_kwargs = {
                key: value
                for key, value in item.items()
                if key != "id"
            }

            if (
                item["section_type"] == "filter"
                and not item["filter_types"]
            ):
                raise ValueError("Не выбран тип фильтра.")

            filter_object = WellFilter(**filter_kwargs)

            if filter_object.to_m > float(total_depth):
                raise ValueError(
                    "Участок выходит за проектную глубину."
                )

            valid_item = filter_object.to_dict()
            valid_item["id"] = item["id"]

            valid_filters.append(valid_item)

        except Exception as e:
            st.warning(f"Участок №{i + 1}: {e}")

    # Расчёт массы обсадных колонн
    # -------------------------------------------------

    st.header("Расчёт массы обсадных колонн")

    mass_results = []
    mass_errors = []
    st.session_state["gtn_mass_results"] = []

    for index, row in casings_df.iterrows():

        # Пропускаем полностью пустые строки
        if row.isna().all():
            continue

        try:
            required_fields = [
                "type",
                "from_m",
                "to_m",
                "od_mm",
                "wall_mm",
                "connection_type",
                "weight_kg_m"
            ]

            missing = [
                field for field in required_fields
                if pd.isna(row[field])
            ]

            if missing:
                raise ValueError(
                    "Не заполнены обязательные поля: "
                    + ", ".join(missing)
                )

            pipe_lengths = row.get("pipe_lengths_m")

            if not isinstance(pipe_lengths, (list, tuple)) or not pipe_lengths:
                raise ValueError(
                    "Не выбраны доступные длины труб."
                )

            depth = float(row["to_m"]) - float(row["from_m"])

            connection = str(row["connection_type"])

            coupling_weight = row.get("coupling_weight_kg")

            if pd.isna(coupling_weight):
                coupling_weight = None

            pipe_mass_by_length = row.get("pipe_mass_by_length_kg")
            if not isinstance(pipe_mass_by_length, dict):
                pipe_mass_by_length = {}

            casing_string = CasingString(
                casing_type=str(row["type"]),
                od_mm=float(row["od_mm"]),
                wall_mm=float(row["wall_mm"]),
                bit_mm=None,
                depth_m=depth,
                connection_type=connection,
                pipe_lengths=pipe_lengths,
                weight_kg_m=float(row["weight_kg_m"]),
                coupling_weight_kg=coupling_weight,
                pipe_mass_by_length_kg=pipe_mass_by_length
            )

            calculator = CasingWeightCalculator(
                casing_string
            )

            result = calculator.calculate(
                distribution=pipe_distribution
            )
            # Подсчитываем количество труб каждой длины
            layout_counts = {}

            for length in result["pipe_layout_m"]:
                layout_counts[length] = (
                    layout_counts.get(length, 0) + 1
                )

            layout_summary = ", ".join(
                f"{length:g} м × {count} шт."
                for length, count in sorted(
                    layout_counts.items(),
                    reverse=True
                )
            )
            material_id_value = row.get("material_id")
            material_label = (
                str(row.get("material_designation"))
                if material_id_value == "upvc" and pd.notna(row.get("material_designation"))
                else (
                    "Сталь"
                    if material_id_value == "steel" or pd.isna(material_id_value)
                    else str(material_id_value)
                )
            )
            standard_id_value = row.get("standard_id")
            standard_label = next(
                (
                    item["designation"]
                    for item in casing_material_catalog.get_standards()
                    if item.get("id") == standard_id_value
                ),
                "ГОСТ 632-80" if pd.isna(standard_id_value) else str(standard_id_value)
            )
            strength_value = (
                str(row["strength_group"])
                if pd.notna(row.get("strength_group"))
                else "—"
            )
            if pd.notna(row.get("strength_type")):
                strength_value += " " + str(row.get("strength_type"))
            steel_grade_value = (
                str(row["steel_grade"])
                if pd.notna(row.get("steel_grade"))
                else "—"
            )

            execution_value = row.get("end_finish")
            execution_labels = {
                "pipe_r_rp": "Трубная резьба R/Rp",
                "trapezoidal_tr": "Трапецеидальная резьба TR",
                "tapered_thrust_k": "Упорная коническая резьба K",
                "P": "Без резьбы",
                "S": "SC",
                "L": "LC",
                "B": "BC",
                "M": "ОТТМ",
                "T": "ОТТГ"
            }
            execution_label = (
                execution_labels.get(str(execution_value), str(execution_value))
                if pd.notna(execution_value)
                else "—"
            )
            if pd.notna(row.get("catalog_connection")):
                execution_label += " / " + str(row.get("catalog_connection"))

            mass_results.append({
                "Колонна": str(row["type"]),
                "Материал": material_label,
                "Норматив": standard_label,
                "Исполнение": execution_label,
                "Марка стали": steel_grade_value,
                "Группа прочности": strength_value,
                "Диаметр, мм": result["od_mm"],
                "Толщина стенки, мм": result["wall_mm"],
                "Интервал, м": (
                    f"{float(row['from_m']):.1f}–"
                    f"{float(row['to_m']):.1f}"
                ),
                "Длина, м": result["depth_m"],
                "Количество труб": result["pipe_count"],
                "Раскладка труб": layout_summary,
                "Масса труб, кг": result["pipe_mass_kg"],
                "Количество муфт": result["coupling_count"],
                "Масса муфт, кг": (
                    result["total_coupling_mass_kg"]
                ),
                "Общая масса, кг": result["total_mass_kg"],
                "Расчёт завершён": (
                    "Да" if result["calculation_complete"]
                    else "Нет"
                )
            })

            if result["warning"]:
                mass_errors.append(
                    f"{row['type']}: {result['warning']}"
                )

        except Exception as e:
            mass_errors.append(
                f"Строка {index + 1}: {e}"
            )


    st.session_state["gtn_mass_results"] = mass_results

    if mass_results:

        mass_df = pd.DataFrame(mass_results)

        st.dataframe(
            mass_df,
            use_container_width=True,
            hide_index=True
        )

        complete_results = [
            item for item in mass_results
            if item["Расчёт завершён"] == "Да"
        ]

        total_mass = sum(
            item["Общая масса, кг"]
            for item in complete_results
        )

        if complete_results:
            st.metric(
                "Суммарная масса обсадных колонн",
                f"{total_mass:,.1f} кг".replace(",", " ")
            )

        if mass_errors:
            for error in mass_errors:
                st.warning(error)

    else:
        st.info(
            "Заполните параметры обсадных колонн "
            "для расчёта их массы."
        )


    # -------------------------------------------------
    # РАСЧЁТ ЦЕМЕНТИРОВАНИЯ ОБСАДНЫХ КОЛОНН
    # -------------------------------------------------

    st.divider()
    st.header("Расчёт цементирования обсадных колонн")

    st.caption(
        "Геометрический объём корректируется по кавернозности открытого ствола "
        "и отдельно заданным дополнительным потерям."
    )

    st.info(
        "Кавернозность применяется только к затрубному пространству открытого ствола. "
        "Межтрубное пространство рассчитывается геометрически. Дополнительные потери "
        "задаются отдельно и не дублируют кавернозность."
    )
    cement_results = []
    st.session_state["gtn_cement_results"] = []

    noncemented_casings = [
        row for row in casing_rows
        if not row.get("cement_enabled", True)
    ]

    if noncemented_casings:
        st.info(
            "Цементирование отключено для колонн: "
            + ", ".join(str(row.get("type", "Без названия")) for row in noncemented_casings)
            + ". Они исключены из расчёта объёма цемента."
        )

    cement_casings = [
        row for row in casing_rows
        if (
            row.get("from_m") is not None
            and row.get("od_mm") is not None
            and row.get("wall_mm") is not None
            and row.get("cement_enabled", True)
        )
    ]

    if not cement_casings:
        st.info(
            "Добавьте заполненные обсадные колонны "
            "с включённым цементированием."
        )

    elif not all(
        row.get("drilling_check_valid", False)
        for row in cement_casings
    ):
        st.warning(
            "Сначала устраните ошибки совместимости "
            "обсадных колонн с интервалами бурения."
        )

    else:
        try:
            diagnostic_depth = max(
                float(row["to_m"])
                for row in casing_rows
            )
            cement_well = Well(
                casings=casing_rows,
                total_depth=diagnostic_depth,
                filters=[]
            )
            cement_calculator = GTNCalculator(
                well=cement_well,
                geology=[],
                bit_sizes=cfg.get("bit_sizes", {}),
                cavernosity=1.0,
                safety_factor=1.0
            )
            geometric_results = (
                cement_calculator.calculate_cement_geometry_volumes()
            )

            adjustments = st.session_state.setdefault(
                "gtn_cement_adjustments", {}
            )
            geology_layers_for_cement = st.session_state.get(
                "geology_layers", []
            )
            initial_adjusted = calculate_adjusted_cement_volumes(
                geometric_results,
                geology_layers_for_cement,
                adjustments
            )

            st.subheader("Поправки по участкам цементирования")
            st.caption(
                "Для каждого участка можно оставить дополнительные потери равными нулю, "
                "задать процентную поправку или указать фактический объём потерь."
            )

            for casing_index, casing_item in enumerate(initial_adjusted["results"]):
                with st.expander(
                    f'{casing_item["col"]} · '
                    f'{casing_item["from_m"]:g}–{casing_item["to_m"]:g} м',
                    expanded=False
                ):
                    for section_index, section in enumerate(casing_item["sections"]):
                        adjustment_key = section["adjustment_key"]
                        current_adjustment = adjustments.get(adjustment_key, {})
                        mode_options = ["none", "percent", "volume"]
                        mode_labels = {
                            "none": "Без дополнительной поправки",
                            "percent": "Поправка, %",
                            "volume": "Фактические потери, м³",
                        }
                        current_mode = current_adjustment.get("mode", "none")
                        if current_mode not in mode_options:
                            current_mode = "none"
                        left, middle, right = st.columns([1.3, 1.2, 1.0])
                        space_label = (
                            "Открытый ствол"
                            if section["space_type"] == "open_hole"
                            else "Межтрубное пространство"
                        )
                        layer_label = (
                            f' · слой {section.get("geology_layer_id")}'
                            if section.get("geology_layer_id") else ""
                        )
                        with left:
                            st.markdown(
                                f'**{space_label} · {section["from_m"]:g}–'
                                f'{section["to_m"]:g} м{layer_label}**'
                            )
                            st.caption(
                                f'Геометрический объём: '
                                f'{section["geometric_volume_m3"]:.3f} м³ · '
                                f'Кавернозность: {section["cavernosity"]:.2f}'
                            )
                        with middle:
                            selected_mode = st.selectbox(
                                "Дополнительная поправка",
                                options=mode_options,
                                index=mode_options.index(current_mode),
                                format_func=lambda value: mode_labels[value],
                                key=f"cement_adjust_mode_{casing_index}_{section_index}",
                            )
                        with right:
                            adjustment_value = st.number_input(
                                "Значение",
                                min_value=0.0,
                                value=float(current_adjustment.get("value", 0.0) or 0.0),
                                step=0.5,
                                disabled=selected_mode == "none",
                                key=f"cement_adjust_value_{casing_index}_{section_index}",
                            )
                        adjustments[adjustment_key] = {
                            "mode": selected_mode,
                            "value": float(adjustment_value),
                        }

            st.session_state["gtn_cement_adjustments"] = adjustments
            adjusted_data = calculate_adjusted_cement_volumes(
                geometric_results,
                geology_layers_for_cement,
                adjustments
            )
            cement_results = adjusted_data["results"]
            st.session_state["gtn_cement_results"] = cement_results

            if not cement_results:
                st.warning(
                    "Не удалось сформировать интервалы цементирования."
                )
            else:
                summary_rows = []
                geometry_rows = []

                for item in cement_results:
                    summary_rows.append({
                        "Обсадная колонна": item["col"],
                        "Интервал цементирования, м": (
                            f'{item["from_m"]:g}–{item["to_m"]:g}'
                        ),
                        "Исходный геометрический объём, м³": round(
                            item["geometric_volume_m3"], 2
                        ),
                        "Увеличение по кавернозности, м³": round(
                            item["cavernosity_addition_m3"], 2
                        ),
                        "Дополнительные потери, м³": round(
                            item["additional_losses_m3"], 2
                        ),
                        "Итоговая потребность, м³": round(
                            item["required_volume_m3"], 2
                        )
                    })

                    for section in item["sections"]:
                        geometry_rows.append({
                            "Колонна": item["col"],
                            "От, м": round(section["from_m"], 2),
                            "До, м": round(section["to_m"], 2),
                            "Длина, м": round(section["length_m"], 2),
                            "Пространство": (
                                "Затрубное"
                                if section["space_type"] == "open_hole"
                                else "Межтрубное"
                            ),
                            "Геологический слой": section.get("geology_layer_id") or "—",
                            "Коэффициент кавернозности": round(
                                section["cavernosity"], 2
                            ),
                            "Геометрический объём, м³": round(
                                section["geometric_volume_m3"], 3
                            ),
                            "Поправка по кавернозности, м³": round(
                                section["cavernosity_addition_m3"], 3
                            ),
                            "Дополнительные потери, м³": round(
                                section["additional_losses_m3"], 3
                            ),
                            "Итого, м³": round(
                                section["required_volume_m3"], 3
                            ),
                            "Наружный диаметр, мм": round(
                                section["outer_diameter_mm"], 2
                            ),
                            "Внутренний диаметр, мм": round(
                                section["inner_diameter_mm"], 2
                            ),
                            "Предыдущая колонна": (
                                section["previous_casing"] or "—"
                            ),
                            "Диаметр инструмента, мм": (
                                round(section["bit_mm"], 2)
                                if section["bit_mm"] is not None
                                else "—"
                            )
                        })

                st.subheader("Сводная таблица цементирования")
                st.dataframe(
                    pd.DataFrame(summary_rows),
                    use_container_width=True,
                    hide_index=True
                )
                st.caption(
                    "Для более точного расчёта заполните в разделе «Геология» "
                    "коэффициент кавернозности, степень трещиноватости, "
                    "гидрогеологическую роль и водоносность слоёв, попадающих "
                    "в интервалы цементирования."
                )

                total_required = sum(
                    item["required_volume_m3"] for item in cement_results
                )
                total_geometric = sum(
                    item["geometric_volume_m3"] for item in cement_results
                )
                total_cavernosity = sum(
                    item["cavernosity_addition_m3"] for item in cement_results
                )
                total_losses = sum(
                    item["additional_losses_m3"] for item in cement_results
                )

                metric1, metric2, metric3, metric4 = st.columns(4)
                metric1.metric("Итоговая потребность", f"{total_required:.2f} м³")
                metric2.metric("Геометрический объём", f"{total_geometric:.2f} м³")
                metric3.metric("Поправка на кавернозность", f"+{total_cavernosity:.2f} м³")
                metric4.metric("Дополнительные потери", f"+{total_losses:.2f} м³")

                st.subheader("Детализация участков")
                st.dataframe(
                    pd.DataFrame(geometry_rows),
                    use_container_width=True,
                    hide_index=True
                )

                st.caption(
                    "Кавернозность увеличивает только объём открытого ствола. "
                    "Для межтрубного пространства она не применяется. "
                    "Дополнительные потери начисляются отдельно — процентом от объёма "
                    "после поправки на кавернозность либо заданным объёмом в м³."
                )

        except Exception as e:
            st.error(
                f"Ошибка расчёта цементирования: {e}"
            )

    # -------------------------------------------------
    # КОНЕЦ РАСЧЁТА ЦЕМЕНТИРОВАНИЯ
    # -------------------------------------------------


    # -------------------------------------------------
    # Определение расположения фильтровых участков
    # -------------------------------------------------

    filter_locations = []

    if valid_filters:

        if not casing_rows:

            st.info(
                "Добавьте обсадные колонны "
                "для определения расположения фильтров."
            )

        elif not all(
            row.get("drilling_check_valid", False)
            for row in casing_rows
        ):

            st.warning(
                "Сначала устраните ошибки совместимости "
                "обсадных колонн с интервалами бурения."
            )

        else:

            try:

                filter_well = Well(
                    casings=casing_rows,
                    total_depth=float(total_depth),
                    filters=valid_filters
                )

                filter_locations = (
                    filter_well.get_filter_locations()
                )

            except Exception as e:

                st.warning(
                    f"Ошибка определения расположения фильтров: {e}"
                )

    # -------------------------------------------------
    # Таблица расположения фильтровых участков
    # -------------------------------------------------

    if filter_locations:

        st.subheader("Расположение фильтровых участков")

        location_rows = []

        for filter_data in filter_locations:

            filter_name = (
                "Отстойник"
                if filter_data["section_type"] == "sump"
                else "Фильтр"
            )

            filter_types_text = ", ".join(
                FILTER_TYPES.get(item, item)
                for item in filter_data["filter_types"]
            ) if filter_data["filter_types"] else "—"

            for section in filter_data["sections"]:

                if section["location_type"] == "open_hole":

                    location_name = "Открытый ствол"

                else:

                    casing_names = []

                    for casing in section["casings"]:
                        casing_names.append(
                            casing["name"]
                        )

                    location_name = "; ".join(casing_names)

                location_rows.append({
                    "Тип участка": filter_name,
                    "Тип фильтра": filter_types_text,
                    "Начало, м": section["from_m"],
                    "Конец, м": section["to_m"],
                    "Длина, м": section["length_m"],
                    "Расположение": location_name
                })

        if location_rows:

            location_df = pd.DataFrame(location_rows)

            st.dataframe(
                location_df,
                use_container_width=True,
                hide_index=True
            )


    # -------------------------------------------------


    # 
    # -------------------------------------------------
    # ГРАФИЧЕСКАЯ СХЕМА КОНСТРУКЦИИ СКВАЖИНЫ
    # -------------------------------------------------

    if casing_rows:

        import matplotlib.pyplot as plt
        import matplotlib.font_manager
        import matplotlib.patches as patches

        st.divider()
        st.subheader("Графическая схема конструкции скважины")

        # Формат листа схемы конструкции скважины.
        construction_paper_col, construction_orientation_col = st.columns(2)
        with construction_paper_col:
            construction_paper = st.selectbox(
                "Формат листа конструкции скважины",
                ["A4", "A3", "A2", "A1"],
                index=0,
                key="construction_page_format"
            )
        with construction_orientation_col:
            construction_orientation = st.selectbox(
                "Ориентация листа конструкции",
                ["Альбомная", "Книжная"],
                index=0,
                key="construction_page_orientation"
            )

        construction_paper_sizes = {
            "A4": (11.69, 8.27),
            "A3": (16.54, 11.69),
            "A2": (23.39, 16.54),
            "A1": (33.11, 23.39)
        }
        construction_width, construction_height = construction_paper_sizes[
            construction_paper
        ]
        if construction_orientation == "Книжная":
            construction_width, construction_height = (
                construction_height, construction_width
            )

        fig = plt.figure(figsize=(construction_width, construction_height))
        grid = fig.add_gridspec(1, 2, width_ratios=[0.95, 1.25], wspace=0.22)
        ax = fig.add_subplot(grid[0, 0])
        table_ax = fig.add_subplot(grid[0, 1])
        table_ax.axis("off")

        # -------------------------------------------------
        # ОПРЕДЕЛЕНИЕ ОТКРЫТЫХ ИНТЕРВАЛОВ
        # -------------------------------------------------

        tolerance = 0.001
        open_hole_sections = []
        open_hole_unresolved = []
        open_hole_ambiguous = []

        # Собираем все границы бурения и обсадки
        boundaries = {
            0.0,
            float(total_depth)
        }

        for drilling in drilling_results:

            drill_from = float(drilling["from_m"])
            drill_to = float(drilling["to_m"])

            if drill_to <= drill_from:
                continue

            boundaries.add(max(0.0, drill_from))
            boundaries.add(min(float(total_depth), drill_to))

        for casing in casing_rows:

            if (
                casing.get("from_m") is None
                or casing.get("to_m") is None
            ):
                continue

            boundaries.add(float(casing["from_m"]))
            boundaries.add(float(casing["to_m"]))

        boundaries = sorted(
            depth for depth in boundaries
            if 0 <= depth <= float(total_depth)
        )

        # Полный профиль ствола, включая интервалы под обсадными колоннами.
        borehole_sections = []
        if geometry_profile:
            for profile_part in geometry_profile:
                profile_from = float(profile_part["from_m"])
                profile_to = float(profile_part["to_m"])
                profile_diameter = float(profile_part["diameter_mm"])
                if profile_to - profile_from > tolerance and profile_diameter > 0:
                    borehole_sections.append({
                        "from_m": profile_from, "to_m": profile_to,
                        "bit_mm": profile_diameter
                    })
        # Резервный вариант: только однозначные интервалы бурения.
        if not borehole_sections:
            for profile_index in range(len(boundaries) - 1):
                profile_from = boundaries[profile_index]
                profile_to = boundaries[profile_index + 1]
                if profile_to - profile_from <= tolerance:
                    continue
                middle_depth = (profile_from + profile_to) / 2
                active_passes = [
                    drilling for drilling in drilling_results
                    if float(drilling["from_m"]) <= middle_depth < float(drilling["to_m"])
                ]
                if len(active_passes) == 1:
                    profile_bit = active_passes[0].get("bit_mm")
                    if profile_bit is not None and float(profile_bit) > 0:
                        borehole_sections.append({
                            "from_m": profile_from, "to_m": profile_to,
                            "bit_mm": float(profile_bit)
                        })

        # Проверяем каждый элементарный интервал
        for i in range(len(boundaries) - 1):

            section_from = boundaries[i]
            section_to = boundaries[i + 1]

            if section_to - section_from <= tolerance:
                continue

            middle_depth = (
                section_from + section_to
            ) / 2

            # Есть ли обсадная колонна на этом участке
            active_casings = [
                casing
                for casing in casing_rows
                if (
                    float(casing["from_m"]) <= middle_depth
                    < float(casing["to_m"])
                )
            ]

            # Обсаженные участки не являются открытым стволом
            if active_casings:
                continue

            # Ищем соответствующий интервал бурения
            active_drilling = [
                drilling
                for drilling in drilling_results
                if (
                    float(drilling["from_m"]) <= middle_depth
                    < float(drilling["to_m"])
                )
            ]

            if len(active_drilling) > 1:

                open_hole_ambiguous.append(
                    (section_from, section_to)
                )
                continue

            if len(active_drilling) == 0:

                open_hole_unresolved.append(
                    (section_from, section_to)
                )
                continue

            drilling = active_drilling[0]
            bit_mm = drilling.get("bit_mm")

            if bit_mm is None or float(bit_mm) <= 0:

                open_hole_unresolved.append(
                    (section_from, section_to)
                )
                continue

            open_hole_sections.append({
                "from_m": section_from,
                "to_m": section_to,
                "bit_mm": float(bit_mm),
                "pass_name": drilling["pass_name"]
            })

        # Сообщения о проблемных интервалах
        if open_hole_ambiguous:

            st.warning(
                "Не удалось определить диаметр открытого ствола "
                "на некоторых участках: имеются пересекающиеся "
                "интервалы бурения."
            )

        if open_hole_unresolved:

            st.warning(
                "На некоторых участках без обсадки отсутствуют "
                "однозначные данные о диаметре инструмента."
            )

        # -------------------------------------------------
        # ЕДИНАЯ УСЛОВНАЯ ШКАЛА ДИАМЕТРОВ
        # -------------------------------------------------

        graph_diameters = [
            float(casing["od_mm"])
            for casing in casing_rows
            if casing.get("od_mm") is not None
        ]

        graph_diameters.extend(
            section["bit_mm"]
            for section in borehole_sections
        )

        min_graph_diameter = min(graph_diameters)
        max_graph_diameter = max(graph_diameters)

        def get_graph_width(diameter):

            if abs(
                max_graph_diameter - min_graph_diameter
            ) <= tolerance:
                return 0.53

            ratio = (
                float(diameter) - min_graph_diameter
            ) / (
                max_graph_diameter - min_graph_diameter
            )

            return 0.28 + ratio * 0.50

        # Рисуем внешний контур всего ствола, включая обсаженные интервалы.
        for section in borehole_sections:

            hole_width = get_graph_width(
                section["bit_mm"]
            )

            hole_x = (1 - hole_width) / 2

            hole_rect = patches.Rectangle(
                (hole_x, section["from_m"]),
                hole_width,
                section["to_m"] - section["from_m"],
                facecolor="#F4F4F4",
                edgecolor="#777777",
                linestyle="--",
                linewidth=1.4,
                zorder=1
            )

            ax.add_patch(hole_rect)

        # Получаем результаты цементирования
        cement_results_for_plot = globals().get(
            "cement_results",
            []
        )

        # Сортируем колонны от большей к меньшей
        sorted_casings = sorted(
            casing_rows,
            key=lambda x: float(x["od_mm"]),
            reverse=True
        )

        casing_positions = {}

        def make_casing_key(casing):
            return (
                str(casing.get("id")),
                float(casing["from_m"]),
                float(casing["to_m"]),
                float(casing["od_mm"])
            )

        # Сначала определяем положение колонн
        for i, casing in enumerate(sorted_casings):

            casing_width = get_graph_width(
                float(casing["od_mm"])
            )

            x_left = (1 - casing_width) / 2

            casing_key = make_casing_key(casing)

            casing_positions[casing_key] = (
                x_left,
                casing_width
            )

        # Рисуем обсадные колонны
        for casing in sorted_casings:

            x_left, casing_width = (
                casing_positions[make_casing_key(casing)]
            )

            top = float(casing["from_m"])
            bottom = float(casing["to_m"])

            casing_rect = patches.Rectangle(
                (x_left, top),
                casing_width,
                bottom - top,
                facecolor="white",
                edgecolor="#333333",
                linewidth=1.8,
                zorder=2
            )

            ax.add_patch(casing_rect)

        # -------------------------------------------------
        # ОТОБРАЖЕНИЕ ЦЕМЕНТИРОВАНИЯ
        # -------------------------------------------------

        for cement_item in cement_results_for_plot:

            target_casings = [
                casing
                for casing in casing_rows
                if (
                    str(casing["type"]) == str(cement_item["col"])
                    and abs(
                        float(casing["to_m"])
                        - float(cement_item["to_m"])
                    ) <= 0.001
                )
            ]

            if not target_casings:
                continue

            target_casing = target_casings[0]
            target_key = make_casing_key(target_casing)

            if target_key not in casing_positions:
                continue

            target_x, target_width = (
                casing_positions[target_key]
            )

            target_right = target_x + target_width

            for section in cement_item["sections"]:

                top = float(section["from_m"])
                bottom = float(section["to_m"])

                if section["space_type"] == "open_hole":

                    cement_color = "#9DDCF5"

                    # Используем полный профиль ствола, включая обсаженные интервалы.
                    for hole_section in borehole_sections:

                        overlap_top = max(
                            top,
                            hole_section["from_m"]
                        )

                        overlap_bottom = min(
                            bottom,
                            hole_section["to_m"]
                        )

                        if overlap_bottom - overlap_top <= tolerance:
                            continue

                        hole_width = get_graph_width(
                            hole_section["bit_mm"]
                        )

                        borehole_left = (1 - hole_width) / 2
                        borehole_right = borehole_left + hole_width

                        left_width = (
                            target_x - borehole_left
                        )

                        right_width = (
                            borehole_right - target_right
                        )

                        # Штриховка левой стороны затрубного пространства.
                        if left_width > tolerance:
                            ax.add_patch(
                                patches.Rectangle(
                                    (borehole_left, overlap_top),
                                    left_width,
                                    overlap_bottom - overlap_top,
                                    facecolor="none",
                                    edgecolor=cement_color,
                                    hatch="////",
                                    linewidth=0.0,
                                    zorder=4
                                )
                            )

                        # Штриховка правой стороны затрубного пространства.
                        if right_width > tolerance:
                            ax.add_patch(
                                patches.Rectangle(
                                    (target_right, overlap_top),
                                    right_width,
                                    overlap_bottom - overlap_top,
                                    facecolor="none",
                                    edgecolor=cement_color,
                                    hatch="\\\\",
                                    linewidth=0.0,
                                    zorder=4
                                )
                            )

                elif section["space_type"] == "annular":

                    cement_color = "#438FC5"

                    previous_type = section.get(
                        "previous_casing"
                    )

                    previous_casings = [
                        casing
                        for casing in casing_rows
                        if (
                            str(casing["type"]) == str(previous_type)
                            and float(casing["from_m"]) <= top + 0.001
                            and float(casing["to_m"]) >= bottom - 0.001
                        )
                    ]

                    if not previous_casings:
                        continue

                    previous_casing = max(
                        previous_casings,
                        key=lambda x: float(x["to_m"])
                    )

                    previous_key = make_casing_key(
                        previous_casing
                    )

                    if previous_key not in casing_positions:
                        continue

                    previous_x, previous_width = (
                        casing_positions[previous_key]
                    )

                    previous_right = (
                        previous_x + previous_width
                    )

                    left_start = previous_x + 0.01
                    left_width = target_x - left_start - 0.01

                    if left_width > tolerance:
                        ax.add_patch(
                            patches.Rectangle(
                                (left_start, top),
                                left_width,
                                bottom - top,
                                facecolor="none",
                                edgecolor=cement_color,
                                hatch="////",
                                linewidth=0.0,
                                zorder=4
                            )
                        )

                    right_start = target_right + 0.01

                    right_width = (
                        previous_right - right_start - 0.01
                    )

                    if right_width > tolerance:
                        ax.add_patch(
                            patches.Rectangle(
                                (right_start, top),
                                right_width,
                                bottom - top,
                                facecolor="none",
                                edgecolor=cement_color,
                                hatch="\\\\",
                                linewidth=0.0,
                                zorder=4
                            )
                        )

        # -------------------------------------------------
        # РИСУЕМ ФИЛЬТРЫ И ОТСТОЙНИКИ
        # -------------------------------------------------


        # Рисуем фильтры и отстойники
        for filter_data in filter_locations:

            is_sump = (
                filter_data["section_type"] == "sump"
            )

            is_open_hole_filter = (
                "open_hole" in filter_data["filter_types"]
            )

            if is_sump:
                color = "#A66A3F"
                filter_hatch = ""
            else:
                color = "white"
                selected_filter_types = filter_data.get("filter_types", [])
                hatch_parts = []
                if "slotted" in selected_filter_types:
                    hatch_parts.append("|" * 4 if filter_data.get("slot_orientation", "vertical") == "vertical" else "-" * 4)
                if "perforated" in selected_filter_types:
                    hatch_parts.append(". .")
                if "screen" in selected_filter_types:
                    hatch_parts.append("++")
                filter_hatch = "".join(hatch_parts)

            for section in filter_data["sections"]:

                top = float(section["from_m"])
                bottom = float(section["to_m"])

                if section["casings"]:

                    # Фильтр типа открытого ствола
                    # не размещается внутри обсадной колонны
                    if not is_sump and is_open_hole_filter:
                        continue

                    # Выбираем самую внутреннюю колонну
                    inner_casing = min(
                        section["casings"],
                        key=lambda x: float(x["od_mm"])
                    )

                    casing_key = (
                        str(inner_casing.get("id")),
                        float(inner_casing["from_m"]),
                        float(inner_casing["to_m"]),
                        float(inner_casing["od_mm"])
                    )

                    if casing_key not in casing_positions:
                        continue

                    x_left, casing_width = (
                        casing_positions[casing_key]
                    )

                    filter_width = casing_width
                    filter_x = x_left

                    filter_rect = patches.Rectangle(
                        (filter_x, top),
                        filter_width,
                        bottom - top,
                        facecolor=color,
                        edgecolor="black",
                        hatch=filter_hatch,
                        linewidth=0.7,
                        zorder=5
                    )

                    ax.add_patch(filter_rect)

                else:

                    # В открытом стволе фильтр
                    # отображается по диаметру соответствующего инструмента
                    if not is_sump and not is_open_hole_filter:
                        continue

                    for hole_section in open_hole_sections:

                        overlap_from = max(
                            top,
                            hole_section["from_m"]
                        )

                        overlap_to = min(
                            bottom,
                            hole_section["to_m"]
                        )

                        if overlap_to - overlap_from <= tolerance:
                            continue

                        filter_width = get_graph_width(
                            hole_section["bit_mm"]
                        )

                        filter_x = (1 - filter_width) / 2

                        filter_rect = patches.Rectangle(
                            (filter_x, overlap_from),
                            filter_width,
                            overlap_to - overlap_from,
                            facecolor=color,
                            edgecolor="black",
                            hatch=filter_hatch,
                            linewidth=0.7,
                            zorder=5
                        )

                        ax.add_patch(filter_rect)


        # -------------------------------------------------
        # ШКАЛА ГЛУБИН
        # -------------------------------------------------

        ax.set_xlim(0, 1.05)
        ax.set_ylim(float(total_depth), 0)

        ax.set_xticks([])
        ax.set_ylabel("Глубина, м")

        ax.set_title(
            "Конструкция скважины",
            fontsize=13
        )

        depth_step = max(
            10,
            int(total_depth // 10)
        )

        depth_ticks = list(range(0, int(total_depth) + 1, depth_step))
        if not depth_ticks or abs(float(depth_ticks[-1]) - float(total_depth)) > 0.001:
            depth_ticks.append(float(total_depth))
        ax.set_yticks(depth_ticks)

        # Геометрия остаётся привязанной к глубине, меняются только подписи шкалы.
        # Таблица справа по-прежнему показывает интервалы в метрах глубины.
        use_absolute_marks_for_construction = st.session_state.get(
            "use_absolute_marks", False
        )
        wellhead_elevation_for_construction = st.session_state.get(
            "wellhead_elevation"
        )
        if use_absolute_marks_for_construction and wellhead_elevation_for_construction is not None:
            try:
                elevation_labels = [
                    f"{float(wellhead_elevation_for_construction) - float(depth):.2f}"
                    for depth in depth_ticks
                ]
                ax.set_yticklabels(elevation_labels)
                ax.set_ylabel("Абсолютная отметка, м")
            except (TypeError, ValueError):
                ax.set_ylabel("Глубина, м")
        else:
            ax.set_ylabel("Глубина, м")

        ax.grid(
            axis="y",
            linestyle="--",
            alpha=0.4,
            zorder=0
        )

        # -------------------------------------------------
        # УСЛОВНЫЕ ОБОЗНАЧЕНИЯ
        # -------------------------------------------------


        # Типы фильтров в легенде показываем только тогда, когда они
        # действительно выбраны хотя бы в одном фильтровом участке.
        configured_filter_types = {
            filter_type
            for filter_data in filter_locations
            if filter_data.get("section_type") != "sump"
            for filter_type in filter_data.get("filter_types", [])
        }

        legend_items = [
            patches.Patch(
                facecolor="white",
                edgecolor="#333333",
                label="Обсадная колонна"
            )
        ]

        if "slotted" in configured_filter_types:
            legend_items.append(
                patches.Patch(
                    facecolor="white",
                    edgecolor="#222222",
                    hatch="||||",
                    label="Щелевой фильтр"
                )
            )

        if "perforated" in configured_filter_types:
            legend_items.append(
                patches.Patch(
                    facecolor="white",
                    edgecolor="#222222",
                    hatch=". .",
                    label="Дырчатый фильтр"
                )
            )

        if "screen" in configured_filter_types:
            legend_items.append(
                patches.Patch(
                    facecolor="white",
                    edgecolor="#222222",
                    hatch="++",
                    label="Сетчатый фильтр"
                )
            )

        legend_items.extend([
            patches.Patch(
                facecolor="#A66A3F",
                label="Отстойник"
            ),
            patches.Patch(
                facecolor="#F4F4F4",
                edgecolor="#777777",
                linestyle="--",
                label="Открытый ствол"
            ),
            patches.Patch(
                facecolor="none",
                edgecolor="#9DDCF5",
                hatch="////",
                label="Цемент в открытом стволе"
            ),
            patches.Patch(
                facecolor="none",
                edgecolor="#438FC5",
                hatch="\\\\",
                label="Цемент в межтрубном пространстве"
            )
        ])


        ax.legend(
            handles=legend_items,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.10),
            ncol=2,
            fontsize=9,
            markerscale=1.6,
            handlelength=3.0,
            handleheight=1.8,
            labelspacing=1.1,
            columnspacing=2.0,
            frameon=False
        )

        # Таблица интервалов бурения и установленных обсадных колонн.
        table_rows = []
        table_boundaries = sorted(set(
            [0.0, float(total_depth)]
            + [float(value) for section in borehole_sections
               for value in (section["from_m"], section["to_m"])]
            + [float(value) for drilling in drilling_results
               for value in (drilling["from_m"], drilling["to_m"])]
            + [float(value) for casing in casing_rows
               for value in (casing["from_m"], casing["to_m"])
               if casing.get("from_m") is not None and casing.get("to_m") is not None]
        ))
        for row_index in range(len(table_boundaries) - 1):
            interval_from = table_boundaries[row_index]
            interval_to = table_boundaries[row_index + 1]
            if interval_to - interval_from <= tolerance:
                continue
            middle_depth = (interval_from + interval_to) / 2
            matching_holes = [
                section for section in borehole_sections
                if float(section["from_m"]) <= middle_depth < float(section["to_m"])
            ]
            borehole_diameter = (
                f'{matching_holes[0]["bit_mm"]:g}' if len(matching_holes) == 1 else "—"
            )
            active_table_casings = [
                casing for casing in casing_rows
                if (
                    float(casing["from_m"]) <= middle_depth < float(casing["to_m"])
                    and casing.get("od_mm") is not None
                )
            ]
            casing_description = (
                "\n".join(
                    f'{casing["type"]}: {float(casing["od_mm"]):g} мм'
                    for casing in sorted(active_table_casings,
                                         key=lambda item: float(item["od_mm"]),
                                         reverse=True)
                ) if active_table_casings else "—"
            )
            table_rows.append([
                f"{interval_from:g}–{interval_to:g}",
                borehole_diameter,
                casing_description
            ])

        table_ax.set_title("Интервалы бурения и обсадки",
                           fontsize=11, fontweight="bold", pad=12)
        if table_rows:
            interval_table = table_ax.table(
                cellText=table_rows,
                colLabels=["Интервал, м", "Диаметр\nбурения, мм",
                           "Установленная колонна\n(наружный диаметр)"],
                cellLoc="center", colLoc="center",
                colWidths=[0.23, 0.20, 0.57],
                loc="upper center", bbox=[0.01, 0.08, 0.98, 0.84]
            )
            interval_table.auto_set_font_size(False)
            interval_table.set_fontsize(7 if len(table_rows) > 18 else 8)
            interval_table.scale(1.0, 1.25)
            for (row_number, column_number), cell in interval_table.get_celld().items():
                cell.set_edgecolor("#A0A0A0")
                cell.set_linewidth(0.55)
                if row_number == 0:
                    cell.set_facecolor("#E8EDF2")
                    cell.set_text_props(weight="bold")
                elif row_number % 2 == 0:
                    cell.set_facecolor("#F7F8FA")
        else:
            table_ax.text(0.5, 0.5, "Нет данных для таблицы",
                          ha="center", va="center")

        # Схема и таблица размещаются на выбранном формате листа.
        fig.subplots_adjust(left=0.055, right=0.97, top=0.91, bottom=0.18)
        st.caption(
            f"Предпросмотр листа {construction_paper}, "
            f"{construction_orientation.lower()} ориентация. "
            "Схема и таблица рассчитаны на одну страницу."
        )
        st.pyplot(fig, use_container_width=False)
        plt.close(fig)


    # -------------------------------------------------

if st.session_state["gtn_active_section"] == "operations":
    st.header("4. Технологические операции")
    render_operations_constructor()

if st.session_state["gtn_active_section"] == "geology":
    # 5. Геологический разрез
    # -------------------------------------------------

    st.header("2. Геологический разрез")


    # -------------------------------------------------
    # 5.2 Источник геологического разреза
    # -------------------------------------------------

    geology_source = st.radio(
        "Источник данных",
        [
            "Справочники и ручной ввод",
            "Загрузить из файла"
        ],
        horizontal=True,
        key="geology_source"
    )

    geology_data = []
    geology_valid = False
    section = None


    # =================================================
    # ВАРИАНТ 1. РУЧНОЙ КОНСТРУКТОР
    # =================================================

    if geology_source == "Справочники и ручной ввод":

        # Получаем справочники

        stratigraphy_items = geo_db.get_stratigraphy()
        lithology_items = geo_db.get_lithology()
        drillability_items = geo_db.get_drillability()

        stratigraphy_options = {
            item["id"]: (
                f'{item.get("code", "")} — '
                f'{item.get("name", "")}'
            ).strip(" —")
            for item in stratigraphy_items
        }
        stratigraphy_code_by_id = {
            item["id"]: item.get("code") or item["id"]
            for item in stratigraphy_items
        }
        lithology_options = {
            item["id"]: item["name"]
            for item in lithology_items
        }




        drillability_reference = geo_db.get_reference(
            "drillability"
        )

        drillability_intervals = drillability_reference.get(
            "intervals", []
        )

        drillability_options = {
            item["id"]: item["id"].upper()
            for item in drillability_items
        }

        drillability_legacy_map = {}

        for interval in drillability_intervals:

            category_ids = interval.get("category_ids", [])

            drillability_legacy_map[
                interval["id"]
            ] = category_ids

            drillability_legacy_map[
                interval["display"]
            ] = category_ids


        drillability_options = {
            item["id"]: item["name"]
            for item in drillability_items
        }

        drillability_legacy_map = {}

        for interval in drillability_intervals:

            drillability_legacy_map[interval["id"]] = (
                interval["category_ids"]
            )

            drillability_legacy_map[interval["display"]] = (
                interval["category_ids"]
            )

        drillability_options = {
            item["id"]: item["name"]
            for item in drillability_items
        }

        # ---------------------------------------------
        # Начальная загрузка проекта
        # ---------------------------------------------

        # Новый проект открывается с пустым разрезом.
        # Демонстрационный example_project_1500 не должен подменять
        # пользовательские данные при первом запуске приложения.
        if "geology_layers" not in st.session_state:
            st.session_state["geology_layers"] = []

        # ---------------------------------------------
        # Управление слоями
        # ---------------------------------------------

        st.subheader("Конструктор геологических слоёв")

        # ---------------------------------------------
        # Редактирование слоёв
        # ---------------------------------------------

        edited_layers = []

        for i, layer in enumerate(
            st.session_state["geology_layers"]
        ):

            layer_id = layer.get(
                "id",
                make_layer_id(i)
            )

            stratigraphy_widget_key = (
                f"geo_strat_index_{layer_id}"
            )

            if stratigraphy_widget_key in st.session_state:

                current_layer_name = (
                    st.session_state[stratigraphy_widget_key]
                )

            else:

                current_layer_name = (
                    layer.get("stratigraphic_index")
                    or stratigraphy_code_by_id.get(
                        layer.get("stratigraphy_id"),
                        ""
                    )
                )

            current_layer_name = (
                str(current_layer_name).strip()
            )

            layer_title = (
                current_layer_name
                if current_layer_name
                else f"Слой {i + 1}"
            )

            with st.container(border=True):

                title_col, toggle_col, delete_col = st.columns(
                    [5.5, 1.5, 1],
                    gap="small"
                )

                with title_col:
                    st.markdown(
                        f"### Интервал {i + 1}  ·  {layer_title}  ·  "
                        f"{layer['from_m']:.2f}–{layer['to_m']:.2f} м"
                    )

                expanded_key = f"geo_layer_expanded_{layer_id}"
                with toggle_col:
                    st.checkbox(
                        "Раскрыть параметры",
                        key=expanded_key
                    )

                with delete_col:
                    if confirm_delete_button(
                        key=f"geo_delete_layer_{layer_id}",
                        label=f"геологический слой {layer.get('from_m', 0):g}–{layer.get('to_m', 0):g} м",
                        button_label="Удалить",
                    ):
                        st.session_state["geology_layers"] = [
                            item
                            for item in st.session_state["geology_layers"]
                            if item.get("id") != layer_id
                        ]
                        st.rerun()

                if not st.session_state.get(expanded_key, False):
                    # Сохраняем исходный слой в модели, даже когда карточка
                    # свёрнута и её поля временно не отображаются.
                    edited_layers.append(layer.copy())
                    continue

                with st.expander("Паспорт интервала", expanded=False):
                    col1, col2 = st.columns(2)

                    with col1:

                        from_m = st.number_input(
                            "Кровля слоя, м",
                            min_value=0.0,
                            value=float(layer["from_m"]),
                            step=10.0,
                            key=f"geo_from_{layer_id}"
                        )

                    with col2:

                        to_m = st.number_input(
                            "Подошва слоя, м",
                            min_value=0.0,
                            value=float(layer["to_m"]),
                            step=10.0,
                            key=f"geo_to_{layer_id}"
                        )

                    # Стратиграфический индекс

                    old_stratigraphic_index = (
                        layer.get("stratigraphic_index")
                    )

                    if not old_stratigraphic_index:

                        old_stratigraphic_index = (
                            stratigraphy_code_by_id.get(
                                layer.get("stratigraphy_id"),
                                ""
                            )
                        )

                    stratigraphic_index = st.text_input(
                        "Стратиграфический индекс",
                        value=old_stratigraphic_index or "",
                        placeholder="Например, Q₄, N₁, K₂",
                        key=f"geo_strat_index_{layer_id}"
                    )

                    # Цвет заливки слоя задаётся отдельно от литологических
                    # штриховок, которые будут нанесены поверх него.
                    old_color = str(layer.get("color") or "#FFFFFF").upper()
                    if not re.fullmatch(r"#[0-9A-F]{6}", old_color):
                        old_color = "#FFFFFF"
                    color_col, rgb_col = st.columns([1, 2])
                    with color_col:
                        layer_color = st.color_picker(
                            "Цвет слоя на разрезе",
                            value=old_color,
                            key=f"geo_layer_color_{layer_id}"
                        )
                    with rgb_col:
                        rgb_text = st.text_input(
                            "Или введите RGB (R, G, B)",
                            value="",
                            placeholder="Например: 210, 225, 240",
                            key=f"geo_layer_rgb_{layer_id}"
                        )
                    if rgb_text.strip():
                        st.caption("Если RGB заполнен, он имеет приоритет; очистите поле, чтобы снова использовать палитру.")
                        rgb_parts = [
                            part.strip()
                            for part in rgb_text.replace(";", ",").split(",")
                        ]
                        if (
                            len(rgb_parts) == 3
                            and all(part.isdigit() for part in rgb_parts)
                            and all(0 <= int(part) <= 255 for part in rgb_parts)
                        ):
                            layer_color = "#{:02X}{:02X}{:02X}".format(
                                *(int(part) for part in rgb_parts)
                            )
                        else:
                            st.warning("Введите три целых значения RGB от 0 до 255.")

                with st.expander("Литологический состав", expanded=False):
                    # Литология

                    old_lithology = layer.get("lithology_ids", [])

                    lithology_ids = st.multiselect(
                        "Литологический состав",
                        options=list(lithology_options.keys()),
                        default=[
                            x for x in old_lithology
                            if x in lithology_options
                        ],
                        format_func=lambda x: lithology_options[x],
                        key=f"geo_lith_{layer_id}"
                    )

                # -----------------------------------------
                # Предварительные рекомендации по буримости
                # -----------------------------------------

                drillability_classifications = (
                    geo_db.get_drillability_classifications()
                )

                if False and lithology_ids:

                    st.markdown(
                        "#### Предварительные рекомендации "
                        "по категориям буримости"
                    )

                    for rock_id in lithology_ids:

                        interval_method = next(
                            (
                                item.get("drilling_method")
                                for item in st.session_state.get("drilling_intervals", [])
                                if item.get("drilling_method")
                            ),
                            None,
                        )
                        for classification in drillability_classifications:

                            recommendation = (
                                geo_db.get_recommended_drillability(
                                    rock_id,
                                    interval_method,
                                    classification["id"]
                                )
                            )

                            with st.container(border=True):

                                st.markdown(
                                    f'**{lithology_options[rock_id]}**'
                                )

                                st.caption(
                                    recommendation[
                                        "classification_name"
                                    ]
                                )

                                if recommendation[
                                    "recommendation_available"
                                ]:

                                    categories_text = ", ".join(
                                        recommendation["categories"]
                                    )

                                    if recommendation[
                                        "recommendation_status"
                                    ] == "mapping_requires_review":

                                        st.warning(
                                            "Предварительные категории: "
                                            f"{categories_text}. "
                                            "Сопоставление требует проверки."
                                        )

                                    else:

                                        st.info(
                                            "Предварительные категории: "
                                            f"{categories_text}"
                                        )

                                else:

                                    status = recommendation[
                                        "recommendation_status"
                                    ]

                                    if status == "unmapped":

                                        st.warning(
                                            "Рекомендация отсутствует: "
                                            "порода не сопоставлена "
                                            "с исходной классификацией."
                                        )

                                    elif status == "method_mismatch":

                                        st.warning(
                                            "Рекомендация отсутствует: "
                                            "классификация не соответствует "
                                            "выбранному способу бурения."
                                        )

                                    else:

                                        st.info(
                                            recommendation[
                                                "applicability"
                                            ]["message"]
                                        )

                                for entry in recommendation[
                                    "source_entries"
                                ]:

                                    st.caption(
                                        "Исходная запись: "
                                        + entry["source_description"]
                                        + " — "
                                        + ", ".join(
                                            entry["categories"]
                                        )
                                    )

                                source = recommendation["source"]

                                st.caption(
                                    f'Источник: {source["organization"]}, '
                                    f'{source["author"]}, '
                                    f'{source["year"]}. '
                                    f'{source["table"]}, '
                                    f'печатная страница '
                                    f'{source["printed_page"]}.'
                                )

                                if source.get("scope_note"):

                                    st.caption(
                                        source["scope_note"]
                                    )

                                for limitation in source.get(
                                    "limitations",
                                    []
                                ):

                                    st.caption(
                                        "• " + limitation
                                    )


                with st.expander("Состав и строение пород", expanded=False):
                    # -----------------------------------------
                    # КАРТОЧКИ ЛИТОЛОГИЧЕСКОГО СОСТАВА
                    # -----------------------------------------

                    old_lithology_composition = layer.get(
                        "lithology_composition",
                        {}
                    )

                    if not isinstance(old_lithology_composition, dict):
                        old_lithology_composition = {}

                    old_lithology_conditions = layer.get(
                        "lithology_conditions",
                        {}
                    )

                    if not isinstance(old_lithology_conditions, dict):
                        old_lithology_conditions = {}

                    # Удаляем состояние полей исключённых пород

                    for rock_id in lithology_options:
                        if rock_id not in lithology_ids:
                            st.session_state.pop(
                                f"geo_composition_{layer_id}_{rock_id}",
                                None
                            )

                    edited_lithology_composition = {}

                    # Загружаем справочник характеристик пород

                    condition_catalog = geo_db.get_reference(
                        "lithology"
                    ).get("condition_properties", {})

                    # Сохраняем характеристики только выбранных пород
                    # Сохраняем ранее введённые примеси

                    old_inclusions = old_lithology_conditions.get(
                        "__inclusions__",
                        []
                    )

                    if not isinstance(old_inclusions, list):
                        old_inclusions = []

                    # Загружаем справочник обломочных включений

                    inclusion_catalog = {
                        item["id"]: item
                        for item in geo_db.get_inclusion_types()
                    }

                    # Правила допустимых включений для каждой породы

                    inclusion_rules_by_host = {
                        rule["host_rock_id"]: rule.get(
                            "inclusions", []
                        )
                        for rule in geo_db.get_inclusion_rules()
                    }

                    # Справочник размерных фракций

                    fraction_groups = {
                        group["id"]: group
                        for group in geo_db.get_grain_size_fractions()
                    }
                    edited_lithology_conditions = {
                        rock_id: dict(
                            old_lithology_conditions.get(rock_id, {})
                        )
                        for rock_id in lithology_ids
                        if isinstance(
                            old_lithology_conditions.get(rock_id, {}),
                            dict
                        )
                    }

                    # -----------------------------------------
                    # ПОДГОТОВКА ПРОСЛОЁВ И ЛИНЗ
                    # -----------------------------------------

                    interbed_structures = {
                        item["id"]: item
                        for item in geo_db.get_interbed_structures()
                    }

                    interbed_rules_by_host = {
                        rule["host_rock_id"]: rule.get(
                            "structures", []
                        )
                        for rule in geo_db.get_interbed_rules()
                    }

                    old_interbeds = old_lithology_conditions.get(
                        "__interbeds__",
                        []
                    )

                    if not isinstance(old_interbeds, list):
                        old_interbeds = []

                    remove_interbed_uid = None

                    # Компактная таблица литологического состава
                    if lithology_ids:

                        st.markdown("#### Литологический состав и характеристики пород")

                        table_properties = [
                            (property_id, property_data)
                            for property_id, property_data in condition_catalog.items()
                            if property_data.get("type") == "select"
                            and property_data.get("values")
                            and any(
                                rock_id in property_data.get("applicable_rocks", [])
                                for rock_id in lithology_ids
                            )
                        ]

                        header_columns = st.columns(
                            [1.25, 0.85] + [1.2] * len(table_properties),
                            gap="small"
                        )

                        header_columns[0].markdown("**Порода**")
                        header_columns[1].markdown("**Содержание, %**")

                        for property_index, (property_id, property_data) in enumerate(table_properties):
                            header_columns[property_index + 2].markdown(
                                f"**{property_data.get('name', property_id)}**"
                            )

                        st.divider()

                        for rock_id in lithology_ids:

                            row_columns = st.columns(
                                [1.25, 0.85] + [1.2] * len(table_properties),
                                gap="small"
                            )

                            row_columns[0].markdown(
                                f"**{lithology_options[rock_id]}**"
                            )

                            stored_percentage = float(
                                old_lithology_composition.get(rock_id, 0.0)
                            )

                            percentage = row_columns[1].number_input(
                                "Содержание в слое, %",
                                min_value=0.0,
                                max_value=100.0,
                                value=stored_percentage,
                                step=1.0,
                                format="%.1f",
                                key=f"geo_composition_{layer_id}_{rock_id}",
                                label_visibility="collapsed"
                            )

                            edited_lithology_composition[rock_id] = float(percentage)

                            rock_condition_values = dict(
                                edited_lithology_conditions.get(rock_id, {})
                            )

                            for property_index, (property_id, property_data) in enumerate(table_properties):

                                cell = row_columns[property_index + 2]
                                property_name = property_data.get("name", property_id)
                                property_values = property_data.get("values", [])

                                if rock_id not in property_data.get("applicable_rocks", []):
                                    cell.caption("—")
                                    continue

                                stored_value = rock_condition_values.get(property_id)
                                options = ["Не задано"] + property_values
                                selected_index = (
                                    options.index(stored_value)
                                    if stored_value in property_values
                                    else 0
                                )

                                selected_value = cell.selectbox(
                                    property_name,
                                    options=options,
                                    index=selected_index,
                                    key=f"geo_condition_{layer_id}_{rock_id}_{property_id}",
                                    label_visibility="collapsed"
                                )

                                if selected_value == "Не задано":
                                    rock_condition_values.pop(property_id, None)
                                else:
                                    rock_condition_values[property_id] = selected_value

                            if rock_condition_values:
                                edited_lithology_conditions[rock_id] = rock_condition_values
                            else:
                                edited_lithology_conditions.pop(rock_id, None)

                        st.caption(
                            "Для пород, к которым параметр неприменим, ячейка оставлена пустой."
                        )

                    feature_hosts = [
                        rock_id for rock_id in lithology_ids
                        if (
                            inclusion_rules_by_host.get(rock_id)
                            or interbed_rules_by_host.get(rock_id)
                            or any(
                                item.get("host_rock_id") == rock_id
                                for item in old_inclusions + old_interbeds
                            )
                        )
                    ]
                    features_rock_id = None
                    if feature_hosts:
                        feature_title_col, feature_select_col = st.columns([1.2, 2.0], gap="medium")
                        feature_title_col.markdown("#### Дополнительные особенности пород")
                        features_rock_id = feature_select_col.selectbox(
                            "Порода",
                            options=feature_hosts,
                            format_func=lambda x: lithology_options[x],
                            key=f"geo_features_host_{layer_id}"
                        )

                    edited_inclusions = [
                        item for item in old_inclusions
                        if item.get("host_rock_id") != features_rock_id
                    ]
                    edited_interbeds = [
                        item for item in old_interbeds
                        if item.get("host_rock_id") != features_rock_id
                    ]

                    # Дополнительные характеристики, которые не помещаются
                    # в основную таблицу: включения, примеси, прослои и линзы.
                    for rock_id in ([features_rock_id] if features_rock_id else []):
                        # ОБЛОМОЧНЫЕ ВКЛЮЧЕНИЯ И ПРИМЕСИ
                        # -----------------------------------------

                        allowed_inclusions = inclusion_rules_by_host.get(
                            rock_id,
                            []
                        )

                        allowed_ids = [
                            item if isinstance(item, str)
                            else item.get("id")
                            for item in allowed_inclusions
                        ]

                        allowed_ids = [
                            item_id
                            for item_id in allowed_ids
                            if item_id in inclusion_catalog
                        ]

                        if allowed_ids:

                            st.divider()
                            st.markdown("**Обломочные включения и примеси**")

                            previous_host_inclusions = [
                                item
                                for item in old_inclusions
                                if item.get("host_rock_id") == rock_id
                            ]

                            selected_inclusions = st.multiselect(
                                "Наличие включений",
                                options=allowed_ids,
                                default=[
                                    item["id"]
                                    for item in previous_host_inclusions
                                    if item.get("id") in allowed_ids
                                ],
                                format_func=lambda x: inclusion_catalog[x]["name"],
                                key=f"geo_inclusions_{layer_id}_{rock_id}"
                            )

                            for inclusion_id in selected_inclusions:

                                inclusion = inclusion_catalog[inclusion_id]

                                size_group_id = inclusion.get("size_group")
                                selected_fraction = None

                                if size_group_id:

                                    fraction_group = fraction_groups.get(
                                        size_group_id,
                                        {}
                                    )

                                    fractions = fraction_group.get(
                                        "fractions",
                                        []
                                    )

                                    if fractions:

                                        fraction_labels = {}

                                        for fraction in fractions:

                                            min_mm = fraction.get("min_mm")
                                            max_mm = fraction.get("max_mm")

                                            if min_mm is not None and max_mm is not None:
                                                size_text = (
                                                    f"{min_mm:g}–{max_mm:g} мм"
                                                )
                                            elif min_mm is not None:
                                                size_text = f"более {min_mm:g} мм"
                                            elif max_mm is not None:
                                                size_text = f"до {max_mm:g} мм"
                                            else:
                                                size_text = ""

                                            fraction_labels[fraction["id"]] = (
                                                f'{fraction["name"]} ({size_text})'
                                            )

                                        previous_fraction = next(
                                            (
                                                item.get("fraction_id")
                                                for item in previous_host_inclusions
                                                if item.get("id") == inclusion_id
                                            ),
                                            None
                                        )

                                        fraction_ids = [
                                            item["id"]
                                            for item in fractions
                                        ]

                                        fraction_index = (
                                            fraction_ids.index(previous_fraction)
                                            if previous_fraction in fraction_ids
                                            else 0
                                        )

                                        selected_fraction = st.selectbox(
                                            f'Фракция: {inclusion["name"]}',
                                            options=fraction_ids,
                                            index=fraction_index,
                                            format_func=lambda x: fraction_labels[x],
                                            key=(
                                                f"geo_inclusion_fraction_"
                                                f"{layer_id}_{rock_id}_"
                                                f"{inclusion_id}"
                                            )
                                        )

                                rule_status = next(
                                    (
                                        item.get("status")
                                        for item in allowed_inclusions
                                        if isinstance(item, dict)
                                        and item.get("id") == inclusion_id
                                    ),
                                    None
                                )

                                edited_inclusions.append({
                                    "host_rock_id": rock_id,
                                    "id": inclusion_id,
                                    "fraction_id": selected_fraction,
                                    "status": rule_status or "requires_review"
                                })

                        # -----------------------------------------
                        # ПРОСЛОИ И ЛИНЗЫ
                        # -----------------------------------------

                        host_structures = interbed_rules_by_host.get(
                            rock_id,
                            []
                        )

                        if host_structures:

                            st.divider()
                            st.markdown("**Прослои и линзы**")

                            host_interbeds = [
                                item
                                for item in old_interbeds
                                if item.get("host_rock_id") == rock_id
                            ]

                            for interbed_index, old_interbed in enumerate(
                                host_interbeds
                            ):

                                uid = old_interbed.get(
                                    "uid",
                                    interbed_index + 1
                                )

                                structure_ids = [
                                    item["type"]
                                    for item in host_structures
                                    if item.get("type") in interbed_structures
                                ]

                                if not structure_ids:
                                    continue

                                structure_id = old_interbed.get(
                                    "structure_id"
                                )

                                if structure_id not in structure_ids:
                                    structure_id = structure_ids[0]

                                structure_col, rock_col = st.columns(2)

                                with structure_col:

                                    structure_id = st.selectbox(
                                        "Тип структуры",
                                        options=structure_ids,
                                        index=structure_ids.index(structure_id),
                                        format_func=lambda x: (
                                            interbed_structures[x]["name"]
                                        ),
                                        key=(
                                            f"geo_interbed_structure_"
                                            f"{layer_id}_{uid}"
                                        )
                                    )

                                structure_rule = next(
                                    item
                                    for item in host_structures
                                    if item["type"] == structure_id
                                )

                                allowed_rocks = [
                                    item
                                    for item in structure_rule.get(
                                        "allowed_rocks", []
                                    )
                                    if item in lithology_options
                                ]

                                if not allowed_rocks:
                                    continue

                                interbed_rock_id = old_interbed.get(
                                    "lithology_id"
                                )

                                if interbed_rock_id not in allowed_rocks:
                                    interbed_rock_id = allowed_rocks[0]

                                with rock_col:

                                    interbed_rock_id = st.selectbox(
                                        "Порода",
                                        options=allowed_rocks,
                                        format_func=lambda x: (
                                            lithology_options[x]
                                        ),
                                        index=allowed_rocks.index(
                                            interbed_rock_id
                                        ),
                                        key=(
                                            f"geo_interbed_rock_"
                                            f"{layer_id}_{uid}"
                                        )
                                    )

                                st.caption(
                                    f"Основная порода: "
                                    f"{lithology_options[rock_id]}"
                                )

                                stored_from = float(
                                    old_interbed.get("from_m", from_m)
                                )

                                stored_from = min(
                                    max(stored_from, float(from_m)),
                                    float(to_m)
                                )

                                depth_col1, depth_col2 = st.columns(2)

                                with depth_col1:

                                    interbed_from = st.number_input(
                                        "Кровля, м",
                                        min_value=float(from_m),
                                        max_value=float(to_m),
                                        value=stored_from,
                                        step=0.1,
                                        format="%.2f",
                                        key=(
                                            f"geo_interbed_from_"
                                            f"{layer_id}_{uid}"
                                        )
                                    )

                                stored_to = float(
                                    old_interbed.get(
                                        "to_m",
                                        min(
                                            interbed_from + 1.0,
                                            float(to_m)
                                        )
                                    )
                                )

                                stored_to = min(
                                    max(stored_to, interbed_from),
                                    float(to_m)
                                )

                                with depth_col2:

                                    interbed_to = st.number_input(
                                        "Подошва, м",
                                        min_value=float(interbed_from),
                                        max_value=float(to_m),
                                        value=stored_to,
                                        step=0.1,
                                        format="%.2f",
                                        key=(
                                            f"geo_interbed_to_"
                                            f"{layer_id}_{uid}"
                                        )
                                    )


                                if confirm_delete_button(
                                    key=f"geo_interbed_delete_{layer_id}_{uid}",
                                    label="геологический прослой / линзу",
                                    button_label="Удалить прослой / линзу",
                                    use_container_width=False,
                                ):
                                    edited_interbeds = [
                                        item
                                        for item in old_interbeds
                                        if item.get("uid") != uid
                                    ]

                                    edited_lithology_conditions[
                                        "__interbeds__"
                                    ] = edited_interbeds

                                    st.session_state["geology_layers"][i][
                                        "lithology_conditions"
                                    ] = edited_lithology_conditions

                                    st.rerun()


                                edited_interbeds.append({
                                    "uid": uid,
                                    "host_rock_id": rock_id,
                                    "structure_id": structure_id,
                                    "lithology_id": interbed_rock_id,
                                    "from_m": float(interbed_from),
                                    "to_m": float(interbed_to)
                                })

                            if st.button(
                                "➕ Добавить прослой или линзу",
                                key=f"geo_interbed_add_{layer_id}_{rock_id}"
                            ):

                                default_structure = host_structures[0]

                                default_rocks = [
                                    item
                                    for item in default_structure.get(
                                        "allowed_rocks", []
                                    )
                                    if item in lithology_options
                                ]

                                if default_rocks:

                                    next_uid = max(
                                        [
                                            int(item.get("uid", 0))
                                            for item in old_interbeds
                                        ],
                                        default=0
                                    ) + 1

                                    edited_interbeds.append({
                                        "uid": next_uid,
                                        "host_rock_id": rock_id,
                                        "structure_id": default_structure["type"],
                                        "lithology_id": default_rocks[0],
                                        "from_m": float(from_m),
                                        "to_m": min(
                                            float(from_m) + 1.0,
                                            float(to_m)
                                        )
                                    })

                                    edited_lithology_conditions["__interbeds__"] = edited_interbeds

                                    st.session_state["geology_layers"][i][
                                        "lithology_conditions"
                                    ] = edited_lithology_conditions

                                    st.rerun()

                # Сохраняем примеси всех выбранных пород

                edited_lithology_conditions["__inclusions__"] = (
                    edited_inclusions
                )

                # Сохраняем прослои и линзы

                edited_lithology_conditions["__interbeds__"] = (
                    edited_interbeds
                )
                # Обновляем состав слоя

                layer["lithology_composition"] = (
                    edited_lithology_composition
                )



                with st.expander("Буримость и физико-механические свойства", expanded=False):
                    # -----------------------------------------
                    # Категории пород по буримости
                    # -----------------------------------------



                    old_drillability = layer.get(
                        "drillability", {}
                    )

                    old_categories = old_drillability.get(
                        "category_ids", []
                    )

                    old_display = old_drillability.get(
                        "display", ""
                    )

                    migrated_categories = []

                    # Перенос старых самостоятельных категорий
                    for old_category in old_categories:

                        if old_category in drillability_options:

                            migrated_categories.append(
                                old_category
                            )

                        elif old_category in drillability_legacy_map:

                            migrated_categories.extend(
                                drillability_legacy_map[old_category]
                            )

                    # Перенос старого текстового значения
                    if not old_categories and old_display:

                        migrated_categories.extend(
                            drillability_legacy_map.get(
                                old_display,
                                [old_display]
                                if old_display in drillability_options
                                else []
                            )
                        )

                    migrated_categories = list(dict.fromkeys(
                        category
                        for category in migrated_categories
                        if category in drillability_options
                    ))

                    drillability_ids = st.multiselect(
                        "Категории пород по буримости",
                        options=list(drillability_options.keys()),
                        default=migrated_categories,
                        format_func=lambda x: drillability_options[x],
                        key=f"geo_drill_categories_v4_{layer_id}"
                    )

                    drillability_display = ", ".join(
                        drillability_options[x]
                        for x in drillability_ids
                    )




                    # -----------------------------------------
                    # Физико-механические свойства
                    # -----------------------------------------

                    st.markdown("#### Физико-механические свойства")

                    rock_properties = dict(
                        layer.get("rock_properties", {})
                    )

                    # Перенос старой прочности в новый идентификатор

                    legacy_strength = rock_properties.pop(
                        "strength_mpa",
                        None
                    )

                    if (
                        "uniaxial_compressive_strength"
                        not in rock_properties
                        and legacy_strength is not None
                    ):
                        rock_properties[
                            "uniaxial_compressive_strength"
                        ] = legacy_strength

                    # Загружаем справочник свойств

                    rock_property_groups = geo_db.get_rock_properties()

                    rock_property_catalog = [
                        prop
                        for group in rock_property_groups
                        for prop in group.get("properties", [])
                    ]

                    unit_labels = {
                        "kg/m3": "кг/м³",
                        "%": "%",
                        "MPa": "МПа",
                        "GPa": "ГПа",
                        "dimensionless": "безразмерный",
                        "class": ""
                    }

                    active_properties = [
                        prop
                        for prop in rock_property_catalog
                        if prop["id"] in rock_properties
                    ]

                    edited_rock_properties = dict(rock_properties)

                    remove_property_id = None

                    # Отображение добавленных свойств

                    if not active_properties:
                        st.caption(
                            "Физико-механические свойства пока не добавлены."
                        )

                    for prop in active_properties:

                        property_id = prop["id"]
                        property_name = prop.get("name", property_id)
                        property_unit = prop.get("unit", "")

                        unit_label = unit_labels.get(
                            property_unit,
                            property_unit
                        )

                        field_label = (
                            f"{property_name}, {unit_label}"
                            if unit_label
                            else property_name
                        )

                        version_key = (
                            f"geo_rock_prop_version_{layer_id}_{property_id}"
                        )

                        if version_key not in st.session_state:
                            st.session_state[version_key] = 0

                        widget_key = (
                            f"geo_rock_prop_{layer_id}_{property_id}_"
                            f"{st.session_state[version_key]}"
                        )

                        prop_col, remove_col = st.columns([5, 1])

                        with prop_col:

                            if property_unit == "class":

                                class_options = (
                                    ["Не задано"]
                                    + prop.get("allowed_values", [])
                                )

                                stored_value = rock_properties.get(
                                    property_id
                                )

                                class_index = (
                                    class_options.index(stored_value)
                                    if stored_value in class_options
                                    else 0
                                )

                                selected_value = st.selectbox(
                                    field_label,
                                    options=class_options,
                                    index=class_index,
                                    key=widget_key
                                )

                                edited_rock_properties[property_id] = (
                                    None
                                    if selected_value == "Не задано"
                                    else selected_value
                                )

                            else:


                                stored_value = rock_properties.get(
                                    property_id
                                )

                                if stored_value is None:
                                    stored_value = prop.get("default")

                                if stored_value is None:
                                    min_value = prop.get("min")

                                    stored_value = (
                                        float(min_value)
                                        if min_value is not None
                                        else 0.0
                                    )


                                if property_id == "density":
                                    step_value = 50.0
                                elif property_unit == "GPa":
                                    step_value = 0.1
                                elif property_id == "poisson_ratio":
                                    step_value = 0.01
                                else:
                                    step_value = 1.0

                                number_kwargs = {
                                    "label": field_label,
                                    "value": float(stored_value),
                                    "step": step_value,
                                    "key": widget_key
                                }

                                if prop.get("min") is not None:
                                    number_kwargs["min_value"] = float(
                                        prop["min"]
                                    )

                                if prop.get("max") is not None:
                                    number_kwargs["max_value"] = float(
                                        prop["max"]
                                    )

                                edited_rock_properties[property_id] = (
                                    st.number_input(**number_kwargs)
                                )

                        with remove_col:

                            if confirm_delete_button(
                                key=f"geo_remove_prop_{layer_id}_{property_id}",
                                label=f"свойство породы «{field_label}»",
                                button_label="Удалить",
                                use_container_width=False,
                            ):
                                remove_property_id = property_id

                    # Удаление выбранного свойства

                    if remove_property_id is not None:

                        edited_rock_properties.pop(
                            remove_property_id,
                            None
                        )

                        version_key = (
                            f"geo_rock_prop_version_"
                            f"{layer_id}_{remove_property_id}"
                        )

                        st.session_state[version_key] = (
                            int(st.session_state[version_key]) + 1
                        )

                        st.session_state["geology_layers"][i][
                            "rock_properties"
                        ] = edited_rock_properties

                        st.rerun()

                    # Формирование списка доступных свойств

                    available_properties = [
                        prop
                        for prop in rock_property_catalog
                        if prop["id"] not in edited_rock_properties
                    ]

                    if available_properties:

                        available_ids = [
                            prop["id"]
                            for prop in available_properties
                        ]

                        available_names = {
                            prop["id"]: prop.get("name", prop["id"])
                            for prop in available_properties
                        }

                        add_version_key = (
                            f"geo_add_prop_version_{layer_id}"
                        )

                        if add_version_key not in st.session_state:
                            st.session_state[add_version_key] = 0

                        add_widget_key = (
                            f"geo_add_prop_select_{layer_id}_"
                            f"{st.session_state[add_version_key]}"
                        )

                        add_col, add_button_col = st.columns([4, 1])

                        with add_col:

                            selected_property_id = st.selectbox(
                                "Выберите свойство",
                                options=available_ids,
                                format_func=lambda x: available_names[x],
                                key=add_widget_key
                            )

                        with add_button_col:

                            if st.button(
                                "Добавить свойство",
                                key=(
                                    f"geo_add_prop_button_{layer_id}_"
                                    f"{st.session_state[add_version_key]}"
                                ),
                                use_container_width=True
                            ):

                                edited_rock_properties[
                                    selected_property_id
                                ] = None

                                st.session_state["geology_layers"][i][
                                    "rock_properties"
                                ] = edited_rock_properties

                                st.session_state[add_version_key] += 1

                                st.rerun()

                    else:

                        st.caption(
                            "Все свойства из справочника добавлены."
                        )


                with st.expander("Гидрогеологические условия", expanded=False):
                    # -----------------------------------------
                    # Водоносность и пластовые характеристики
                    # -----------------------------------------

                    st.markdown("#### Водоносность и пластовые характеристики")

                    water_options = {
                        "unknown": "Не определена",
                        "dry": "Не водоносный",
                        "water_bearing": "Водоносный",
                        "oil_bearing": "Нефтеносный",
                        "gas_bearing": "Газоносный"
                    }

                    old_water = layer.get(
                        "water_bearing", "unknown"
                    )

                    water_keys = list(water_options.keys())

                    water_bearing = st.selectbox(
                        "Характеристика пласта",
                        options=water_keys,
                        format_func=lambda x: water_options[x],
                        index=(
                            water_keys.index(old_water)
                            if old_water in water_keys else 0
                        ),
                        key=f"geo_water_{layer_id}"
                    )
                    # -----------------------------------------
                    # Гидрогеологическая роль
                    # -----------------------------------------

                    old_hydro_role = layer.get(
                        "hydrogeological_role",
                        "unknown"
                    )

                    hydro_role_keys = list(
                        HYDROGEOLOGICAL_ROLES.keys()
                    )

                    hydrogeological_role = st.selectbox(
                        "Гидрогеологическая роль",
                        options=hydro_role_keys,
                        format_func=lambda x: HYDROGEOLOGICAL_ROLES[x],
                        index=(
                            hydro_role_keys.index(old_hydro_role)
                            if old_hydro_role in hydro_role_keys
                            else hydro_role_keys.index("unknown")
                        ),
                        key=f"geo_hydro_role_{layer_id}"
                    )
                    reservoir = dict(
                        layer.get("reservoir_properties", {})
                    )

                    res_col1, res_col2 = st.columns(2)

                    with res_col1:
                        pressure = st.number_input(
                            "Пластовое давление, МПа",
                            min_value=0.0,
                            value=float(reservoir.get("pressure_mpa", 0.0)),
                            step=0.1,
                            key=f"geo_pressure_{layer_id}"
                        )

                    with res_col2:
                        temperature = st.number_input(
                            "Пластовая температура, °C",
                            value=float(reservoir.get("temperature_c", 0.0)),
                            step=1.0,
                            key=f"geo_temperature_{layer_id}"
                        )

                with st.expander("Особенности и геологические осложнения", expanded=False):
                    # -----------------------------------------
                    # Трещиноватость и кавернозность
                    # -----------------------------------------

                    st.markdown("#### Трещиноватость и кавернозность")

                    raw_fracture = layer.get("fracture", {})

                    if isinstance(raw_fracture, dict):
                        fracture_data = raw_fracture.copy()
                    elif isinstance(raw_fracture, str):
                        fracture_data = {"degree": raw_fracture}
                    else:
                        fracture_data = {}

                    fracture_options = {
                        "unknown": "Не определена",
                        "none": "Отсутствует",
                        "weak": "Слабая",
                        "medium": "Средняя",
                        "strong": "Сильная"
                    }

                    old_fracture = fracture_data.get(
                        "degree", "unknown"
                    )

                    fracture_keys = list(fracture_options.keys())

                    fracture_degree = st.selectbox(
                        "Степень трещиноватости",
                        options=fracture_keys,
                        format_func=lambda x: fracture_options[x],
                        index=(
                            fracture_keys.index(old_fracture)
                            if old_fracture in fracture_keys else 0
                        ),
                        key=f"geo_fracture_{layer_id}"
                    )

                    legacy_cavernosity = layer.get("cavernosity")
                    legacy_cavernosity_known = (
                        legacy_cavernosity is not None
                        and float(legacy_cavernosity) > 1.0
                    )
                    cavernosity_known = st.checkbox(
                        "Известен коэффициент кавернозности",
                        value=bool(layer.get(
                            "cavernosity_known", legacy_cavernosity_known
                        )),
                        key=f"geo_cavernosity_known_{layer_id}"
                    )
                    if cavernosity_known:
                        cavernosity = st.number_input(
                            "Коэффициент кавернозности",
                            min_value=1.0,
                            max_value=3.0,
                            value=float(layer.get("cavernosity") or 1.0),
                            step=0.05,
                            key=f"geo_cavernosity_{layer_id}"
                        )
                    else:
                        cavernosity = None
                        st.caption(
                            "Коэффициент не задан. В расчёте цементирования "
                            "для этого слоя будет принято 1,00 с предупреждением."
                        )

                    # -----------------------------------------
                    # Осложнения и примечания
                    # -----------------------------------------

                    st.markdown("#### Геологические осложнения")

                    complications = st.text_area(
                        "Описание осложнений",
                        value=", ".join(
                            layer.get("complications", [])
                        ),
                        key=f"geo_complications_{layer_id}"
                    )

                    notes = st.text_area(
                        "Примечания к слою",
                        value=layer.get("notes") or "",
                        key=f"geo_notes_{layer_id}"
                    )

                # -----------------------------------------
                # Сборка изменённого слоя
                # -----------------------------------------

                edited_layers.append({
                    "id": layer_id,
                    "color": layer_color,
                    "from_m": float(from_m),
                    "to_m": float(to_m),
                    "stratigraphy_id": layer.get(
                        "stratigraphy_id"
                    ),
                    "stratigraphic_index": (
                        stratigraphic_index.strip() or None
                    ),
                    "lithology_ids": lithology_ids,
                    "lithology_conditions": edited_lithology_conditions,
                    "lithology_composition": edited_lithology_composition,
                    "drillability": {
                        "display": drillability_display,
                        "category_ids": drillability_ids,
                        "status": "project_input"
                    },

                    "rock_properties": edited_rock_properties,

                    "reservoir_properties": {
                        "pressure_mpa": pressure,
                        "temperature_c": temperature
                    },

                    "water_bearing": water_bearing,
                    "hydrogeological_role": hydrogeological_role,

                    "fracture": {
                        "degree": fracture_degree
                    },

                    "cavernosity": cavernosity,
                    "cavernosity_known": bool(cavernosity_known),

                    "complications": [
                        x.strip()
                        for x in complications.split(",")
                        if x.strip()
                    ],

                    "notes": notes
                })

        # Сохраняем отредактированные данные слоёв после каждого rerun.
        # Это важно для дополнительных особенностей: при переключении
        # породы виджеты другой породы временно не отображаются, поэтому
        # их значения должны оставаться в модели геологического слоя.
        st.session_state["geology_layers"] = edited_layers

        # ---------------------------------------------
        # Добавление нового пустого слоя
        # ---------------------------------------------

        existing_layer_ids = [
            str(item.get("id"))
            for item in edited_layers
        ]

        layer_labels = {
            item["id"]: (
                f'Интервал {index + 1} · '
                f'{float(item["from_m"]):.2f}–'
                f'{float(item["to_m"]):.2f} м'
            )
            for index, item in enumerate(edited_layers)
        }

        add_col, target_col, insert_col = st.columns([1.4, 2.2, 1.6])

        with add_col:
            add_to_end = st.button(
                "➕ Добавить слой",
                use_container_width=True,
                key="geo_add_layer_bottom"
            )

        with target_col:
            target_layer_id = st.selectbox(
                "Добавить перед интервалом",
                options=existing_layer_ids,
                format_func=lambda value: layer_labels[value],
                index=0 if existing_layer_ids else None,
                placeholder="Выберите слой",
                key="geo_insert_before_target",
                disabled=not existing_layer_ids
            )

        with insert_col:
            add_before = st.button(
                "Добавить перед выбранным",
                use_container_width=True,
                key="geo_add_layer_before",
                disabled=not existing_layer_ids
            )

        if add_to_end or add_before:
            existing_ids = {
                str(item.get("id"))
                for item in edited_layers
            }

            new_number = 1
            new_layer_id = f"layer_added_{new_number:03d}"
            while new_layer_id in existing_ids:
                new_number += 1
                new_layer_id = f"layer_added_{new_number:03d}"

            new_layer = {
                "id": new_layer_id,
                "from_m": 0.0,
                "to_m": 0.0,
                "stratigraphy_id": None,
                "stratigraphic_index": None,
                "lithology_ids": [],
                "lithology_conditions": {},
                "lithology_composition": {},
                "drillability": {
                    "display": "",
                    "category_ids": [],
                    "status": "project_input"
                },
                "rock_properties": {},
                "reservoir_properties": {},
                "water_bearing": "unknown",
                "hydrogeological_role": "unknown",
                "fracture": {},
                "cavernosity": None,
                "cavernosity_known": False,
                "complications": [],
                "notes": ""
            }

            if add_before and target_layer_id is not None:
                target_index = next(
                    index
                    for index, item in enumerate(edited_layers)
                    if item.get("id") == target_layer_id
                )
                edited_layers.insert(target_index, new_layer)
            else:
                edited_layers.append(new_layer)

            st.session_state["geology_layers"] = edited_layers
            st.rerun()

        # ---------------------------------------------
        # Проверка и формирование геологического разреза
        # ---------------------------------------------

        if edited_layers:

            try:
                section = GeologySection(
                    layers=edited_layers,
                    total_depth=float(total_depth),
                    wellhead_elevation=wellhead_elevation,
                    elevation_system=elevation_system
                )

                section.validate(allow_gaps=False)

                if abs(section.depth_coverage - float(total_depth)) > 0.1:
                    raise ValueError(
                        "Геологический разрез не доходит "
                        "до проектной глубины скважины."
                    )

                # Проверка ссылок на справочники
                for layer in edited_layers:
                    geo_db.validate_layer_references(layer)

                geology_data = get_core_geology(
                    edited_layers
                )

                geology_valid = True

                st.success(
                    f"Геологический разрез проверен: "
                    f"{len(edited_layers)} слоёв, "
                    f"глубина {section.depth_coverage:.2f} м."
                )

                # Абсолютные отметки
                if use_absolute_marks:

                    st.subheader(
                        "Абсолютные отметки геологических границ"
                    )

                    absolute_data = section.calculate_absolute_marks()

                    absolute_df = pd.DataFrame([
                        {
                            "Слой": item["id"],
                            "Кровля, м": item["from_m"],
                            "Подошва, м": item["to_m"],
                            "Абсолютная отметка кровли, м": item["absolute_top_m"],
                            "Абсолютная отметка подошвы, м": item["absolute_bottom_m"]
                        }
                        for item in absolute_data
                    ])

                    st.dataframe(
                        absolute_df,
                        use_container_width=True,
                        hide_index=True
                    )

            except Exception as e:

                geology_valid = False

                st.error(
                    f"Ошибка геологического разреза: {e}"
                )

        else:

            st.warning(
                "Добавьте геологические слои."
            )


    # =================================================
    # ВАРИАНТ 2. ЗАГРУЗКА ГЕОЛОГИИ ИЗ CSV / EXCEL
    # =================================================

    elif geology_source == "Загрузить из файла":

        st.subheader("Импорт геологического разреза")

        uploaded_file = st.file_uploader(
            "Выберите файл геологического разреза",
            type=["csv", "xlsx", "xls"],
            key="uploaded_geology_table"
        )

        if uploaded_file is not None:

            try:
                filename = uploaded_file.name.lower()

                if filename.endswith(".csv"):
                    try:
                        df = pd.read_csv(
                            uploaded_file,
                            sep=None,
                            engine="python",
                            encoding="utf-8-sig"
                        )
                    except UnicodeDecodeError:
                        uploaded_file.seek(0)
                        df = pd.read_csv(
                            uploaded_file,
                            sep=None,
                            engine="python",
                            encoding="cp1251"
                        )

                else:
                    df = pd.read_excel(uploaded_file)

                st.markdown("#### Предварительный просмотр")

                st.dataframe(
                    df,
                    use_container_width=True,
                    hide_index=True
                )

                if st.button(
                    "Проверить и загрузить разрез",
                    use_container_width=True
                ):

                    validated_df = validate_uploaded_geology(
                        df.copy(),
                        float(total_depth)
                    )

                    imported_layers = []

                    for i, row in validated_df.iterrows():

                        imported_layers.append({
                            "id": make_layer_id(i),
                            "from_m": float(row["from_m"]),
                            "to_m": float(row["to_m"]),
                            "stratigraphy_id": None,
                            "lithology_ids": [],
                            "drillability": {
                                "display": str(row["category"]),
                                "category_ids": [],
                                "status": "imported"
                            },
                            "rock_properties": {},
                            "reservoir_properties": {},
                            "water_bearing": "unknown",
                            "hydrogeological_role": "unknown",
                            "fracture": {},
                            "cavernosity": None,
                            "cavernosity_known": False,
                            "complications": [],
                            "notes": (
                                f"Стратиграфия: {row['formation']}; "
                                f"Литология: {row['lithology']}"
                            ),
                            "source": uploaded_file.name
                        })

                    section = GeologySection(
                        layers=imported_layers,
                        total_depth=float(total_depth),
                        wellhead_elevation=wellhead_elevation,
                        elevation_system=elevation_system
                    )

                    section.validate(allow_gaps=False)

                    geology_data = [
                        {
                            "from_m": float(row["from_m"]),
                            "to_m": float(row["to_m"]),
                            "formation": str(row["formation"]),
                            "lithology": str(row["lithology"]),
                            "category": str(row["category"])
                        }
                        for _, row in validated_df.iterrows()
                    ]

                    geology_valid = True

                    st.session_state["imported_geology_layers"] = (
                        imported_layers
                    )

                    st.success(
                        f"Разрез успешно загружен: "
                        f"{len(imported_layers)} слоёв."
                    )

                    st.dataframe(
                        pd.DataFrame(geology_data),
                        use_container_width=True,
                        hide_index=True
                    )

                    if use_absolute_marks:

                        st.subheader("Абсолютные отметки")

                        absolute_df = pd.DataFrame(
                            section.calculate_absolute_marks()
                        )

                        st.dataframe(
                            absolute_df[
                                [
                                    "id",
                                    "absolute_top_m",
                                    "absolute_bottom_m"
                                ]
                            ],
                            use_container_width=True,
                            hide_index=True
                        )

            except Exception as e:

                geology_valid = False

                st.error(
                    f"Ошибка импорта геологического разреза: {e}"
                )

    # =================================================
    # ВИЗУАЛИЗАЦИЯ ГЕОЛОГИЧЕСКОГО РАЗРЕЗА
    # =================================================

    if geology_valid and section is not None:

        st.divider()
        st.subheader("Графическое представление геологического разреза")

        import matplotlib.pyplot as plt
        import matplotlib.patches as patches
        from matplotlib.font_manager import FontProperties

        # ---------------------------------------------
        # Режим отображения абсолютных отметок
        # ---------------------------------------------

        show_absolute_marks = (
            use_absolute_marks
            and section.wellhead_elevation is not None
        )

        # ---------------------------------------------
        # Загрузка названий пород и примесей
        # ---------------------------------------------

        lithology_name_by_id = {
            item["id"]: item["name"]
            for item in geo_db.get_lithology()
        }

        stratigraphic_code_by_id = {
            item["id"]: item.get("code", item["id"])
            for item in geo_db.get_stratigraphy()
        }

        inclusion_name_by_id = {
            item["id"]: item["name"]
            for item in geo_db.get_inclusion_types()
        }

        condition_catalog = geo_db.get_reference(
            "lithology"
        ).get("condition_properties", {})

        fraction_name_by_id = {}

        for group in geo_db.get_grain_size_fractions():

            for fraction in group.get("fractions", []):

                fraction_name_by_id[fraction["id"]] = (
                    fraction.get("name", fraction["id"])
                )

        interbed_structure_names = {}

        for item in geo_db.get_interbed_structures():

            interbed_structure_names[item["id"]] = (
                item.get("name", item["id"])
            )

            if item.get("type"):
                interbed_structure_names[item["type"]] = (
                    item.get("name", item["type"])
                )

        # Отображаем интервалы строго по глубине: порядок карточек
        # не должен влиять на видимость подписей и границ.
        display_layers = sorted(
            section.layers,
            key=lambda item: (item.from_m, item.to_m)
        )

        # Проверяем процентный состав до построения разреза.
        invalid_compositions = []
        for layer in display_layers:
            selected_rocks = [
                rock_id for rock_id in layer.lithology_ids
                if rock_id in lithology_name_by_id
            ]
            if selected_rocks:
                total_percent = sum(
                    float((layer.lithology_composition or {}).get(rock_id, 0) or 0)
                    for rock_id in selected_rocks
                )
                if abs(total_percent - 100.0) > 0.05:
                    invalid_compositions.append(
                        f"{layer.from_m:g}–{layer.to_m:g} м: {total_percent:.1f}%"
                    )

        if invalid_compositions:
            st.warning(
                "Нельзя корректно построить литологическую штриховку: "
                "сумма содержания пород должна составлять 100%. "
                "Исправьте состав в следующих слоях: "
                + "; ".join(invalid_compositions)
            )

        # ---------------------------------------------
        # Формат листа геологического разреза.
        paper_col, orientation_col = st.columns(2)
        with paper_col:
            geology_paper = st.selectbox(
                "Формат листа геологического разреза",
                ["A4", "A3", "A2", "A1"],
                index=1,
                key="geology_page_format"
            )
        with orientation_col:
            geology_orientation = st.selectbox(
                "Ориентация листа",
                ["Альбомная", "Книжная"],
                key="geology_page_orientation"
            )
        paper_sizes = {
            "A4": (11.69, 8.27),
            "A3": (16.54, 11.69),
            "A2": (23.39, 16.54),
            "A1": (33.11, 23.39)
        }
        geology_width, geology_height = paper_sizes[geology_paper]
        if geology_orientation == "Книжная":
            geology_width, geology_height = geology_height, geology_width

        # ---------------------------------------------
        # Создание графических областей: гидрогеологическая
        # колонка справа от литологии имеет 20% её ширины.
        fig = plt.figure(figsize=(geology_width, geology_height))

        gs = fig.add_gridspec(
            1,
            5,
            width_ratios=[3.9, 1.5, 0.3, 4.5, 1.8],
            wspace=0.08
        )

        ax_table = fig.add_subplot(gs[0, 0])
        ax = fig.add_subplot(gs[0, 1], sharey=ax_table)
        ax_hydro = fig.add_subplot(gs[0, 2], sharey=ax_table)
        ax_desc = fig.add_subplot(gs[0, 3], sharey=ax_table)
        ax_casing = fig.add_subplot(gs[0, 4], sharey=ax_table)

        # ---------------------------------------------
        # Нейтральная чёрно-белая основа разреза.
        # Цветовая стратиграфическая шкала будет добавлена после
        # подтверждения привязки индексов к нормативной легенде.
        # ---------------------------------------------

        lithology_background = "#FFFFFF"

        # ---------------------------------------------
        # Предварительные графические обозначения пород
        # ---------------------------------------------

        # Монохромные условные знаки литологии.
        # Перед заявлением о полном соответствии ГОСТ требуется
        # сверка каждого знака с официальной таблицей стандарта.
        lithology_hatches = {
            "sand": "...",
            "sand_loose": "...",
            "clay": "---",
            "clay_loose": "---",
            "sandy_loam": "..-",
            "loam": ".-.",
            "gravel": "o.",
            "sandstone": "///",
            "siltstone": "--.",
            "argillite": "xxx",
            "conglomerate": "O.",
            "breccia": "+.",
            "limestone": "++",
            "dolomite": "xx",
            "marl": "-/",
            "gypsum": "\\\\",
            "anhydrite": "||",
            "halite": "+",
            "granite": "o.",
            "basalt": "xxx",
            "diabase": "++",
            "quartzite": "///",
            "gneiss": "\\\\\\\\",
            "crystalline_schist": "|||",
            "peat": "....",
            "lignite": "oo",
            "hard_coal": "xx"
        }

        # ---------------------------------------------
        # Гидрогеологические обозначения
        # ---------------------------------------------

        hydro_styles = {
            "aquifer": {
                "label": "Водоносный горизонт",
                "color": "#1677C8",
                "hatch": "///"
            },
            "weak_aquifer": {
                "label": "Слабоводоносный горизонт",
                "color": "#39A9DB",
                "hatch": "..."
            },
            "sporadic": {
                "label": "Спорадический",
                "color": "#E69B35",
                "hatch": "xx"
            },
            "aquitard": {
                "label": "Водоупор",
                "color": "#555555",
                "hatch": "---"
            },
            "relative_aquitard": {
                "label": "Относительный водоупор",
                "color": "#987044",
                "hatch": "\\\\"
            }
        }

        used_hydro_roles = set()

        # ---------------------------------------------
        # Общая глубинная шкала
        # ---------------------------------------------

        ax_table.set_xlim(0, 4)

        ax_table.set_ylim(
            float(total_depth),
            0
        ) 
        # ---------------------------------------------
        # Заголовки таблицы
        # ---------------------------------------------

        column_titles = [
            "Индекс",
            "Кровля, м",
            "Подошва, м",
            "Мощность, м"
        ]

        ax_table.set_xticks([
            0.5,
            1.5,
            2.5,
            3.5
        ])

        ax_table.set_xticklabels(
            column_titles,
            fontsize=9
        )

        ax_table.tick_params(
            axis="x",
            top=True,
            bottom=False,
            labeltop=True,
            labelbottom=False,
            length=0,
            pad=10
        )

        ax_table.set_ylabel("Глубина, м")

        # ---------------------------------------------
        # Формирование таблицы геологических слоёв
        # ---------------------------------------------

        for layer in display_layers:

            top = layer.from_m
            bottom = layer.to_m
            thickness = bottom - top

            stratigraphic_index = (
                layer.stratigraphic_index
                or stratigraphic_code_by_id.get(
                    layer.stratigraphy_id,
                    ""
                )
                or ""
            )

            if show_absolute_marks:

                roof_value = section.depth_to_elevation(top)

                bottom_value = section.depth_to_elevation(
                    bottom
                )

            else:

                roof_value = top
                bottom_value = bottom

            row_values = [
                stratigraphic_index,
                f"{roof_value:.2f}",
                f"{bottom_value:.2f}",
                f"{thickness:.2f}"
            ]

            for column_index, value in enumerate(row_values):

                cell = patches.Rectangle(
                    (column_index, top),
                    1,
                    thickness,
                    facecolor="white",
                    edgecolor="black",
                    linewidth=0.8,
                    zorder=2
                )

                ax_table.add_patch(cell)

                ax_table.text(
                    column_index + 0.5,
                    top + thickness / 2,
                    value,
                    ha="center",
                    va="center",
                    fontsize=8,
                    zorder=3,
                    clip_on=False
                )

        # ---------------------------------------------
        # Масштабируемое отображение литологии
        # ---------------------------------------------

        # Нейтральная белая основа без цветового кодирования слоёв.
        for layer in display_layers:

            top = layer.from_m
            bottom = layer.to_m
            thickness = bottom - top

            layer_color = getattr(layer, "color", None) or "#FFFFFF"
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(layer_color)):
                layer_color = "#FFFFFF"
            base_rect = patches.Rectangle(
                (0, top),
                1,
                thickness,
                facecolor=layer_color,
                edgecolor="black",
                linewidth=0.8,
                zorder=1
            )
            ax.add_patch(base_rect)

            rock_ids = [
                rock_id
                for rock_id in layer.lithology_ids
                if rock_id in lithology_name_by_id
            ]
            composition = layer.lithology_composition or {}

            # Каждая порода занимает часть мощности слоя,
            # пропорциональную своему процентному содержанию.
            # Порядок полос строго соответствует порядку lithology_ids.
            positive_rocks = [
                (rock_id, float(composition.get(rock_id, 0) or 0))
                for rock_id in rock_ids
                if float(composition.get(rock_id, 0) or 0) > 0
            ]
            composition_total = sum(
                percentage for _, percentage in positive_rocks
            )

            # Некорректный состав не нормируем автоматически:
            # при сумме, отличной от 100%, штриховку не рисуем.
            if positive_rocks and abs(composition_total - 100.0) <= 0.05:
                zone_top = top

                for rock_id, percentage in positive_rocks:
                    zone_thickness = thickness * percentage / 100.0
                    zone_bottom = zone_top + zone_thickness

                    rock_rect = patches.Rectangle(
                        (0, zone_top),
                        1,
                        zone_thickness,
                        facecolor="none",
                        edgecolor="black",
                        hatch=lithology_hatches.get(rock_id, "..."),
                        linewidth=0.25,
                        zorder=2
                    )
                    ax.add_patch(rock_rect)
                    zone_top = zone_bottom

            # Гидрогеологические обозначения вынесены в отдельную
            # узкую колонку справа от литологического разреза.
            hydro_role = layer.hydrogeological_role
            hydro_style = hydro_styles.get(hydro_role)
            if hydro_style:
                used_hydro_roles.add(hydro_role)
                hydro_rect = patches.Rectangle(
                    (0, top),
                    1,
                    thickness,
                    facecolor="white",
                    edgecolor=hydro_style["color"],
                    hatch=hydro_style["hatch"],
                    linewidth=0.5,
                    zorder=2
                )
                ax_hydro.add_patch(hydro_rect)

        # ---------------------------------------------
        # Настройки литологической и гидрогеологической колонок
        # ---------------------------------------------

        ax_hydro.set_xlim(0, 1)
        ax_hydro.set_ylim(float(total_depth), 0)
        ax_hydro.set_xticks([])
        ax_hydro.tick_params(axis="y", labelleft=False, left=False)
        ax_hydro.set_title("Водоносность", fontsize=8, pad=10)

        ax.set_xlim(0, 1)

        ax.set_ylim(
            float(total_depth),
            0
        )

        ax.set_xticks([])

        ax.tick_params(
            axis="y",
            labelleft=False
        )

        ax.set_title(
            "Литологический разрез",
            fontsize=10,
            pad=10
        )
        # ---------------------------------------------
        # Текстовая колонка литологического описания.
        # Вертикальная шкала совпадает с таблицей и литологической колонкой:
        # каждый прямоугольник занимает фактическую мощность своего слоя.
        ax_desc.set_title(
            "Литологическое описание",
            fontsize=10,
            pad=10
        )
        ax_desc.set_xlim(0, 1)
        ax_desc.set_ylim(float(total_depth), 0)
        ax_desc.set_xticks([])
        ax_desc.tick_params(axis="y", left=False, labelleft=False)

        # Расширения образуют самостоятельную вертикальную компоновку:
        # каждый следующий слой смещается на сумму расширений выше него.
        description_cumulative_shift = 0.0
        for layer_index, layer in enumerate(display_layers):
            top = float(layer.from_m)
            bottom = float(layer.to_m)
            thickness = max(0.0, bottom - top)
            if thickness <= 0:
                continue

            display_top = top + description_cumulative_shift
            display_bottom = bottom + description_cumulative_shift

            rock_ids = [
                rock_id
                for rock_id in layer.lithology_ids
                if rock_id in lithology_name_by_id
            ]
            composition = layer.lithology_composition or {}
            conditions = layer.lithology_conditions or {}

            # Основные породы перечисляются в одну строку.
            # Значения характеристик добавляются непосредственно к названию.
            rock_descriptions = []
            for rock_id in rock_ids:
                try:
                    percentage = float(composition.get(rock_id, 0) or 0)
                except (TypeError, ValueError):
                    percentage = 0.0
                if percentage <= 0:
                    continue

                rock_name = lithology_name_by_id[rock_id].lower()
                rock_conditions = conditions.get(rock_id, {})
                property_phrases = []

                if isinstance(rock_conditions, dict):
                    for property_id, value in rock_conditions.items():
                        if value is None or value == "" or value == []:
                            continue

                        property_data = condition_catalog.get(property_id, {})
                        property_name = str(
                            property_data.get("name", property_id)
                        ).lower()

                        if isinstance(value, (list, tuple, set)):
                            value_text = ", ".join(str(item) for item in value if item)
                        elif isinstance(value, dict):
                            value_text = ", ".join(
                                str(item) for item in value.values() if item
                            )
                        else:
                            value_text = str(value)

                        if not value_text:
                            continue

                        value_text = value_text.strip()
                        # Эти значения являются готовыми описательными
                        # прилагательными: "крупнозернистый", "тугопластичная".
                        if property_id in {
                            "grain_size",
                            "consistency",
                            "density_state",
                            "weathering",
                        }:
                            property_phrases.append(value_text.lower())
                        elif property_id == "cementation":
                            property_phrases.append(
                                f"{value_text.lower()} цементация"
                            )
                        else:
                            property_phrases.append(
                                f"{property_name}: {value_text.lower()}"
                            )

                rock_text = rock_name
                if property_phrases:
                    rock_text += " " + ", ".join(property_phrases)
                rock_text += f" ({percentage:g}%)"
                rock_descriptions.append(rock_text)

            description_lines = []
            if rock_descriptions:
                description_lines.append("; ".join(rock_descriptions))
            else:
                description_lines.append("Литологический состав не указан")

            # Дополнительные особенности сохраняются в описании,
            # но не меняют вертикальную высоту основного слоя.
            inclusions = conditions.get("__inclusions__", [])
            inclusion_descriptions = []
            for inclusion in inclusions:
                if not isinstance(inclusion, dict):
                    continue
                inclusion_name = inclusion_name_by_id.get(
                    inclusion.get("id"),
                    inclusion.get("id", "Неизвестное включение")
                )
                host_name = lithology_name_by_id.get(
                    inclusion.get("host_rock_id"), ""
                )
                fraction_name = fraction_name_by_id.get(
                    inclusion.get("fraction_id"), ""
                )
                inclusion_text = inclusion_name
                if fraction_name:
                    inclusion_text += f" ({fraction_name})"
                if host_name:
                    inclusion_text += f" в породе: {host_name}"
                inclusion_descriptions.append(inclusion_text)

            if inclusion_descriptions:
                description_lines.append(
                    "Примеси и включения: " + "; ".join(inclusion_descriptions)
                )

            interbeds = conditions.get("__interbeds__", [])
            interbed_descriptions = []
            sorted_interbeds = sorted(
                [item for item in interbeds if isinstance(item, dict)],
                key=lambda item: float(item.get("from_m", 0) or 0)
            )
            for interbed in sorted_interbeds:
                interbed_rock_name = lithology_name_by_id.get(
                    interbed.get("lithology_id"),
                    interbed.get("lithology_id", "Неизвестная порода")
                )
                structure_name = interbed_structure_names.get(
                    interbed.get("structure_id"),
                    "Прослой / линза"
                )
                interbed_from = float(interbed.get("from_m", 0) or 0)
                interbed_to = float(interbed.get("to_m", 0) or 0)
                interbed_text = (
                    f"{structure_name.lower()}: {interbed_rock_name.lower()} "
                    f"{interbed_from:.2f}–{interbed_to:.2f} м"
                )
                host_rock_name = lithology_name_by_id.get(
                    interbed.get("host_rock_id"), ""
                )
                if host_rock_name:
                    interbed_text += f" в породе: {host_rock_name.lower()}"
                interbed_descriptions.append(interbed_text)

            if interbed_descriptions:
                description_lines.append(
                    "Прослои и линзы: " + "; ".join(interbed_descriptions)
                )

            # Разбиваем описание на строки по фактической ширине
            # колонки, затем равномерно распределяем пробелы в строках.
            fontsize = 7.5
            font_properties = FontProperties(size=fontsize)
            ax_desc.figure.canvas.draw()
            renderer = ax_desc.figure.canvas.get_renderer()
            available_width_pt = ax_desc.bbox.width * 72.0 / ax_desc.figure.dpi * 0.92
            space_width = renderer.get_text_width_height_descent(
                " ", font_properties, ismath=False
            )[0]

            wrapped_paragraphs = []
            for paragraph in description_lines:
                words = paragraph.split()
                if not words:
                    wrapped_paragraphs.append([""])
                    continue
                paragraph_rows = []
                current_words = []
                current_width = 0.0
                for word in words:
                    word_width = renderer.get_text_width_height_descent(
                        word, font_properties, ismath=False
                    )[0]
                    candidate_width = (
                        current_width + (space_width if current_words else 0.0)
                        + word_width
                    )
                    if current_words and candidate_width > available_width_pt:
                        paragraph_rows.append(current_words)
                        current_words = [word]
                        current_width = word_width
                    else:
                        current_words.append(word)
                        current_width = candidate_width
                if current_words:
                    paragraph_rows.append(current_words)
                wrapped_paragraphs.append(paragraph_rows)

            text_rows = [
                row
                for paragraph_rows in wrapped_paragraphs
                for row in paragraph_rows
            ]
            line_count = max(1, len(text_rows))

            plot_height_in = max(1.0, geology_height * 0.76)
            points_per_line = fontsize * 1.45
            line_height_m = (
                points_per_line / 72.0
                * float(total_depth) / plot_height_in
            )
            required_height = line_count * line_height_m + 3.0
            extra_height = max(0.0, required_height - thickness)
            cell_bottom = display_bottom + extra_height

            if extra_height > 0.5:
                # Перегибы боковых граней ставим на уровне первой
                # строки текста, а нижняя часть расширения остаётся
                # симметричной и заканчивается под последней строкой.
                bend_depth = min(
                    display_bottom,
                    display_top + line_height_m
                )
                cell_vertices = [
                    (0.0, display_top),
                    (1.0, display_top),
                    (1.0, bend_depth),
                    (0.82, cell_bottom),
                    (0.18, cell_bottom),
                    (0.0, bend_depth),
                ]
                row_rect = patches.Polygon(
                    cell_vertices,
                    closed=True,
                    facecolor="#FFFFFF",
                    edgecolor="black",
                    linewidth=0.8,
                    zorder=4
                )
            else:
                row_rect = patches.Rectangle(
                    (0, display_top),
                    1,
                    thickness,
                    facecolor="#FFFFFF",
                    edgecolor="black",
                    linewidth=0.8,
                    zorder=1
                )
            ax_desc.add_patch(row_rect)

            # Строки располагаются по левому краю с обычными пробелами.
            # Ширина строки уже рассчитана при переносе выше; не растягиваем
            # промежутки между словами, чтобы текст оставался компактным.
            current_row_index = 0
            for paragraph_rows in wrapped_paragraphs:
                for words in paragraph_rows:
                    if not words:
                        current_row_index += 1
                        continue

                    y_position = display_top + 2.0 + current_row_index * line_height_m
                    ax_desc.annotate(
                        " ".join(words),
                        xy=(0.035, y_position),
                        xycoords=("axes fraction", "data"),
                        ha="left",
                        va="top",
                        fontsize=fontsize,
                        color="black",
                        clip_on=True,
                        zorder=5
                    )
                    current_row_index += 1

            # Следующий интервал начинается на новой отметке после
            # расширения текущей ячейки. Это смещает и его границу,
            # и текст, сохраняя исходные глубины в остальных колонках.
            description_cumulative_shift += extra_height

        # Удлиняем только ось описаний, чтобы нижние смещённые ячейки
        # оставались внутри листа и не обрезались по нижнему краю.
        ax_desc.set_ylim(
            float(total_depth) + description_cumulative_shift,
            0
        )

        # ---------------------------------------------
        # Колонка конструкции скважины
        # Глубины совпадают с литологией; названия колонн не выводятся.
        # Обычная колонна начинается от устья, потайная имеет две отметки.
        # ---------------------------------------------

        ax_casing.set_title(
            "Конструкция скважины",
            fontsize=10,
            pad=10
        )
        ax_casing.set_xlim(0, 1)
        ax_casing.set_ylim(float(total_depth), 0)
        ax_casing.set_xticks([])
        ax_casing.tick_params(axis="y", left=False, labelleft=False)

        valid_casings = []
        saved_casing_rows = st.session_state.get("casing_rows", [])
        for casing in saved_casing_rows:
            try:
                casing_top = float(casing.get("from_m", 0) or 0)
                casing_bottom = float(casing.get("to_m", 0) or 0)
                casing_diameter = float(casing.get("od_mm") or 0)
            except (TypeError, ValueError):
                continue

            if (
                casing_diameter > 0
                and casing_bottom > casing_top
                and casing_top < float(total_depth)
                and casing_bottom > 0
            ):
                valid_casings.append((
                    max(0.0, casing_top),
                    min(float(total_depth), casing_bottom),
                    casing_diameter
                ))

        if valid_casings:
            max_casing_diameter = max(item[2] for item in valid_casings)

            # Сначала широкие колонны, затем более узкие:
            # так сохраняется видимость вложенной конструкции.
            for casing_top, casing_bottom, casing_diameter in sorted(
                valid_casings,
                key=lambda item: item[2],
                reverse=True
            ):
                casing_width = 0.66 * casing_diameter / max_casing_diameter
                casing_left = 0.5 - casing_width / 2

                casing_rect = patches.Rectangle(
                    (casing_left, casing_top),
                    casing_width,
                    casing_bottom - casing_top,
                    facecolor="white",
                    edgecolor="black",
                    linewidth=1.1,
                    zorder=3
                )
                ax_casing.add_patch(casing_rect)

                # Диаметр располагаем внутри соответствующей колонны.
                # Стрелки направлены к её левой и правой границам.
                middle_depth = (casing_top + casing_bottom) / 2
                arrow_half_width = min(
                    0.13,
                    max(0.06, casing_width * 0.22)
                )
                ax_casing.annotate(
                    "",
                    xy=(casing_left + 0.012, middle_depth),
                    xytext=(0.5 - arrow_half_width, middle_depth),
                    arrowprops=dict(
                        arrowstyle="-|>",
                        color="black",
                        linewidth=0.85,
                        shrinkA=0,
                        shrinkB=0
                    ),
                    zorder=5
                )
                ax_casing.annotate(
                    "",
                    xy=(casing_left + casing_width - 0.012, middle_depth),
                    xytext=(0.5 + arrow_half_width, middle_depth),
                    arrowprops=dict(
                        arrowstyle="-|>",
                        color="black",
                        linewidth=0.85,
                        shrinkA=0,
                        shrinkB=0
                    ),
                    zorder=5
                )
                ax_casing.text(
                    0.5,
                    middle_depth,
                    f"Ø{casing_diameter:g}",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    fontweight="bold",
                    color="black",
                    bbox=dict(
                        facecolor="white",
                        edgecolor="none",
                        alpha=0.96,
                        pad=1.5
                    ),
                    clip_on=True,
                    zorder=6
                )

                # Отметки глубин оформляем как выносные подписи:
                # увеличенный жирный шрифт и линия-указатель к границе
                # соответствующей обсадной колонны.
                def add_depth_callout(depth_value, vertical_alignment):
                    casing_right = casing_left + casing_width
                    label_x = 0.91
                    leader_end_x = min(0.86, max(casing_right + 0.025, 0.70))
                    ax_casing.annotate(
                        "",
                        xy=(casing_right, depth_value),
                        xytext=(leader_end_x, depth_value),
                        arrowprops=dict(
                            arrowstyle="-|>",
                            color="black",
                            linewidth=0.85,
                            shrinkA=0,
                            shrinkB=0
                        ),
                        zorder=6
                    )
                    ax_casing.text(
                        label_x,
                        depth_value,
                        f"{depth_value:g}",
                        ha="center",
                        va=vertical_alignment,
                        fontsize=8.5,
                        fontweight="bold",
                        color="black",
                        bbox=dict(
                            facecolor="white",
                            edgecolor="none",
                            alpha=0.96,
                            pad=1.2
                        ),
                        clip_on=True,
                        zorder=7
                    )

                if casing_top > 0.001:
                    add_depth_callout(casing_top, "bottom")

                add_depth_callout(casing_bottom, "top")
        else:
            ax_casing.text(
                0.5,
                0.5,
                "Конструкция\nне задана",
                transform=ax_casing.transAxes,
                ha="center",
                va="center",
                fontsize=7
            )

        # Получаем расположение фильтров непосредственно для геологического
        # разреза: блок конструкции может не выполняться в текущем проходе
        # Streamlit, поэтому локальная переменная из него здесь недоступна.
        filter_locations = []
        saved_filter_rows = st.session_state.get("well_filters", [])
        if saved_filter_rows and saved_casing_rows:
            try:
                geology_filter_well = Well(
                    casings=saved_casing_rows,
                    total_depth=float(total_depth),
                    filters=saved_filter_rows
                )
                filter_locations = geology_filter_well.get_filter_locations()
            except Exception as filter_error:
                st.warning(
                    f"Не удалось отобразить фильтровые участки в геологическом разрезе: {filter_error}"
                )

        # Фильтровые участки отображаются поверх обсадных колонн
        # теми же условными знаками, что и на общей схеме конструкции.
        max_casing_for_filters = max(
            (item[2] for item in valid_casings),
            default=0.0
        )
        for filter_data in filter_locations:
            if filter_data.get("section_type") == "sump":
                continue
            selected_types = filter_data.get("filter_types", [])
            hatch_parts = []
            if "slotted" in selected_types:
                hatch_parts.append(
                    "|" * 4
                    if filter_data.get("slot_orientation", "vertical") == "vertical"
                    else "-" * 4
                )
            if "perforated" in selected_types:
                hatch_parts.append(". .")
            if "screen" in selected_types:
                hatch_parts.append("++")
            filter_hatch = "".join(hatch_parts)

            for section in filter_data.get("sections", []):
                section_top = float(section.get("from_m", 0))
                section_bottom = float(section.get("to_m", 0))
                if section_bottom <= section_top:
                    continue
                if section.get("casings") and max_casing_for_filters > 0:
                    inner_casing = min(
                        section["casings"], key=lambda item: float(item.get("od_mm") or 0)
                    )
                    diameter = float(inner_casing.get("od_mm") or 0)
                    if diameter <= 0:
                        continue
                    filter_width = 0.66 * diameter / max_casing_for_filters
                elif "open_hole" in selected_types:
                    filter_width = 0.66
                else:
                    continue
                filter_rect = patches.Rectangle(
                    (0.5 - filter_width / 2, section_top),
                    filter_width,
                    section_bottom - section_top,
                    facecolor="white",
                    edgecolor="#222222",
                    hatch=filter_hatch,
                    linewidth=0.65,
                    zorder=5
                )
                ax_casing.add_patch(filter_rect)

        # Общая шкала глубин
        # ---------------------------------------------

        depth_ticks = list(
            range(
                0,
                int(total_depth) + 1,
                100
            )
        )

        if (
            not depth_ticks
            or abs(depth_ticks[-1] - total_depth) > 0.001
        ):

            depth_ticks.append(
                float(total_depth)
            )

        ax_table.set_yticks(depth_ticks)

        if show_absolute_marks:

            elevation_labels = [
                f"{section.depth_to_elevation(float(depth)):.2f}"
                for depth in depth_ticks
            ]

            ax_table.set_yticklabels(
                elevation_labels
            )

            ax_table.set_ylabel(
                "Абсолютная отметка, м"
            )

        else:

            ax_table.set_ylabel(
                "Глубина, м"
            )

        # ---------------------------------------------
        # Настройки оси литологического разреза
        # ---------------------------------------------

        ax.set_ylim(
            float(total_depth),
            0
        )

        ax.tick_params(
            axis="y",
            left=False,
            labelleft=False
        )

        # ---------------------------------------------
        # Настройки текстовой колонки
        # ---------------------------------------------

        ax_desc.set_ylim(
            float(total_depth),
            0
        )

        ax_desc.tick_params(
            axis="both",
            length=0,
            labelleft=False,
            labelbottom=False
        )

        ax_casing.set_ylim(float(total_depth), 0)
        ax_casing.tick_params(
            axis="both",
            length=0,
            labelleft=False,
            labelbottom=False
        )

        # ---------------------------------------------
        # Легенда гидрогеологических ролей
        # ---------------------------------------------

        if used_hydro_roles:

            hydro_legend_items = [
                patches.Patch(
                    facecolor="white",
                    edgecolor=hydro_styles[key]["color"],
                    hatch=hydro_styles[key]["hatch"],
                    label=hydro_styles[key]["label"]
                )
                for key in hydro_styles
                if key in used_hydro_roles
            ]

            fig.legend(
                handles=hydro_legend_items,
                loc="lower center",
                bbox_to_anchor=(0.5, 0.015),
                ncol=min(
                    len(hydro_legend_items),
                    3
                ),
                fontsize=8,
                title="Гидрогеологические обозначения"
            )

        # ---------------------------------------------
        # Финальное оформление
        # ---------------------------------------------

        fig.subplots_adjust(
            left=0.08,
            right=0.98,
            top=0.90,
            bottom=0.14,
            wspace=0.08
        )

        st.pyplot(
            fig,
            use_container_width=True
        )

        plt.close(fig)


        # Таблица интервалов
        st.markdown("#### Сводная таблица геологических интервалов")

        geology_summary = []
        hydro_flag_labels = {
            "aquifer": "Водоносный",
            "weak_aquifer": "Слабоводоносный",
            "sporadic": "Спорадический",
            "aquitard": "Водоупорный",
            "relative_aquitard": "Относительный водоупор",
            "unknown": "Не определено",
        }

        for layer in display_layers:
            stratigraphic_index = (
                layer.stratigraphic_index
                or stratigraphic_code_by_id.get(
                    layer.stratigraphy_id,
                    layer.stratigraphy_id or ""
                )
                or "Не указан"
            )
            rock_names = [
                lithology_name_by_id.get(rock_id, rock_id)
                for rock_id in layer.lithology_ids
            ]

            geology_summary.append({
                "Интервал": layer.id,
                "Индекс горизонта": stratigraphic_index,
                "Кровля, м": layer.from_m,
                "Гидрогеологический флаг": hydro_flag_labels.get(
                    layer.hydrogeological_role,
                    "Не определено"
                ),
                "Подошва, м": layer.to_m,
                "Мощность, м": layer.thickness_m,
                "Литология": ", ".join(rock_names) or "Не указана",
                "Буримость": layer.drillability.get(
                    "display", "Не указана"
                ),
            })

        st.dataframe(
            pd.DataFrame(geology_summary),
            use_container_width=True,
            hide_index=True,
        )

    # =================================================
    # ВАРИАНТ 2. ЗАГРУЗКА ГЕОЛОГИИ ИЗ EXCEL / CSV
    # =================================================

    elif geology_source == "Загрузить из файла":

        st.subheader("Импорт геологического разреза")

        uploaded_file = st.file_uploader(
            "Выберите файл геологического разреза",
            type=["csv", "xlsx"],
            key="geology_file_upload"
        )

        if uploaded_file is not None:

            try:

                # Чтение файла
                if uploaded_file.name.lower().endswith(".csv"):

                    df = pd.read_csv(uploaded_file)

                else:

                    df = pd.read_excel(uploaded_file)

                st.markdown("#### Предварительный просмотр")

                st.dataframe(
                    df,
                    use_container_width=True,
                    hide_index=True
                )

                if st.button(
                    "Проверить и загрузить разрез",
                    use_container_width=True
                ):

                    try:

                        df = validate_uploaded_geology(
                            df,
                            float(total_depth)
                        )

                        geology_data = df.to_dict(
                            orient="records"
                        )

                        section = GeologySection(
                            layers=[
                                {
                                    "id": make_layer_id(i),
                                    "from_m": float(row["from_m"]),
                                    "to_m": float(row["to_m"]),
                                    "notes": str(row.get("formation", "")),
                                    "lithology_ids": [],
                                    "stratigraphy_id": None
                                }
                                for i, row in df.iterrows()
                            ],
                            total_depth=float(total_depth),
                            wellhead_elevation=wellhead_elevation,
                            elevation_system=elevation_system
                        )

                        section.validate(
                            allow_gaps=False
                        )

                        geology_valid = True

                        st.session_state["uploaded_geology_data"] = geology_data

                        st.success(
                            f"Геологический разрез успешно загружен: "
                            f"{len(df)} слоёв."
                        )

                        st.dataframe(
                            df,
                            use_container_width=True,
                            hide_index=True
                        )

                    except Exception as e:

                        geology_valid = False

                        st.error(
                            f"Ошибка проверки файла: {e}"
                        )

            except Exception as e:

                st.error(
                    f"Не удалось прочитать файл: {e}"
                )

        else:

            st.info(
                "Загрузите файл CSV или Excel "
                "с геологическим разрезом."
            )

    # Название проекта задаётся в общей панели вверху приложения.

# Сохраняем итоговое состояние после формирования всех разделов и карточек.
# Данные записываются в localStorage профиля текущего браузера.
try:
    write_browser_project(_project_state_snapshot())
except Exception as error:
    st.warning(f"Не удалось выполнить автосохранение в браузере: {error}")
