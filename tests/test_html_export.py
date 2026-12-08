# -*- coding: utf-8 -*-
"""Export HTML : scene affichee, donnees, page et ecriture."""

import base64
import gzip
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest
import vtk
from vtk.util.numpy_support import vtk_to_numpy

import clip_box
import grid
import html_export
from test_wire3d_mode import _scene_widget
from load_lines import LoadLines
from viewer_widget import VTKViewerWidget

ACTORS = (
    "_lines_actor", "_profiles_actor", "_planar_actor", "_planar_faces_actor", "_planar_edges_actor",
    "_openings_actor", "_load_areas_actor", "_load_areas_faces_actor", "_support_punctual_actor",
    "_support_linear_actor", "_support_planar_actor", "_support_planar_faces_actor",
)

BARS = [((0, 0, 0), (1, 0, 0)), ((0, 5, 0), (1, 5, 0)), ((20, 0, 0), (21, 0, 0))]


def _square(x0, x1):
    return [(x0, 0, 0), (x1, 0, 0), (x1, 0, 4), (x0, 0, 4)]


def _hole(x0):
    return [(x0 + 1, 0, 1), (x0 + 2, 0, 1), (x0 + 2, 0, 2), (x0 + 1, 0, 2)]


WALLS = [
    {"outer": _square(0, 4), "openings": [_hole(0)]},
    {"outer": _square(4, 8), "openings": [_hole(4)]},
]


def _viewer(mode="wire_hidden"):
    w = VTKViewerWidget.__new__(VTKViewerWidget)
    for name in ACTORS:
        setattr(w, name, None)
    w._display_mode = mode
    w._profiles_base_colors = None
    w._color_by_section = False
    w._filtered_line_indexes = lambda: [0, 1]
    w.renderer = vtk.vtkRenderer()
    w.selection_color = (1.0, 0.0, 0.0)
    w._model_data = {"lines": BARS, "planars": WALLS, "load_areas": [], "punctual_supports": [],
                     "linear_supports": [], "planar_supports": []}
    w._clip = _Clip()
    w._punctual_load_actors, w._linear_load_actors, w._planar_load_actors = [], [], []
    return w


def _actor(w, polydata):
    return w._make_polydata_actor(polydata, (0.1, 0.2, 0.3))


def _wall_viewer():
    w = _viewer()
    faces = w._build_faces_polydata(WALLS)
    w._planar_faces_actor = _actor(w, faces)
    w._planar_edges_actor = _actor(w, w._build_planar_edges_polydata(faces))
    w._openings_actor = _actor(w, w._build_loops_wire_polydata(WALLS, openings=True))
    return w


def _rgb(n):
    colors = vtk.vtkUnsignedCharArray()
    colors.SetName("section_colors")
    colors.SetNumberOfComponents(3)
    for i in range(n):
        colors.InsertNextTuple3(i, 100, 200)
    return colors


def _colored_profiles_viewer(mode="profiles_full"):
    w = _viewer(mode)
    faces = w._build_faces_polydata(WALLS)
    faces.GetCellData().SetScalars(_rgb(faces.GetNumberOfCells()))
    w._profiles_base_colors = _rgb(faces.GetNumberOfCells())
    w._profiles_actor = _actor(w, faces)
    return w


def _clip(actor, box):
    for plane in clip_box.make_planes(box):
        actor.GetMapper().AddClippingPlane(plane)


def _entry(scene, name):
    return next(e for e in scene if e["name"] == name)


def _cell_count(entry):
    count = 0
    for key in ("verts", "lines", "polys"):
        flat, i = entry[key], 0
        while i < len(flat):
            i += int(flat[i]) + 1
            count += 1
    return count


def _cell_points(entry, key):
    flat, i, cells = entry[key], 0, []
    while i < len(flat):
        n = int(flat[i])
        cells.append(entry["points"][flat[i + 1:i + 1 + n]])
        i += n + 1
    return cells


def _load_actor(w, indexes, x=0.0):
    lines = LoadLines(w.ELEMENT_INDEX_ARRAY)
    for i, index in enumerate(indexes):
        lines.add_arrow((x + 3 * i, 1, 0), (0, 0, 1), 1.0, 0.2, index)
    return _actor(w, lines.to_polydata())


def _grid_viewer():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    base = {"x": (0.0, 4.0), "y": (0.0, 4.0), "z": 0.0}
    w._grid_actors = [_actor(w, grid.build_polydata(base, 1.0, 1.0, major)) for major in (False, True)]
    return w


def test_grid_is_collected_only_when_asked_and_visible():
    w = _grid_viewer()
    assert not any(e["role"] == "grid" for e in html_export.collect_scene(w))
    entries = [e for e in html_export.collect_scene(w, grid=True) if e["role"] == "grid"]
    assert len(entries) == 2
    assert all(not e["pickable"] and not e["element_index"].any() for e in entries)
    for actor in w._grid_actors:
        actor.SetVisibility(False)
    assert not any(e["role"] == "grid" for e in html_export.collect_scene(w, grid=True))


def test_grid_is_kept_when_exporting_a_selection():
    w = _grid_viewer()
    whole = [e for e in html_export.collect_scene(w, grid=True) if e["role"] == "grid"]
    scene = html_export.collect_scene(w, {("lines", 0)}, grid=True)
    kept = [e for e in scene if e["role"] == "grid"]
    assert [_cell_count(e) for e in kept] == [_cell_count(e) for e in whole]


def test_payload_nodes_ignore_the_grid_role():
    w = _grid_viewer()
    scene = html_export.collect_scene(w, grid=True)
    model_data = {"line_properties": [{"type_label": "B"}] * 3}
    payload = html_export.build_payload(
        w, scene, model_data, fit=True, title="T", ui=UI, colors=COLORS, system_label=lambda n: "",
    )
    keys = json.loads(_unpack(payload["data"]))["nodeKeys"]
    assert keys and not any(k.startswith("grid") for k in keys)


def _wire_viewer(mode="profiles_full"):
    w = _colored_profiles_viewer(mode)
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    w._openings_actor = _actor(w, w._build_loops_wire_polydata(WALLS, openings=True))
    for actor in (w._lines_actor, w._openings_actor):
        actor.SetVisibility(0)   # masques en mode profiles, comme dans le viewer
    w._planar_faces_actor = _actor(w, w._build_faces_polydata(WALLS))
    w._planar_faces_actor.GetProperty().SetOpacity(1.0)
    w._show_lines = w._show_planars = True
    w._transparency_percent = 40
    w.planar_faces_base_opacity = 0.5
    return w


def test_wire_entries_are_added_with_their_modes_in_a_profile_mode():
    w = _wire_viewer()
    assert not any("modes" in e for e in html_export.collect_scene(w))
    scene = html_export.collect_scene(w, wire=True)
    assert _entry(scene, "_profiles_actor")["modes"] == ["profiles"]
    for name in ("_lines_actor", "_openings_actor"):
        assert _entry(scene, name)["modes"] == ["wire"]
    lines = _entry(scene, "_lines_actor")
    assert lines["role"] == "lines" and lines["pickable"] and _cell_count(lines) == len(BARS)
    faces = _entry(scene, "_planar_faces_actor")
    assert "modes" not in faces and faces["opacity"] == 1.0
    assert faces["opacityWire"] == pytest.approx(0.5 * 0.6)


def test_wire_is_ignored_outside_a_profile_mode():
    w = _wire_viewer("wire_hidden")
    w._lines_actor.SetVisibility(1)
    scene = html_export.collect_scene(w, wire=True)
    assert not any("modes" in e or "opacityWire" in e for e in scene)
    assert sum(e["name"] == "_lines_actor" for e in scene) == 1


def test_wire_keeps_the_hidden_types_hidden():
    w = _wire_viewer()
    w._show_lines = False
    names = [e["name"] for e in html_export.collect_scene(w, wire=True)]
    assert "_lines_actor" not in names and "_openings_actor" in names


def test_loads_are_left_out_unless_asked():
    w = _viewer()
    w._punctual_load_actors = [_load_actor(w, [0])]
    assert html_export.collect_scene(w) == []


def test_loads_asked_are_collected_and_pickable():
    w = _viewer()
    w._punctual_load_actors = [_load_actor(w, [4])]
    (entry,) = html_export.collect_scene(w, loads=True)
    assert entry["role"] == "punctual_load" and entry["pickable"] is True
    assert set(entry["element_index"].tolist()) == {4}


def test_hidden_load_actor_is_not_collected():
    w = _viewer()
    w._linear_load_actors = [_load_actor(w, [0])]
    w._linear_load_actors[0].VisibilityOff()
    assert html_export.collect_scene(w, loads=True) == []


def test_selection_keeps_only_the_selected_loads():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    w._linear_load_actors = [_load_actor(w, [0, 1])]
    scene = html_export.collect_scene(w, {("linear_load", 1)}, loads=True)
    assert [e["role"] for e in scene] == ["linear_load"]
    assert set(scene[0]["element_index"].tolist()) == {1}
    scene = html_export.collect_scene(w, {("lines", 0)}, loads=True)
    assert [e["role"] for e in scene] == ["lines"]


def test_clip_box_cuts_the_loads():
    w = _viewer()
    w._planar_load_actors = [_load_actor(w, [0, 1])]
    _clip(w._planar_load_actors[0], [-1, 2, -2, 2, -1, 4])
    scene = html_export.collect_scene(w, loads=True)
    assert html_export.present_items(scene) == {("planar_load", 0)}


def test_only_visible_structural_actors_are_collected():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    w._support_linear_actor = _actor(w, w._build_lines_polydata(BARS))
    w._support_linear_actor.SetVisibility(0)
    empty = vtk.vtkPolyDataMapper()
    empty.SetInputData(vtk.vtkPolyData())
    w._planar_actor = vtk.vtkActor()
    w._planar_actor.SetMapper(empty)
    w._mesh_actor = _actor(w, w._build_lines_polydata(BARS))
    scene = html_export.collect_scene(w)
    assert [e["name"] for e in scene] == ["_lines_actor"]
    entry = scene[0]
    assert entry["role"] == "lines" and entry["pickable"] is True
    assert np.allclose(entry["color"], (0.1, 0.2, 0.3))
    assert entry["points"].dtype == np.float32 and entry["points"].shape == (6, 3)
    assert entry["lines"].dtype == np.uint32 and entry["lines"].tolist() == [2, 0, 1, 2, 2, 3, 2, 4, 5]
    assert len(entry["verts"]) == 0 and len(entry["polys"]) == 0
    assert entry["element_index"].dtype == np.int32
    assert entry["colors"] is None and entry["normals"] is None


def test_selection_keeps_only_its_cells_and_points():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    entry, = html_export.collect_scene(w, {("lines", 1)})
    assert entry["element_index"].tolist() == [1]
    assert entry["points"].tolist() == [[0, 5, 0], [1, 5, 0]]
    assert entry["lines"].tolist() == [2, 0, 1]
    assert html_export.collect_scene(w, set()) == []


def test_selected_wall_keeps_its_openings_and_rebuilt_edges():
    w = _wall_viewer()

    def has_shared_edge(entry):
        return any(np.allclose(c[:, 0], 4) for c in _cell_points(entry, "lines"))

    # paroi voisine presente : le bord partage x=4 n'est pas une arete
    assert not has_shared_edge(_entry(html_export.collect_scene(w), "_planar_edges_actor"))
    scene = html_export.collect_scene(w, {("planars", 1)})
    edges = _entry(scene, "_planar_edges_actor")
    assert edges["pickable"] is False
    assert set(edges["element_index"].tolist()) == {1}
    segments = _cell_points(edges, "lines")
    for axis, value in ((0, 4), (0, 8), (2, 0), (2, 4)):   # contour complet
        assert any(np.allclose(c[:, axis], value) for c in segments)
    assert edges["points"][:, 0].min() == 4 and edges["points"][:, 0].max() == 8
    openings = _entry(scene, "_openings_actor")
    assert openings["element_index"].tolist() == [1] * 4
    assert openings["points"][:, 0].min() == 5 and openings["points"][:, 0].max() == 6
    assert _entry(scene, "_planar_faces_actor")["points"][:, 0].min() == 4


def test_clip_box_cuts_the_geometry():
    w = _viewer()
    bars = [((0, 0, 0), (1, 0, 0)), ((20, 0, 0), (21, 0, 0)), ((-5, 1, 0), (5, 1, 0))]
    w._lines_actor = _actor(w, w._build_lines_polydata(bars))
    box = [-1, 2, -2, 2, -1, 1]
    _clip(w._lines_actor, box)
    scene = html_export.collect_scene(w)
    assert html_export.present_items(scene) == {("lines", 0), ("lines", 2)}
    for entry in scene:
        for axis in range(3):
            assert entry["points"][:, axis].min() >= box[2 * axis] - 1e-5
            assert entry["points"][:, axis].max() <= box[2 * axis + 1] + 1e-5


def test_clip_keeps_cell_data_aligned_with_mixed_cell_types():
    w = _viewer()
    points = vtk.vtkPoints()
    for x in range(4):
        points.InsertNextPoint(x, 0, 0)
    points.InsertNextPoint(0, 1, 0)
    pd = vtk.vtkPolyData()
    pd.SetPoints(points)
    for setter, ids in ((pd.SetVerts, [3]), (pd.SetLines, [1, 2]), (pd.SetPolys, [0, 1, 4])):
        cells = vtk.vtkCellArray()
        cells.InsertNextCell(len(ids), ids)
        setter(cells)
    index = w._make_int_array()
    for value in (10, 20, 30):
        index.InsertNextValue(value)
    pd.GetCellData().AddArray(index)
    w._lines_actor = _actor(w, pd)
    _clip(w._lines_actor, [-1, 5, -1, 5, -1, 1])
    entry, = html_export.collect_scene(w)
    assert entry["element_index"].tolist() == [10, 20, 30]
    assert _cell_count(entry) == 3


def test_profile_colors_ignore_the_selection_highlight():
    w = _colored_profiles_viewer()
    pd = w._profiles_actor.GetMapper().GetInput()
    highlight = _rgb(pd.GetNumberOfCells())
    highlight.FillComponent(0, 255)
    pd.GetCellData().SetScalars(highlight)
    entry, = html_export.collect_scene(w)
    assert entry["colors"].dtype == np.uint8
    assert np.array_equal(entry["colors"], vtk_to_numpy(w._profiles_base_colors))
    w._display_mode = "profiles_wire"
    entry, = html_export.collect_scene(w)
    assert entry["colors"] is None


def test_wire3d_profiles_are_exported_as_wireframe():
    w = _scene_widget("profiles_wire")
    for name in ("_planar_faces_actor", "_planar_edges_actor", "_load_areas_faces_actor", "_support_planar_faces_actor"):
        setattr(w, name, None)
    faces = w._build_faces_polydata(WALLS)
    w._profiles_base_colors = _rgb(faces.GetNumberOfCells())
    w._profiles_actor = _actor(w, faces)
    w._filtered_line_indexes = lambda: [0, 1]
    w._apply_visibility_state()
    entry, = html_export.collect_scene(w)
    assert entry["representation"] == 1
    assert entry["lighting"] is False
    assert entry["colors"] is None


def test_every_cell_array_matches_the_cell_count():
    w = _colored_profiles_viewer()
    _clip(w._profiles_actor, [-1, 6.5, -1, 1, -1, 3])
    entry, = html_export.collect_scene(w, {("lines", 1)})
    n = _cell_count(entry)
    assert n > 0
    assert len(entry["element_index"]) == len(entry["colors"]) == len(entry["normals"]) == n
    assert entry["normals"].dtype == np.float32 and entry["normals"].shape == (n, 3)
    assert set(entry["element_index"].tolist()) == {1}
    # la couleur suit sa cellule d'origine a travers selection et coupe
    base = vtk_to_numpy(w._profiles_base_colors)
    source = vtk_to_numpy(w._profiles_actor.GetMapper().GetInput().GetCellData().GetArray("element_index"))
    assert {tuple(c) for c in entry["colors"]} <= {tuple(c) for c in base[source == 1]}
    used = np.concatenate([c for c in _cell_points(entry, "polys")])
    assert len(np.unique(used, axis=0)) == len(entry["points"])


def test_export_leaves_the_viewer_data_untouched():
    w = _wall_viewer()
    w._profiles_actor = _colored_profiles_viewer()._profiles_actor
    w._profiles_base_colors = _rgb(w._profiles_actor.GetMapper().GetInput().GetNumberOfCells())
    actors = [getattr(w, name) for name in ACTORS if getattr(w, name) is not None]
    for actor in actors:
        _clip(actor, [-1, 6, -1, 1, -1, 3])

    def snapshot():
        out = []
        for actor in actors:
            pd = actor.GetMapper().GetInput()
            scalars = pd.GetCellData().GetScalars()
            out.append((
                pd.GetNumberOfCells(), pd.GetNumberOfPoints(), pd.GetCellData().GetNumberOfArrays(),
                None if scalars is None else vtk_to_numpy(scalars).tolist(),
            ))
        return out

    before = snapshot()
    html_export.collect_scene(w, {("lines", 1), ("planars", 1)})
    html_export.collect_scene(w)
    assert snapshot() == before


def test_exportable_selection_maps_aliases_and_drops_loads_and_hidden():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    scene = html_export.collect_scene(w)
    selected = [
        {"role": "element_linear", "index": 0},
        {"role": "linear_load", "index": 0},
        {"role": "lines", "index": 99},
    ]
    assert html_export.exportable_selection(scene, selected) == {("lines", 0)}


def test_stale_profiles_actor_exports_only_filtered_lines():
    # apres une erreur de construction, l'ancien acteur montre encore la barre masquee
    w = _colored_profiles_viewer()
    w._filtered_line_indexes = lambda: [0]
    scene = html_export.collect_scene(w)
    entry, = scene
    assert set(entry["element_index"].tolist()) == {0}
    assert len(entry["colors"]) == len(entry["normals"]) == _cell_count(entry)
    assert html_export.present_items(scene) == {("lines", 0)}
    assert html_export.collect_scene(w, {("lines", 1)}) == []
    w._filtered_line_indexes = lambda: []
    assert html_export.collect_scene(w) == []


HOSTILE = '</script><img src=x onerror=alert(1)> "é"'
UI = {"html_page_types": "Types"}
COLORS = {"panel": "#000000", "fg": "#ffffff", "dim": "#888888", "accent": "#0088ff", "border": "#333333"}


def _unpack(block):
    return gzip.decompress(base64.b64decode(block["b64"]))


def _payload(names=("Bar 0", "Bar 1", "Bar 2"), selection=None, title="Projet", system="Niveau", **extra):
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    scene = html_export.collect_scene(w, selection)
    model_data = {
        "line_properties": [{"type_label": name} for name in names],
        "systems_tree": {"roots": [1], "nodes": {1: {"name": system, "children": []}}},
        "system_direct_items": {1: [{"role": "lines", "index": 0}]},
        **extra,
    }
    payload = html_export.build_payload(
        w, scene, model_data, fit=True, title=title, ui=UI, colors=COLORS, system_label=lambda n: n["name"],
    )
    return scene, payload


def _data_block(page):
    start = page.index('<script type="application/json" id="data">')
    start = page.index(">", start) + 1
    return page[start:page.index("</script>", start)]


def test_systems_keep_only_present_items_and_their_parents():
    def node(name, *children):
        return {"name": name, "children": list(children)}

    def item(index):
        return {"role": "lines", "index": index}

    tree = {
        "roots": [20, 30, 10],
        "nodes": {
            10: node("Racine A"),
            20: node("Racine B", 22, 21, 99),
            21: node("Niveau", 23),
            22: node("Vide"),
            23: node("Feuille"),
            30: node("Racine vide", 31),
            31: node("Feuille masquee"),
        },
    }
    direct = {10: [item(1)], 22: [item(7)], 23: [item(0), item(7)], 31: [item(7)]}
    result = html_export.systems_payload(tree, direct, {("lines", 0), ("lines", 1)}, lambda n: n["name"])
    assert result == [
        {"label": "Racine B", "items": [], "checked": True, "pruned": ["checked"], "children": [
            {"label": "Niveau", "items": [], "checked": True, "pruned": [], "children": [
                {"label": "Feuille", "items": ["lines:0"], "checked": True, "pruned": [], "children": []},
            ]},
        ]},
        {"label": "Racine A", "items": ["lines:1"], "checked": True, "pruned": [], "children": []},
    ]


def test_systems_keep_the_viewer_states_without_the_pruned_names():
    # Parent avec elements directs : enfant retire coche, enfant garde decoche -> partiel comme dans Qt
    tree = {"roots": [1], "nodes": {
        1: {"name": "Parent", "children": [2, 3]},
        2: {"name": "Vide-secret", "children": [4, 5]},
        3: {"name": "Decoche", "children": []},
        4: {"name": "a", "children": []},
        5: {"name": "b", "children": []},
    }}
    direct = {1: [{"role": "lines", "index": 0}], 3: [{"role": "lines", "index": 1}], 4: [{"role": "lines", "index": 9}]}
    present = {("lines", 0), ("lines", 1)}
    result = html_export.systems_payload(tree, direct, present, lambda n: n["name"], unchecked={3, 5})
    assert result == [{"label": "Parent", "items": ["lines:0"], "checked": True, "pruned": ["partial"], "children": [
        {"label": "Decoche", "items": ["lines:1"], "checked": False, "pruned": [], "children": []},
    ]}]
    assert "secret" not in json.dumps(result)
    tree["nodes"][2]["children"] = []
    assert html_export.systems_payload(tree, direct, present, lambda n: n["name"], unchecked={3})[0]["pruned"] == ["checked"]
    assert html_export.systems_payload(tree, direct, present, lambda n: n["name"], unchecked={2, 3})[0]["checked"] is False


def test_payload_only_describes_present_items():
    scene, payload = _payload(names=("Bar 0", "Absent-secret", "Bar 2"), selection={("lines", 0), ("lines", 2)})
    text = _unpack(payload["data"]).decode("utf-8")
    data = json.loads(text)
    assert set(data["props"]) == {"%s:%d" % p for p in html_export.present_items(scene)} == {"lines:0", "lines:2"}
    assert data["props"]["lines:2"]["title"] == "Bar 2"
    assert data["systems"] == [{"label": "Niveau", "items": ["lines:0"], "children": [], "checked": True, "pruned": []}]
    assert "Absent-secret" not in text
    assert payload["title"] == "Projet" and payload["ui"] == UI
    assert payload["colors"] == {**COLORS, "selection": [1.0, 0.0, 0.0], "background": [0.0, 0.0, 0.0]}
    camera = payload["camera"]
    assert camera["fit"] is True and camera["parallel"] is False
    assert set(camera) == {"position", "focalPoint", "viewUp", "parallel", "parallelScale", "viewAngle", "fit"}
    assert payload["actors"][0]["name"] == "_lines_actor" and payload["actors"][0]["colors"] is None


def test_payload_nodes_ignore_load_roles():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    w._punctual_load_actors = [_load_actor(w, [0])]
    scene = html_export.collect_scene(w, loads=True)
    model_data = {"line_properties": [{"type_label": "B"}] * 3, "punctual_loads": [{}]}
    payload = html_export.build_payload(
        w, scene, model_data, fit=True, title="T", ui=UI, colors=COLORS, system_label=lambda n: "",
    )
    keys = json.loads(_unpack(payload["data"]))["nodeKeys"]
    assert keys and not any(k.startswith("punctual_load") for k in keys)


def test_packed_arrays_round_trip():
    w = _colored_profiles_viewer()
    scene = html_export.collect_scene(w)
    model_data = {"line_properties": [{}, {}], "systems_tree": {}, "system_direct_items": {}}
    payload = html_export.build_payload(
        w, scene, model_data, fit=False, title="t", ui={}, colors={}, system_label=None,
    )
    types = set()
    for entry, packed in zip(scene, payload["actors"]):
        for key, value in entry.items():
            if not isinstance(value, np.ndarray):
                assert packed[key] == value
                continue
            types.add(packed[key]["type"])
            dtype = packed[key]["type"].replace("Array", "").lower()
            decoded = np.frombuffer(_unpack(packed[key]), dtype=dtype)
            assert decoded.dtype == value.dtype
            assert np.array_equal(decoded, value.ravel())
    assert types == {"Float32Array", "Uint32Array", "Int32Array", "Uint8Array"}


def test_float64_arrays_round_trip():
    values = np.array([[0.1, 1e-9, 12345.678901234567]], dtype=np.float64)
    packed = html_export._pack(values)
    assert packed["type"] == "Float64Array"
    assert np.array_equal(np.frombuffer(_unpack(packed), dtype=np.float64), values.ravel())


def test_payload_nodes_are_limited_to_present_items():
    scene, payload = _payload(selection={("lines", 0), ("lines", 2)})
    nodes = payload["nodes"]
    keys = json.loads(_unpack(payload["data"]))["nodeKeys"]   # compressees avec les proprietes
    assert set(nodes) == {"points", "links"}
    present = {"%s:%d" % p for p in html_export.present_items(scene)}
    assert set(keys) <= present == {"lines:0", "lines:2"}
    points = np.frombuffer(_unpack(nodes["points"]), dtype=np.float64).reshape(-1, 3)
    links = np.frombuffer(_unpack(nodes["links"]), dtype=np.int32).reshape(-1, 2)
    assert nodes["points"]["type"] == "Float64Array" and nodes["links"]["type"] == "Int32Array"
    assert len(points) == 4 and len(links) == 4
    assert links[:, 0].max() < len(points) and links[:, 1].max() < len(keys)


def test_payload_measure_follows_the_viewer_units():
    import display_units
    try:
        display_units.set_unit("length", "mm")
        display_units.set_decimals("angle", 1)
        measure = _payload()[1]["measure"]
    finally:
        display_units.reset()
    assert measure["length"] == {"unit": "mm", "factor": 1000.0, "decimals": 2}
    assert measure["angle"]["decimals"] == 1
    assert measure["angle"]["unit"] == "°" and measure["angle"]["factor"] == pytest.approx(180 / np.pi)


def test_page_escapes_hostile_names():
    _, payload = _payload(names=(HOSTILE,) * 3, title=HOSTILE, system=HOSTILE)
    page = html_export.render_html(payload, 'var x = "</script>";')
    block = json.loads(_data_block(page))
    assert block["title"] == HOSTILE
    data = json.loads(_unpack(block["data"]))
    assert data["props"]["lines:0"]["title"] == HOSTILE
    assert data["systems"][0]["label"] == HOSTILE
    assert page.count("</script>") == 2   # donnees et script, rien d'autre
    assert "<img" not in page
    assert "<title>&lt;/script&gt;&lt;img" in page
    assert r'var x = "<\/script>";' in page


def test_page_loads_nothing_external():
    _, payload = _payload()
    page = html_export.render_html(payload, "")
    assert not re.search(r"\s(src|href)\s*=", page)
    assert page.count("url(") == page.count("url(data:font/ttf;base64,") == 2
    assert "@import" not in page
    assert page.count('"Be Vietnam Pro", "Segoe UI", sans-serif') == 2
    csp = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
           "img-src data: blob:; font-src data:; connect-src blob:")
    assert f'<meta http-equiv="Content-Security-Policy" content="{csp}">' in page
    assert page.index("Content-Security-Policy") < page.index("<script")
    for element_id in ("view", "measure", "toolbar", "types", "systems", "props", "error"):
        assert page.count(f'id="{element_id}"') == 1
    assert re.findall(r'data-view="(\w+)"', page) == ["fit", "front", "top", "right", "iso"]
    assert re.findall(r'data-measure="(\w+)"', page) == ["distance", "angle"]


def test_payload_has_no_local_path():
    _, payload = _payload(normalized_path=r"C:\Dossier-prive\Projet.fto")
    page = html_export.render_html(payload, "")
    decoded = _unpack(payload["data"]).decode("utf-8")
    for text in (page, decoded):
        assert "Dossier-prive" not in text and ".fto" not in text
    assert "<title>Projet</title>" in page


def test_write_atomic_writes_utf8_without_newline_translation(tmp_path):
    target = tmp_path / "page.html"
    html_export.write_atomic(str(target), "é\n")
    assert target.read_bytes() == b"\xc3\xa9\n"
    assert list(tmp_path.iterdir()) == [target]


def test_failed_write_keeps_the_old_file_and_no_temp(tmp_path, monkeypatch):
    target = tmp_path / "page.html"
    target.write_text("ancien", encoding="utf-8")
    user_tmp = tmp_path / "page.html.tmp"   # fichier de l'utilisateur, pas le notre
    user_tmp.write_bytes(b"a garder")

    def locked(source, destination):
        raise PermissionError("verrouille")

    monkeypatch.setattr(html_export.os, "replace", locked)
    with pytest.raises(PermissionError):
        html_export.write_atomic(str(target), "nouveau")
    assert target.read_text(encoding="utf-8") == "ancien"
    assert sorted(tmp_path.iterdir()) == [target, user_tmp] and user_tmp.read_bytes() == b"a garder"
    monkeypatch.undo()
    html_export.write_atomic(str(target), "nouveau")
    assert target.read_text(encoding="utf-8") == "nouveau"
    assert sorted(tmp_path.iterdir()) == [target, user_tmp] and user_tmp.read_bytes() == b"a garder"


class _Clip:
    def __init__(self, box=None):
        self.box = box

    def accepts_point(self, point):
        return self.box is None or all(lo <= c <= hi for c, lo, hi in zip(point, self.box[::2], self.box[1::2]))


def _nodes_viewer(box=None, **model):
    w = VTKViewerWidget.__new__(VTKViewerWidget)
    w._model_data = {"lines": [], "planars": [], "load_areas": [], "punctual_supports": [],
                     "linear_supports": [], "planar_supports": [], **model}
    w._clip = _Clip(box)
    return w


def _node_set(nodes):
    return {tuple(np.round(p, 6)) for p in nodes["points"]}


def test_nodes_of_every_role_including_opening_vertices():
    w = _nodes_viewer(
        lines=[((0, 0, 0), (1, 0, 0))],
        planars=[{"outer": _square(10, 14), "openings": [_hole(10)]}],
        load_areas=[{"outer": [(30, 0, 0), (31, 0, 0), (31, 1, 0)]}],
        punctual_supports=[(40, 0, 0)],
        linear_supports=[((50, 0, 0), (51, 0, 0))],
        planar_supports=[{"outer": [(60, 0, 0), (61, 0, 0), (61, 1, 0)]}],
    )
    present = {("lines", 0), ("planars", 0), ("load_areas", 0), ("support_punctual", 0),
               ("support_linear", 0), ("support_planar", 0)}
    nodes = html_export.collect_nodes(w, present)
    assert nodes["points"].dtype == np.float64 and nodes["points"].shape == (2 + 8 + 3 + 1 + 2 + 3, 3)
    expected = {(0, 0, 0), (1, 0, 0), (40, 0, 0), (50, 0, 0), (51, 0, 0), (30, 0, 0), (31, 1, 0),
                (60, 0, 0), (61, 1, 0), (10, 0, 4), (14, 0, 0), (11, 0, 1), (12, 0, 2)}
    assert expected <= _node_set(nodes)
    assert nodes["keys"] == sorted(html_export._key(r, i) for r, i in present)


def test_shared_nodes_are_merged_within_one_millimeter():
    def build(dx):
        w = _nodes_viewer(lines=[((0, 0, 0), (1, 0, 0)), ((1 + dx, 0, 0), (2, 0, 0))])
        return html_export.collect_nodes(w, {("lines", 0), ("lines", 1)})

    near = build(0.0004)
    assert len(near["points"]) == 3
    shared = next(i for i, p in enumerate(near["points"]) if abs(p[0] - 1) < 0.01)
    assert (near["links"][:, 0] == shared).sum() == 2
    assert len(build(0.01)["points"]) == 4


def test_only_present_elements_have_nodes():
    w = _nodes_viewer(lines=[((0, 0, 0), (1, 0, 0)), ((5, 0, 0), (6, 0, 0))])
    nodes = html_export.collect_nodes(w, {("lines", 0)})
    assert nodes["keys"] == ["lines:0"]
    assert _node_set(nodes) == {(0, 0, 0), (1, 0, 0)}


def test_nodes_outside_the_clip_box_are_dropped():
    w = _nodes_viewer(box=[0, 10, 0, 10, 0, 10],
                      lines=[((5, 5, 5), (15, 5, 5)), ((20, 0, 0), (21, 0, 0))])
    nodes = html_export.collect_nodes(w, {("lines", 0), ("lines", 1)})
    assert nodes["keys"] == ["lines:0"]
    assert _node_set(nodes) == {(5, 5, 5)}


def test_links_and_keys_are_consistent():
    w = _nodes_viewer(lines=[((i, 0, 0), (i + 1, 0, 0)) for i in range(11)], punctual_supports=[(1, 0, 0)])
    nodes = html_export.collect_nodes(w, {("support_punctual", 0), ("lines", 10), ("lines", 2), ("lines", 1), ("lines", 0)})
    links, n, keys = nodes["links"], len(nodes["points"]), nodes["keys"]
    assert links.dtype == np.int32 and links.shape[1] == 2
    assert set(links[:, 1]) <= set(range(len(keys)))
    assert set(links[:, 0]) == set(range(n))
    # role puis index numerique : lines:2 avant lines:10
    assert keys == sorted(keys, key=lambda k: (k.rsplit(":", 1)[0], int(k.rsplit(":", 1)[1])))
    assert keys.index("lines:2") < keys.index("lines:10")


def test_no_present_item_gives_empty_arrays():
    nodes = html_export.collect_nodes(_nodes_viewer(lines=[((0, 0, 0), (1, 0, 0))]), set())
    assert nodes["points"].shape == (0, 3) and nodes["links"].shape == (0, 2) and nodes["keys"] == []


def _loads_model(**extra):
    return {
        "line_properties": [{"type_label": "B"}] * 3,
        "punctual_loads": [{"user_id": 7, "load_case_label": "G", "load_case_eid": 11, "fx": 1.5, "fz": -2.0}],
        "load_tree": [{"name": "Permanentes", "eid": 5, "cases": [{"eid": 11, "user_id": 1, "name": "G"}]}],
        **extra,
    }


def _loads_payload(unchecked=frozenset(), **model):
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    w._punctual_load_actors = [_load_actor(w, [0])]
    scene = html_export.collect_scene(w, loads=True)
    payload = html_export.build_payload(
        w, scene, _loads_model(**model), fit=True, title="T", ui=UI, colors=COLORS,
        system_label=lambda n: n["name"], unchecked_systems=unchecked, loads_root_label="Chargement",
    )
    return json.loads(_unpack(payload["data"]))


def test_payload_lists_the_load_types_hidden_at_opening():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    scene = html_export.collect_scene(w)
    args = dict(fit=True, title="T", ui=UI, colors=COLORS, system_label=lambda n: "")
    assert html_export.build_payload(w, scene, {"line_properties": [{"type_label": "B"}] * 3}, **args)["hiddenTypes"] == []
    hidden = html_export.build_payload(w, scene, {"line_properties": [{"type_label": "B"}] * 3}, hide_loads=True, **args)
    assert hidden["hiddenTypes"] == ["punctual_load", "linear_load", "planar_load"]


def test_load_sheet_lists_the_viewer_components():
    sheet = html_export.property_sheet("punctual_load", _loads_model()["punctual_loads"][0])
    rows = sheet["sections"][0]["rows"]
    assert sheet["title"].endswith("n\u00b07 - G")
    assert [r[0] for r in rows] == ["Fx", "Fy", "Fz", "F résultante", "Mx", "My", "Mz"]
    assert rows[0][2].startswith("1.50 kN") and rows[3][2].startswith("2.50 kN")
    linear = html_export.property_sheet("linear_load", {"fx": 1.0, "coeff1": 0.5})
    assert [r[2] for r in linear["sections"][0]["rows"]][-2:] == ["0.50", "1.00"]
    assert [r[0] for r in html_export.property_sheet("planar_load", {})["sections"][0]["rows"]][-3:] == [
        "Coefficient 1", "Coefficient 2", "Coefficient 3"]


def test_payload_describes_the_present_loads():
    data = _loads_payload()
    assert "punctual_load:0" in data["props"] and data["props"]["punctual_load:0"]["sections"]


def test_load_branch_groups_loads_by_family_and_case():
    branch = _loads_payload()["systems"][-1]
    assert branch["label"] == "Chargement" and branch["items"] == []
    (family,) = branch["children"]
    assert family["label"] == "Permanentes" and family["items"] == []
    (case,) = family["children"]
    assert case["label"] == "1 - G" and case["items"] == ["punctual_load:0"] and case["checked"] is True


def test_load_branch_follows_unchecked_cases():
    branch = _loads_payload({html_export.load_case_node_key(11)})["systems"][-1]
    assert branch["checked"] is False and branch["children"][0]["children"][0]["checked"] is False


def test_no_load_branch_without_present_loads():
    w = _viewer()
    w._lines_actor = _actor(w, w._build_lines_polydata(BARS))
    scene = html_export.collect_scene(w)
    payload = html_export.build_payload(
        w, scene, _loads_model(), fit=True, title="T", ui=UI, colors=COLORS, system_label=lambda n: n["name"],
        loads_root_label="Chargement",
    )
    assert not any(node["label"] == "Chargement" for node in json.loads(_unpack(payload["data"]))["systems"])


def test_every_page_role_has_a_label_in_both_languages():
    import lang.lang_en as en
    import lang.lang_fr as fr
    source = open(os.path.join(os.path.dirname(html_export.__file__), "html_viewer", "viewer.js"), encoding="utf-8").read()
    roles = re.findall(r'"(\w+)"', re.search(r"const ROLES = \[(.*?)\];", source, re.S).group(1))
    assert "linear_load" in roles
    for role in roles:
        assert f"html_type_{role}" in fr.MSG_UI and f"html_type_{role}" in en.MSG_UI


def test_load_branch_keeps_the_order_of_the_load_tree():
    model = _loads_model(load_tree=[
        {"name": "Q", "eid": 20, "cases": [{"eid": 9, "user_id": 3, "name": "Q1"}, {"eid": 2, "user_id": 4, "name": "Q2"}]},
        {"name": "G", "eid": 10, "cases": [{"eid": 11, "user_id": 1, "name": "G"}]},
    ])
    model["punctual_loads"] = [{"load_case_eid": 9}, {"load_case_eid": 2}, {"load_case_eid": 11}]
    tree, direct = html_export.with_load_branch({}, {}, model, "Chargement")
    families = tree["nodes"]["loads"]["children"]
    assert [tree["nodes"][k]["name"] for k in families] == ["Q", "G"]
    assert [tree["nodes"][k]["name"] for k in tree["nodes"][families[0]]["children"]] == ["3 - Q1", "4 - Q2"]
    scene = [{"role": "punctual_load", "element_index": np.array([0, 1, 2])}]
    branch = html_export.systems_payload(tree, direct, html_export.present_items(scene), lambda n: n["name"])
    (root,) = branch
    assert [f["label"] for f in root["children"]] == ["Q", "G"]
