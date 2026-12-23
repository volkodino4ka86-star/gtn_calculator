"""Расчёт потребности в цементном растворе с геологическими поправками.

Геометрия остаётся исходной. Кавернозность применяется только к открытому
стволу; дополнительные потери задаются отдельно и не дублируют кавернозность.
"""

from copy import deepcopy
import math


def _overlap(a_from, a_to, b_from, b_to, tolerance=1e-9):
    return min(a_to, b_to) - max(a_from, b_from) > tolerance


def _geometry_volume(section, length_m):
    outer = float(section["outer_diameter_mm"])
    inner = float(section["inner_diameter_mm"])
    if outer <= inner:
        raise ValueError("Наружный диаметр должен быть больше внутреннего.")
    return math.pi / 4 * (outer ** 2 - inner ** 2) * float(length_m) / 1_000_000


def _segment_key(casing, from_m, to_m, space_type):
    return f"{casing}|{from_m:.3f}|{to_m:.3f}|{space_type}"


def calculate_adjusted_cement_volumes(cement_results, geology_layers, adjustments=None):
    """Добавляет кавернозность и пользовательские потери к геометрическим объёмам.

    adjustments: {segment_key: {"mode": "percent"|"volume", "value": float}}
    """
    adjustments = adjustments or {}
    layers = sorted(
        [layer for layer in (geology_layers or []) if isinstance(layer, dict)],
        key=lambda layer: float(layer.get("from_m", 0) or 0),
    )
    warnings = []
    adjusted_results = []
    used_layer_ids = set()

    for casing_result in cement_results or []:
        casing = str(casing_result.get("col", "Колонна"))
        adjusted_sections = []
        totals = {
            "geometric_volume_m3": 0.0,
            "cavernosity_addition_m3": 0.0,
            "additional_losses_m3": 0.0,
            "required_volume_m3": 0.0,
        }

        for section_index, section in enumerate(casing_result.get("sections", []), start=1):
            start = float(section["from_m"])
            end = float(section["to_m"])
            space_type = section.get("space_type", "annular")
            boundaries = {start, end}
            overlapping_layers = []

            if space_type == "open_hole":
                for layer in layers:
                    try:
                        layer_from = float(layer.get("from_m", 0))
                        layer_to = float(layer.get("to_m", 0))
                    except (TypeError, ValueError):
                        continue
                    if _overlap(start, end, layer_from, layer_to):
                        overlapping_layers.append(layer)
                        boundaries.add(max(start, layer_from))
                        boundaries.add(min(end, layer_to))

            boundaries = sorted(boundaries)
            for part_index, (part_from, part_to) in enumerate(zip(boundaries, boundaries[1:]), start=1):
                if part_to <= part_from:
                    continue
                length = part_to - part_from
                geometric = _geometry_volume(section, length)
                layer = None
                cavernosity = 1.0

                if space_type == "open_hole":
                    matches = [
                        item for item in overlapping_layers
                        if float(item.get("from_m", 0) or 0) <= part_from + 1e-8
                        and float(item.get("to_m", 0) or 0) >= part_to - 1e-8
                    ]
                    if len(matches) == 1:
                        layer = matches[0]
                        if layer.get("id") is not None:
                            used_layer_ids.add(str(layer.get("id")))
                        raw_cavernosity = layer.get("cavernosity")
                        legacy_cavernosity_known = (
                            raw_cavernosity is not None
                            and float(raw_cavernosity) > 1.0
                        )
                        cavernosity_known = layer.get(
                            "cavernosity_known", legacy_cavernosity_known
                        )
                        if not cavernosity_known or raw_cavernosity is None:
                            warnings.append(
                                f'{part_from:g}–{part_to:g} м: не задан коэффициент кавернозности слоя {layer.get("id", "")}. Принято 1,00.'
                            )
                        else:
                            cavernosity = float(raw_cavernosity)
                            if not math.isfinite(cavernosity) or cavernosity < 1.0:
                                raise ValueError("Коэффициент кавернозности должен быть конечным числом не меньше 1,00.")
                    else:
                        warnings.append(
                            f"{part_from:g}–{part_to:g} м: нет однозначного соответствия геологическому слою. Принята кавернозность 1,00."
                        )

                cavernosity_volume = geometric * (cavernosity - 1.0)
                volume_before_losses = geometric + cavernosity_volume
                key = _segment_key(casing, part_from, part_to, space_type)
                adjustment = adjustments.get(key, {})
                mode = adjustment.get("mode", "none")
                value = float(adjustment.get("value", 0) or 0)
                if not math.isfinite(value) or value < 0:
                    raise ValueError("Дополнительная поправка/потери не могут быть отрицательными.")
                if mode == "percent":
                    additional_losses = volume_before_losses * value / 100.0
                elif mode == "volume":
                    additional_losses = value
                else:
                    additional_losses = 0.0

                required = volume_before_losses + additional_losses
                part = deepcopy(section)
                part.update({
                    "from_m": part_from,
                    "to_m": part_to,
                    "length_m": length,
                    "geology_layer_id": layer.get("id") if layer else None,
                    "cavernosity": cavernosity if space_type == "open_hole" else 1.0,
                    "geometric_volume_m3": geometric,
                    "cavernosity_addition_m3": cavernosity_volume,
                    "additional_losses_m3": additional_losses,
                    "required_volume_m3": required,
                    "adjustment_mode": mode,
                    "adjustment_value": value,
                    "adjustment_key": key,
                })
                adjusted_sections.append(part)
                totals["geometric_volume_m3"] += geometric
                totals["cavernosity_addition_m3"] += cavernosity_volume
                totals["additional_losses_m3"] += additional_losses
                totals["required_volume_m3"] += required

        result = deepcopy(casing_result)
        result["sections"] = adjusted_sections
        result.update(totals)
        result["total_volume_m3"] = totals["required_volume_m3"]
        result["open_hole_volume_m3"] = sum(
            part["required_volume_m3"] for part in adjusted_sections
            if part.get("space_type") == "open_hole"
        )
        result["annular_volume_m3"] = sum(
            part["required_volume_m3"] for part in adjusted_sections
            if part.get("space_type") == "annular"
        )
        adjusted_results.append(result)

    # Дополнительные геологические сведения полезны для оценки риска поглощения,
    # но не превращаются в автоматические числовые коэффициенты.
    for layer in layers:
        if str(layer.get("id")) not in used_layer_ids:
            continue
        start = float(layer.get("from_m", 0) or 0)
        end = float(layer.get("to_m", 0) or 0)
        if end <= start:
            continue
        fracture_data = layer.get("fracture", {})
        fracture_degree = (
            fracture_data.get("degree", "unknown")
            if isinstance(fracture_data, dict)
            else (fracture_data if isinstance(fracture_data, str) else "unknown")
        )
        if fracture_degree in (None, "", "unknown"):
            warnings.append(
                f'{start:g}–{end:g} м: желательно указать степень трещиноватости.'
            )
        if layer.get("hydrogeological_role", "unknown") == "unknown":
            warnings.append(
                f'{start:g}–{end:g} м: желательно указать гидрогеологическую роль слоя.'
            )
        if layer.get("water_bearing", "unknown") == "unknown":
            warnings.append(
                f'{start:g}–{end:g} м: желательно уточнить водоносность слоя.'
            )

    return {
        "results": adjusted_results,
        "warnings": list(dict.fromkeys(warnings)),
    }
