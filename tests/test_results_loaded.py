# -*- coding: utf-8 -*-
"""Resultats d'analyse recus : diagramme sur une barre ou tableau (hote sans fenetre)."""

import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

import display_units
import main_window as mw
from test_export_analysis_results import _Host
from viewer_config import tr_ui

SERIES = [{"value": 2.0}, {"value": -5.5}, {}]
SELECTION = {"role": "lines", "index": 1}
MODEL = {"lines": ["L0", "L1"], "line_properties": ["P0", "P1"]}
LINEAR = ("lines", "line", "linear", "element_linear")


def _host(selection=SELECTION, model=MODEL, combos=("Efforts", "Fx"), viewer=True):
    display_units.reset()
    host = _Host()
    host.current_analysis_selection = selection
    host.current_model_data = model
    host.current_linear_diagram_payload = "ancien"
    host.viewer = MagicMock() if viewer else None
    host.analysis_results_value_combo = host.analysis_results_component_combo = None
    if combos:
        host.analysis_results_value_combo = MagicMock(currentText=lambda: f" {combos[0]} ")
        host.analysis_results_component_combo = MagicMock(currentText=lambda: f" {combos[1]} ")
    host.out = MagicMock()
    host._set_analysis_results_output_message = host.out.message
    host._render_analysis_results_rows = host.out.rows
    return host


def _diagram(**extra):
    return {"kind": "linear_diagram", "series": SERIES, **extra}


def _shown(host):
    return host.out.message.call_args.args[0]


def _message(title, suffix=""):
    return tr_ui("analysis_results_linear_diagram_shown", title=title, points=3, max_abs="5.5", suffix=suffix)


# --- diagramme
def test_diagram_is_drawn_on_the_selected_line():
    host = _host()
    payload = _diagram(title="Titre", unit=" kN ", decimals=1)
    host._on_analysis_results_loaded(payload)
    host.viewer.clear_result_diagram.assert_called_once_with()
    host.viewer.set_linear_result_diagram.assert_called_once_with(
        "L1", SERIES, "Titre", "P1", unit="kN", decimals=1)
    assert host.current_linear_diagram_payload == {**payload, "selection": SELECTION}
    assert "selection" not in payload
    assert _shown(host) == _message("Efforts Fx", " kN")


def test_diagram_defaults_without_title_unit_or_line_properties():
    host = _host(model={"lines": ["L0", "L1"]}, combos=("Efforts", ""))
    host._on_analysis_results_loaded(_diagram())
    host.viewer.set_linear_result_diagram.assert_called_once_with("L1", SERIES, "", {}, unit="", decimals=3)
    assert _shown(host) == _message("Efforts")


@pytest.mark.parametrize("extra, title", [
    ({"family_label": "forces", "value_label": " Fy "}, mw._analysis_result_display_label("forces") + " Fy"),
    ({}, mw._analysis_result_display_label("")),
])
def test_diagram_title_without_combos(extra, title):
    host = _host(combos=None)
    host._on_analysis_results_loaded(_diagram(**extra))
    assert _shown(host) == _message(title)


@pytest.mark.parametrize("series", [[], None])
def test_diagram_without_values(series):
    host = _host()
    host._on_analysis_results_loaded({"kind": "linear_diagram", "series": series})
    assert host.current_linear_diagram_payload is None
    assert _shown(host) == tr_ui("analysis_no_diagram_value")
    host.viewer.clear_result_diagram.assert_called_once_with()
    host.viewer.set_linear_result_diagram.assert_not_called()


@pytest.mark.parametrize("host_args", [
    {"viewer": False}, {"selection": None}, {"selection": {"index": -1}}, {"selection": {"index": 2}},
    {"selection": {}}, {"model": None}, {"model": {}},
])
def test_diagram_element_not_found(host_args):
    host = _host(**host_args)
    host._on_analysis_results_loaded(_diagram())
    assert host.current_linear_diagram_payload is None
    assert _shown(host) == tr_ui("analysis_diagram_element_not_found")


def test_diagram_on_the_first_line():
    host = _host(selection={"index": 0})
    host._on_analysis_results_loaded(_diagram())
    assert host.viewer.set_linear_result_diagram.call_args.args[0] == "L0"


def test_diagram_selection_without_index_is_not_found():
    host = _host(selection={"role": "lines"})
    host._on_analysis_results_loaded(_diagram())
    assert _shown(host) == tr_ui("analysis_diagram_element_not_found")


# --- tableau
def _rows(host):
    title, rows = host.out.rows.call_args.args
    assert title == ""
    return rows


@pytest.mark.parametrize("role", LINEAR)
def test_rows_for_a_line_clear_the_diagram(role):
    host = _host(selection={"role": role})
    payload = [{"name": "a"}]
    host._on_analysis_results_loaded(payload)
    host.viewer.clear_result_diagram.assert_called_once_with()
    host.viewer.clear_planar_support_result_centroid.assert_called_once_with()
    assert _rows(host) == payload and _rows(host) is not payload


def test_explicit_role_wins_over_the_selection():
    host = _host(selection={"role": "lines"})
    host._on_analysis_results_loaded([], " support_punctual ")
    host.viewer.clear_result_diagram.assert_not_called()


@pytest.mark.parametrize("payload", [None, {"kind": "autre"}, "texte"])
def test_unreadable_payload_gives_an_empty_table(payload):
    host = _host(selection=None, viewer=False)
    host._on_analysis_results_loaded(payload)
    assert _rows(host) == []


def _centroid_rows(info):
    return [{"kind": "section_title", "name": tr_ui("prop_cg_coordinates")}] + [
        {"name": axis, "value": display_units.fmt(info.get(axis.lower()), "length")} for axis in "XYZ"]


@pytest.mark.parametrize("payload, shown", [([{"name": "a"}], True), ([], False)])
def test_planar_support_shows_its_centroid(payload, shown):
    host = _host()
    info = {"x": 1.0, "y": 2.0, "z": 3.0}
    host._on_analysis_results_loaded(payload, "support_planar", info)
    if shown:
        host.viewer.show_planar_support_result_centroid.assert_called_once_with(info)
        host.viewer.clear_planar_support_result_centroid.assert_not_called()
    else:
        host.viewer.show_planar_support_result_centroid.assert_not_called()
        host.viewer.clear_planar_support_result_centroid.assert_called_once_with()
    assert _rows(host) == payload + _centroid_rows(info)


@pytest.mark.parametrize("viewer", [True, False])
def test_planar_support_without_centroid(viewer):
    host = _host(viewer=viewer)
    host._on_analysis_results_loaded([{"name": "a"}], "support_planar", None)
    if viewer:
        host.viewer.clear_planar_support_result_centroid.assert_called_once_with()
    assert _rows(host) == [{"name": "a"}]


def test_centroid_that_cannot_be_formatted_keeps_the_table(monkeypatch):
    def fail(*args):
        raise ValueError("x")

    host = _host()
    monkeypatch.setattr(mw.display_units, "fmt", fail)
    host._on_analysis_results_loaded([{"name": "a"}], "support_planar", {"x": 1})
    assert _rows(host) == [{"name": "a"}]


def test_diagram_line_without_its_own_properties():
    host = _host(model={"lines": ["L0", "L1"], "line_properties": ["P0"]})
    host._on_analysis_results_loaded(_diagram())
    assert host.viewer.set_linear_result_diagram.call_args.args[3] == {}


def test_centroid_is_ignored_for_other_supports():
    host = _host()
    host._on_analysis_results_loaded([{"name": "a"}], "support_punctual", {"x": 1.0})
    assert _rows(host) == [{"name": "a"}]
    host.viewer.show_planar_support_result_centroid.assert_not_called()
