# -*- coding: utf-8 -*-
"""Fiche de proprietes des elements : contenu du panneau Qt (caracterisation)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QTableWidget, QWidget

import element_properties as ep
import main_window as mw
import viewer_config
from viewer_config import tr_ui

_PANEL_PREFIXES = (
    "_render_", "_add_properties_", "_create_properties_table", "_set_table_", "_read_only_checkbox",
    "_finalize_properties_table", "_clear_layout_widgets", "_set_properties_message", "_format_stiffness",
)


@pytest.fixture(autouse=True)
def _french():
    previous = viewer_config.get_language()
    viewer_config.set_language("fr")
    yield
    viewer_config.set_language(previous)


@pytest.fixture
def host():
    app = QApplication.instance() or QApplication([])
    members = {k: v for k, v in mw.MainWindow.__dict__.items() if k.startswith(_PANEL_PREFIXES)}
    h = type("PanelHost", (), members)()
    h.properties_container = QWidget()
    yield h
    h.properties_container.deleteLater()
    app.processEvents()


def panel_content(host) -> list:
    layout = host.properties_container.layout()
    content = []
    for i in range(layout.count()):
        widget = layout.itemAt(i).widget()
        if isinstance(widget, QLabel):
            content.append(widget.text())
        elif isinstance(widget, QTableWidget):
            rows = []
            for r in range(widget.rowCount()):
                cell = widget.cellWidget(r, 2)
                value = cell.findChild(QCheckBox).isChecked() if cell else widget.item(r, 2).text()
                rows.append((widget.item(r, 0).text(), value))
            content.append(rows)
        elif widget is not None:
            content.append(("spacer", widget.maximumHeight()))
    return content


def _flags(*checked):
    return [(key, key in checked) for key in ("TX", "TY", "TZ", "RX", "RY", "RZ")]


def test_panel_linear(host):
    host._render_linear_element_properties({
        "type_label": "Poutre 3", "rows": [("A", "1"), ("B", 2)],
        "start_relaxation": {"RY": True}, "end_relaxation": {"TX": True},
    })
    assert panel_content(host) == [
        "Poutre 3", ("spacer", 2), [("A", "1"), ("B", "2")],
        ("spacer", 2), tr_ui("prop_relaxation_end_1"), _flags("RY"),
        ("spacer", 4), tr_ui("prop_relaxation_end_2"), _flags("TX"),
    ]


def test_panel_linear_without_data(host):
    host._render_linear_element_properties({})
    assert panel_content(host) == [
        tr_ui("prop_linear_element"), ("spacer", 2),
        ("spacer", 2), tr_ui("prop_relaxation_end_1"), _flags(),
        ("spacer", 4), tr_ui("prop_relaxation_end_2"), _flags(),
    ]


def test_panel_planar(host):
    host._render_planar_element_properties({
        "type_label": "Voile 4",
        "prop_rows": [("Materiau", "text", "C25/30"), ("Excentrement FEM", "bool", True)],
        "mesh_rows": [("Un libelle de maillage nettement plus long", "bool", False), ("Type", "text", 3)],
    })
    assert panel_content(host) == [
        "Voile 4", ("spacer", 8), [("Materiau", "C25/30"), ("Excentrement FEM", True)],
        ("spacer", 6), tr_ui("prop_mesh_section"),
        [("Un libelle de maillage nettement plus long", False), ("Type", "3")],
    ]
    tables = [w for w in (host.properties_container.layout().itemAt(i).widget() for i in range(6))
              if isinstance(w, QTableWidget)]
    assert tables[0].columnWidth(0) == tables[1].columnWidth(0) > 110
    assert all(t.width() == sum(t.columnWidth(c) for c in range(3)) for t in tables)


def test_panel_planar_legacy_rows(host):
    host._render_planar_element_properties({"rows": [("Materiau", "S235")]})
    assert panel_content(host) == [tr_ui("prop_planar_element"), ("spacer", 8), [("Materiau", "S235")]]


def test_panel_planar_empty(host):
    host._render_planar_element_properties({})
    assert panel_content(host) == [tr_ui("prop_no_planar")]


def test_panel_load_area(host):
    host._render_load_area_properties({
        "user_id": 7, "climatic_tr_key": "prop_load_area_climatic_building", "climatic_raw": "x",
        "transfer_raw": "brut", "rigid_diafragm": True, "wind": 1,
    })
    assert panel_content(host) == [
        f"{tr_ui('prop_load_area')} n°7", ("spacer", 8),
        [(tr_ui("prop_load_area_type"), tr_ui("prop_load_area_climatic_building")),
         (tr_ui("prop_load_area_transfer_method"), "brut"),
         (tr_ui("prop_load_area_span_direction"), "")],
        ("spacer", 6),
        [(tr_ui("prop_load_area_rigid_diafragm"), True),
         (tr_ui("prop_load_area_self_weight"), False),
         (tr_ui("prop_load_area_snow"), False),
         (tr_ui("prop_load_area_wind"), True)],
    ]


def test_panel_support_rigid(host):
    host._render_punctual_support_properties(
        {"type_label": "Appui 1", "kind": "rigid", "restraints": {"TZ": True}})
    assert panel_content(host) == ["Appui 1", ("spacer", 8), tr_ui("prop_blocking"), _flags("TZ")]


def test_panel_support_elastic(host):
    host._render_punctual_support_properties(
        {"kind": "elastic", "section_title": "Raideurs", "stiffness": {"KTX": 1000, "KRX": 180.0}})
    assert panel_content(host) == [
        tr_ui("prop_punctual_support"), ("spacer", 8), "Raideurs",
        [("KTX", "1000 N/m"), ("KTY", "0 N/m"), ("KTZ", "0 N/m"),
         ("KRX", "3.14159 N*m/°"), ("KRY", "0 N*m/°"), ("KRZ", "0 N*m/°")],
    ]


def test_panel_support_tc(host):
    host._render_punctual_support_properties(
        {"type_label": "Butee 2", "kind": "tc", "tc_behavior": " Compression "})
    content = panel_content(host)
    assert content[:3] == ["Butee 2", ("spacer", 8), tr_ui("prop_stiffness")]
    assert content[3][:2] == [(tr_ui("prop_operation"), "Compression"), ("KTX", "0 N/m")]
    assert len(content) == 4 and len(content[3]) == 7


def test_panel_support_unknown_kind(host):
    host._render_punctual_support_properties({"type_label": "Appui 9", "kind": "?", "message": "m"})
    assert panel_content(host) == ["Appui 9", ("spacer", 8), "m"]
    host._render_punctual_support_properties({})
    assert panel_content(host) == [tr_ui("prop_punctual_support"), ("spacer", 8), tr_ui("prop_not_supported")]


def test_linear_sheet_has_rows_then_both_relaxation_blocks():
    sheet = ep.property_sheet("lines", {"type_label": "Poutre 3", "rows": [("A", "1")], "start_relaxation": {"RY": True}})
    assert sheet["title"] == "Poutre 3" and sheet["message"] is None
    assert [s["title"] for s in sheet["sections"]] == [None, tr_ui("prop_relaxation_end_1"), tr_ui("prop_relaxation_end_2")]
    assert sheet["sections"][1]["rows"][4] == ("RY", "bool", True)


def test_empty_planar_and_unknown_support_give_a_message():
    assert ep.property_sheet("planars", {})["message"] == tr_ui("prop_no_planar")
    sheet = ep.property_sheet("support_linear", {"kind": "?", "message": "m"})
    assert sheet["sections"] == [] and sheet["message"] == "m"


def test_rotational_stiffness_is_converted_per_degree():
    assert ep.format_stiffness(180.0, "N*m/°") == f"{math.pi:.6g} N*m/°"


def test_load_area_title_and_translated_rows():
    sheet = ep.property_sheet("load_areas", {"user_id": 7, "climatic_raw": "x", "snow": True})
    assert sheet["title"].endswith("n°7")
    assert sheet["sections"][0]["rows"][0] == (tr_ui("prop_load_area_type"), "text", "x")
    assert sheet["sections"][1]["rows"][2] == (tr_ui("prop_load_area_snow"), "bool", True)
