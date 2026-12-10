# -*- coding: utf-8 -*-
"""Bouton Appliquer des resultats d'analyse : validation puis lancement des chargements (hote sans fenetre)."""

import os
import sys
import types
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

import main_window as mw
from test_export_analysis_results import _Host
from viewer_config import tr_ui

LINEAR = ("lines", "line", "linear", "element_linear")
MODEL = {"line_eids": [10, None, 12], "lines": ["L0", "L1", "L2"], "line_properties": ["P0", "P1", "P2"]}


@pytest.fixture
def worker(monkeypatch):
    factory = MagicMock()
    monkeypatch.setattr(mw, "LoadAnalysisResultsWorker", factory)
    return factory


def _host(role="lines", family="forces", value="fx", case=None, selected="auto", combos=("Efforts", "Fx"),
          multi=(), viewer=True):
    host = _Host()
    host.current_linear_diagram_payload = "ancien"
    host.current_analysis_selection = {"role": role, "index": 2}
    host.current_model_data = MODEL
    host._current_multi_selection = [dict(item) for item in multi]
    host.project_session = "session"
    info = {"role": role, "index": 2, "eid": "12"} if selected == "auto" else selected
    host._get_current_selected_support_info = lambda: info
    host._get_selected_analysis_case_entry = lambda: {"eid": 7} if case is None else case
    host._get_selected_analysis_result_family_key = lambda: family
    host._get_selected_analysis_result_component_key = lambda: value
    host.analysis_results_value_combo = host.analysis_results_component_combo = None
    if combos:
        host.analysis_results_value_combo = MagicMock(currentText=lambda: f" {combos[0]} ")
        host.analysis_results_component_combo = MagicMock(currentText=lambda: f" {combos[1]} ")
    host.viewer = MagicMock() if viewer else None
    host.analysis_results_apply_btn = MagicMock()
    host.out = MagicMock()
    host._set_analysis_results_output_message = host.out.message
    host._start_next_multi_linear_worker = host.out.next_worker
    host._on_analysis_results_loaded = host.out.loaded
    host._on_analysis_results_error = host.out.error
    host._on_analysis_results_worker_finished = host.out.finished
    return host


def _messages(host):
    return [c.args[0] for c in host.out.message.call_args_list]


# --- demandes refusees
@pytest.mark.parametrize("args, message", [
    ({"selected": None}, "analysis_results_select_supported_element_and_case"),
    ({"case": {}}, "analysis_results_select_supported_element_and_case"),
    ({"family": ""}, "analysis_results_invalid_type"),
    *[({"role": role, "value": ""}, "analysis_results_invalid_linear_value") for role in LINEAR],
])
def test_refused_request(worker, args, message):
    host = _host(**args)
    host.apply_analysis_results()
    assert _messages(host) == [tr_ui(message)]
    assert host.current_linear_diagram_payload is None
    host.viewer.clear_result_diagram.assert_not_called()
    host.analysis_results_apply_btn.setEnabled.assert_not_called()
    worker.assert_not_called()


# --- un element
def test_single_line_starts_one_worker(worker):
    host = _host()
    host.apply_analysis_results()
    worker.assert_called_once_with("session", 12, 7, "forces", "lines", "fx")
    created = worker.return_value
    created.start.assert_called_once_with()
    created.error.connect.assert_called_once_with(host.out.error)
    created.finished.connect.assert_called_once_with(host.out.finished)
    created.success.connect.call_args.args[0]("resultat")
    host.out.loaded.assert_called_once_with("resultat", "lines", None)
    host.analysis_results_apply_btn.setEnabled.assert_called_once_with(False)
    assert _messages(host) == [tr_ui("analysis_results_loading")]
    host.viewer.clear_result_diagram.assert_called_once_with()
    host.viewer.clear_planar_support_result_centroid.assert_called_once_with()
    assert host.current_analysis_result_family_key == "forces"
    assert host.current_analysis_result_type_label == host.current_analysis_result_value_label == "Efforts"
    assert host.current_analysis_result_component_label == "fx"


@pytest.mark.parametrize("combos, value, type_label, component", [
    (None, "", mw._analysis_result_display_label("forces"), ""),
    (("", "Fx "), "", mw._analysis_result_display_label("forces"), "Fx"),
])
def test_labels_without_combo_text_or_component(worker, combos, value, type_label, component):
    host = _host(role="support_punctual", value=value, combos=combos, viewer=False)
    host.apply_analysis_results()
    assert host.current_analysis_result_type_label == type_label
    assert host.current_analysis_result_component_label == component
    worker.assert_called_once_with("session", 12, 7, "forces", "support_punctual", value)


@pytest.mark.parametrize("case, case_id", [({"id": 5}, 5), ({"eid": 0, "id": 5}, 0), ({"label": "x"}, 0)])
def test_case_identifier(worker, case, case_id):
    _host(case=case).apply_analysis_results()
    assert worker.call_args.args[2] == case_id


@pytest.mark.parametrize("fails, centroid", [(False, {"x": 1}), (True, None)])
def test_planar_support_reads_its_centroid(worker, fails, centroid):
    host = _host(role="support_planar", value="")
    host.viewer.get_planar_support_centroid_info.side_effect = ValueError if fails else None
    host.viewer.get_planar_support_centroid_info.return_value = {"x": 1}
    host.apply_analysis_results()
    host.viewer.get_planar_support_centroid_info.assert_called_once_with(2)
    worker.return_value.success.connect.call_args.args[0]([])
    host.out.loaded.assert_called_once_with([], "support_planar", centroid)


@pytest.mark.parametrize("args", [{"role": "support_punctual"}, {"role": "support_planar", "viewer": False}])
def test_no_centroid_otherwise(worker, args):
    host = _host(**args)
    host.apply_analysis_results()
    if host.viewer is not None:
        host.viewer.get_planar_support_centroid_info.assert_not_called()
    worker.return_value.success.connect.call_args.args[0]([])
    assert host.out.loaded.call_args.args[2] is None


# --- plusieurs barres
def _items(*indexes, role="lines"):
    return [{"role": role, "index": i} for i in indexes]


def test_several_lines_are_queued(worker):
    host = _host(multi=_items(0, 1, 2, 3, -1) + [{"role": "line"}])
    host.apply_analysis_results()
    assert host._multi_linear_pending == [{"index": 0, "eid": 10, "role": "lines"},
                                          {"index": 2, "eid": 12, "role": "lines"}]
    assert host._multi_linear_params == {
        "case_id": 7, "family_key": "forces", "value_key": "fx", "all_lines": MODEL["lines"],
        "all_line_props": MODEL["line_properties"], "family_label": "Efforts", "value_label": "Fx",
        "loaded_count": 0, "total": 2}
    host.out.next_worker.assert_called_once_with()
    host.analysis_results_apply_btn.setEnabled.assert_called_once_with(False)
    assert _messages(host) == [tr_ui("analysis_results_loading")]
    worker.assert_not_called()


def test_several_lines_without_any_identifier(worker):
    host = _host(multi=_items(1, 5))
    host.apply_analysis_results()
    assert _messages(host) == [tr_ui("analysis_results_select_supported_element_and_case")]
    host.analysis_results_apply_btn.setEnabled.assert_not_called()
    host.out.next_worker.assert_not_called()
    worker.assert_not_called()


@pytest.mark.parametrize("args", [
    {"multi": _items(0)},
    {"multi": _items(0, 2, role="planars")},
    {"multi": _items(0, 2), "role": "support_punctual"},
    {"multi": [{"role": "lines", "index": 0}, {"index": 2}]},
])
def test_other_selections_load_the_current_element_only(worker, args):
    host = _host(**args)
    host.apply_analysis_results()
    worker.assert_called_once()
    host.out.next_worker.assert_not_called()


def test_selected_line_without_index_is_not_queued(worker):
    host = _host(multi=_items(0) + [{"role": "lines"}])
    host.current_model_data = {"line_eids": [10, 11]}
    host.apply_analysis_results()
    assert [t["eid"] for t in host._multi_linear_pending] == [10]


def test_planar_support_selection_without_index(worker):
    host = _host(role="support_planar", value="")
    host.current_analysis_selection = {"role": "support_planar"}
    host.apply_analysis_results()
    host.viewer.get_planar_support_centroid_info.assert_called_once_with(-1)
