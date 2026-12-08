# -*- coding: utf-8 -*-
"""Page d'essai de la visionneuse : python make_fixture.py <sortie.html> [mode d'affichage]"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtWidgets import QApplication

import ad_model_data
import html_export
from viewer_widget import VTKViewerWidget

HOSTILE = "</script><img src=x onerror=window.hacked=1>"
UI = {
    "html_page_types": "Types", "html_page_systems": "Systèmes", "html_page_properties": "Propriétés",
    "html_page_fit": "Ajuster", "html_page_front": "Face", "html_page_top": "Dessus", "html_page_right": "Droite",
    "html_page_iso": "Iso", "html_page_no_selection": "Cliquez un élément.",
    "html_page_distance": "Distance", "html_page_angle": "Angle", "html_page_delta_x": "ΔX",
    "html_page_delta_y": "ΔY", "html_page_delta_z": "ΔZ", "html_page_side_1": "Côté 1",
    "html_page_side_2": "Côté 2", "html_page_measure_hint": "Cliquez un nœud.",
    "html_page_error": "Impossible d'afficher le modèle dans ce navigateur.",
    "html_type_lines": "Filaires", "html_type_planars": "Surfaciques", "html_type_load_areas": "Parois",
    "html_type_support_punctual": "Appuis ponctuels", "html_type_support_linear": "Appuis linéaires",
    "html_type_support_planar": "Appuis surfaciques", "html_type_punctual_load": "Charges ponctuelles",
    "html_type_linear_load": "Charges lineaires", "html_type_planar_load": "Charges surfaciques",
    "html_type_grid": "Grille",
    "html_page_view_profiles": "Profilés", "html_page_view_wire": "Filaire",
}
UNCHECKED = {6}
# Image d'un pixel : les vraies icones viennent du viewer (main_window._html_view_icons).
PIXEL = ("data:image/png;base64,"
         "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
ICONS = {name: PIXEL for name in ("fit", "front", "top", "right", "iso", "distance", "angle", "mode_profiles", "mode_wire")}
COLORS = {"panel": "#202124", "fg": "#e8eaed", "dim": "#9aa0a6", "accent": "#8ab4f8", "border": "#3c4043"}
SECTIONS = {1: {"name": "IPE 300", "type": "I_SYMETRIC"}, 2: {"name": "CHS 114.3x5", "type": "CIRCULAR_TUBE"},
            3: {"name": "RECT 30 20"}}


def model():
    lines, sections, props = [], [], []
    for i, eid in enumerate(SECTIONS):
        p1, p2 = {"x": 0.0, "y": 3.0 * i, "z": 3.0}, {"x": 4.0, "y": 3.0 * i, "z": 3.0}
        element = {"generalBeamType": "Beam", "section": {"value": eid}, "sectionOrientationAngle": 0.0,
                   "geomPtStart": p1, "geomPtEnd": p2}
        sections.append(ad_model_data._build_line_section_render(element, p1, p2, SECTIONS))
        lines.append([(p1["x"], p1["y"], p1["z"]), (p2["x"], p2["y"], p2["z"])])
        name = SECTIONS[eid]["name"]
        props.append({"section": name, "type_label": f"Poutre {i}", "rows": [("Section", name)]})
    # ouverture hors du centre de la paroi
    wall = {"outer": [(8, 0, 0), (12, 0, 0), (12, 0, 3), (8, 0, 3)],
            "openings": [[(8.5, 0, 0.5), (9.5, 0, 0.5), (9.5, 0, 2), (8.5, 0, 2)]]}
    nodes = {
        1: {"name": "Structure", "children": [2, 3]},
        2: {"name": "Niveau 1", "children": []},
        3: {"name": HOSTILE, "children": []},
        4: {"name": "Appuis", "children": [5, 6]},
        5: {"name": "Vide", "children": []},        # sans element : retire de la page, coche
        6: {"name": "Secondaire", "children": []},  # decoche dans le viewer (UNCHECKED)
    }
    data = ad_model_data.build_model_data({
        "lines": lines, "line_sections": sections, "line_properties": props,
        "planars": [wall],
        "planar_properties": [{"type_label": "Voile", "prop_rows": [("Épaisseur", "text", "20 cm"), ("Porteur", "bool", True)]}],
        "punctual_supports": [(6.0, 8.0, 0.0)],
        "punctual_support_properties": [{"type_label": "Appui", "kind": "rigid", "restraints": {"TX": True, "TZ": True}}],
        "systems_tree": {"roots": [1, 4], "nodes": nodes},
        "system_direct_items": {
            2: [{"role": "lines", "index": 0}, {"role": "lines", "index": 1}],
            3: [{"role": "lines", "index": 1}, {"role": "planars", "index": 0}],
            4: [{"role": "support_punctual", "index": 0}],
            6: [{"role": "lines", "index": 1}],
        },
    })
    data["punctual_loads"] = [{"pos": (2.0, 1.0, 4.0), "fx": 0.0, "fy": 0.0, "fz": -5.0, "load_case_eid": 11,
                               "user_id": 1, "load_case_label": "G"}]
    data["load_tree"] = [{"name": "Permanentes", "eid": 5, "cases": [{"eid": 11, "user_id": 1, "name": "G"}]}]
    return data


def main(out, mode="profiles_hidden"):
    app = QApplication.instance() or QApplication([])
    viewer = VTKViewerWidget()
    viewer.set_color_by_section(True)
    data = model()
    viewer.load_model(data)
    viewer.load_punctual_loads(data["punctual_loads"])
    viewer.set_show_punctual_loads(True)
    viewer.set_display_mode(mode)
    # grille bien plus grande que le modele : sa profondeur depasse celle des elements (controle de la plage de decoupe)
    viewer._grid_base = {**viewer._grid_base, "x": (-60.0, 70.0), "y": (-60.0, 70.0)}
    viewer._rebuild_grid()
    scene = html_export.collect_scene(viewer, loads=True, grid=True, wire=True)
    payload = html_export.build_payload(
        viewer, scene, data, fit=False, title="Modèle d'essai", ui=UI, colors=COLORS,
        system_label=lambda node: node["name"], unchecked_systems=UNCHECKED, icons=ICONS, loads_root_label="Chargement", hide_loads=(mode == "wireframe"),
    )
    with open(os.path.join(HERE, "viewer.bundle.js"), encoding="utf-8") as f:
        bundle = f.read()
    html_export.write_atomic(out, html_export.render_html(payload, bundle))
    viewer.close()


if __name__ == "__main__":
    main(*sys.argv[1:3])
