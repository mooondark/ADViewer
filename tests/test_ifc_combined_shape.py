# -*- coding: utf-8 -*-
"""Export IFC d'une section combinee : deux volumes, axe, orientation et variation de section."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("ifcopenshell")

import ad_ifc_exporter as ifc

CS1 = {"name": "CS1 IPE300 IPE200", "type": "Combined"}
CS1_BIG = {"name": "CS1 IPE400 IPE240", "type": "Combined"}
CS2 = {"name": "CS2 IPE400 IPE240", "type": "Combined"}
writers = []   # le modele IFC doit rester en vie tant qu'on lit ses entites


def _shape(el=None, end=(4, 0, 0), sec=CS1, beam_type="", sec_end=None):
    writer = ifc.IfcWriter()
    writers.append(writer)
    return ifc.combined_body_shape(writer, el or {}, [0, 0, 0], list(end), sec, beam_type, sec.get("name"), sec_end)


def _representations(shape):
    return {r.RepresentationIdentifier: r for r in shape.Representations}


def _section(brep, face):
    """Points de la section de depart (face 0) ou d'arrivee (face 1) d'un volume."""
    return [tuple(p.Coordinates) for p in brep.Outer.CfsFaces[face].Bounds[0].Bound.Polygon]


def _volumes(**kwargs):
    return _representations(_shape(**kwargs)[0])["Body"].Items


def _xy(points):
    return sorted((round(x, 9), round(y, 9)) for x, y, _ in points)


@pytest.mark.parametrize("sec", [None, {}, {"name": "IPE 300"}, {"name": "CS1 INCONNU AUTRE", "type": "Combined"}])
def test_other_sections_are_not_handled(sec):
    writer = ifc.IfcWriter()
    assert ifc.combined_body_shape(writer, {}, [0, 0, 0], [4, 0, 0], sec, "", None) == (None, None, False)


def test_zero_length_member_is_only_an_axis():
    shape, placement, ok = _shape(end=(0, 0, 0))
    assert (placement, ok) == (None, False)
    assert list(_representations(shape)) == ["Axis"]


def test_two_prismatic_volumes_along_the_member():
    shape, placement, ok = _shape(end=(3, 0, 4))
    assert ok is True
    assert placement.RelativePlacement.Location.Coordinates == (0.0, 0.0, 0.0)
    assert placement.RelativePlacement.Axis.DirectionRatios == (0.6, 0.0, 0.8)
    assert placement.RelativePlacement.RefDirection.DirectionRatios == (0.0, 1.0, 0.0)
    axis = _representations(shape)["Axis"].Items[0]
    assert [p.Coordinates for p in axis.Points] == [(0.0, 0.0, 0.0), (0.0, 0.0, 5.0)]
    body = _representations(shape)["Body"]
    assert body.RepresentationType == "Brep" and len(body.Items) == 2
    for brep in body.Items:
        start, end = _section(brep, 0), _section(brep, 1)
        assert {z for *_, z in start} == {0.0} and {z for *_, z in end} == {5.0}
        assert _xy(start) == _xy(end)


@pytest.mark.parametrize("end", [(0, 0, 3), (0, 0, -3)])
def test_vertical_member_uses_the_x_axis_as_reference(end):
    placement = _shape(end=end)[1].RelativePlacement
    sign = 1.0 if end[2] > 0 else -1.0
    assert placement.Axis.DirectionRatios == (0.0, 0.0, sign)
    assert placement.RefDirection.DirectionRatios == (0.0, -sign, 0.0)


def test_section_angle_rotates_the_profiles():
    plain, rotated = _volumes()[0], _volumes(el={"sectionOrientationAngle": math.pi / 2})[0]
    assert _xy(_section(rotated, 0)) == sorted((round(-y, 9), round(x, 9)) for x, y in _xy(_section(plain, 0)))


def test_excentration_moves_the_profiles():
    plain, moved = _volumes()[0], _volumes(el={"sectionExcentration": {"option": "droite_bas"}})[0]
    assert _xy(_section(moved, 0)) != _xy(_section(plain, 0))


def test_variable_member_goes_from_one_section_to_the_other():
    tapered = _volumes(beam_type="VariableBeam", sec_end=CS1_BIG)
    big = _volumes(sec=CS1_BIG)
    for brep, small, large in zip(tapered, _volumes(), big):
        assert _xy(_section(brep, 0)) == _xy(_section(small, 0))
        assert _xy(_section(brep, 1)) == _xy(_section(large, 0))


@pytest.mark.parametrize("beam_type, sec_end", [
    ("beam", CS1_BIG), ("variableBeam", None), ("variableBeam", CS2), ("variableBeam", {"name": "IPE 300"})])
def test_section_stays_constant_otherwise(beam_type, sec_end):
    for brep in _volumes(beam_type=beam_type, sec_end=sec_end):
        assert _xy(_section(brep, 0)) == _xy(_section(brep, 1))


def test_thresholds_are_exact():
    # pile sur le seuil de verticalite : la barre n'est pas encore consideree comme verticale
    assert ifc._section_x_axis([math.sqrt(1 - 0.999 ** 2), 0.0, 0.999])[1] == pytest.approx(1.0)
    # une longueur de 1e-9 n'est pas nulle
    assert _shape(end=(1e-9, 0, 0))[2] is True
