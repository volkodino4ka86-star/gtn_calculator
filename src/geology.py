
"""
geology.py

Геологический модуль инженерного калькулятора ГТН.

Возможности:
- Загрузка геологических справочников JSON.
- Работа с геологическими слоями.
- Проверка геологического разреза.
- Пересчёт глубин в абсолютные отметки.
- Импорт и экспорт геологических проектов.
- Загрузка готовых геологических проектов.
- Проверка ссылок между справочниками.
- Контроль качества исходных данных.
"""

import json
import math
import csv
import copy

from pathlib import Path
from typing import Optional, List, Dict, Any


# =========================================================
# 1. ИСКЛЮЧЕНИЯ
# =========================================================

class GeologyError(Exception):
    """Базовая ошибка геологического модуля."""
    pass


class GeologyValidationError(GeologyError):
    """Ошибка проверки геологического разреза."""
    pass


class GeologyDatabaseError(GeologyError):
    """Ошибка загрузки геологических справочников."""
    pass


class GeologyImportError(GeologyError):
    """Ошибка импорта геологического проекта."""
    pass


class GeologyExportError(GeologyError):
    """Ошибка экспорта геологического проекта."""
    pass


# =========================================================
# 2. КОНСТАНТЫ МОДУЛЯ
# =========================================================

DEFAULT_CAVERNOSITY = 1.25

DEFAULT_ALLOW_GAPS = False

DEFAULT_ELEVATION_SYSTEM = "БСВ"

DEFAULT_ENCODING = "utf-8"
# Гидрогеологические роли геологических слоёв
HYDROGEOLOGICAL_ROLES = {
    "aquifer": "Водоносный горизонт",
    "weak_aquifer": "Слабоводоносный горизонт",
    "sporadic": "Спорадический",
    "aquitard": "Водоупор",
    "relative_aquitard": "Относительный водоупор",
    "unknown": "Не определено"
}

# =========================================================
# 3. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# =========================================================

def _finite_float(value, field_name):
    """
    Проверка числового значения.

    Запрещает:
    - нечисловые значения;
    - бесконечность;
    - NaN.
    """

    try:
        result = float(value)

    except (TypeError, ValueError):
        raise GeologyValidationError(
            f"Поле '{field_name}' должно быть числом."
        )

    if not math.isfinite(result):
        raise GeologyValidationError(
            f"Поле '{field_name}' содержит недопустимое число."
        )

    return result


def _positive_float(value, field_name):
    """Проверка положительного числового значения."""

    result = _finite_float(value, field_name)

    if result <= 0:
        raise GeologyValidationError(
            f"Поле '{field_name}' должно быть больше нуля."
        )

    return result


def _non_negative_float(value, field_name):
    """Проверка неотрицательного числового значения."""

    result = _finite_float(value, field_name)

    if result < 0:
        raise GeologyValidationError(
            f"Поле '{field_name}' не может быть отрицательным."
        )

    return result


def _unique_ids(items, description):
    """
    Проверка уникальности идентификаторов
    в геологических справочниках.
    """

    if not isinstance(items, list):
        raise GeologyDatabaseError(
            f"Справочник '{description}' должен быть списком."
        )

    ids = []

    for item in items:

        if not isinstance(item, dict):
            raise GeologyDatabaseError(
                f"Некорректная запись в справочнике "
                f"'{description}'."
            )

        item_id = item.get("id")

        if not isinstance(item_id, str) or not item_id.strip():
            raise GeologyDatabaseError(
                f"В справочнике '{description}' "
                "найдена запись без идентификатора."
            )

        ids.append(item_id)

    if len(ids) != len(set(ids)):
        raise GeologyDatabaseError(
            f"В справочнике '{description}' "
            "обнаружены повторяющиеся ID."
        )

    return set(ids)


def _deep_copy(data):
    """Безопасное копирование исходных данных."""

    return copy.deepcopy(data)


def _load_json_file(filepath):
    """
    Универсальная загрузка JSON-файла.
    """

    path = Path(filepath)

    if not path.is_file():
        raise GeologyDatabaseError(
            f"Файл не найден: {path}"
        )

    try:
        with open(
            path,
            "r",
            encoding=DEFAULT_ENCODING
        ) as file:

            data = json.load(file)

    except json.JSONDecodeError as exc:
        raise GeologyDatabaseError(
            f"Ошибка JSON в файле {path.name}: {exc}"
        ) from exc

    except OSError as exc:
        raise GeologyDatabaseError(
            f"Ошибка чтения файла {path}: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise GeologyDatabaseError(
            f"Корневой элемент {path.name} "
            "должен быть JSON-объектом."
        )

    return data


def _validate_interval(from_m, to_m):
    """
    Проверка интервала глубин.
    """

    start = _non_negative_float(
        from_m,
        "from_m"
    )

    end = _positive_float(
        to_m,
        "to_m"
    )

    if end <= start:
        raise GeologyValidationError(
            "Конечная глубина должна быть больше начальной."
        )

    return start, end


def _round_value(value, digits=3):
    """Округление числового результата."""

    return round(
        _finite_float(value, "calculation_result"),
        digits
    )


# =========================================================
# 4. ВСПОМОГАТЕЛЬНАЯ ПРОВЕРКА СТРУКТУРЫ
# =========================================================

def _require_dict(data, description):
    """Проверка, что объект является словарём."""

    if not isinstance(data, dict):
        raise GeologyValidationError(
            f"{description} должен быть словарём."
        )

    return True


def _require_list(data, description):
    """Проверка, что объект является списком."""

    if not isinstance(data, list):
        raise GeologyValidationError(
            f"{description} должен быть списком."
        )

    return True


def _optional_dict(data, default=None):
    """Получение словаря с безопасным значением по умолчанию."""

    if data is None:
        return {} if default is None else copy.deepcopy(default)

    if not isinstance(data, dict):
        raise GeologyValidationError(
            "Ожидается словарь геологических свойств."
        )

    return copy.deepcopy(data)


def _optional_list(data, default=None):
    """Получение списка с безопасным значением по умолчанию."""

    if data is None:
        return [] if default is None else copy.deepcopy(default)

    if not isinstance(data, list):
        raise GeologyValidationError(
            "Ожидается список геологических данных."
        )

    return copy.deepcopy(data)


# =========================================================
# 5. ГЕОЛОГИЧЕСКАЯ БАЗА ДАННЫХ
# =========================================================

class GeologyDatabase:
    """Загрузка и проверка геологических справочников."""

    REQUIRED_FILES = [
        "stratigraphy.json",
        "lithology.json",
        "lithology_symbols.json",
        "lithology_inclusions.json",
        "lithology_interbeds.json",
        "grain_size_fractions.json",
        "drillability.json",
        "rock_properties.json",
        "reservoir_properties.json",
        "fracture_cavernosity.json",
        "formations.json",
        "schema.json"
    ]

    DRILLABILITY_FILES = {
        "drillability_catalog": (
            Path("drillability") / "catalog.json"
        ),
        "drillability_rotary_sof_mgri_2022": (
            Path("drillability")
            / "rotary_sof_mgri_2022.json"
        ),
        "lithology_mapping_rotary": (
            Path("drillability")
            / "lithology_mapping_rotary.json"
        )
    }

    def __init__(self, data_dir=None):
        if data_dir is None:
            self.data_dir = (
               Path(__file__).resolve().parent.parent
               / "data"
               / "geology"
            )
        else:
            self.data_dir = Path(data_dir)

        self.data = {}
        self.load_all()

    def load_all(self):
        """Загрузка всех обязательных справочников."""

        if not self.data_dir.is_dir():
            raise GeologyDatabaseError(
                f"Каталог справочников не найден: {self.data_dir}"
            )

        loaded = {}

        for filename in self.REQUIRED_FILES:
            path = self.data_dir / filename

            loaded[filename.removesuffix(".json")] = (
                _load_json_file(path)
            )

        drillability_paths = {
            name: self.data_dir / relative_path
            for name, relative_path
            in self.DRILLABILITY_FILES.items()
        }

        existing_files = {
            name: path
            for name, path in drillability_paths.items()
            if path.is_file()
        }

        if existing_files and (
            len(existing_files)
            != len(self.DRILLABILITY_FILES)
        ):
            missing_files = [
                str(path)
                for name, path in drillability_paths.items()
                if name not in existing_files
            ]

            raise GeologyDatabaseError(
                "Не найдены файлы классификации "
                "буримости:\n"
                + "\n".join(missing_files)
            )

        if len(existing_files) == len(
            self.DRILLABILITY_FILES
        ):
            for name, path in existing_files.items():
                loaded[name] = _load_json_file(path)

        previous = self.data
        self.data = loaded

        try:
            self.validate_references()
        except Exception:
            self.data = previous
            raise

        return True

    def get_reference(self, name):
        return _deep_copy(self.data.get(name, {}))

    def get_stratigraphy(self):
        return _deep_copy(
            self.data["stratigraphy"].get(
                "project_indices", []
            )
        )

    def get_lithology(self):
        result = []

        for group in self.data["lithology"].get("groups", []):
            for rock in group.get("rocks", []):
                item = _deep_copy(rock)
                item["group"] = group.get("name", "")
                result.append(item)

        return result

    def get_lithology_symbols(self):
        """Получение графических обозначений литологии."""

        return _deep_copy(
            self.data["lithology_symbols"].get(
                "symbols", []
            )
        )

    def get_lithology_inclusions(self):
        """Получение справочника обломочных включений."""

        return self.get_reference(
            "lithology_inclusions"
        )

    def get_inclusion_types(self):
        """Получение списка типов обломочных включений."""

        return _deep_copy(
            self.data["lithology_inclusions"].get(
                "inclusion_types", []
            )
        )

    def get_inclusion_rules(self):
        """Получение правил совместимости включений."""

        return _deep_copy(
            self.data["lithology_inclusions"].get(
                "host_rules", []
            )
        )

    def get_grain_size_fractions(self):
        """Получение размерных групп и фракций."""

        return _deep_copy(
            self.data["grain_size_fractions"].get(
                "groups", []
            )
        )

    def get_lithology_interbeds(self):
        """Получение справочника прослоев и линз."""

        return self.get_reference(
            "lithology_interbeds"
        )

    def get_interbed_rules(self):
        """Получение правил совместимости прослоев и линз."""

        return _deep_copy(
            self.data["lithology_interbeds"].get(
                "host_rules", []
            )
        )

    def get_interbed_structures(self):
        """Получение типов геологических структур."""

        return _deep_copy(
            self.data["lithology_interbeds"].get(
                "structures", []
            )
        )

    def get_drillability(self):
        return _deep_copy(
            self.data["drillability"].get("categories", [])
        )

    def get_rock_properties(self):
        return _deep_copy(
            self.data["rock_properties"].get(
                "property_groups", []
            )
        )

    def get_reservoir_properties(self):
        return _deep_copy(
            self.data["reservoir_properties"].get(
                "properties", []
            )
        )

    def get_fracture_reference(self):
        return self.get_reference("fracture_cavernosity")

    def get_formation_projects(self):
        return _deep_copy(
            self.data["formations"].get("projects", [])
        )

    def get_project(self, project_id):
        return next(
            (
                project
                for project in self.get_formation_projects()
                if project.get("id") == project_id
            ),
            None
        )

    def get_drillability_classifications(self):
        """Получение списка доступных классификаций буримости."""

        catalog = self.data.get(
            "drillability_catalog", {}
        )

        return _deep_copy(
            catalog.get("classifications", [])
        )

    def get_lithology_drillability_info(
        self,
        lithology_id,
        classification_id
    ):
        """
        Получение исходных категорий буримости
        для выбранной литологии и классификации.

        Категории возвращаются в исходном виде,
        без автоматического сужения диапазона.
        """

        known_rocks = {
            item["id"]
            for item in self.get_lithology()
        }

        if lithology_id not in known_rocks:
            raise GeologyValidationError(
                f"Неизвестная литология: {lithology_id}"
            )

        classifications = (
            self.get_drillability_classifications()
        )

        classification = next(
            (
                item
                for item in classifications
                if item.get("id") == classification_id
            ),
            None
        )

        if classification is None:
            raise GeologyDatabaseError(
                "Запрошенная классификация "
                "буримости отсутствует в каталоге."
            )

        data_filename = classification.get("data_file")

        if not data_filename:
            raise GeologyDatabaseError(
                "В каталоге не указан файл классификации."
            )

        data_key = (
            "drillability_"
            + Path(data_filename).stem
        )

        classification_data = self.data.get(
            data_key
        )

        if classification_data is None:
            raise GeologyDatabaseError(
                f"Данные классификации не загружены: "
                f"{data_filename}"
            )

        mapping_data = self.data.get(
            "lithology_mapping_rotary"
        )

        if mapping_data is None:
            raise GeologyDatabaseError(
                "Не загружен справочник "
                "сопоставления литологии."
            )

        if mapping_data.get(
            "classification_id"
        ) != classification_id:
            raise GeologyDatabaseError(
                "Справочник сопоставления относится "
                "к другой классификации."
            )

        mapping = next(
            (
                item
                for item in mapping_data.get(
                    "mappings", []
                )
                if item.get("lithology_id") == lithology_id
            ),
            None
        )

        if mapping is None:
            raise GeologyDatabaseError(
                f"Не найдено сопоставление для "
                f"литологии {lithology_id}."
            )

        entries_by_id = {
            item["id"]: item
            for item in classification_data.get(
                "entries", []
            )
        }

        source_entries = []

        for source_id in mapping.get(
            "source_entry_ids", []
        ):
            entry = entries_by_id.get(source_id)

            if entry is None:
                raise GeologyDatabaseError(
                    f"Не найдена запись классификации: "
                    f"{source_id}"
                )

            source_entries.append(
                _deep_copy(entry)
            )

        return {
            "lithology_id": lithology_id,
            "classification": _deep_copy(
                classification
            ),
            "mapping_status": mapping.get(
                "mapping_status"
            ),
            "mapping_notes": mapping.get(
                "notes", ""
            ),
            "source_entries": source_entries
        }

    def check_drillability_classification_applicability(
        self,
        drilling_method,
        classification_id
    ):
        """
        Проверка соответствия классификации
        выбранному способу бурения.
        """

        classifications = (
            self.get_drillability_classifications()
        )

        classification = next(
            (
                item
                for item in classifications
                if item.get("id") == classification_id
            ),
            None
        )

        if classification is None:
            raise GeologyDatabaseError(
                "Запрошенная классификация "
                "буримости отсутствует в каталоге."
            )

        classification_method = classification.get(
            "drilling_method"
        )

        method_codes = {
            "Вращательное бурение сплошным забоем с промывкой":
                "rotary",

            "Колонковое бурение": "core",

            "Ударно-канатное бурение": "cable_tool",

            "Шнековое бурение": "auger",

            "Ударно-вращательное бурение":
                "percussion_rotary",

            "Комбинированное бурение": None,

            "Другой способ": None
        }

        if not drilling_method:
            status = "method_not_selected"
            method_match = False
            requires_confirmation = True

            message = (
                "Способ бурения не выбран. "
                "Применимость классификации "
                "определить невозможно."
            )

        elif drilling_method not in method_codes:
            status = "unknown_method"
            method_match = False
            requires_confirmation = True

            message = (
                "Способ бурения отсутствует "
                "в справочнике методов."
            )

        elif drilling_method in (
            "Комбинированное бурение",
            "Другой способ"
        ):
            status = "requires_review"
            method_match = False
            requires_confirmation = True

            message = (
                "Для данного способа бурения "
                "требуется отдельная проверка "
                "применимости классификации."
            )

        elif (
            method_codes[drilling_method]
            == classification_method
        ):
            status = "method_match_requires_confirmation"
            method_match = True
            requires_confirmation = True

            message = (
                "Способ бурения соответствует "
                "области классификации. "
                "Необходимо инженерное подтверждение "
                "применимости к конкретной технологии."
            )

        else:
            status = "method_mismatch"
            method_match = False
            requires_confirmation = False

            message = (
                "Классификация не предназначена "
                "для автоматически используемого "
                "определения категорий при выбранном "
                "способе бурения."
            )

        return {
            "classification_id": classification_id,
            "classification_method": classification_method,
            "drilling_method": drilling_method,
            "status": status,
            "method_match": method_match,
            "requires_engineering_confirmation":
                requires_confirmation,
            "message": message,
            "scope_note": classification.get(
                "scope_note", ""
            ),
            "limitations": _deep_copy(
                classification.get("limitations", [])
            )
        }

    def check_drillability_classification_applicability(
        self,
        drilling_method,
        classification_id
    ):
        """Проверка применимости классификации."""

        classifications = (
            self.get_drillability_classifications()
        )

        classification = next(
            (
                item
                for item in classifications
                if item.get("id") == classification_id
            ),
            None
        )

        if classification is None:
            raise GeologyDatabaseError(
                "Запрошенная классификация "
                "буримости отсутствует в каталоге."
            )

        method_codes = {
            "Вращательное бурение сплошным забоем с промывкой":
                "rotary",
            "Колонковое бурение": "core",
            "Ударно-канатное бурение": "cable_tool",
            "Шнековое бурение": "auger",
            "Ударно-вращательное бурение":
                "percussion_rotary",
            "Комбинированное бурение": None,
            "Другой способ": None
        }

        classification_method = classification.get(
            "drilling_method"
        )

        if not drilling_method:
            status = "method_not_selected"
            method_match = False
            requires_confirmation = True

            message = (
                "Способ бурения не выбран."
            )

        elif drilling_method not in method_codes:
            status = "unknown_method"
            method_match = False
            requires_confirmation = True

            message = (
                "Неизвестный способ бурения."
            )

        elif drilling_method in (
            "Комбинированное бурение",
            "Другой способ"
        ):
            status = "requires_review"
            method_match = False
            requires_confirmation = True

            message = (
                "Требуется отдельная проверка "
                "применимости классификации."
            )

        elif (
            method_codes[drilling_method]
            == classification_method
        ):
            status = "method_match_requires_confirmation"
            method_match = True
            requires_confirmation = True

            message = (
                "Способ бурения соответствует области "
                "классификации. Требуется инженерное "
                "подтверждение применимости."
            )

        else:
            status = "method_mismatch"
            method_match = False
            requires_confirmation = False

            message = (
                "Классификация не предназначена "
                "для выбранного способа бурения."
            )

        return {
            "classification_id": classification_id,
            "classification_method": classification_method,
            "drilling_method": drilling_method,
            "status": status,
            "method_match": method_match,
            "requires_engineering_confirmation":
                requires_confirmation,
            "message": message,
            "scope_note": classification.get(
                "scope_note", ""
            ),
            "limitations": _deep_copy(
                classification.get("limitations", [])
            )
        }

    def get_recommended_drillability(
        self,
        lithology_id,
        drilling_method,
        classification_id
    ):
        """
        Объединённое получение рекомендации
        по категории буримости для выбранной породы.
        """

        lithology = next(
            (
                item
                for item in self.get_lithology()
                if item["id"] == lithology_id
            ),
            None
        )

        if lithology is None:
            raise GeologyValidationError(
                f"Неизвестная литология: {lithology_id}"
            )

        applicability = (
            self.check_drillability_classification_applicability(
                drilling_method,
                classification_id
            )
        )

        info = self.get_lithology_drillability_info(
            lithology_id,
            classification_id
        )

        mapping_status = info["mapping_status"]
        source_entries = info["source_entries"]

        categories = []

        method_compatible = (
            applicability["method_match"]
            and applicability["status"]
            == "method_match_requires_confirmation"
        )

        if (
            method_compatible
            and mapping_status in ("direct", "conditional")
        ):
            for entry in source_entries:
                for category in entry.get("categories", []):
                    if category not in categories:
                        categories.append(category)

        if applicability["status"] == "method_mismatch":
            recommendation_status = "method_mismatch"

        elif not method_compatible:
            recommendation_status = applicability["status"]

        elif mapping_status == "unmapped":
            recommendation_status = "unmapped"

        elif mapping_status == "conditional":
            recommendation_status = "mapping_requires_review"

        else:
            recommendation_status = "preliminary"

        source = info["classification"]

        return {
            "lithology_id": lithology_id,
            "lithology_name": lithology["name"],

            "drilling_method": drilling_method,

            "classification_id": classification_id,
            "classification_name": source.get("name"),
            "classification_short_name": source.get(
                "short_name"
            ),

            "applicability": applicability,

            "mapping_status": mapping_status,
            "mapping_notes": info["mapping_notes"],

            "source_entries": source_entries,

            "categories": categories,

            "recommendation_status": recommendation_status,

            "recommendation_available": bool(categories),

            "requires_engineering_confirmation": True,

            "source": {
                "organization": source.get("organization"),
                "author": source.get("author"),
                "year": source.get("year"),
                "table": source.get("table"),
                "printed_page": source.get("printed_page"),
                "source_url": source.get("source_url"),
                "scope_note": source.get("scope_note"),
                "limitations": _deep_copy(
                    source.get("limitations", [])
                ),
                "transcription_status": source.get(
                    "transcription_status"
                )
            }
        }

    def validate_drillability_classifications(self):
        """Проверка новых классификаций буримости."""

        required_names = [
            "drillability_catalog",
            "drillability_rotary_sof_mgri_2022",
            "lithology_mapping_rotary"
        ]

        if not all(
            name in self.data
            for name in required_names
        ):
            return True

        catalog = self.data["drillability_catalog"]

        classification = self.data[
            "drillability_rotary_sof_mgri_2022"
        ]

        mapping = self.data[
            "lithology_mapping_rotary"
        ]

        catalog_items = catalog.get(
            "classifications", []
        )

        catalog_ids = _unique_ids(
            catalog_items,
            "drillability catalog"
        )

        classification_id = classification.get(
            "classification_id"
        )

        if classification_id not in catalog_ids:
            raise GeologyDatabaseError(
                "Классификация буримости отсутствует "
                "в каталоге."
            )

        catalog_item = next(
            item
            for item in catalog_items
            if item["id"] == classification_id
        )

        if catalog_item.get(
            "data_file"
        ) != "rotary_sof_mgri_2022.json":
            raise GeologyDatabaseError(
                "Неверный файл классификации "
                "в каталоге буримости."
            )

        entry_ids = _unique_ids(
            classification.get("entries", []),
            "rotary drillability"
        )

        if mapping.get(
            "classification_id"
        ) != classification_id:
            raise GeologyDatabaseError(
                "ID классификации в файле "
                "сопоставлений не совпадает."
            )

        mappings = mapping.get("mappings", [])

        mapping_ids = _unique_ids(
            [
                {
                    "id": item.get("lithology_id")
                }
                for item in mappings
            ],
            "lithology mapping"
        )

        rock_ids = {
            item["id"]
            for item in self.get_lithology()
        }

        if mapping_ids != rock_ids:
            missing = rock_ids - mapping_ids
            unknown = mapping_ids - rock_ids

            raise GeologyDatabaseError(
                "Несоответствие литологических ID "
                "в сопоставлении.\n"
                f"Не сопоставлены: {sorted(missing)}\n"
                f"Неизвестные ID: {sorted(unknown)}"
            )

        allowed_statuses = {
            "direct",
            "conditional",
            "unmapped"
        }

        for item in mappings:

            status = item.get("mapping_status")

            if status not in allowed_statuses:
                raise GeologyDatabaseError(
                    "Неизвестный статус сопоставления: "
                    f"{status}"
                )

            source_ids = item.get(
                "source_entry_ids", []
            )

            if not isinstance(source_ids, list):
                raise GeologyDatabaseError(
                    "source_entry_ids должен быть списком."
                )

            if status == "unmapped" and source_ids:
                raise GeologyDatabaseError(
                    "Для unmapped не должны быть "
                    "указаны исходные записи."
                )

            if status != "unmapped" and not source_ids:
                raise GeologyDatabaseError(
                    "Для сопоставленной породы "
                    "не указаны исходные записи."
                )

            for source_id in source_ids:

                if source_id not in entry_ids:
                    raise GeologyDatabaseError(
                        f"Неизвестная запись классификации: "
                        f"{source_id}"
                    )

        return True

    
    def validate_references(self):
        """Проверка уникальности ID и ссылок между справочниками."""

        required = [
            "stratigraphy",
            "lithology",
            "lithology_symbols",
            "lithology_inclusions",
            "lithology_interbeds",
            "grain_size_fractions",
            "drillability",
            "formations"
        ]

        for name in required:
            if name not in self.data:
                raise GeologyDatabaseError(
                    f"Отсутствует справочник: {name}"
                )

        errors = []

        def check_refs(values, known_ids, description):
            if not isinstance(values, list):
                errors.append(
                    f"{description}: ожидается список ID."
                )
                return

            for item_id in values:
                if item_id not in known_ids:
                    errors.append(
                        f"{description}: неизвестный ID "
                        f"{item_id}"
                    )

        # -------------------------------------------------
        # 1. ОСНОВНЫЕ ИДЕНТИФИКАТОРЫ
        # -------------------------------------------------

        strat_ids = _unique_ids(
            self.data["stratigraphy"].get(
                "project_indices", []
            ),
            "stratigraphy"
        )

        rock_ids = _unique_ids(
            self.get_lithology(),
            "lithology"
        )

        _unique_ids(
            self.data["drillability"].get(
                "categories", []
            ),
            "drillability"
        )

        # -------------------------------------------------
        # 2. ГРАФИЧЕСКИЕ ОБОЗНАЧЕНИЯ
        # -------------------------------------------------

        symbols_data = self.data["lithology_symbols"]

        symbol_type_ids = _unique_ids(
            symbols_data.get("symbol_types", []),
            "lithology_symbols.symbol_types"
        )

        symbols = symbols_data.get("symbols", [])

        symbol_ids = _unique_ids(
            symbols,
            "lithology_symbols.symbols"
        )

        symbols_by_type = {}

        for symbol in symbols:
            symbol_id = symbol["id"]
            symbol_type = symbol.get("type")

            if symbol_type not in symbol_type_ids:
                errors.append(
                    f"Графическое обозначение {symbol_id}: "
                    f"неизвестный тип {symbol_type}."
                )
                continue

            symbols_by_type.setdefault(
                symbol_type, set()
            ).add(symbol_id)

        missing_rock_symbols = (
            rock_ids
            - symbols_by_type.get("lithology", set())
        )

        extra_rock_symbols = (
            symbols_by_type.get("lithology", set())
            - rock_ids
        )

        for item_id in sorted(missing_rock_symbols):
            errors.append(
                f"lithology_symbols: отсутствует "
                f"обозначение породы {item_id}."
            )

        for item_id in sorted(extra_rock_symbols):
            errors.append(
                f"lithology_symbols: неизвестная "
                f"основная порода {item_id}."
            )

        # -------------------------------------------------
        # 3. ОБЛОМОЧНЫЕ ВКЛЮЧЕНИЯ
        # -------------------------------------------------

        inclusions_data = self.data["lithology_inclusions"]

        inclusion_types = inclusions_data.get(
            "inclusion_types", []
        )

        inclusion_ids = _unique_ids(
            inclusion_types,
            "lithology_inclusions.inclusion_types"
        )

        missing_inclusion_symbols = (
            inclusion_ids
            - symbols_by_type.get("inclusion", set())
        )

        extra_inclusion_symbols = (
            symbols_by_type.get("inclusion", set())
            - inclusion_ids
        )

        for item_id in sorted(missing_inclusion_symbols):
            errors.append(
                f"lithology_symbols: отсутствует "
                f"обозначение включения {item_id}."
            )

        for item_id in sorted(extra_inclusion_symbols):
            errors.append(
                f"lithology_symbols: неизвестное "
                f"обломочное включение {item_id}."
            )

        # -------------------------------------------------
        # 4. РАЗМЕРНЫЕ ГРУППЫ И ФРАКЦИИ
        # -------------------------------------------------

        fraction_groups = self.data[
            "grain_size_fractions"
        ].get("groups", [])

        fraction_group_ids = _unique_ids(
            fraction_groups,
            "grain_size_fractions.groups"
        )

        for group in fraction_groups:
            _unique_ids(
                group.get("fractions", []),
                f"grain_size_fractions.{group['id']}.fractions"
            )

        for inclusion in inclusion_types:
            size_group = inclusion.get("size_group")

            if (
                size_group is not None
                and size_group not in fraction_group_ids
            ):
                errors.append(
                    f"Включение {inclusion['id']}: "
                    f"неизвестная размерная группа "
                    f"{size_group}."
                )

        # -------------------------------------------------
        # 5. ПРАВИЛА СОВМЕСТИМОСТИ ВКЛЮЧЕНИЙ
        # -------------------------------------------------

        allowed_statuses = {
            "normative",
            "engineering_rule",
            "requires_review"
        }

        host_rules = inclusions_data.get(
            "host_rules", []
        )

        checked_hosts = set()

        for rule in host_rules:
            host_id = rule.get("host_rock_id")

            if host_id not in rock_ids:
                errors.append(
                    f"lithology_inclusions: "
                    f"неизвестная основная порода {host_id}."
                )

            if host_id in checked_hosts:
                errors.append(
                    f"lithology_inclusions: "
                    f"повторяется правило для породы {host_id}."
                )

            checked_hosts.add(host_id)

            checked_inclusions = set()

            for inclusion in rule.get("inclusions", []):
                inclusion_id = inclusion.get("id")
                status = inclusion.get("status")

                if inclusion_id not in inclusion_ids:
                    errors.append(
                        f"Правило включений для {host_id}: "
                        f"неизвестное включение {inclusion_id}."
                    )

                if inclusion_id in checked_inclusions:
                    errors.append(
                        f"Правило для {host_id}: "
                        f"повторяется включение {inclusion_id}."
                    )

                checked_inclusions.add(inclusion_id)

                if status not in allowed_statuses:
                    errors.append(
                        f"Включение {inclusion_id} "
                        f"для {host_id}: неизвестный статус "
                        f"{status}."
                    )

        # -------------------------------------------------
        # 6. НОРМАТИВНЫЕ ПРОЦЕНТНЫЕ ПРАВИЛА
        # -------------------------------------------------

        percentage_rules = inclusions_data.get(
            "normative_percentage_rules", []
        )

        for rule in percentage_rules:
            check_refs(
                rule.get("host_rock_ids", []),
                rock_ids,
                "normative_percentage_rules.host_rock_ids"
            )

            check_refs(
                rule.get("inclusion_ids", []),
                inclusion_ids,
                "normative_percentage_rules.inclusion_ids"
            )

            _unique_ids(
                rule.get("rules", []),
                "normative_percentage_rules.rules"
            )

        # -------------------------------------------------
        # 7. ПРОСЛОИ И ЛИНЗЫ
        # -------------------------------------------------

        interbeds_data = self.data["lithology_interbeds"]

        structures = interbeds_data.get(
            "structures", []
        )

        structure_ids = _unique_ids(
            structures,
            "lithology_interbeds.structures"
        )

        for structure_id in structure_ids:
            if structure_id not in symbol_type_ids:
                errors.append(
                    f"lithology_symbols: отсутствует "
                    f"тип структуры {structure_id}."
                )

            if structure_id not in symbol_ids:
                errors.append(
                    f"lithology_symbols: отсутствует "
                    f"обозначение структуры {structure_id}."
                )

            if structure_id not in symbols_by_type.get(
                structure_id, set()
            ):
                errors.append(
                    f"lithology_symbols: обозначение "
                    f"{structure_id} имеет неправильный тип."
                )

        for symbol_type in ("interbed", "lens"):
            if symbol_type not in structure_ids:
                if symbol_type in symbols_by_type:
                    errors.append(
                        f"lithology_symbols: "
                        f"неизвестная структура {symbol_type}."
                    )

        interbed_rules = interbeds_data.get(
            "host_rules", []
        )

        checked_hosts = set()

        for rule in interbed_rules:
            host_id = rule.get("host_rock_id")

            if host_id not in rock_ids:
                errors.append(
                    f"lithology_interbeds: "
                    f"неизвестная основная порода {host_id}."
                )

            if host_id in checked_hosts:
                errors.append(
                    f"lithology_interbeds: "
                    f"повторяется правило для породы {host_id}."
                )

            checked_hosts.add(host_id)

            checked_structures = set()

            for structure in rule.get("structures", []):
                structure_type = structure.get("type")

                if structure_type not in structure_ids:
                    errors.append(
                        f"Правило для {host_id}: "
                        f"неизвестная структура {structure_type}."
                    )

                if structure_type in checked_structures:
                    errors.append(
                        f"Правило для {host_id}: "
                        f"повторяется структура {structure_type}."
                    )

                checked_structures.add(structure_type)

                check_refs(
                    structure.get("allowed_rocks", []),
                    rock_ids,
                    f"Правило {structure_type} "
                    f"для {host_id}.allowed_rocks"
                )

        # -------------------------------------------------
        # 8. ГИДРОГЕОЛОГИЧЕСКИЕ РОЛИ ПРОСЛОЕВ
        # -------------------------------------------------

        hydrogeology = interbeds_data.get(
            "hydrogeology", {}
        )

        hydro_roles = _unique_ids(
            hydrogeology.get("roles", []),
            "lithology_interbeds.hydrogeology.roles"
        )

        default_role = hydrogeology.get("default_role")

        if default_role not in hydro_roles:
            errors.append(
                "lithology_interbeds: "
                f"неизвестная роль по умолчанию {default_role}."
            )

        # -------------------------------------------------
        # 9. ПРОЕКТЫ ГЕОЛОГИИ
        # -------------------------------------------------

        project_ids = set()

        for project in self.get_formation_projects():
            project_id = project.get("id")

            if not project_id:
                errors.append(
                    "Проект геологии не имеет идентификатора."
                )
                continue

            if project_id in project_ids:
                errors.append(
                    f"Повторяется ID проекта: {project_id}"
                )

            project_ids.add(project_id)

            for layer in project.get("layers", []):
                layer_id = layer.get("id", "без ID")

                sid = layer.get("stratigraphy_id")

                if sid and sid not in strat_ids:
                    errors.append(
                        f"{layer_id}: неизвестный "
                        f"стратиграфический индекс {sid}"
                    )

                for rock_id in layer.get("lithology_ids", []):
                    if rock_id not in rock_ids:
                        errors.append(
                            f"{layer_id}: неизвестная "
                            f"порода {rock_id}"
                        )

        # -------------------------------------------------
        # 10. ИТОГОВАЯ ПРОВЕРКА
        # -------------------------------------------------

        if errors:
            raise GeologyDatabaseError(
                "Ошибки связей справочников:\n"
                + "\n".join(errors)
            )

        self.validate_drillability_classifications()

        return True



    def validate_layer_references(self, layer):
        """Проверка ссылок конкретного геологического слоя."""

        strat_ids = {
            item["id"] for item in self.get_stratigraphy()
        }

        rock_ids = {
            item["id"] for item in self.get_lithology()
        }

        sid = layer.get("stratigraphy_id")

        if sid and sid not in strat_ids:
            raise GeologyValidationError(
                f"Неизвестный стратиграфический индекс: {sid}"
            )

        for rock_id in layer.get("lithology_ids", []):
            if rock_id not in rock_ids:
                raise GeologyValidationError(
                    f"Неизвестная литологическая порода: {rock_id}"
                )

        return True


# =========================================================
# 4. МОДЕЛЬ ГЕОЛОГИЧЕСКОГО СЛОЯ
# =========================================================

class GeologyLayer:
    """Модель отдельного геологического слоя."""

    def __init__(
        self,
        layer_id,
        from_m,
        to_m,
        stratigraphy_id=None,
        lithology_ids=None,
        drillability=None,
        rock_properties=None,
        reservoir_properties=None,
        water_bearing="unknown",
        fracture=None,
        cavernosity=None,
        complications=None,
        notes=None,
        source=None,
        hydrogeological_role="unknown",
        lithology_conditions=None,
        lithology_composition=None,
        stratigraphic_index=None,
        cavernosity_known=None,
        color=None
    ):

        self.id = str(layer_id)

        self.from_m = _finite_float(from_m, "from_m")
        self.to_m = _finite_float(to_m, "to_m")

        self.stratigraphy_id = stratigraphy_id
        self.stratigraphic_index = (
            str(stratigraphic_index).strip()
            if stratigraphic_index is not None
            and str(stratigraphic_index).strip()
            else None
        )
        self.lithology_ids = list(lithology_ids or [])
        self.lithology_conditions = _optional_dict(
            lithology_conditions
        )       
        self.lithology_composition = _optional_dict(
            lithology_composition
        )
        self.drillability = copy.deepcopy(
            drillability or {}
        )

        self.rock_properties = copy.deepcopy(
            rock_properties or {}
        )

        self.reservoir_properties = copy.deepcopy(
            reservoir_properties or {}
        )

        self.water_bearing = water_bearing
        self.hydrogeological_role = (
            hydrogeological_role or "unknown"
        )
        color_text = str(color or "#FFFFFF").upper()
        self.color = (
            color_text
            if len(color_text) == 7
            and color_text.startswith("#")
            and all(char in "0123456789ABCDEF" for char in color_text[1:])
            else "#FFFFFF"
        )
        self.fracture = copy.deepcopy(
            fracture or {}
        )

        self.cavernosity = cavernosity
        self.cavernosity_known = (
            bool(cavernosity_known)
            if cavernosity_known is not None
            else (
                cavernosity is not None
                and _finite_float(cavernosity, "cavernosity") > 1.0
            )
        )

        self.complications = list(
            complications or []
        )

        self.notes = notes
        self.source = source

        self.validate()

    @property
    def thickness_m(self):

        return round(
            self.to_m - self.from_m,
            3
        )

    def validate(self):

        if not self.id:
            raise GeologyValidationError(
                "У геологического слоя отсутствует ID."
            )

        if self.from_m < 0:
            raise GeologyValidationError(
                f"Отрицательная глубина слоя {self.id}."
            )

        if self.to_m <= self.from_m:
            raise GeologyValidationError(
                f"Некорректный интервал слоя {self.id}."
            )

        if not isinstance(self.lithology_ids, list):
            raise GeologyValidationError(
                "lithology_ids должен быть списком."
            )
        for rock_id, percentage in self.lithology_composition.items():

            percentage = _finite_float(
                percentage,
                f"lithology_composition.{rock_id}"
            )

            if not 0 <= percentage <= 100:
                raise GeologyValidationError(
                    f"Содержание породы '{rock_id}' "
                    "должно находиться в диапазоне 0–100%."
                )

            self.lithology_composition[rock_id] = percentage
        if self.hydrogeological_role not in HYDROGEOLOGICAL_ROLES:
            raise GeologyValidationError(
                f"Неизвестная гидрогеологическая роль: "
                f"{self.hydrogeological_role}"
            )
        if self.cavernosity is not None:

            value = _finite_float(
                self.cavernosity,
                "cavernosity"
            )

            if value < 1.0:
                raise GeologyValidationError(
                    "Коэффициент кавернозности "
                    "не может быть меньше 1.0."
                )

            self.cavernosity = value

        return True

    @classmethod
    def from_dict(cls, data):

        if not isinstance(data, dict):
            raise GeologyValidationError(
                "Данные слоя должны быть словарём."
            )

        return cls(
            layer_id=data.get("id"),
            from_m=data.get("from_m"),
            to_m=data.get("to_m"),
            stratigraphy_id=data.get("stratigraphy_id"),
            stratigraphic_index=data.get(
                "stratigraphic_index"
            ),
            lithology_ids=data.get("lithology_ids", []),
            drillability=data.get("drillability"),
            rock_properties=data.get("rock_properties"),
            reservoir_properties=data.get("reservoir_properties"),
            water_bearing=data.get("water_bearing", "unknown"),
            fracture=data.get("fracture"),
            cavernosity=data.get("cavernosity"),
            cavernosity_known=data.get("cavernosity_known"),
            complications=data.get("complications"),
            notes=data.get("notes"),
            source=data.get("source"),
            hydrogeological_role=data.get(
                "hydrogeological_role",
                "unknown"
            ),
            lithology_conditions=data.get(
                "lithology_conditions",
                {}
            ),
            lithology_composition=data.get(
                "lithology_composition",
                {}
            ),
            color=data.get("color")
        )

    def to_dict(self):

        return {
            "id": self.id,
            "from_m": self.from_m,
            "to_m": self.to_m,
            "thickness_m": self.thickness_m,
            "stratigraphy_id": self.stratigraphy_id,
            "stratigraphic_index": self.stratigraphic_index,
            "lithology_ids": copy.deepcopy(
                self.lithology_ids
            ),
            "lithology_conditions": copy.deepcopy(
                self.lithology_conditions
            ),
            "lithology_composition": copy.deepcopy(
                self.lithology_composition
            ),
            "drillability": copy.deepcopy(
                self.drillability
            ),
            "rock_properties": copy.deepcopy(
                self.rock_properties
            ),
            "reservoir_properties": copy.deepcopy(
                self.reservoir_properties
            ),
            "water_bearing": self.water_bearing,
            "hydrogeological_role": self.hydrogeological_role,
            "color": self.color,
            "fracture": copy.deepcopy(
                self.fracture
            ),
            "cavernosity": self.cavernosity,
            "cavernosity_known": self.cavernosity_known,
            "complications": copy.deepcopy(
                self.complications
            ),
            "notes": self.notes,
            "source": self.source
        }


# =========================================================
# 5. ГЕОЛОГИЧЕСКИЙ РАЗРЕЗ
# =========================================================

class GeologySection:

    def __init__(
        self,
        layers,
        total_depth=None,
        wellhead_elevation=None,
        elevation_system=None
    ):

        self.layers = [
            layer if isinstance(layer, GeologyLayer)
            else GeologyLayer.from_dict(layer)
            for layer in layers
        ]

        self.total_depth = (
            _finite_float(total_depth, "total_depth")
            if total_depth is not None
            else None
        )

        self.wellhead_elevation = (
            _finite_float(
                wellhead_elevation,
                "wellhead_elevation"
            )
            if wellhead_elevation is not None
            else None
        )

        self.elevation_system = elevation_system

        if (
            self.total_depth is not None
            and self.total_depth <= 0
        ):
            raise GeologyValidationError(
                "Проектная глубина должна быть больше нуля."
            )

    @property
    def depth_coverage(self):

        if not self.layers:
            return 0.0

        sorted_layers = sorted(
            self.layers,
            key=lambda layer: layer.from_m
        )

        return round(
            sorted_layers[-1].to_m
            - sorted_layers[0].from_m,
            3
        )

    def validate(self, allow_gaps=False):

        if not self.layers:
            raise GeologyValidationError(
                "Геологический разрез не содержит слоёв."
            )

        ids = [
            layer.id
            for layer in self.layers
        ]

        if len(ids) != len(set(ids)):
            raise GeologyValidationError(
                "Обнаружены повторяющиеся ID "
                "геологических слоёв."
            )

        sorted_layers = sorted(
            self.layers,
            key=lambda layer: layer.from_m
        )

        for layer in sorted_layers:

            layer.validate()

            if (
                self.total_depth is not None
                and layer.to_m > self.total_depth + 0.001
            ):
                raise GeologyValidationError(
                    f"Слой {layer.id} "
                    "выходит за проектную глубину."
                )

        for previous, current in zip(
            sorted_layers,
            sorted_layers[1:]
        ):

            if current.from_m < previous.to_m - 0.001:
                raise GeologyValidationError(
                    f"Перекрытие слоёв: "
                    f"{previous.id} и {current.id}."
                )

            if (
                not allow_gaps
                and abs(
                    current.from_m - previous.to_m
                ) > 0.001
            ):
                raise GeologyValidationError(
                    f"Разрыв между слоями "
                    f"{previous.id} и {current.id}."
                )

        return True

    # -----------------------------------------------------
    # Абсолютные отметки
    # -----------------------------------------------------

    def set_wellhead_elevation(
        self,
        elevation,
        elevation_system="БСВ"
    ):

        elevation = _finite_float(
            elevation,
            "wellhead_elevation"
        )

        if not -500.0 <= elevation <= 10000.0:
            raise GeologyValidationError(
                "Некорректная абсолютная отметка устья."
            )

        self.wellhead_elevation = elevation
        self.elevation_system = elevation_system

        return elevation

    def depth_to_elevation(self, depth):

        if self.wellhead_elevation is None:
            raise GeologyError(
                "Не задана абсолютная отметка устья."
            )

        depth = _finite_float(
            depth,
            "depth"
        )

        if depth < 0:
            raise GeologyValidationError(
                "Глубина не может быть отрицательной."
            )

        if (
            self.total_depth is not None
            and depth > self.total_depth
        ):
            raise GeologyValidationError(
                "Глубина превышает проектную глубину."
            )

        return round(
            self.wellhead_elevation - depth,
            3
        )

    def elevation_to_depth(self, elevation):

        if self.wellhead_elevation is None:
            raise GeologyError(
                "Не задана абсолютная отметка устья."
            )

        depth = (
            self.wellhead_elevation
            - _finite_float(elevation, "elevation")
        )

        if depth < 0:
            raise GeologyValidationError(
                "Отметка находится выше устья скважины."
            )

        if (
            self.total_depth is not None
            and depth > self.total_depth
        ):
            raise GeologyValidationError(
                "Отметка находится ниже забоя скважины."
            )

        return round(depth, 3)

    def calculate_absolute_marks(self):

        if self.wellhead_elevation is None:
            raise GeologyError(
                "Для расчёта необходимо задать "
                "отметку устья."
            )

        result = []

        for layer in sorted(
            self.layers,
            key=lambda item: item.from_m
        ):

            result.append({
                "id": layer.id,
                "from_m": layer.from_m,
                "to_m": layer.to_m,
                "thickness_m": layer.thickness_m,
                "absolute_top_m": self.depth_to_elevation(
                    layer.from_m
                ),
                "absolute_bottom_m": self.depth_to_elevation(
                    layer.to_m
                ),
                "elevation_system": self.elevation_system
            })

        return result

    def to_dict(self):

        return {
            "total_depth_m": self.total_depth,
            "wellhead_elevation_m": self.wellhead_elevation,
            "elevation_system": self.elevation_system,
            "layers": [
                layer.to_dict()
                for layer in self.layers
            ]
        }
# =========================================================
# 6. ЗАГРУЗКА И СОХРАНЕНИЕ ГЕОЛОГИЧЕСКИХ ПРОЕКТОВ
# =========================================================


def load_geology_project(
    database,
    project_id,
    total_depth=None
):
    """
    Загружает геологический проект из formations.json.
    """

    project = database.get_project(project_id)

    if project is None:
        raise GeologyDatabaseError(
            f"Геологический проект не найден: {project_id}"
        )

    layers_data = project.get("layers", [])

    if not layers_data:
        raise GeologyValidationError(
            f"Проект {project_id} не содержит геологических слоёв."
        )

    for layer in layers_data:
        database.validate_layer_references(layer)

    depth = (
        total_depth
        if total_depth is not None
        else project.get("total_depth_m")
    )

    section = GeologySection(
        layers=layers_data,
        total_depth=depth,
        wellhead_elevation=project.get(
            "wellhead_elevation_m"
        ),
        elevation_system=project.get(
            "elevation_system"
        )
    )

    section.validate(allow_gaps=False)

    if (
        section.total_depth is not None
        and abs(
            section.depth_coverage - section.total_depth
        ) > 0.1
    ):
        raise GeologyValidationError(
            "Покрытие геологического разреза "
            "не соответствует проектной глубине."
        )

    return section


def save_geology_project(
    section,
    filepath
):
    """
    Сохраняет геологический проект в JSON.
    """

    if not isinstance(section, GeologySection):
        raise GeologyValidationError(
            "Ожидается объект GeologySection."
        )

    section.validate(allow_gaps=False)

    path = Path(filepath)

    try:
        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                section.to_dict(),
                file,
                ensure_ascii=False,
                indent=4
            )

    except OSError as exc:
        raise GeologyError(
            f"Ошибка сохранения проекта: {exc}"
        ) from exc

    return True


def load_geology_json(filepath):
    """
    Загружает геологический проект из JSON-файла.
    """

    path = Path(filepath)

    if not path.is_file():
        raise GeologyError(
            f"Файл проекта не найден: {path}"
        )

    try:
        with open(
            path,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

    except json.JSONDecodeError as exc:
        raise GeologyError(
            f"Ошибка чтения JSON: {exc}"
        ) from exc

    except OSError as exc:
        raise GeologyError(
            f"Ошибка доступа к файлу: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise GeologyValidationError(
            "Корневой элемент проекта "
            "должен быть JSON-объектом."
        )

    if "layers" not in data:
        raise GeologyValidationError(
            "В проекте отсутствует список "
            "геологических слоёв."
        )

    section = GeologySection(
        layers=data["layers"],
        total_depth=data.get("total_depth_m"),
        wellhead_elevation=data.get(
            "wellhead_elevation_m"
        ),
        elevation_system=data.get(
            "elevation_system"
        )
    )

    section.validate(allow_gaps=False)

    return section


# =========================================================
# 7. ИМПОРТ ГЕОЛОГИЧЕСКОГО РАЗРЕЗА ИЗ CSV
# =========================================================


def import_geology_csv(
    filepath,
    total_depth=None
):
    """
    Полноценный импорт геологического разреза из CSV.

    Сложные структуры хранятся в CSV как JSON-строки.
    Поддерживается обратная совместимость со старым CSV.
    """

    path = Path(filepath)

    if not path.is_file():
        raise GeologyError(
            f"CSV-файл не найден: {path}"
        )

    layers = []

    def parse_json_field(value, default):
        if value is None or not value.strip():
            return copy.deepcopy(default)

        try:
            return json.loads(value)
        except json.JSONDecodeError as exc:
            raise GeologyValidationError(
                f"Некорректное JSON-поле CSV: {exc}"
            ) from exc

    try:
        with open(
            path,
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            reader = csv.DictReader(
                file,
                delimiter=";"
            )

            required = {"from_m", "to_m"}

            if (
                not reader.fieldnames
                or not required.issubset(
                    set(reader.fieldnames)
                )
            ):
                raise GeologyValidationError(
                    "CSV должен содержать "
                    "столбцы from_m и to_m."
                )

            for index, row in enumerate(reader):

                lithology_raw = (
                    row.get("lithology_ids") or ""
                )

                lithology_ids = [
                    value.strip()
                    for value in lithology_raw.split("|")
                    if value.strip()
                ]

                layers.append({
                    "id": (
                        row.get("id")
                        or f"layer_{index + 1:03d}"
                    ),

                    "from_m": _finite_float(
                        row["from_m"],
                        "from_m"
                    ),

                    "to_m": _finite_float(
                        row["to_m"],
                        "to_m"
                    ),
                    "color": row.get("color") or "#FFFFFF",

                    "stratigraphy_id": (
                        row.get("stratigraphy_id") or None
                    ),

                    "lithology_ids": lithology_ids,
                    "lithology_conditions": parse_json_field(
                        row.get("lithology_conditions"),
                        {}
                    ),
                    "lithology_composition": parse_json_field(
                        row.get("lithology_composition"),
                        {}
                    ),
                    "drillability": parse_json_field(
                        row.get("drillability"),
                        {}
                    ),

                    "rock_properties": parse_json_field(
                        row.get("rock_properties"),
                        {}
                    ),

                    "reservoir_properties": parse_json_field(
                        row.get("reservoir_properties"),
                        {}
                    ),

                    "water_bearing": (
                        row.get("water_bearing")
                        or "unknown"
                    ),
                    "hydrogeological_role": (
                        row.get("hydrogeological_role")
                        or "unknown"
                    ),
                    "fracture": parse_json_field(
                        row.get("fracture"),
                        {}
                    ),

                    "cavernosity": (
                        _finite_float(
                            row["cavernosity"],
                            "cavernosity"
                        )
                        if row.get("cavernosity")
                        else None
                    ),
                    "cavernosity_known": (
                        str(row.get("cavernosity_known")).strip().lower()
                        in {"1", "true", "yes", "да"}
                        if row.get("cavernosity_known") not in (None, "")
                        else None
                    ),

                    "complications": parse_json_field(
                        row.get("complications"),
                        []
                    ),

                    "notes": row.get("notes") or None,

                    "source": row.get("source") or str(path)
                })

    except OSError as exc:
        raise GeologyError(
            f"Ошибка чтения CSV: {exc}"
        ) from exc

    section = GeologySection(
        layers=layers,
        total_depth=total_depth
    )

    section.validate(allow_gaps=False)

    if (
        total_depth is not None
        and abs(
            section.depth_coverage - total_depth
        ) > 0.1
    ):
        raise GeologyValidationError(
            "Импортированный разрез не соответствует "
            "проектной глубине."
        )

    return section

# =========================================================
# 8. ЭКСПОРТ ГЕОЛОГИЧЕСКОГО РАЗРЕЗА В CSV
# =========================================================


def export_geology_csv(
    section,
    filepath
):
    """
    Полноценный экспорт геологического разреза в CSV.

    Все сложные свойства сохраняются как JSON-строки.
    """

    if not isinstance(section, GeologySection):
        raise GeologyValidationError(
            "Ожидается объект GeologySection."
        )

    section.validate(allow_gaps=False)

    path = Path(filepath)

    fieldnames = [
        "id",
        "from_m",
        "to_m",
        "color",
        "stratigraphy_id",
        "lithology_ids",
        "lithology_conditions",
        "lithology_composition",
        "drillability",
        "rock_properties",
        "reservoir_properties",
        "water_bearing",
        "hydrogeological_role",
        "fracture",
        "cavernosity",
        "cavernosity_known",
        "complications",
        "notes",
        "source"
    ]

    def json_value(value):
        return json.dumps(
            value,
            ensure_ascii=False
        )

    try:
        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            path,
            "w",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames,
                delimiter=";"
            )

            writer.writeheader()

            for layer in sorted(
                section.layers,
                key=lambda item: item.from_m
            ):

                writer.writerow({
                    "id": layer.id,

                    "from_m": layer.from_m,

                    "to_m": layer.to_m,
                    "color": layer.color,

                    "stratigraphy_id": (
                        layer.stratigraphy_id or ""
                    ),

                    "lithology_ids": "|".join(
                        layer.lithology_ids
                    ),
                    "lithology_conditions": json_value(
                        layer.lithology_conditions
                    ),
                    "lithology_composition": json_value(
                        layer.lithology_composition
                    ),
                    "drillability": json_value(
                        layer.drillability
                    ),

                    "rock_properties": json_value(
                        layer.rock_properties
                    ),

                    "reservoir_properties": json_value(
                        layer.reservoir_properties
                    ),

                    "water_bearing": (
                        layer.water_bearing
                    ),
                    "hydrogeological_role": (
                        layer.hydrogeological_role
                    ),
                    "fracture": json_value(
                        layer.fracture
                    ),

                    "cavernosity": (
                        layer.cavernosity
                        if layer.cavernosity is not None
                        else ""
                    ),
                    "cavernosity_known": layer.cavernosity_known,

                    "complications": json_value(
                        layer.complications
                    ),

                    "notes": layer.notes or "",

                    "source": layer.source or ""
                })

    except OSError as exc:
        raise GeologyError(
            f"Ошибка экспорта CSV: {exc}"
        ) from exc

    return True


# =========================================================
# 9. КОМПЛЕКСНАЯ ПРОВЕРКА ГЕОЛОГИЧЕСКОГО ПРОЕКТА
# =========================================================


def validate_geology_project(
    database,
    section,
    allow_gaps=False
):
    """
    Комплексная проверка геологического проекта:

    1. Проверка структуры геологического разреза.
    2. Проверка проектной глубины.
    3. Проверка ссылок на стратиграфический справочник.
    4. Проверка ссылок на литологический справочник.
    """

    if not isinstance(section, GeologySection):
        raise GeologyValidationError(
            "Передан некорректный объект "
            "геологического разреза."
        )

    if not isinstance(database, GeologyDatabase):
        raise GeologyDatabaseError(
            "Передан некорректный объект "
            "геологической базы данных."
        )

    section.validate(
        allow_gaps=allow_gaps
    )

    if (
        section.total_depth is not None
        and section.depth_coverage > section.total_depth
    ):
        raise GeologyValidationError(
            "Покрытие превышает проектную глубину."
        )

    for layer in section.layers:

        database.validate_layer_references(
            layer.to_dict()
        )

    return True


# =========================================================
# 10. ПУБЛИЧНЫЕ КЛАССЫ И ФУНКЦИИ МОДУЛЯ
# =========================================================


__all__ = [
    "GeologyError",
    "GeologyValidationError",
    "GeologyDatabaseError",

    "GeologyDatabase",

    "GeologyLayer",
    "GeologySection",

    "load_geology_project",
    "save_geology_project",
    "load_geology_json",

    "import_geology_csv",
    "export_geology_csv",

    "validate_geology_project",
    "HYDROGEOLOGICAL_ROLES"
]