# -*- coding: utf-8 -*-
"""Lecture du maillage FEM : noeuds et faces par element, a partir de reponses d'API simulees."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ad_model_data as model

NODES = [{"x": 1, "y": "2.5", "z": 3}, {"x": 4}]
PARSED = [(1.0, 2.5, 3.0), (4.0, 0.0, 0.0)]


def _element(eid=7, data=(0, 1, 2, 3, 4, 5), rows=3, cols=2, **extra):
    return {"id": {"value": eid}, "connectivity": {"_data": list(data), "rows": rows, "cols": cols}, **extra}


@pytest.fixture
def api(monkeypatch):
    asked = []

    def run(nodes=NODES, connectivity=(), element_eids=None):
        def answer(value):
            def reply(*args):
                asked.append(args)
                if isinstance(value, Exception):
                    raise value
                return value
            return reply

        monkeypatch.setattr(model, "get_mesh_nodes", answer(nodes))
        monkeypatch.setattr(model, "get_mesh_connectivity", answer(connectivity))
        return model.read_fem_mesh("hote", element_eids)

    run.asked = asked
    return run


# --- noeuds
def test_nodes_and_faces(api):
    assert api(connectivity=[_element()], element_eids=[7]) == (PARSED, {7: [[0, 1, 2], [3, 4, 5]]})
    assert api.asked == [("hote",), ("hote", [7])]


@pytest.mark.parametrize("nodes", [ValueError("x"), None, []])
def test_without_nodes_there_is_no_mesh(api, nodes):
    assert api(nodes=nodes, connectivity=[_element()]) == ([], {})
    assert len(api.asked) == 1


def test_unreadable_nodes(api):
    nodes = ["pas un dict", {"x": "a"}, {"y": None}, {"z": 2}]
    assert api(nodes=nodes)[0] == [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 2.0)]


@pytest.mark.parametrize("connectivity", [ValueError("x"), None, []])
def test_nodes_are_kept_without_connectivity(api, connectivity):
    assert api(connectivity=connectivity) == (PARSED, {})


# --- connectivite
@pytest.mark.parametrize("element", [
    "pas un dict", {}, _element(eid=0), {**_element(), "id": None}, {**_element(), "id": 7},
    {**_element(), "connectivity": None}, {**_element(), "connectivity": [1]},
    _element(data=()), _element(rows=2), _element(rows=None), _element(data=(0, 1)),
])
def test_unusable_element_is_ignored(api, element):
    assert api(connectivity=[element, _element(eid=9)])[1] == {9: [[0, 1, 2], [3, 4, 5]]}


@pytest.mark.parametrize("element, faces", [
    (_element(cols=0), [[0, 1, 2], [3, 4, 5]]),                  # nombre de faces deduit
    (_element(cols=None), [[0, 1, 2], [3, 4, 5]]),
    (_element(cols=-1), [[0, 1, 2], [3, 4, 5]]),
    (_element(cols=1), [[0, 1, 2]]),
    (_element(cols=3), [[0, 1, 2], [3, 4, 5]]),                  # donnees plus courtes qu'annonce
    (_element(data=("0", 1.0, 2, 3, 4)), [[0, 1, 2]]),           # derniere face incomplete
    (_element(data=range(8), rows=4), [[0, 1, 2, 3], [4, 5, 6, 7]]),
    (_element(data=range(7), rows=4, cols=0), [[0, 1, 2, 3]]),
    (_element(data=range(7), rows=4, cols=2), [[0, 1, 2, 3], [4, 5, 6]]),
])
def test_faces(api, element, faces):
    assert api(connectivity=[element])[1] == {7: faces}


def test_element_with_a_text_identifier(api):
    assert list(api(connectivity=[_element(eid="12")])[1]) == [12]


@pytest.mark.parametrize("element", [_element(eid="x"), _element(cols="x"), _element(data=("a", 1, 2))])
def test_corrupt_numbers_are_not_hidden(api, element):
    with pytest.raises(ValueError):
        api(connectivity=[element])
