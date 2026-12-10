# -*- coding: utf-8 -*-
"""Export IFC d'un element filaire : entite, forme retenue, materiau et metadonnees."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("ifcopenshell")

from ifcopenshell.util.element import get_material, get_psets

import ad_ifc_exporter as ifc

MATERIALS = {1: {"name": "S355"}, 2: {}}
SECTIONS = {10: {"name": "IPE 300"}, 11: {"name": "IPE 200"}, 12: {"name": "CHS 168.3X10"},
            13: {"name": "CS1 IPE300 IPE200", "type": "Combined"}}
HAUNCH = {"haunchPosition": "bottom", "haunchSectionType": "Precedent"}
NO_HAUNCH = {"haunchPosition": "No_Haunch"}


def _element(**extra):
    return {"geomPtStart": {"x": 0}, "geomPtEnd": {"x": 4}, "section": {"value": 10}, "material": {"value": 1},
            "userID": 5, "type": "Linear", "linearElementType": "S", **extra}


@pytest.fixture
def export(monkeypatch):
    """Exporte un element en remplacant les formes : (produit, metadonnees, appels aux formes)."""
    calls = []
    writers = []   # le modele IFC doit rester en vie tant qu'on lit ses entites (sinon segfault)

    def run(element, haunch_shape="forme", exported=True):
        def haunch(w, el, start, end, sec, *args):
            calls.append(("haunch", sec, args))
            return (None, None, False) if haunch_shape is None else ("$", "$", exported)

        def body(w, el, start, end, sec, beam_type, sec_name, sec_end, sec_end_name):
            calls.append(("body", sec, sec_end))
            return "$", "$"

        monkeypatch.setattr(ifc, "linear_haunch_body_shape", haunch)
        monkeypatch.setattr(ifc, "linear_body_shape", body)
        writer = ifc.IfcWriter()
        writers.append(writer)
        ifc.add_linear_product(writer, element, MATERIALS, SECTIONS)
        product = writer.contained[0]
        return product, get_psets(product)["Pset_AD_Metadata"], calls

    return run


@pytest.mark.parametrize("role, entity", [
    (None, "IfcBeam"), ("beam", "IfcBeam"), ("Column", "IfcColumn"), ("BracingBar", "IfcColumn"),
    ("strut", "IfcColumn"), ("Tie", "IfcMember"), ("cable", "IfcMember"),
])
def test_entity_follows_the_beam_type(export, role, entity):
    product, _, _ = export(_element(generalBeamType=role))
    assert product.is_a() == entity
    assert (product.Name, product.Description) == ("Linear_5", "Linear")


def test_element_without_user_id(export):
    element = _element()
    del element["userID"]
    assert export(element)[0].Name == "Linear_NA"


# --- forme retenue
@pytest.mark.parametrize("start, end", [(HAUNCH, None), (None, HAUNCH), (HAUNCH, NO_HAUNCH), (None, NO_HAUNCH)])
def test_haunch_shape_for_i_sections_with_a_haunch(export, start, end):
    _, psets, calls = export(_element(haunchStart=start, haunchEnd=end))
    assert [c[0] for c in calls] == ["haunch"]
    assert psets["AD_HaunchExported"] is True


@pytest.mark.parametrize("extra", [
    {"haunchStart": NO_HAUNCH, "haunchEnd": NO_HAUNCH},
    {"haunchStart": HAUNCH, "haunchEnd": NO_HAUNCH, "generalBeamType": "variableBeam"},
    {"haunchStart": HAUNCH, "section": {"value": 12}},
])
def test_plain_shape_otherwise(export, extra):
    _, psets, calls = export(_element(**extra))
    assert [c[0] for c in calls] == ["body"]
    assert psets["AD_HaunchExported"] is False


def test_plain_shape_when_the_haunch_shape_fails(export):
    _, psets, calls = export(_element(haunchStart=HAUNCH), haunch_shape=None)
    assert [c[0] for c in calls] == ["haunch", "body"]
    assert psets["AD_HaunchExported"] is False


# --- materiau et sections
@pytest.mark.parametrize("material, name", [(1, "S355"), (2, None), (99, None)])
def test_material_is_assigned_and_copied_into_the_sections(export, material, name):
    element = _element(material={"value": material}, sectionEnd={"value": 11}, haunchStart=NO_HAUNCH,
                       haunchEnd=NO_HAUNCH)
    product, psets, calls = export(element)
    assigned = get_material(product)
    assert (assigned.Name if assigned else None) == name
    _, sec, sec_end = calls[0]
    assert sec.get("materialName") == sec_end.get("materialName") == name
    assert "materialName" not in SECTIONS[10] and "materialName" not in SECTIONS[11]


def test_metadata(export):
    haunch_end = {"haunchPosition": "top", "haunchSectionType": "autre"}
    _, psets, _ = export(_element(generalBeamType="beam", haunchStart=HAUNCH, haunchEnd=haunch_end,
                                  sectionEnd={"value": 11}))
    psets.pop("id")
    assert psets == {
        "AD_Type": "Linear", "AD_UserID": 5, "AD_GeneralBeamType": "beam", "AD_LinearElementType": "S",
        "AD_Material": "S355", "AD_Section": "IPE 300", "AD_SectionType": None, "AD_SectionEnd": "IPE 200",
        "AD_SectionEndType": None, "AD_HasSectionEnd": True, "AD_IsTaperedExport": False,
        "AD_HaunchStartPosition": "bottom", "AD_HaunchEndPosition": "top", "AD_HaunchExported": True,
        "AD_HaunchStartDisplaySectionType": "identical", "AD_HaunchEndDisplaySectionType": "autre",
        "AD_RelaxationExported": False, "AD_CombinedSection": False, "AD_CombinedSectionCode": None,
        "AD_SectionExcentrationOption": "center_alignment", "AD_SectionOffsetYZ": "-0.0,-0.0",
        "AD_SectionOrientationAngleDeg": 0.0,
    }


@pytest.mark.parametrize("beam_type, section_end, tapered", [
    ("variableBeam", {"value": 11}, True), ("VariableBeam", None, False), ("beam", {"value": 11}, False)])
def test_tapered_flag(export, beam_type, section_end, tapered):
    _, psets, _ = export(_element(generalBeamType=beam_type, sectionEnd=section_end))
    assert psets["AD_IsTaperedExport"] is tapered


def test_combined_section_metadata_and_offset(export):
    plain = export(_element(section={"value": 13}))[1]
    _, shifted, _ = export(_element(section={"value": 13}, sectionExcentration={"option": "droite_bas"}))
    assert shifted["AD_CombinedSection"] is True
    assert shifted["AD_CombinedSectionCode"] == "CS1"
    assert shifted["AD_SectionExcentrationOption"] == "droite_bas"
    assert shifted["AD_SectionOffsetYZ"] != plain["AD_SectionOffsetYZ"]
