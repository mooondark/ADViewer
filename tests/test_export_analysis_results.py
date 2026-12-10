# -*- coding: utf-8 -*-
"""Export .xlsx des resultats des elements filaires : fichiers reellement ecrits puis relus.
Le dialogue, l'API et la selection sont simules."""

import inspect
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

from openpyxl import load_workbook

import display_units
import main_window as mw
from viewer_config import tr_log, tr_ui

CASE = {"eid": 7, "label": "101 : Vent X"}
FAMILIES = {
    "deplacements": {"components": ["dx"], "rows": [{"abscissa": 0.0, "dx": 1.5}, {"abscissa": 2.0}]},
    "efforts": {"components": ["fx", "autre"], "rows": [{"abscissa": None, "fx": 3.0, "autre": "a"}]},
    "contraintes": {"components": ["sv"], "rows": []},
}
CASE_HEADER = [
    [tr_ui("analysis_results_export_case_header")],
    [tr_ui("analysis_results_export_case_number"), "101"],
    [tr_ui("analysis_results_export_case_name"), "Vent X"],
    [],
]
DISPLACEMENTS = [["abscissa (m)", "dx (cm)"], [0, 1.5], [2, None]]
FORCES = [["abscissa (m)", "fx (kN)", "autre"], [None, 3.0, "a"]]


class _Host:
    """Methodes reelles de MainWindow, sans fenetre ; le reste est pose par le test."""

    def __getattr__(self, name):
        return inspect.getattr_static(mw.MainWindow, name).__get__(self, type(self))


def _info(eid, name="Poutre", user_id=None):
    return {"eid": eid, "index": eid, "name": name, "user_id": user_id or str(eid)}


@pytest.fixture
def export(tmp_path, monkeypatch):
    display_units.reset()
    env = types.SimpleNamespace(tmp=tmp_path, payloads={11: FAMILIES}, calls=[], messages=[], logs=[],
                                answer=mw.QMessageBox.Yes, asked=0)
    session = mw.ProjectSessionManager("http://hote/", str(tmp_path / "Mon projet.fto"))
    session.can_read_results = lambda: True
    host = env.host = _Host()
    host.project_session = session
    host.fto_edit = types.SimpleNamespace(text=lambda: str(tmp_path / "Mon projet.fto"))
    host._current_multi_selection = []
    host._get_selected_linear_element_export_info = lambda: _info(11, "Poutre A", "P 1")
    host._get_selected_analysis_case_entry = lambda: CASE
    host._linear_export_info_for_index = lambda i: _info(i) if i >= 0 else None
    host._set_analysis_results_output_message = env.messages.append
    host.log = lambda *args: env.logs.append(args)

    def read(api_host, eid, case_id):
        env.calls.append((api_host, eid, case_id))
        return env.payloads.get(eid, {})

    def question(*args):
        env.asked += 1
        return env.answer

    monkeypatch.setattr(mw, "read_linear_element_all_families_export", read)
    monkeypatch.setattr(mw.QMessageBox, "question", question)
    return env


def _sheets(path):
    def trimmed(row):
        values = list(row)
        while values and values[-1] is None:
            values.pop()
        return values

    book = load_workbook(path)
    return {ws.title: [trimmed(r) for r in ws.iter_rows(values_only=True)] for ws in book.worksheets}


def _files(env):
    return sorted(p.name for p in env.tmp.glob("*.xlsx"))


def _select(env, *indexes, role="lines"):
    env.host._current_multi_selection = [{"role": role, "index": i} for i in indexes]


def _trim(rows):
    return [r[:] if not r or r[-1] is not None else r[:-1] for r in rows]


# --- export non disponible
@pytest.mark.parametrize("broken", ["info", "case", "no_session", "unreadable", "no_path", "no_field"])
def test_export_not_available(export, broken):
    host = export.host
    if broken == "info":
        host._get_selected_linear_element_export_info = lambda: None
    elif broken == "case":
        host._get_selected_analysis_case_entry = lambda: None
    elif broken == "no_session":
        host.project_session = None
    elif broken == "unreadable":
        host.project_session.can_read_results = lambda: False
    elif broken == "no_path":
        host.fto_edit = types.SimpleNamespace(text=lambda: "   ")
    else:
        host.fto_edit = None
    host.export_analysis_results_csv()
    assert export.messages == [tr_ui("analysis_results_export_not_available")]
    assert export.calls == [] and _files(export) == []


# --- un seul element : une feuille par famille
def test_single_element_writes_one_sheet_per_family_with_data(export):
    export.host.export_analysis_results_csv()
    path = export.tmp / "Poutre_A_P_1.xlsx"
    assert export.calls == [("http://hote", 11, 7)]
    assert _sheets(path) == {
        tr_ui("analysis_results_export_sheet_displacements"): CASE_HEADER + _trim(DISPLACEMENTS),
        tr_ui("analysis_results_export_sheet_forces"): CASE_HEADER + FORCES,
    }
    assert export.logs == [(tr_ui("analysis_results_export_workbook_success",
                                  path=mw.os.path.join(mw.os.path.dirname(
                                      mw.normalize_windows_path(export.host.fto_edit.text())), path.name)), "ok")]


@pytest.mark.parametrize("payloads", [{}, None, {"efforts": {"components": [], "rows": [{}]}}])
def test_single_element_without_data_writes_nothing(export, payloads):
    export.payloads[11] = payloads
    export.host.export_analysis_results_csv()
    assert _files(export) == []
    assert export.messages == [tr_ui("analysis_results_export_no_data")]
    assert export.logs == [(tr_log("results_export_no_data", eid=11), "warn")]


@pytest.mark.parametrize("case, number, name", [
    ({"id": 5, "label": "Neige"}, "5", "Neige"),
    ({"eid": 9}, "9", None),
    ({"label": ""}, "0", None),
])
def test_case_header_and_id_without_number_in_label(export, case, number, name):
    export.host._get_selected_analysis_case_entry = lambda: case
    export.host.export_analysis_results_csv()
    assert export.calls[0][2] == int(number)
    rows = next(iter(_sheets(export.tmp / "Poutre_A_P_1.xlsx").values()))
    assert rows[1][1] == number
    assert rows[2][1:] == ([name] if name else [])


# --- plusieurs elements : une feuille par element
def test_several_elements_write_one_sheet_each(export):
    export.payloads = {1: FAMILIES, 2: {}}
    _select(export, 1, 2, -1)
    export.host.export_analysis_results_csv()
    title = tr_ui("analysis_results_export_sheet_displacements")
    forces = tr_ui("analysis_results_export_sheet_forces")
    assert _sheets(export.tmp / "Mon_projet_resultats.xlsx") == {
        "Poutre_1": CASE_HEADER + [[title]] + _trim(DISPLACEMENTS) + [[], [forces]] + FORCES,
        "Poutre_2": CASE_HEADER + [[tr_ui("analysis_results_export_no_data")]],
    }
    assert export.logs[0][1] == "ok"


def test_several_elements_without_any_data_write_nothing(export):
    export.payloads = {}
    _select(export, 1, 2)
    export.host.export_analysis_results_csv()
    assert _files(export) == []
    assert export.messages == [tr_ui("analysis_results_export_no_data")]
    assert export.logs == [(tr_log("results_export_no_data", eid=1), "warn")]


@pytest.mark.parametrize("indexes, role", [((1,), "lines"), ((1, -1), "lines"), ((1, 2), "planars"), ((1, 2), None)])
def test_selection_that_is_not_several_linear_elements_exports_the_current_one(export, indexes, role):
    _select(export, *indexes, role=role)
    export.host.export_analysis_results_csv()
    assert _files(export) == ["Poutre_A_P_1.xlsx"]


# --- fichier existant et erreurs
@pytest.mark.parametrize("answer, rewritten", [(mw.QMessageBox.No, False), (mw.QMessageBox.Yes, True)])
def test_existing_file_is_rewritten_only_after_confirmation(export, answer, rewritten):
    path = export.tmp / "Poutre_A_P_1.xlsx"
    path.write_bytes(b"ancien")
    export.answer = answer
    export.host.export_analysis_results_csv()
    assert export.asked == 1
    assert (path.read_bytes() != b"ancien") == rewritten
    assert bool(export.calls) == rewritten


@pytest.mark.parametrize("error", [OSError, PermissionError, ValueError])
def test_failure_is_logged_as_a_write_error(export, monkeypatch, error):
    def fail(*args):
        raise error("x")

    monkeypatch.setattr(mw, "read_linear_element_all_families_export", fail)
    export.host.export_analysis_results_csv()
    assert export.logs[0][1] == "error"
    assert "Poutre_A_P_1.xlsx" in export.logs[0][0]


def test_selected_item_without_index_is_ignored(export):
    export.payloads = {1: FAMILIES, 2: FAMILIES}
    _select(export, 1, 2)
    export.host._current_multi_selection.append({"role": "lines"})
    export.host.export_analysis_results_csv()
    assert list(_sheets(export.tmp / "Mon_projet_resultats.xlsx")) == ["Poutre_1", "Poutre_2"]


# --- nom et identifiant des elements exportes
MODEL = {"line_eids": [21, None, 23, 24, 25],
         "line_properties": [{"base_type_label": " Poutre ", "type_label": "Type", "user_id": " U1 "},
                             {}, {"type_label": "Poteau", "user_id": 0}, "pas un dict"]}
KEYS = ("eid", "index", "name", "user_id")


def _model_host(model=MODEL, selected=None):
    host = _Host()
    host.current_model_data = model
    host._get_current_selected_support_info = lambda: selected
    return host


def _values(info):
    return None if info is None else tuple(info[k] for k in KEYS)


@pytest.mark.parametrize("index, expected", [
    (0, (21, 0, "Poutre", "U1")),
    (2, (23, 2, "Poteau", "23")),                          # sans libelle de base ; identifiant vide -> eid
    (3, (24, 3, tr_ui("prop_linear_element"), "24")),      # proprietes illisibles
    (4, (25, 4, tr_ui("prop_linear_element"), "25")),      # pas de proprietes pour cet index
    (1, None), (-1, None), (5, None),
])
def test_export_info_for_index(index, expected):
    assert _values(_model_host()._linear_export_info_for_index(index)) == expected


@pytest.mark.parametrize("model", [None, {}])
def test_export_info_without_model_data(model):
    assert _model_host(model)._linear_export_info_for_index(0) is None
    host = _model_host(model, {"role": "lines", "index": 0, "eid": 8})
    assert _values(host._get_selected_linear_element_export_info()) == (8, 0, tr_ui("prop_linear_element"), "8")


@pytest.mark.parametrize("role", ["lines", "line", "linear", " element_linear "])
def test_selected_export_info_for_every_linear_role(role):
    host = _model_host(selected={"role": role, "index": 0, "eid": "99"})
    assert _values(host._get_selected_linear_element_export_info()) == (99, 0, "Poutre", "U1")


@pytest.mark.parametrize("selected", [None, {}, {"role": "planars", "index": 0, "eid": 1}, {"index": 0, "eid": 1}])
def test_selected_export_info_needs_a_linear_selection(selected):
    assert _model_host(selected=selected)._get_selected_linear_element_export_info() is None


def test_selected_export_info_without_index():
    host = _model_host(selected={"role": "lines", "eid": 8})
    assert _values(host._get_selected_linear_element_export_info()) == (8, -1, tr_ui("prop_linear_element"), "8")
