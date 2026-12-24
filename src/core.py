
"""
GTN Calculator — Core
Часть 1. Конфигурация, справочники и модели обсадных труб.
"""

import json
import math

from pathlib import Path
from typing import List, Dict, Any, Optional


# =========================================================
# 1. Загрузка конфигурации
# =========================================================

def load_config(path="config.json"):
    path = Path(path)

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


# =========================================================
# 2. Справочник обсадных труб
# =========================================================

class CasingCatalog:

    def __init__(self, config):
        self.config = config

        standards = config.get("casing_standards", {})

        self.diameters = standards.get("diameters", {})
        self.bit_sizes = config.get("bit_sizes", {})

    def get_diameters(self):
        return sorted(
            [int(d) for d in self.diameters.keys()],
            reverse=True
        )

    def get_wall_thicknesses(self, od_mm):
        key = str(int(od_mm))

        if key not in self.diameters:
            raise ValueError(
                f"Диаметр {od_mm} мм отсутствует в справочнике."
            )

        return [
            float(item["wall_mm"])
            for item in self.diameters[key]
        ]

    def get_pipe_weight(self, od_mm, wall_mm):
        key = str(int(od_mm))

        if key not in self.diameters:
            raise ValueError(
                f"Диаметр {od_mm} мм отсутствует в справочнике."
            )

        for item in self.diameters[key]:
            if math.isclose(
                float(item["wall_mm"]),
                float(wall_mm),
                abs_tol=0.001
            ):
                return float(item["weight_kg_m"])

        raise ValueError(
            f"Не найдена масса трубы {od_mm}×{wall_mm} мм."
        )

    def get_bit_sizes(self, od_mm):
        return self.bit_sizes.get(str(int(od_mm)), [])


class CasingMaterialCatalog:
    """Нормативный каталог трубных изделий, независимый от legacy config.json."""

    def __init__(self, data):
        self.data = data or {}
        self.standards = {
            item.get("id"): item
            for item in self.data.get("standards", [])
            if item.get("id")
        }

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as file:
            return cls(json.load(file))

    def get_standards(self, material_id=None):
        items = list(self.standards.values())
        if material_id:
            items = [
                item for item in items
                if item.get("material_id") == material_id
            ]
        return items

    def get_standard(self, standard_id):
        try:
            return self.standards[standard_id]
        except KeyError as exc:
            raise ValueError(f"Неизвестный нормативный документ: {standard_id}") from exc

    def get_tables(self, standard_id, product_type=None):
        standard = self.get_standard(standard_id)
        tables = standard.get("tables", [])
        if product_type:
            tables = [
                table for table in tables
                if table.get("product_type") == product_type
            ]
        return tables

    def get_stainless_pairs(self, standard_id, od_mm=None):
        """Точные пары наружного диаметра и стенки из таблицы 1 выбранного стандарта."""
        standard = self.get_standard(standard_id)
        pairs = standard.get("allowed_pairs", [])
        if od_mm is not None:
            pairs = [
                item for item in pairs
                if math.isclose(
                    float(item["od_mm"]), float(od_mm), abs_tol=0.001
                )
            ]
        return [dict(item) for item in pairs]

    def get_stainless_wall_thicknesses(self, standard_id, od_mm):
        return sorted({
            float(item["wall_mm"])
            for item in self.get_stainless_pairs(standard_id, od_mm)
        })

    def get_stainless_grades(self, standard_id, od_mm, wall_mm):
        """Марки стали с учётом возможных ограничений выбранного стандарта."""
        standard = self.get_standard(standard_id)
        limits = {
            item["designation"]: item
            for item in standard.get("steel_grade_limits", [])
        }
        result = []
        for grade in standard.get("steel_grades", []):
            limit = limits.get(grade["designation"])
            if limit:
                max_od = limit.get("max_od_mm")
                exceptions = limit.get("exception_pairs", [])
                exception_matches = any(
                    math.isclose(float(pair["od_mm"]), float(od_mm), abs_tol=0.001)
                    and math.isclose(float(pair["wall_mm"]), float(wall_mm), abs_tol=0.001)
                    for pair in exceptions
                )
                if max_od is not None and float(od_mm) > float(max_od) and not exception_matches:
                    continue
            result.append(dict(grade))
        return result


    def get_diameters(self, standard_id, product_type, table_id=None):
        values = {
            float(row["od_mm"])
            for table in self.get_tables(standard_id, product_type)
            if not table_id or table.get("id") == table_id
            for row in table.get("rows", [])
        }
        return sorted(values)

    def get_rows(self, standard_id, product_type, od_mm=None, table_id=None):
        rows = []
        for table in self.get_tables(standard_id, product_type):
            if table_id and table.get("id") != table_id:
                continue
            for row in table.get("rows", []):
                if od_mm is None or math.isclose(
                    float(row["od_mm"]), float(od_mm), abs_tol=0.001
                ):
                    item = dict(row)
                    item["table_id"] = table["id"]
                    item["mass_basis"] = table.get("mass_basis")
                    item["mass_unit"] = table.get("mass_unit")
                    rows.append(item)
        return rows

    def get_wall_thicknesses(self, standard_id, product_type, od_mm, table_id=None):
        rows = self.get_rows(standard_id, product_type, od_mm)
        if table_id:
            rows = [row for row in rows if row.get("table_id") == table_id]
        return sorted({float(row["wall_mm"]) for row in rows})

    def get_allowed_strength_groups(self, standard_id, product_type, od_mm, wall_mm):
        groups = set()
        for row in self.get_rows(standard_id, product_type, od_mm):
            if not math.isclose(float(row["wall_mm"]), float(wall_mm), abs_tol=0.001):
                continue
            groups.update(
                key for key, value in row.get("end_finish_by_strength", {}).items()
                if value and value != "-"
            )
        return sorted(groups)

    def get_allowed_end_finishes(
        self, standard_id, product_type, od_mm, wall_mm, strength_group
    ):
        finishes = set()
        for row in self.get_rows(standard_id, product_type, od_mm):
            if not math.isclose(float(row["wall_mm"]), float(wall_mm), abs_tol=0.001):
                continue
            value = row.get("end_finish_by_strength", {}).get(strength_group)
            if value and value != "-":
                finishes.add(value)
        return sorted(finishes)

    def get_mass_correction_factor(self, standard_id, strength_group=None, strength_type=None):
        standard = self.get_standard(standard_id)
        correction = standard.get("martensitic_mass_correction", {})
        designation = f"{strength_group}_{strength_type}" if strength_group and strength_type else None
        if designation and designation in correction.get("applies_to", []):
            return float(correction.get("factor", 1.0))
        return 1.0

    def get_mass_options(self, standard_id, product_type, od_mm, wall_mm):
        """Возвращает только явно опубликованные значения массы и их базис."""
        options = []
        for row in self.get_rows(standard_id, product_type, od_mm):
            if not math.isclose(float(row["wall_mm"]), float(wall_mm), abs_tol=0.001):
                continue
            if row.get("weight_kg_m") is not None:
                options.append({
                    "value": float(row["weight_kg_m"]),
                    "basis": row.get("mass_basis"),
                    "unit": row.get("mass_unit"),
                    "table_id": row.get("table_id")
                })
            if row.get("connection_masses_kg_m"):
                for connection, value in row["connection_masses_kg_m"].items():
                    options.append({
                        "value": float(value),
                        "basis": row.get("mass_basis"),
                        "unit": row.get("mass_unit"),
                        "connection": connection,
                        "table_id": row.get("table_id")
                    })
            if row.get("mass_by_length_kg"):
                for length_mm, value in zip(
                    row.get("assembled_length_mm", []),
                    row.get("mass_by_length_kg", [])
                ):
                    options.append({
                        "value": float(value),
                        "length_mm": int(length_mm),
                        "basis": row.get("mass_basis"),
                        "unit": row.get("mass_unit"),
                        "table_id": row.get("table_id")
                    })
        return options


# =========================================================
# 3. Справочник соединений
# =========================================================

class ConnectionCatalog:

    def __init__(self, config):
        self.database = config.get(
            "connection_database",
            {}
        )

    def get_sources(self):
        return self.database.get("sources", [])

    def get_connection_types(self):
        return self.database.get("connection_types", [])

    def get_connection_type(self, connection_id):
        for item in self.get_connection_types():
            if item["id"] == connection_id:
                return item

        raise ValueError(
            f"Неизвестный тип соединения: {connection_id}"
        )

    def get_couplings(self):
        return self.database.get("couplings", [])

    def find_coupling(
        self,
        od_mm,
        wall_mm,
        source_id=None
    ):
        for item in self.get_couplings():

            if int(item.get("od_mm", 0)) != int(od_mm):
                continue

            if not math.isclose(
                float(item.get("wall_mm", 0)),
                float(wall_mm),
                abs_tol=0.001
            ):
                continue

            if (
                source_id is not None
                and item.get("source_id") != source_id
            ):
                continue

            return item

        return None


# =========================================================
# 4. Модель обсадной трубы / колонны
# =========================================================


class Casing:

    def __init__(self, **kwargs):

        self.type = kwargs.get(
            "type",
            kwargs.get("c_type", "Эксплуатационная")
        )
        self.id = kwargs.get("id")

        self.from_m = float(kwargs["from_m"])
        self.to_m = float(kwargs["to_m"])

        self.od_mm = float(kwargs["od_mm"])
        if math.isclose(self.od_mm, round(self.od_mm), abs_tol=0.001):
            self.od_mm = int(round(self.od_mm))
        self.wall_mm = float(kwargs["wall_mm"])

        # Нормативная идентификация трубы; legacy-проекты могут не содержать эти поля.
        def optional_value(key, default=None):
            value = kwargs.get(key, default)
            if isinstance(value, float) and math.isnan(value):
                return default
            return value

        self.material_id = optional_value("material_id")
        self.material_designation = optional_value("material_designation")
        self.standard_id = optional_value("standard_id")
        self.product_type = optional_value("product_type")
        self.steel_grade = optional_value("steel_grade")
        self.strength_group = optional_value(
            "strength_group", optional_value("steel_grade")
        )
        self.strength_type = optional_value("strength_type")
        self.end_finish = optional_value("end_finish")
        self.catalog_connection = optional_value("catalog_connection")
        self.connection_type_display = optional_value("connection_type_display")
        self.connection_execution = optional_value("connection_execution")
        self.mass_basis = optional_value("mass_basis")
        pipe_mass_data = optional_value("pipe_mass_by_length_kg", {})
        self.pipe_mass_by_length_kg = (
            dict(pipe_mass_data) if isinstance(pipe_mass_data, dict) else {}
        )

        self.cement_enabled = bool(
            kwargs.get("cement_enabled", True)
        )

        self.cement_to = kwargs.get(
            "cement_to",
            "устья"
        )

        # Фактические участки бурения
        self.drilling_sections = [
            {
                "from_m": float(item["from_m"]),
                "to_m": float(item["to_m"]),
                "bit_mm": float(item["bit_mm"]),
                "pass_name": item.get("pass_name", "")
            }
            for item in kwargs.get("drilling_sections", [])
        ]

    @property
    def length(self):
        return self.to_m - self.from_m

    @property
    def id_mm(self):
        return self.od_mm - 2 * self.wall_mm
    
    

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "from_m": self.from_m,
            "to_m": self.to_m,
            "od_mm": self.od_mm,
            "wall_mm": self.wall_mm,
            "material_id": self.material_id,
            "material_designation": self.material_designation,
            "standard_id": self.standard_id,
            "product_type": self.product_type,
            "steel_grade": self.steel_grade,
            "strength_group": self.strength_group,
            "strength_type": self.strength_type,
            "end_finish": self.end_finish,
            "catalog_connection": self.catalog_connection,
            "connection_type_display": self.connection_type_display,
            "connection_execution": self.connection_execution,
            "mass_basis": self.mass_basis,
            "pipe_mass_by_length_kg": self.pipe_mass_by_length_kg,
            "cement_enabled": self.cement_enabled,
            "cement_to": self.cement_to,
            "drilling_sections": self.drilling_sections
        }



# =========================================================
# 5. Конструктор обсадной колонны
# =========================================================

class CasingString:

    def __init__(
        self,
        casing_type,
        od_mm,
        wall_mm,
        bit_mm,
        depth_m,
        connection_type,
        pipe_lengths,
        weight_kg_m,
        coupling_weight_kg=None,
        coupling_data=None,
        pipe_mass_by_length_kg=None
    ):

        self.casing_type = str(casing_type)

        self.od_mm = float(od_mm)
        if math.isclose(self.od_mm, round(self.od_mm), abs_tol=0.001):
            self.od_mm = int(round(self.od_mm))
        self.wall_mm = float(wall_mm)

        self.bit_mm = (
            float(bit_mm)
            if bit_mm is not None
            else None
        )
        self.depth_m = float(depth_m)

        self.connection_type = str(connection_type)

        self.pipe_lengths = [
            float(x) for x in pipe_lengths
        ]

        self.weight_kg_m = float(weight_kg_m)

        self.coupling_data = coupling_data

        self.pipe_mass_by_length_kg = {
            float(length): float(mass)
            for length, mass in (pipe_mass_by_length_kg or {}).items()
        }

        self.coupling_weight_kg = (
            float(coupling_weight_kg)
            if coupling_weight_kg is not None
            else None
        )

        self._validate()

    def _validate(self):

        if self.depth_m <= 0:
            raise ValueError(
                "Глубина колонны должна быть больше нуля."
            )

        if self.od_mm <= 0:
            raise ValueError(
                "Диаметр трубы должен быть положительным."
            )

        if self.wall_mm <= 0:
            raise ValueError(
                "Толщина стенки должна быть положительной."
            )

        if self.wall_mm * 2 >= self.od_mm:
            raise ValueError(
                "Некорректная толщина стенки."
            )

        if (
            self.bit_mm is not None
            and self.bit_mm <= self.od_mm
            ):
            raise ValueError(
                "Диаметр бурения должен быть больше диаметра трубы."
        )

        if self.weight_kg_m <= 0:
            raise ValueError(
                "Погонная масса должна быть положительной."
            )

        if not self.pipe_lengths:
            raise ValueError(
                "Не выбраны длины труб."
            )

        if any(x <= 0 for x in self.pipe_lengths):
            raise ValueError(
                "Длины труб должны быть положительными."
            )

        if self.connection_type not in (
            "coupling",
            "couplingless"
        ):
            raise ValueError(
                "Неизвестный тип соединения."
            )

        if (
            self.coupling_weight_kg is not None
            and self.coupling_weight_kg <= 0
        ):
            raise ValueError(
                "Масса муфты должна быть положительной."
            )

    @property
    def id_mm(self):
        return self.od_mm - 2 * self.wall_mm

# =========================================================
# 6. Раскладка обсадных труб
# =========================================================

class PipeLayoutCalculator:

    @staticmethod
    def calculate(
        depth_m,
        available_lengths,
        distribution="both"
    ):
        """
        Раскладка труб по заданным длинам.

        longest  — сначала длинные трубы.
        shortest — сначала короткие трубы.
        both     — смешанная раскладка.

        Последняя труба может быть укорочена.
        """

        depth_m = float(depth_m)

        if depth_m <= 0:
            raise ValueError("Глубина должна быть больше нуля.")

        lengths = sorted(
            set(float(x) for x in available_lengths),
            reverse=True
        )

        if not lengths:
            raise ValueError("Справочник длин труб пуст.")

        if any(x <= 0 for x in lengths):
            raise ValueError("Некорректная длина трубы.")

        if distribution == "shortest":
            lengths.reverse()

        remaining = depth_m
        layout = []

        while remaining > 0.000001:

            selected = next(
                (
                    length
                    for length in lengths
                    if length <= remaining + 0.000001
                ),
                None
            )

            if selected is None:
                selected = min(lengths)

            actual_length = min(selected, remaining)

            layout.append(round(actual_length, 3))

            remaining -= actual_length

        return layout


# =========================================================
# 7. Расчёт массы обсадной колонны
# =========================================================

class CasingWeightCalculator:

    def __init__(self, casing_string):
        self.casing = casing_string

    def calculate(self, distribution="both"):

        casing = self.casing

        # Раскладка труб
        layout = PipeLayoutCalculator.calculate(
            depth_m=casing.depth_m,
            available_lengths=casing.pipe_lengths,
            distribution=distribution
        )

        pipe_count = len(layout)

        # Масса труб. Для НПВХ норматив задаёт массу по монтажной
        # длине изделия, поэтому используем отдельную массу для каждой
        # фактической трубы. Укороченный последний отрезок учитывается
        # пропорционально его длине.
        mass_estimation_notes = []
        if casing.pipe_mass_by_length_kg:
            pipe_mass = 0.0
            for actual_length in layout:
                matching_length = next(
                    (
                        nominal for nominal in casing.pipe_mass_by_length_kg
                        if math.isclose(nominal, actual_length, abs_tol=0.001)
                    ),
                    None
                )
                if matching_length is None:
                    matching_length = next(
                        (
                            nominal for nominal in sorted(
                                casing.pipe_mass_by_length_kg, reverse=True
                            )
                            if nominal >= actual_length
                        ),
                        None
                    )
                if matching_length is None:
                    raise ValueError(
                        f"Нет нормативной массы для трубы длиной {actual_length:g} м."
                    )
                nominal_mass = casing.pipe_mass_by_length_kg[matching_length]
                if actual_length < matching_length - 0.001:
                    mass_estimation_notes.append(
                        "Масса укороченного последнего отрезка оценена пропорционально длине."
                    )
                pipe_mass += nominal_mass * actual_length / matching_length
        else:
            pipe_mass = casing.depth_m * casing.weight_kg_m

        # Количество муфт
        if casing.connection_type == "coupling":
            coupling_count = max(pipe_count - 1, 0)
        else:
            coupling_count = 0

        # Масса муфт
        if casing.connection_type == "couplingless":
            coupling_mass = 0.0

        elif casing.coupling_weight_kg is not None:
            coupling_mass = (
                coupling_count * casing.coupling_weight_kg
            )

        else:
            coupling_mass = None

        # Итоговая масса
        if coupling_mass is None:
            total_mass = None
        else:
            total_mass = pipe_mass + coupling_mass

        return {
            "casing_type": casing.casing_type,
            "od_mm": casing.od_mm,
            "wall_mm": casing.wall_mm,
            "id_mm": round(casing.id_mm, 2),
            "bit_mm": casing.bit_mm,
            "depth_m": round(casing.depth_m, 2),

            "connection_type": casing.connection_type,

            "weight_kg_m": casing.weight_kg_m,

            "pipe_count": pipe_count,
            "pipe_layout_m": layout,

            "pipe_mass_kg": round(pipe_mass, 1),

            "coupling_count": coupling_count,
            "coupling_weight_kg": casing.coupling_weight_kg,

            "total_coupling_mass_kg": (
                round(coupling_mass, 1)
                if coupling_mass is not None
                else None
            ),

            "total_mass_kg": (
                round(total_mass, 1)
                if total_mass is not None
                else None
            ),

            "calculation_complete": (
                total_mass is not None
            ),

            "warning": (
                " ".join(dict.fromkeys(mass_estimation_notes))
                if total_mass is not None and mass_estimation_notes
                else (
                    None
                    if total_mass is not None
                    else "Не задана масса муфты. Общая масса не рассчитана."
                )
            )
        }

    def calculate_all(self, distribution="both"):
        return self.calculate(distribution)

# =========================================================
# 7.1. Модель фильтра скважины
# =========================================================


class WellFilter:

    FILTER_TYPES = (
        "perforated",
        "screen",
        "slotted",
        "open_hole"
    )

    SECTION_TYPES = (
        "filter",
        "sump"
    )

    PERFORATION_METHODS = (
        "cumulative",
        "mechanical",
        "factory",
        "none",
        "other"
    )

    def __init__(
        self,
        filter_types,
        from_m,
        to_m,
        perforation_method="none",
        installation_method="",
        description="",
        section_type="filter",
        id=None,
        catalog_standard_id=None,
        catalog_table_id=None,
        catalog_od_mm=None,
        catalog_wall_mm=None,
        slot_width_mm=None,
        min_flow_section_mm2=None,
        min_slots_per_plane=None,
        total_slot_length_mm=None,
        effective_area_percent=None,
        mesh_type=None,
        mesh_cell_size_mm=None,
        perforation_holes_per_m=None,
        slot_length_mm=None,
        slots_per_m=None,
        slot_orientation="vertical"
    ):

        if isinstance(filter_types, str):
            filter_types = [filter_types]

        self.filter_types = list(dict.fromkeys(
            str(x) for x in filter_types
        ))

        self.from_m = float(from_m)
        self.to_m = float(to_m)

        self.section_type = str(section_type)
        self.id = id

        self.perforation_method = str(
            perforation_method
        )

        self.installation_method = str(
            installation_method
        )

        self.description = str(description)

        # Optional normative data for a slotted filter; absent in legacy projects.
        self.catalog_standard_id = catalog_standard_id
        self.catalog_table_id = catalog_table_id
        self.catalog_od_mm = float(catalog_od_mm) if catalog_od_mm is not None else None
        self.catalog_wall_mm = float(catalog_wall_mm) if catalog_wall_mm is not None else None
        self.slot_width_mm = float(slot_width_mm) if slot_width_mm is not None else None
        self.min_flow_section_mm2 = (
            float(min_flow_section_mm2) if min_flow_section_mm2 is not None else None
        )
        self.min_slots_per_plane = (
            int(min_slots_per_plane) if min_slots_per_plane is not None else None
        )
        self.total_slot_length_mm = (
            float(total_slot_length_mm) if total_slot_length_mm is not None else None
        )
        self.effective_area_percent = (
            float(effective_area_percent) if effective_area_percent is not None else None
        )
        self.mesh_type = str(mesh_type).strip() if mesh_type else None
        self.mesh_cell_size_mm = (
            float(mesh_cell_size_mm) if mesh_cell_size_mm not in (None, "") else None
        )
        self.perforation_holes_per_m = (
            int(perforation_holes_per_m)
            if perforation_holes_per_m not in (None, "") else None
        )
        self.slot_length_mm = (
            float(slot_length_mm) if slot_length_mm not in (None, "") else None
        )
        self.slots_per_m = (
            int(slots_per_m) if slots_per_m not in (None, "") else None
        )
        self.slot_orientation = str(slot_orientation or "vertical")

        self._validate()

    def _validate(self):

        if self.section_type not in self.SECTION_TYPES:
            raise ValueError(
                "Неизвестное назначение участка."
            )

        if self.section_type == "filter":

            if not self.filter_types:
                raise ValueError(
                    "Необходимо выбрать конструкцию фильтра."
                )

            for item in self.filter_types:
                if item not in self.FILTER_TYPES:
                    raise ValueError(
                        f"Неизвестный тип фильтра: {item}"
                    )

            if (
                "open_hole" in self.filter_types
                and len(self.filter_types) > 1
            ):
                raise ValueError(
                    "Открытый ствол нельзя объединять "
                    "с конструктивными типами фильтров."
                )

        elif self.section_type == "sump":

            if self.filter_types:
                raise ValueError(
                    "Для отстойника конструкция фильтра "
                    "не задаётся."
                )

        if self.slot_orientation not in {"vertical", "horizontal"}:
            raise ValueError("Неизвестная ориентация щелей фильтра.")

        if self.to_m <= self.from_m:
            raise ValueError(
                "Конец интервала должен быть "
                "глубже начала."
            )

        if self.from_m < 0:
            raise ValueError(
                "Глубина установки не может быть отрицательной."
            )

        if (
            self.perforation_method
            not in self.PERFORATION_METHODS
        ):
            raise ValueError(
                "Неизвестный способ перфорации."
            )

        for value, label in (
            (self.mesh_cell_size_mm, "Размер ячейки сетки"),
            (self.slot_length_mm, "Длина щели"),
        ):
            if value is not None and value <= 0:
                raise ValueError(f"{label} должен быть больше нуля.")
        for value, label in (
            (self.perforation_holes_per_m, "Количество отверстий на метр"),
            (self.slots_per_m, "Количество щелей на метр"),
        ):
            if value is not None and value <= 0:
                raise ValueError(f"{label} должно быть больше нуля.")

        if self.catalog_standard_id is not None:
            if self.catalog_standard_id != "gost-r-71495-2024":
                raise ValueError("Неизвестный нормативный каталог фильтра.")
            if self.section_type != "filter" or "slotted" not in self.filter_types:
                raise ValueError("Нормативные параметры применимы только к щелевому фильтру.")
            if self.catalog_table_id not in {"table-2", "table-4", "table-6"}:
                raise ValueError("Неизвестная таблица щелевого фильтра.")
            catalog_values = (
                self.catalog_od_mm, self.catalog_wall_mm, self.slot_width_mm,
                self.min_flow_section_mm2, self.min_slots_per_plane
            )
            if any(value is None for value in catalog_values):
                raise ValueError("Не заполнены нормативные параметры щелевого фильтра.")
            if any(value <= 0 for value in catalog_values):
                raise ValueError("Нормативные параметры щелевого фильтра должны быть положительными.")
            if (
                self.effective_area_percent is not None
                and self.effective_area_percent <= 0
            ):
                raise ValueError("Эффективная площадь щелей должна быть положительной.")
            if (
                self.total_slot_length_mm is not None
                and self.total_slot_length_mm <= 0
            ):
                raise ValueError("Нормативная длина щелей должна быть положительной.")

    @property
    def length(self):
        return self.to_m - self.from_m

    def to_dict(self):
        return {
            "id": self.id,
            "section_type": self.section_type,
            "filter_types": self.filter_types,
            "from_m": self.from_m,
            "to_m": self.to_m,
            "perforation_method": (
                self.perforation_method
            ),
            "installation_method": (
                self.installation_method
            ),
            "description": self.description,
            "catalog_standard_id": self.catalog_standard_id,
            "catalog_table_id": self.catalog_table_id,
            "catalog_od_mm": self.catalog_od_mm,
            "catalog_wall_mm": self.catalog_wall_mm,
            "slot_width_mm": self.slot_width_mm,
            "min_flow_section_mm2": self.min_flow_section_mm2,
            "min_slots_per_plane": self.min_slots_per_plane,
            "total_slot_length_mm": self.total_slot_length_mm,
            "effective_area_percent": self.effective_area_percent,
            "mesh_type": self.mesh_type,
            "mesh_cell_size_mm": self.mesh_cell_size_mm,
            "perforation_holes_per_m": self.perforation_holes_per_m,
            "slot_length_mm": self.slot_length_mm,
            "slots_per_m": self.slots_per_m,
            "slot_orientation": self.slot_orientation
        }



# =========================================================
# 8. Модель скважины
# =========================================================

class Well:

    def __init__(
        self,
        casings: List[dict],
        total_depth: float,
        filters: Optional[List[dict]] = None
    ):

        self.casings = [
            c if isinstance(c, Casing) else Casing(**c)
            for c in casings
        ]

        self.casings.sort(key=lambda c: c.from_m)

        self.total_depth = float(total_depth)

        self.filters = [
            f if isinstance(f, WellFilter) else WellFilter(**f)
            for f in (filters or [])
        ]

        self._validate()

    def _validate(self):

        if not self.casings:
            raise ValueError("Не заданы обсадные колонны.")

        if self.total_depth <= 0:
            raise ValueError(
                "Проектная глубина должна быть больше нуля."
            )

        for casing in self.casings:

            if casing.from_m < 0:
                raise ValueError(
                    f"Отрицательная глубина колонны {casing.type}."
                )

            if casing.to_m <= casing.from_m:
                raise ValueError(
                    f"Некорректный интервал колонны {casing.type}."
                )

            if casing.to_m > self.total_depth:
                raise ValueError(
                    f"Колонна {casing.type} выходит за глубину скважины."
                )

        
        # Проверка интервалов фильтров
        for filter_item in self.filters:

            if filter_item.to_m > self.total_depth:
                raise ValueError(
                    "Интервал фильтра выходит "
                    "за проектную глубину скважины."
                )
    def get_filter_locations(self):

        result = []
        tolerance = 0.001

        for filter_index, filter_item in enumerate(self.filters):

            boundaries = {
                filter_item.from_m,
                filter_item.to_m
            }

            # Добавляем границы всех колонн,
            # попадающих внутрь фильтрового интервала
            for casing in self.casings:

                if (
                    filter_item.from_m + tolerance
                    < casing.from_m
                    < filter_item.to_m - tolerance
                ):
                    boundaries.add(casing.from_m)

                if (
                    filter_item.from_m + tolerance
                    < casing.to_m
                    < filter_item.to_m - tolerance
                ):
                    boundaries.add(casing.to_m)

            boundaries = sorted(boundaries)

            sections = []

            # Анализируем каждый полученный участок
            for i in range(len(boundaries) - 1):

                section_from = boundaries[i]
                section_to = boundaries[i + 1]

                if section_to - section_from <= tolerance:
                    continue

                middle_depth = (
                    section_from + section_to
                ) / 2

                available_casings = []

                for casing_index, casing in enumerate(self.casings):

                    if (
                        casing.from_m - tolerance
                        <= middle_depth
                        < casing.to_m - tolerance
                    ):

                        available_casings.append({
                            "id": getattr(casing, "id", None),
                            "casing_index": casing_index,
                            "name": casing.type,
                            "from_m": casing.from_m,
                            "to_m": casing.to_m,
                            "od_mm": casing.od_mm,
                            "id_mm": casing.id_mm
                        })

                if not available_casings:
                    location_type = "open_hole"

                elif len(available_casings) == 1:
                    location_type = "casing"

                else:
                    location_type = "multiple_casings"

                sections.append({
                    "from_m": section_from,
                    "to_m": section_to,
                    "length_m": section_to - section_from,
                    "location_type": location_type,
                    "casings": available_casings
                })

            result.append({
                "filter_index": filter_index,
                "section_type": filter_item.section_type,
                "filter_types": filter_item.filter_types,
                "slot_orientation": filter_item.slot_orientation,
                "from_m": filter_item.from_m,
                "to_m": filter_item.to_m,
                "catalog_standard_id": filter_item.catalog_standard_id,
                "catalog_table_id": filter_item.catalog_table_id,
                "catalog_od_mm": filter_item.catalog_od_mm,
                "catalog_wall_mm": filter_item.catalog_wall_mm,
                "slot_width_mm": filter_item.slot_width_mm,
                "min_flow_section_mm2": filter_item.min_flow_section_mm2,
                "min_slots_per_plane": filter_item.min_slots_per_plane,
                "total_slot_length_mm": filter_item.total_slot_length_mm,
                "effective_area_percent": filter_item.effective_area_percent,
                "sections": sections
            })

        return result
        
    def to_dict(self):

        return {
            "total_depth": self.total_depth,

            "casings": [
                casing.to_dict()
                for casing in self.casings
            ],

            "filters": [
                filter_item.to_dict()
                for filter_item in self.filters
            ]
        }

    
    
    def cement_intervals(self):

        result = []
        tolerance = 0.001

        for casing in self.casings:

            # Не рассчитываем цементирование для отключённых колонн.
            if not casing.cement_enabled:
                continue

            # Цементирование рассчитывается и для потайных колонн.

            # Определяем верхнюю границу цементирования
            cement_value = casing.cement_to

            if str(cement_value).strip().lower() == "устья":
                cement_from = 0.0
            else:
                try:
                    cement_from = float(cement_value)
                except (TypeError, ValueError):
                    raise ValueError(
                        f"Некорректная глубина цементирования "
                        f"для колонны {casing.type}: "
                        f"{cement_value}"
                    )

            # Проверка глубины цементирования
            if cement_from < 0:
                raise ValueError(
                    f"Отрицательная глубина цементирования "
                    f"для колонны {casing.type}."
                )

            if cement_from > casing.to_m + tolerance:
                raise ValueError(
                    f"Глубина цементирования "
                    f"{cement_from:g} м глубже башмака "
                    f"колонны {casing.type} "
                    f"({casing.to_m:g} м)."
                )

            # Конец интервала — башмак колонны
            cement_to = casing.to_m

            # Пропускаем нулевые интервалы
            if cement_to - cement_from <= tolerance:
                continue

            result.append({
                "col": casing.type,
                "from_m": cement_from,
                "to_m": cement_to,
                "cement_mode": (
                    "to_surface"
                    if cement_from <= tolerance
                    else "partial"
                )
            })

        return result



# =========================================================
# 9. Геологический слой
# =========================================================

class GeologyLayer:

    def __init__(self, data: Dict[str, Any]):

        self.from_m = float(data["from_m"])
        self.to_m = float(data["to_m"])

        self.formation = str(
            data.get("formation", "")
        )

        self.lithology = str(
            data.get("lithology", "")
        )

        self.category = str(
            data.get("category", "")
        )

        if self.to_m <= self.from_m:
            raise ValueError(
                "Конец геологического слоя должен быть "
                "глубже его начала."
            )


# =========================================================
# 10. Расчёт ГТН
# =========================================================

class GTNCalculator:

    def __init__(
        self,
        well: Well,
        geology: List[Dict],
        bit_sizes: Dict[str, List[int]],
        cavernosity=1.25,
        safety_factor=1.10,
        cement_density=1850
    ):

        self.well = well

        self.geology = [
            GeologyLayer(g) for g in geology
        ]

        self.bit_sizes = bit_sizes

        self.cavernosity = float(cavernosity)
        self.safety_factor = float(safety_factor)
        self.cement_density = float(cement_density)

        self.casings = well.casings
    def _build_cement_geometry(self):

        result = []
        tolerance = 0.001

        cement_intervals = self.well.cement_intervals()

        for casing_index, casing in enumerate(self.casings):

            # Учитываем как обычные, так и потайные колонны.

            # Находим интервал цементирования
            interval = next(
                (
                    item for item in cement_intervals
                    if (
                        item["col"] == casing.type
                        and abs(
                            item["to_m"] - casing.to_m
                        ) <= tolerance
                    )
                ),
                None
            )

            if interval is None:
                continue

            cement_from = float(interval["from_m"])
            cement_to = float(interval["to_m"])

            # Предыдущие колонны
            previous_casings = self.casings[:casing_index]

            # Границы участков
            boundaries = {
                cement_from,
                cement_to
            }

            # Добавляем границы фактических проходок
            for section in casing.drilling_sections:
                if cement_from < section["from_m"] < cement_to:
                    boundaries.add(section["from_m"])

                if cement_from < section["to_m"] < cement_to:
                    boundaries.add(section["to_m"])

            # Добавляем границы предыдущих колонн
            for previous in previous_casings:
                if cement_from < previous.from_m < cement_to:
                    boundaries.add(previous.from_m)

                if cement_from < previous.to_m < cement_to:
                    boundaries.add(previous.to_m)

            boundaries = sorted(boundaries)

            sections_result = []

            # Последовательно определяем геометрию
            for i in range(len(boundaries) - 1):

                section_from = boundaries[i]
                section_to = boundaries[i + 1]

                if section_to - section_from <= tolerance:
                    continue

                length = section_to - section_from

                # Ищем ближайшую предыдущую колонну
                surrounding = [
                    (index, previous)
                    for index, previous in enumerate(previous_casings)
                    if (
                        previous.from_m <= section_from + tolerance
                        and previous.to_m >= section_to - tolerance
                    )
                ]

                if surrounding:

                    # Выбираем колонну с наиболее глубоким башмаком
                    _, previous = max(
                        surrounding,
                        key=lambda item: (
                            item[1].to_m,
                            item[0]
                        )
                    )

                    outer_diameter = previous.id_mm
                    inner_diameter = casing.od_mm

                    if outer_diameter <= inner_diameter:
                        raise ValueError(
                            f"Некорректная геометрия между "
                            f"колоннами {previous.type} "
                            f"и {casing.type} на участке "
                            f"{section_from:g}–{section_to:g} м."
                        )

                    sections_result.append({
                        "from_m": section_from,
                        "to_m": section_to,
                        "length_m": length,
                        "space_type": "annular",
                        "outer_diameter_mm": outer_diameter,
                        "inner_diameter_mm": inner_diameter,
                        "previous_casing": previous.type,
                        "bit_mm": None,
                        "pass_name": ""
                    })

                else:

                    # Ищем фактический диаметр долота
                    drilling_matches = [
                        section
                        for section in casing.drilling_sections
                        if (
                            section["from_m"] <= section_from + tolerance
                            and section["to_m"] >= section_to - tolerance
                        )
                    ]

                    if len(drilling_matches) == 0:
                        raise ValueError(
                            f"Нет данных о диаметре долота "
                            f"на участке {section_from:g}–"
                            f"{section_to:g} м "
                            f"для колонны {casing.type}."
                        )

                    if len(drilling_matches) > 1:
                        raise ValueError(
                            f"Перекрытие интервалов бурения "
                            f"на участке {section_from:g}–"
                            f"{section_to:g} м."
                        )

                    drilling = drilling_matches[0]
                    bit = float(drilling["bit_mm"])

                    if bit <= casing.od_mm:
                        raise ValueError(
                            f"Диаметр долота {bit:g} мм "
                            f"не больше наружного диаметра "
                            f"колонны {casing.od_mm} мм."
                        )

                    sections_result.append({
                        "from_m": section_from,
                        "to_m": section_to,
                        "length_m": length,
                        "space_type": "open_hole",
                        "outer_diameter_mm": bit,
                        "inner_diameter_mm": casing.od_mm,
                        "previous_casing": None,
                        "bit_mm": bit,
                        "pass_name": drilling["pass_name"]
                    })

            result.append({
                "col": casing.type,
                "interval": {
                    "from_m": cement_from,
                    "to_m": cement_to
                },
                "sections": sections_result
            })

        return result
    
    def calculate_cement_geometry_volumes(self):

        geometry = self._build_cement_geometry()

        result = []

        for casing_data in geometry:

            open_hole_volume = 0.0
            annular_volume = 0.0

            for section in casing_data["sections"]:

                diameter_outer = float(
                    section["outer_diameter_mm"]
                )

                diameter_inner = float(
                    section["inner_diameter_mm"]
                )

                length = float(section["length_m"])

                # Проверка геометрии
                if diameter_outer <= diameter_inner:
                    raise ValueError(
                        f"Неверная геометрия цементирования "
                        f"колонны {casing_data['col']}."
                    )

                # Объём разности двух цилиндров
                volume = (
                    3.141592653589793 / 4
                    * (
                        diameter_outer ** 2
                        - diameter_inner ** 2
                    )
                    / 1000000
                    * length
                )

                if section["space_type"] == "open_hole":
                    open_hole_volume += volume

                elif section["space_type"] == "annular":
                    annular_volume += volume

            result.append({
                "col": casing_data["col"],
                "from_m": casing_data["interval"]["from_m"],
                "to_m": casing_data["interval"]["to_m"],
                "open_hole_volume_m3": open_hole_volume,
                "annular_volume_m3": annular_volume,
                "total_volume_m3": (
                    open_hole_volume + annular_volume
                ),
                "sections": casing_data["sections"]
            })

        return result
   
    def _find_bit(self, od_mm):

        key = str(od_mm)

        if key in self.bit_sizes:
            return self.bit_sizes[key][0]

        return od_mm + 30

    def build_gtn_table(self):

        table = []

        for casing in self.well.casings:

            bit = self._find_bit(casing.od_mm)

            table.append({

                "interval": (
                    f"{casing.from_m:.0f}–"
                    f"{casing.to_m:.0f}"
                ),

                "operation": (
                    f"Бурение под {casing.type}"
                ),

                "bit_mm": bit,

                "casing_od_mm": casing.od_mm,

                "casing_wall_mm": casing.wall_mm,

                "note": (
                    "Режимы бурения уточнить "
                    "по категории пород"
                )

            })

        return table

    
    def cement_volumes(self):

        result = []

        for interval in self.well.cement_intervals():

            casing = next(
                (
                    c for c in self.casings
                    if (
                        c.type == interval["col"]
                        and c.from_m <= interval["from_m"]
                        and c.to_m >= interval["to_m"]
                    )
                ),
                None
            )

            if casing is None:
                raise ValueError(
                    f"Не найдена обсадная колонна "
                    f"для интервала {interval['from_m']}–"
                    f"{interval['to_m']} м."
                )

            if not casing.drilling_sections:
                raise ValueError(
                    f"Для колонны {casing.type} "
                    "не заданы фактические участки бурения."
                )

            cement_from = float(interval["from_m"])
            cement_to = float(interval["to_m"])

            sections = sorted(
                casing.drilling_sections,
                key=lambda x: x["from_m"]
            )

            current_depth = cement_from
            total_volume = 0.0
            section_results = []

            for section in sections:

                section_from = max(
                    cement_from,
                    section["from_m"]
                )

                section_to = min(
                    cement_to,
                    section["to_m"]
                )

                if section_to <= section_from:
                    continue

                if section_from > current_depth + 0.001:
                    raise ValueError(
                        f"Нет данных о диаметре ствола "
                        f"на участке {current_depth:g}–"
                        f"{section_from:g} м "
                        f"для колонны {casing.type}."
                    )

                if section_from < current_depth - 0.001:
                    raise ValueError(
                        f"Перекрытие участков бурения "
                        f"для колонны {casing.type}."
                    )

                bit = float(section["bit_mm"])

                if bit <= casing.od_mm:
                    raise ValueError(
                        f"Диаметр долота {bit:g} мм "
                        f"не больше наружного диаметра "
                        f"колонны {casing.od_mm} мм."
                    )

                length = section_to - section_from

                annulus_area = math.pi * (
                    (bit / 1000 / 2) ** 2
                    - (casing.od_mm / 1000 / 2) ** 2
                )

                volume = (
                    annulus_area
                    * length
                    * self.cavernosity
                    * self.safety_factor
                )

                total_volume += volume

                section_results.append({
                    "from_m": section_from,
                    "to_m": section_to,
                    "bit_mm": bit,
                    "length_m": length,
                    "annulus_m3": round(volume, 3)
                })

                current_depth = section_to

            if current_depth < cement_to - 0.001:
                raise ValueError(
                    f"Нет данных о диаметре ствола "
                    f"на участке {current_depth:g}–"
                    f"{cement_to:g} м "
                    f"для колонны {casing.type}."
                )

            mass = total_volume * self.cement_density

            result.append({

                "col": casing.type,

                "interval": (
                    f"{cement_from:.0f}–"
                    f"{cement_to:.0f}"
                ),

                "bit_mm": (
                    section_results[0]["bit_mm"]
                    if len(section_results) == 1
                    else None
                ),

                "drilling_sections": section_results,

                "annulus_m3": round(total_volume, 3),

                "cement_mass_kg": round(mass, 1)

            })

        return result

