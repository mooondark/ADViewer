# -*- coding: utf-8 -*-
"""Action d'export HTML de la fenetre principale : refus, portee, dialogues et erreurs (hote simule)."""

import os
import sys
from unittest.mock import MagicMock

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

import main_window as mw
from viewer_config import tr_ui

SCENE = [{"role": "lines", "element_index": np.array([0, 1])}]
CHOSEN = [{"role": "lines", "index": 1}]


def _host(selected=(), **attributes):
    attributes.setdefault("current_model_data", {"normalized_path": r"C:\x\m.fto"})
    attributes.setdefault("_profiles_worker", None)
    attributes.setdefault("_loads_worker", None)
    attributes.setdefault("_loads_debounce_timer", None)
    host = MagicMock(**attributes)
    host.fto_edit.text.return_value = r"C:\autre\champ.fto"
    host.viewer.get_selected_items.return_value = list(selected)
    host._ribbon_colors.return_value = ("#1", "#2", "#3", "#4", "#5")
    return host


def _export(monkeypatch, host, save_to=r"C:\x\out.html", answer="Yes", scene=SCENE, collect=None, write_error=None,
            during_question=lambda: None, during_save=lambda: None):
    seen = {"dialog": [], "question": [], "warning": [], "critical": [], "information": [], "cursor": []}
    monkeypatch.setattr(
        mw.QFileDialog, "getSaveFileName",
        lambda *a: seen["dialog"].append(a[2]) or seen["cursor"].append("save") or during_save() or (save_to, ""),
    )
    monkeypatch.setattr(
        mw.QMessageBox, "question",
        lambda parent, title, text, buttons, default: seen["question"].append((text, buttons, default))
        or seen["cursor"].append("question") or during_question() or getattr(mw.QMessageBox, answer),
    )
    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(
            mw.QMessageBox, kind,
            lambda parent, title, text, kind=kind: seen[kind].append(text) or seen["cursor"].append(kind),
        )
    monkeypatch.setattr(mw.QApplication, "setOverrideCursor", lambda *a: seen["cursor"].append("wait"))
    monkeypatch.setattr(mw.QApplication, "restoreOverrideCursor", lambda *a: seen["cursor"].append("restore"))
    fakes = {
        "collect_scene": MagicMock(return_value=scene, side_effect=collect),   # collect : erreur ou retours successifs
        "build_payload": MagicMock(),
        "render_html": MagicMock(return_value="<html>"),
        "write_atomic": MagicMock(side_effect=write_error),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(mw.html_export, name, fake)
        seen[name] = fake
    mw.MainWindow.export_html_from_viewer(host)
    _assert_cursor_never_left(seen["cursor"])
    return seen


def _assert_cursor_never_left(events):
    """Aucun dialogue sous le curseur d'attente, et curseur rendu en sortie (succes, erreur ou abandon)."""
    depth = 0
    for event in events:
        depth += {"wait": 1, "restore": -1}.get(event, 0)
        assert depth in (0, 1), events
        assert event in ("wait", "restore") or depth == 0, events
    assert depth == 0, events


def _logged(host):
    return [c.args for c in host.log.call_args_list]


def test_no_model_warns_and_writes_nothing(monkeypatch):
    seen = _export(monkeypatch, _host(CHOSEN, current_model_data=None))
    assert seen["warning"] == [tr_ui("export_html_no_model")]
    assert seen["question"] == [] and seen["dialog"] == []
    assert not seen["collect_scene"].called and not seen["write_atomic"].called


def test_profiles_build_in_progress_refuses(monkeypatch):
    seen = _export(monkeypatch, _host(CHOSEN, _profiles_worker=object()))
    assert seen["warning"] == [tr_ui("export_html_busy")]
    assert seen["question"] == [] and seen["dialog"] == [] and not seen["write_atomic"].called


def test_a_scene_reduced_to_the_grid_writes_nothing(monkeypatch):
    grid_only = [{"role": "grid", "element_index": np.array([0, 0])}]
    seen = _export(monkeypatch, _host(CHOSEN), scene=grid_only)
    assert seen["warning"] == [tr_ui("export_html_empty")]
    assert not seen["write_atomic"].called


def test_nothing_displayed_writes_nothing(monkeypatch):
    seen = _export(monkeypatch, _host(CHOSEN), scene=[])
    assert seen["warning"] == [tr_ui("export_html_empty")]
    assert seen["question"] == [] and seen["dialog"] == [] and not seen["write_atomic"].called


@pytest.mark.parametrize("selected", [[], [{"role": "planars", "index": 0}]])
def test_no_exportable_selection_asks_nothing(monkeypatch, selected):
    seen = _export(monkeypatch, _host(selected))
    assert seen["question"] == []
    assert seen["collect_scene"].call_count == 1
    assert seen["build_payload"].call_args.kwargs["fit"] is False
    assert seen["write_atomic"].called


def test_yes_limits_to_the_selection(monkeypatch):
    host = _host(CHOSEN + [{"role": "planars", "index": 7}])
    limited = [{"role": "lines", "element_index": np.array([1])}]
    seen = _export(monkeypatch, host, collect=[SCENE, limited])
    assert seen["build_payload"].call_args.args[1] is limited
    buttons = mw.QMessageBox.Yes | mw.QMessageBox.No | mw.QMessageBox.Cancel
    assert seen["question"] == [(tr_ui("export_html_ask_selection", count=1), buttons, mw.QMessageBox.Yes)]
    assert [c.args for c in seen["collect_scene"].call_args_list] == [(host.viewer, None), (host.viewer, {("lines", 1)})]
    assert seen["cursor"] == ["wait", "restore", "question", "wait", "restore", "save", "wait", "restore", "information"]
    assert seen["build_payload"].call_args.kwargs["fit"] is True
    assert (tr_ui("export_html_scope_selection", count=1), "info") in _logged(host)


def test_no_exports_everything_displayed(monkeypatch):
    host = _host(CHOSEN)
    seen = _export(monkeypatch, host, answer="No")
    assert seen["collect_scene"].call_count == 1
    assert seen["build_payload"].call_args.kwargs["fit"] is False
    assert (tr_ui("export_html_scope_displayed"), "info") in _logged(host)


def test_cancel_exports_nothing(monkeypatch):
    seen = _export(monkeypatch, _host(CHOSEN), answer="Cancel")
    assert seen["dialog"] == [] and not seen["write_atomic"].called


@pytest.mark.parametrize("path, suggested, title", [
    (r"C:\x\m.fto", r"C:\x\m.html", "m"),
    ("", "export.html", "export"),
])
def test_default_name_and_title_come_from_the_loaded_project(monkeypatch, path, suggested, title):
    seen = _export(monkeypatch, _host(current_model_data={"normalized_path": path}))
    assert seen["dialog"] == [suggested]
    assert seen["build_payload"].call_args.kwargs["title"] == title


def test_dismissed_save_dialog_writes_nothing(monkeypatch):
    host = _host()
    seen = _export(monkeypatch, host, save_to="")
    assert not seen["build_payload"].called and not seen["write_atomic"].called
    assert seen["cursor"] == ["wait", "restore", "save"] and _logged(host) == []


def test_success_writes_the_bundled_page_and_reports_it(monkeypatch):
    host = _host()
    seen = _export(monkeypatch, host)
    payload = seen["build_payload"].return_value
    assert seen["build_payload"].call_args.args == (host.viewer, SCENE, host.current_model_data)
    kwargs = seen["build_payload"].call_args.kwargs
    assert kwargs["icons"] is host._html_view_icons.return_value
    assert kwargs["colors"] == {"panel": "#1", "fg": "#2", "dim": "#3", "accent": "#4", "border": "#5"}
    assert kwargs["system_label"] is host._system_tree_label
    assert kwargs["loads_root_label"] == tr_ui("loads_tree_root")
    assert kwargs["ui"] == {k: tr_ui(k) for k in mw.lang_fr.MSG_UI if k.startswith(("html_page_", "html_type_"))}
    assert len(kwargs["ui"]) == 30
    with open(os.path.join(os.path.dirname(mw.__file__), "html_viewer", "viewer.bundle.js"), encoding="utf-8") as f:
        assert seen["render_html"].call_args.args == (payload, f.read())
    assert seen["write_atomic"].call_args.args == (r"C:\x\out.html", "<html>")
    message = tr_ui("export_html_success", path=r"C:\x\out.html")
    assert seen["information"] == [message] and seen["critical"] == []
    assert (message, "info") in _logged(host)
    host._set_analysis_results_output_message.assert_not_called()
    assert seen["cursor"] == ["wait", "restore", "save", "wait", "restore", "information"]


def _assert_failure(host, seen, details):
    message = tr_ui("export_html_failed", details=details)
    assert seen["critical"] == [message] and seen["information"] == []
    assert (message, "error") in _logged(host)
    host._set_analysis_results_output_message.assert_not_called()


def test_write_failure_reports_and_restores_the_cursor(monkeypatch):
    host = _host()
    seen = _export(monkeypatch, host, write_error=PermissionError("verrou"))
    _assert_failure(host, seen, "verrou")
    assert seen["cursor"] == ["wait", "restore", "save", "wait", "restore", "critical"]


def test_missing_bundle_is_reported(monkeypatch, tmp_path):
    host = _host()
    monkeypatch.setattr(mw, "resource_path", lambda relative: str(tmp_path / relative))
    seen = _export(monkeypatch, host)
    assert len(seen["critical"]) == 1 and "viewer.bundle.js" in seen["critical"][0]
    assert not seen["write_atomic"].called
    assert seen["cursor"] == ["wait", "restore", "save", "wait", "restore", "critical"]


def test_collection_failure_is_reported_even_without_a_message(monkeypatch):
    host = _host()
    seen = _export(monkeypatch, host, collect=AssertionError())
    _assert_failure(host, seen, "AssertionError")
    assert seen["dialog"] == [] and seen["cursor"] == ["wait", "restore", "critical"]


@pytest.mark.parametrize("dialog", ["during_question", "during_save"])
def test_a_model_loaded_during_a_dialog_cancels_the_export(monkeypatch, dialog):
    host = _host(CHOSEN)

    def reload():
        host.current_model_data = {"normalized_path": r"C:\y\autre.fto"}

    seen = _export(monkeypatch, host, **{dialog: reload})
    message = tr_ui("export_html_model_changed")
    assert not seen["build_payload"].called and not seen["write_atomic"].called
    assert seen["warning"] == [message] and seen["information"] == [] and seen["critical"] == []
    assert _logged(host) == [(message, "warn")]
    host._set_analysis_results_output_message.assert_not_called()
    assert seen["cursor"] == ["wait", "restore", "question", "wait", "restore", "save", "warning"]


def test_unchecked_systems_are_read_from_the_structure_branch_only():
    app = mw.QApplication.instance() or mw.QApplication([])
    host = MagicMock(_LOAD_NODE_ROLE=mw.MainWindow._LOAD_NODE_ROLE, systems_tree=mw.QTreeWidget())

    def item(parent, eid, state, kind=None):
        node = mw.QTreeWidgetItem([str(eid)])
        node.setData(0, mw.Qt.UserRole, eid)
        node.setData(0, mw.MainWindow._LOAD_NODE_ROLE, kind)
        node.setCheckState(0, state)
        if parent is None:
            host.systems_tree.addTopLevelItem(node)
        else:
            parent.addChild(node)
        return node

    root = item(None, 1, mw.Qt.PartiallyChecked)
    item(root, 2, mw.Qt.Unchecked)
    item(root, 3, mw.Qt.Checked)
    loads = item(None, None, mw.Qt.Unchecked, "loads_root")
    item(loads, 50, mw.Qt.Unchecked, "case")
    assert mw.MainWindow._unchecked_system_eids(host) == {2}


@pytest.mark.parametrize("flag", [False, True])
def test_the_loads_option_reaches_the_scene_collection(monkeypatch, flag):
    seen = _export(monkeypatch, _host(html_export_loads=flag))
    assert seen["collect_scene"].call_args.kwargs["loads"] is flag


@pytest.mark.parametrize("flag", [False, True])
def test_the_grid_option_reaches_the_scene_collection(monkeypatch, flag):
    seen = _export(monkeypatch, _host(html_export_grid=flag))
    assert seen["collect_scene"].call_args.kwargs["grid"] is flag


@pytest.mark.parametrize("flag", [False, True])
def test_the_wire_option_reaches_the_scene_collection(monkeypatch, flag):
    seen = _export(monkeypatch, _host(html_export_wire=flag))
    assert seen["collect_scene"].call_args.kwargs["wire"] is flag


@pytest.mark.parametrize("loads, hidden, expected", [(True, True, True), (True, False, False), (False, True, False)])
def test_loads_are_hidden_at_opening_only_when_exported_and_asked(monkeypatch, loads, hidden, expected):
    seen = _export(monkeypatch, _host(html_export_loads=loads, html_export_loads_hidden=hidden))
    assert seen["build_payload"].call_args.kwargs["hide_loads"] is expected


class _Timer:
    def isActive(self):
        return True


@pytest.mark.parametrize("busy", [{"_loads_worker": object()}, {"_loads_debounce_timer": _Timer()}])
def test_loads_rebuild_in_progress_refuses_only_when_loads_are_exported(monkeypatch, busy):
    seen = _export(monkeypatch, _host(CHOSEN, html_export_loads=True, **busy))
    assert seen["warning"] == [tr_ui("export_html_busy")]
    assert seen["dialog"] == [] and not seen["write_atomic"].called
    seen = _export(monkeypatch, _host(CHOSEN, html_export_loads=False, **busy))
    assert seen["warning"] == [] and seen["write_atomic"].called
