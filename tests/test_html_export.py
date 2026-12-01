# -*- coding: utf-8 -*-
"""Export HTML : extraction de la scene affichee."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

import clip_box
import html_export
from test_wire3d_mode import _scene_widget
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
