# -*- coding: utf-8 -*-
"""Changement de selection : panneau Proprietes et combos de resultats (hote sans fenetre)."""

import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

from test_export_analysis_results import _Host
from viewer_config import tr_ui

LINEAR = ("lines", "line", "linear", "element_linear")
PLANAR = ("planars", "planar", "element_planar")
# role -> (liste du modele, methode d'affichage, message si l'element manque)
PANELS = {
    **{r: ("line_properties", "_render_linear_element_properties", "prop_no_linear") for r in LINEAR},
    **{r: ("planar_properties", "_render_planar_element_properties", "prop_no_planar") for r in PLANAR},
    "support_punctual": ("punctual_support_properties", "_render_punctual_support_properties", "prop_no_support_punctual"),
    "support_linear": ("linear_support_properties", "_render_punctual_support_properties", "prop_no_support_linear"),
    "support_planar": ("planar_support_properties", "_render_punctual_support_properties", "prop_no_support_planar"),
    "load_areas": ("load_area_properties", "_render_load_area_properties", "prop_no_load_area"),
    "punctual_load": ("punctual_loads", "_render_load_properties", "prop_no_punctual_load"),
    "linear_load": ("linear_loads", "_render_load_properties", "prop_no_linear_load"),
    "planar_load": ("planar_loads", "_render_load_properties", "prop_no_planar_load"),
}
RENDERERS = sorted({method for _, method, _ in PANELS.values()})


def _host(data=None, handled=False, isolated=False):
    host = _Host()
    host.current_model_data = data
    host.current_multi_selection = host.current_analysis_selection = "ancien"
    host.current_linear_diagram_payload = "ancien"
    host.viewer = MagicMock()
    host.viewer.has_isolated_selection.return_value = isolated
    host.model_check = MagicMock()
    host.model_check.on_selection.return_value = handled
    host.log_calls = MagicMock()
    for name in ("_apply_isolate_button_icon", "_update_analysis_results_value_combo", "_set_properties_message",
                 "_set_analysis_results_output_message", *RENDERERS):
        setattr(host, name, getattr(host.log_calls, name))
    return host


def _calls(host):
    return [(c[0], c.args) for c in host.log_calls.mock_calls]


@pytest.mark.parametrize("isolated", [False, True])
def test_selection_change_clears_the_previous_results(isolated):
    host = _host(isolated=isolated, handled=True)
    host.on_viewer_selection_changed([{"role": "lines", "index": 0}])
    assert host._current_multi_selection == [{"role": "lines", "index": 0}]
    assert host.current_linear_diagram_payload is None
    host.viewer.clear_planar_support_result_centroid.assert_called_once_with()
    host.viewer.clear_result_diagram.assert_called_once_with()
    assert _calls(host) == ([] if isolated else [("_apply_isolate_button_icon", (False,))])
    host.model_check.on_selection.assert_called_once_with([{"role": "lines", "index": 0}])


@pytest.mark.parametrize("selection", [[], None])
def test_empty_selection(selection):
    host = _host()
    host.viewer = None
    host.on_viewer_selection_changed(selection)
    assert host._current_multi_selection == []
    assert host.current_analysis_selection == {}
    assert _calls(host) == [("_update_analysis_results_value_combo", ({},)),
                            ("_set_properties_message", (tr_ui("select_element"),))]


@pytest.mark.parametrize("role", sorted(PANELS))
def test_single_selection_shows_the_element_properties(role):
    key, method, _ = PANELS[role]
    host = _host({key: ["autre", "element"]})
    host.viewer = None
    selection = {"role": role, "index": 1}
    host.on_viewer_selection_changed([selection])
    args = (role, "element") if method == "_render_load_properties" else ("element",)
    assert _calls(host) == [("_update_analysis_results_value_combo", (selection,)), (method, args)]


@pytest.mark.parametrize("role", sorted(PANELS))
@pytest.mark.parametrize("extra, data", [({"index": 2}, ["a", "b"]), ({"index": -1}, ["a"]), ({}, ["a"]),
                                         ({"index": 0}, None)])
def test_single_selection_of_a_missing_element(role, extra, data):
    key, _, message = PANELS[role]
    host = _host(None if data is None else {key: data})
    host.viewer = None
    selection = {"role": role, **extra}
    host.on_viewer_selection_changed([selection])
    assert _calls(host) == [("_update_analysis_results_value_combo", (selection,)),
                            ("_set_properties_message", (tr_ui(message),))]


@pytest.mark.parametrize("role", ["inconnu", None])
def test_single_selection_of_an_unknown_role(role):
    host = _host({})
    host.viewer = None
    host.on_viewer_selection_changed([{"role": role}])
    assert _calls(host)[1] == ("_set_properties_message", (tr_ui("properties_available_hint"),))


def test_several_linear_elements_keep_the_results_available():
    host = _host()
    host.viewer = None
    first = {"role": "line", "index": 0}
    host.on_viewer_selection_changed([first, {"role": "element_linear", "index": 1}])
    assert _calls(host) == [("_set_properties_message", (tr_ui("multi_select_properties_unavailable"),)),
                            ("_update_analysis_results_value_combo", (first,)),
                            ("_set_analysis_results_output_message", (tr_ui("multi_select_results_linear_hint"),))]
    assert host.current_analysis_selection == first and host.current_analysis_selection is not first


@pytest.mark.parametrize("roles", [("lines", "planars"), ("planars", "planar"), ("support_linear", "support_linear"),
                                   (None, None)])
def test_other_multiple_selections_disable_the_results(roles):
    host = _host()
    host.viewer = None
    host.on_viewer_selection_changed([{"role": r, "index": 0} for r in roles])
    assert host.current_analysis_selection == {}
    assert _calls(host) == [("_set_properties_message", (tr_ui("multi_select_properties_unavailable"),)),
                            ("_update_analysis_results_value_combo", ({},)),
                            ("_set_analysis_results_output_message",
                             (tr_ui("multi_select_results_heterogeneous"),))]


def test_single_selection_of_the_first_element():
    host = _host({"line_properties": ["a", "b"]})
    host.viewer = None
    host.on_viewer_selection_changed([{"role": "lines", "index": 0}])
    assert _calls(host)[1] == ("_render_linear_element_properties", ("a",))


def test_selection_without_index_never_picks_an_element():
    host = _host({"line_properties": ["a", "b"]})
    host.viewer = None
    host.on_viewer_selection_changed([{"role": "lines"}])
    assert _calls(host)[1] == ("_set_properties_message", (tr_ui("prop_no_linear"),))
