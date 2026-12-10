# -*- coding: utf-8 -*-
"""Identifiant de l'element selectionne (role, index) -> eid (hote sans fenetre)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

from test_export_analysis_results import _Host


def _info(selection, model):
    host = _Host()
    host.current_analysis_selection = selection
    host.current_model_data = model
    return host._get_current_selected_support_info()


LINEAR = ("lines", "line", "linear", "element_linear")
LISTS = {
    **{role: "line_eids" for role in LINEAR},
    **{role: "planar_eids" for role in ("planars", "planar", "element_planar")},
    "support_punctual": "punctual_support_eids",
    "support_linear": "linear_support_eids",
    "support_planar": "planar_support_eids",
}


@pytest.mark.parametrize("role", sorted(LISTS))
def test_eid_comes_from_the_list_of_the_role(role):
    model = {LISTS[role]: [10, 11, None]}
    assert _info({"role": role, "index": 1}, model) == {"index": 1, "eid": 11, "role": role}
    assert _info({"role": role, "index": 0}, model)["eid"] == 10
    for index in (-1, 2, 3):
        assert _info({"role": role, "index": index}, model) is None
    assert _info({"role": role}, model) is None


@pytest.mark.parametrize("selection", [None, {}, {"role": "load_areas", "index": 0}, {"role": "inconnu", "index": "x"}])
def test_other_selections_have_no_eid(selection):
    assert _info(selection, {"line_eids": [1]}) is None


@pytest.mark.parametrize("role", ["lines", "support_linear"])
@pytest.mark.parametrize("model", [None, {}])
def test_without_model_data(role, model):
    assert _info({"role": role, "index": 0}, model) is None


# --- barres sans liste line_eids : eid lu dans les proprietes
@pytest.mark.parametrize("props, eid", [
    ({"eid": 5, "id": 6}, 5),
    ({"id": "7"}, 7),
    ({"element_id": 8}, 8),
    ({"eid": "x", "id": 9}, 9),                      # valeur illisible : cle suivante
    ({"eid": None, "rows": ["eid", " 12 "]}, 12),
    ({"rows": ["Nom", "P1", " Element ID ", "13"]}, 13),
    ({"rows": ["ID", 14]}, 14),
    ({"rows": ["id", "x", "eid", 15]}, None),         # le premier libelle trouve fait foi
    ({"rows": ["Nom", "id", 16]}, None),             # libelles aux positions paires seulement
    ({"rows": ["id"]}, None),
    ({"rows": None}, None),
    ({}, None),
    ("pas un dict", None),
])
def test_eid_read_from_line_properties(props, eid):
    info = _info({"role": "lines", "index": 1}, {"line_properties": [{"eid": 1}, props]})
    assert info == (None if eid is None else {"index": 1, "eid": eid, "role": "lines"})


def test_line_eids_win_over_properties():
    model = {"line_eids": [21], "line_properties": [{"eid": 99}]}
    assert _info({"role": "lines", "index": 0}, model)["eid"] == 21
