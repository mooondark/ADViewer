# -*- coding: utf-8 -*-
"""Export IFC d'une barre a jarrets : volume courant, jarrets de depart et d'arrivee."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("ifcopenshell")

import ad_ifc_exporter as ifc

IPE = {"name": "IPE 300"}                       # hauteur 0.30
SECTIONS = {4: {"name": "IPE 450"}}
writers = []   # le modele IFC doit rester en vie tant qu'on lit ses entites


def _haunch(position="bas", ratio=0.2, **extra):
    return {"haunchPosition": position, "lengthRatio": ratio, "heightType": "ratio", "heightRatio": 1.0, **extra}


def _shape(start=None, end=None, el=None, length=10, sec=IPE):
    writer = ifc.IfcWriter()
    writers.append(writer)
    return ifc.linear_haunch_body_shape(writer, el or {}, [0, 0, 0], [length, 0, 0], sec, "beam", sec.get("name"),
                                        start, end, SECTIONS)


def _volumes(*args, **kwargs):
    shape, _, ok = _shape(*args, **kwargs)
    assert ok is True
    return {r.RepresentationIdentifier: r for r in shape.Representations}["Body"].Items


def _face(brep, number):
    return [tuple(p.Coordinates) for p in brep.Outer.CfsFaces[number].Bounds[0].Bound.Polygon]


def _station(brep, number):
    values = {round(z, 9) for *_, z in _face(brep, number)}
    assert len(values) == 1
    return values.pop()


def _heights(brep, number):
    ys = [y for _, y, _ in _face(brep, number)]
    return round(min(ys), 9), round(max(ys), 9)


def test_zero_length_member_is_only_an_axis():
    shape, placement, ok = _shape(_haunch(), length=0)
    assert (placement, ok) == (None, False)
    assert [r.RepresentationIdentifier for r in shape.Representations] == ["Axis"]


@pytest.mark.parametrize("sec", [{"name": "CHS 168.3X10"}, {"name": "R20x30"}, {}])
def test_only_i_and_h_catalog_sections_have_haunches(sec):
    assert _shape(_haunch(), sec=sec) == (None, None, False)


@pytest.mark.parametrize("start, end", [
    (None, None), ({}, {}), (_haunch("no_haunch"), _haunch("No_Haunch")), (_haunch(ratio=0.0), None),
])
def test_without_an_active_haunch_there_is_nothing_to_build(start, end):
    assert _shape(start, end) == (None, None, False)


def test_start_haunch_runs_from_the_end_of_the_member():
    base, haunch = _volumes(_haunch("bas"))
    assert (_station(base, 0), _station(base, 1)) == (0.0, 10.0)
    assert _heights(base, 0) == (-0.15, 0.15)
    assert (_station(haunch, 0), _station(haunch, 1)) == (0.0, 2.0)
    assert _heights(haunch, 0) == (-0.45, -0.15)      # pleine hauteur sous la semelle
    assert _heights(haunch, 1) == (-0.15, -0.15)      # raccord a plat sur la barre


def test_end_haunch_runs_to_the_other_end():
    _, haunch = _volumes(None, _haunch("haut"))
    assert (_station(haunch, 0), _station(haunch, 1)) == (8.0, 10.0)
    assert _heights(haunch, 0) == (0.15, 0.15)
    assert _heights(haunch, 1) == (0.15, 0.45)


@pytest.mark.parametrize("position, volumes", [("haut", 2), ("bas", 2), ("haut_et_bas", 3), ("autre", 1)])
def test_one_volume_per_haunched_side(position, volumes):
    assert len(_volumes(_haunch(position))) == volumes


def test_both_ends():
    base, first, second = _volumes(_haunch("bas"), _haunch("haut", 0.3))
    assert (_station(first, 1), _station(second, 0)) == (2.0, 7.0)


def test_overlapping_haunches_are_shortened_in_proportion():
    _, first, second = _volumes(_haunch(ratio=0.9), _haunch(ratio=0.6))
    assert (_station(first, 1), _station(second, 0)) == (6.0, 6.0)


def test_haunch_longer_than_the_member_is_cut():
    _, haunch = _volumes(None, _haunch(ratio=3.0))
    assert (_station(haunch, 0), _station(haunch, 1)) == (0.0, 10.0)


@pytest.mark.parametrize("extra, depth", [({}, 0.30), ({"haunchSectionType": "imposee", "haunchSection": 4}, 0.45)])
def test_haunch_section_can_be_imposed(extra, depth):
    _, haunch = _volumes(_haunch("bas", **extra))
    low, high = _heights(haunch, 0)
    assert round(high - low, 9) == depth


def test_orientation_and_excentration_apply_to_every_volume():
    plain = _volumes(_haunch(), _haunch("haut"))
    turned = _volumes(_haunch(), _haunch("haut"), el={"sectionOrientationAngle": math.pi / 2})
    moved = _volumes(_haunch(), _haunch("haut"), el={"sectionExcentration": {"option": "centre_haut"}})
    xy = lambda brep, face: sorted((round(x, 9), round(y, 9)) for x, y, _ in _face(brep, face))
    for p, t, m in zip(plain, turned, moved):
        for face in (0, 1):
            assert xy(t, face) == sorted((round(-y, 9), round(x, 9)) for x, y in xy(p, face))
            shift = {(round(a[0] - b[0], 9), round(a[1] - b[1], 9)) for a, b in zip(xy(m, face), xy(p, face))}
            assert len(shift) == 1 and shift != {(0.0, 0.0)}


def test_axis_and_placement():
    shape, placement, _ = _shape(_haunch())
    axis = shape.Representations[0].Items[0]
    assert [p.Coordinates for p in axis.Points] == [(0.0, 0.0, 0.0), (0.0, 0.0, 10.0)]
    assert placement.RelativePlacement.Axis.DirectionRatios == (1.0, 0.0, 0.0)


def test_vertical_excentration_moves_the_profiles_vertically_only():
    el = {"sectionExcentration": {"option": "centre_haut"}}
    for plain, moved in zip(_volumes(_haunch()), _volumes(_haunch(), el=el)):
        for face in (0, 1):
            for a, b in zip(_face(moved, face), _face(plain, face)):
                assert a[0] == b[0] and a[1] != b[1]


def test_a_length_of_one_nanometre_is_not_zero():
    # ni volume ni axe seul : le jarret n'a pas de longueur exploitable
    assert _shape(_haunch(), length=1e-9) == (None, None, False)
