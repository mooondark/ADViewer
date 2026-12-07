# -*- coding: utf-8 -*-
"""Fiche de proprietes d'un element, sans Qt : titre, sections de lignes (libelle, "text" | "bool", valeur), message."""

import math

import display_units
from viewer_config import tr_ui

_DOFS = ("TX", "TY", "TZ", "RX", "RY", "RZ")


def format_stiffness(value: float, unit: str) -> str:
    numeric = float(value)
    if unit == "N*m/°":
        numeric = numeric / 180.0 * math.pi
    return f"{numeric:.6g} {unit}"


def _sheet(title: str, sections: list, message: str = None) -> dict:
    return {"title": title, "sections": sections, "message": message}


def _section(rows: list, title: str = None) -> dict:
    return {"title": title, "rows": rows}


def _flag_rows(flags: dict) -> list:
    return [(key, "bool", bool(flags.get(key, False))) for key in _DOFS]


def _linear_sheet(data: dict) -> dict:
    rows = [(str(name), "text", str(value)) for name, value in data.get("rows") or []]
    sections = [_section(rows)] if rows else []
    for tr_key, data_key in (("prop_relaxation_end_1", "start_relaxation"),
                             ("prop_relaxation_end_2", "end_relaxation")):
        sections.append(_section(_flag_rows(data.get(data_key) or {}), tr_ui(tr_key)))
    return _sheet(str(data.get("type_label", tr_ui("prop_linear_element"))), sections)


def _planar_sheet(data: dict) -> dict:
    title = str(data.get("type_label", tr_ui("prop_planar_element")))
    # Repli sur l'ancien format "rows" si prop_rows est absent
    prop_rows = data.get("prop_rows") or [(label, "text", value) for label, value in data.get("rows") or []]
    if not prop_rows:
        return _sheet(title, [], tr_ui("prop_no_planar"))

    def _typed(rows):
        return [(str(label), "bool", bool(value)) if kind == "bool" else (str(label), "text", str(value))
                for label, kind, value in rows]

    sections = [_section(_typed(prop_rows))]
    if data.get("mesh_rows"):
        sections.append(_section(_typed(data["mesh_rows"]), tr_ui("prop_mesh_section")))
    return _sheet(title, sections)


def _load_area_sheet(data: dict) -> dict:
    user_id = data.get("user_id")
    base = tr_ui("prop_load_area")
    title = f"{base} n°{user_id}" if user_id not in (None, "") else base

    text_rows = []
    for tr_key, prefix in (("prop_load_area_type", "climatic"),
                           ("prop_load_area_transfer_method", "transfer"),
                           ("prop_load_area_span_direction", "span")):
        value_key = data.get(f"{prefix}_tr_key")
        value = tr_ui(value_key) if value_key else data.get(f"{prefix}_raw") or ""
        text_rows.append((tr_ui(tr_key), "text", str(value)))

    bool_rows = [(tr_ui(f"prop_load_area_{key}"), "bool", bool(data.get(key, False)))
                 for key in ("rigid_diafragm", "self_weight", "snow", "wind")]
    return _sheet(title, [_section(text_rows), _section(bool_rows)])


def _support_sheet(data: dict) -> dict:
    title = str(data.get("type_label", tr_ui("prop_punctual_support")))
    kind = str(data.get("kind", ""))
    if kind == "rigid":
        section_title = data.get("section_title", tr_ui("prop_blocking"))
        return _sheet(title, [_section(_flag_rows(data.get("restraints") or {}), section_title)])
    if kind not in ("elastic", "tc"):
        return _sheet(title, [], str(data.get("message") or tr_ui("prop_not_supported")))

    rows = []
    if kind == "tc":
        rows.append((tr_ui("prop_operation"), "text", str(data.get("tc_behavior", "")).strip()))
    stiffness = data.get("stiffness") or {}
    for key, unit in (("KTX", "N/m"), ("KTY", "N/m"), ("KTZ", "N/m"),
                      ("KRX", "N*m/°"), ("KRY", "N*m/°"), ("KRZ", "N*m/°")):
        rows.append((key, "text", format_stiffness(stiffness.get(key, 0.0), unit)))
    return _sheet(title, [_section(rows, data.get("section_title", tr_ui("prop_stiffness")))])


def load_value_text(value_k: float, kind: str, per: str = "") -> str:
    """Valeur de charge stockee en kN / kN.m, formatee dans l'unite d'affichage ; per : "/m" ou "/m²"."""
    return display_units.fmt(value_k * 1000.0, kind) + per


# (cle de langue, composantes de force affichees, composantes de moment, nombre de coefficients, par unite)
_LOAD_KINDS = {
    "punctual_load": ("prop_punctual_load", True, True, 0, ""),
    "linear_load": ("prop_linear_load", True, True, 2, "/m"),
    "planar_load": ("prop_planar_load", False, False, 3, "/m²"),
}


def load_sheet(role: str, load: dict) -> dict:
    """Fiche d'une charge ponctuelle, lineaire ou surfacique : composantes, resultante, coefficients."""
    base_key, with_resultant, with_moments, coefficients, per = _LOAD_KINDS[role]
    prefix = base_key
    user_id = load.get("user_id")
    case = str(load.get("load_case_label") or "")
    title = tr_ui(base_key) + (f" n°{user_id}" if user_id not in (None, "") else "") + (f" - {case}" if case else "")
    value = {key: float(load.get(key) or 0.0) for key in ("fx", "fy", "fz", "mx", "my", "mz")}
    rows = [(tr_ui(f"{prefix}_{key}"), "text", load_value_text(value[key], "force", per)) for key in ("fx", "fy", "fz")]
    if with_resultant:
        resultant = math.sqrt(sum(value[key] ** 2 for key in ("fx", "fy", "fz")))
        rows.append((tr_ui(f"{prefix}_f"), "text", load_value_text(resultant, "force", per)))
    if with_moments:
        rows += [(tr_ui(f"{prefix}_{key}"), "text", load_value_text(value[key], "moment", per)) for key in ("mx", "my", "mz")]
    rows += [(tr_ui(f"{prefix}_coeff{i}"), "text", f"{float(load.get(f'coeff{i}') or 1.0):.2f}")
             for i in range(1, coefficients + 1)]
    return _sheet(title, [_section(rows)])


_SHEETS = {
    "lines": _linear_sheet,
    "planars": _planar_sheet,
    "load_areas": _load_area_sheet,
    "support_punctual": _support_sheet,
    "support_linear": _support_sheet,
    "support_planar": _support_sheet,
}


def property_sheet(role: str, data: dict) -> dict:
    if role in _LOAD_KINDS:
        return load_sheet(role, data)
    return _SHEETS[role](data)
