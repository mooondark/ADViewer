# -*- coding: utf-8 -*-
"""Outils de mesure : calculs purs (distance, angle, projection, noeud le plus proche)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest
import viewer_config

from measure import angle_at, delta, distance3, nearest_node, project_all


def test_distance_and_delta():
    assert distance3((0, 0, 0), (3, 4, 12)) == 13.0
    assert delta((1, 2, 3), (4, 6, 15)) == (3, 4, 12)


def test_angle_at_right_and_straight():
    assert angle_at((1, 0, 0), (0, 0, 0), (0, 1, 0)) == math.pi / 2
    assert angle_at((1, 0, 0), (0, 0, 0), (-1, 0, 0)) == math.pi
    assert angle_at((1, 0, 0), (0, 0, 0), (2, 0, 0)) == 0.0


def test_angle_at_zero_side_is_none():
    assert angle_at((0, 0, 0), (0, 0, 0), (1, 0, 0)) is None


def test_project_all_behind_camera_is_nan():
    matrix = np.eye(4)
    points = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    matrix[3] = [0, 0, -1, 0.5]  # w = 0.5 - z : 0.5 devant, -0.5 derriere
    out = project_all(points, matrix, 200, 100)
    assert np.isnan(out[1]).all()
    assert np.allclose(project_all(points[:1], np.eye(4), 200, 100)[0, :2], (100, 50))


def test_nearest_node_radius_and_nan():
    screen = np.array([[10.0, 10.0, 0.0], [np.nan, np.nan, np.nan]])
    assert nearest_node(screen, 50, 50, 5) == -1
    assert nearest_node(screen, 12, 10, 5) == 0
    assert nearest_node(screen[1:], 0, 0, 1e9) == -1


def test_nearest_node_prefers_closer_to_camera_within_1px():
    screen = np.array([[10.0, 0.0, 0.9], [10.5, 0.0, 0.1]])
    assert nearest_node(screen, 10, 0, 5) == 1
    screen = np.array([[10.0, 0.0, 0.9], [12.0, 0.0, 0.1]])
    assert nearest_node(screen, 10, 0, 5) == 0


# --- MeasureController
import vtk

import display_units
from measure import MeasureController
from test_window_select_rect import _screen, _viewer


def _ctl(mode, nodes):
    display_units.reset()
    w = _viewer()
    w.selection_color = (1.0, 0.0, 0.0)
    w._update_view_overlay = lambda *a, **k: None
    c = MeasureController(w)
    c._nodes = lambda: np.array(nodes, dtype=float)
    c.set_mode(mode)
    return w, c


def _click(w, c, p):
    x, y = _screen(w, p[0], p[1])
    c.on_click(int(round(x)), int(round(y)))


def test_click_snaps_to_visible_node_and_builds_distance():
    w, c = _ctl("distance", [(0, 0, 0), (3, 4, 0), (15, 5, 0)])
    _click(w, c, (0, 0))
    _click(w, c, (3, 4))
    assert c.points == [(0.0, 0.0, 0.0), (3.0, 4.0, 0.0)]
    line = c.overlay_lines()[0]
    assert "Distance : 5.00 m" in line
    assert "ΔX : 3.00 m" in line and "ΔY : 4.00 m" in line and "ΔZ : 0.00 m" in line


def test_click_without_node_in_reach_is_ignored():
    w, c = _ctl("distance", [(0, 0, 0)])
    _click(w, c, (15, 5))
    assert c.points == []


def test_vtk_y_is_flipped_before_snapping():
    w, c = _ctl("distance", [(10, -5, 0)])
    x, y = _screen(w, 10, -5)
    assert y < 30
    c.on_click(int(x), int(y))
    assert c.points == [(10.0, -5.0, 0.0)]
    c.set_mode("distance")
    c.on_click(int(x), 300 - int(y))   # y non retourne : rien
    assert c.points == []


def test_third_click_after_complete_distance_restarts():
    w, c = _ctl("distance", [(0, 0, 0), (3, 4, 0)])
    for p in ((0, 0), (3, 4), (0, 0)):
        _click(w, c, p)
    assert c.points == [(0.0, 0.0, 0.0)]


def test_angle_values():
    w, c = _ctl("angle", [(1, 0, 0), (0, 0, 0), (0, 1, 0)])
    for p in ((1, 0), (0, 0), (0, 1)):
        _click(w, c, p)
    line = c.overlay_lines()[0]
    assert "Angle : 90.00 °" in line and "Côté 1 : 1.00 m" in line and "Côté 2 : 1.00 m" in line


def test_angle_with_zero_side_shows_dash():
    w, c = _ctl("angle", [(1, 0, 0), (0, 0, 0), (0, 1, 0)])
    for p in ((0, 0), (0, 0), (0, 1)):
        _click(w, c, p)
    assert "Angle : -" in c.overlay_lines()[0]


def test_incomplete_measure_shows_hint():
    w, c = _ctl("distance", [(0, 0, 0)])
    assert c.overlay_lines() == ["Distance : Cliquez un nœud."]
    c.set_mode(None)
    assert c.overlay_lines() == []


def test_set_mode_clears_points():
    w, c = _ctl("distance", [(0, 0, 0)])
    _click(w, c, (0, 0))
    c.set_mode("angle")
    assert c.points == [] and c.hover is None


def test_invalidate_clears_points_and_cache():
    w, c = _ctl("distance", [(0, 0, 0)])
    _click(w, c, (0, 0))
    c._cache = 1
    c.invalidate()
    assert c.points == [] and c._cache is None


def test_annotation_follows_camera():
    w, c = _ctl("distance", [(0, 0, 0), (4, 0, 0)])
    _click(w, c, (0, 0))
    _click(w, c, (4, 0))
    text = c._actors[3]
    w.renderer.GetActiveCamera().SetParallelScale(5.0)
    w._window.Render()
    got = text.GetPositionCoordinate().GetComputedDoubleDisplayValue(w.renderer)
    x, y = _screen(w, 2, 0)[:2]
    assert got[:2] == pytest.approx((x, y + 8))   # decalage au-dessus du point, en pixels
    assert text.GetVisibility()


def test_angle_text_is_offset_above_the_vertex():
    w, c = _ctl("angle", [(1, 0, 0), (0, 0, 0), (0, 1, 0)])
    for p in ((1, 0), (0, 0), (0, 1)):
        _click(w, c, p)
    got = c._actors[3].GetPositionCoordinate().GetComputedDoubleDisplayValue(w.renderer)
    x, y = _screen(w, 0, 0)[:2]
    assert got[:2] == pytest.approx((x, y + 14))


def test_point_behind_camera_hides_annotation():
    w, c = _ctl("distance", [(0, 0, 0), (4, 0, 0)])
    _click(w, c, (0, 0))
    _click(w, c, (4, 0))
    cam = w.renderer.GetActiveCamera()
    cam.ParallelProjectionOff()
    cam.SetPosition(2.0, 0.0, 10.0)
    cam.SetFocalPoint(2.0, 0.0, 0.0)
    c.points[1] = (4.0, 0.0, 20.0)   # derriere la camera
    c.on_render_start()
    assert not any(a.GetVisibility() for a in c._actors)


def test_nodes_follow_html_rule():
    from test_html_export import _viewer as html_viewer, _Clip, _actor
    w = html_viewer()
    w._model_data["lines"] = [((0, 0, 0), (1, 0, 0)), ((20, 0, 0), (21, 0, 0))]
    w._filtered_line_indexes = lambda: [0, 1]
    w._lines_actor = _actor(w, w._build_lines_polydata(w._model_data["lines"]))
    w._clip = _Clip([-1, 5, -1, 1, -1, 1])
    nodes = MeasureController(w)._nodes()
    assert {tuple(p) for p in nodes.tolist()} == {(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)}


def test_zero_height_view_does_not_raise_nor_snap():
    w, c = _ctl("distance", [(0, 0, 0)])
    w.renderer = vtk.vtkRenderer()   # sans fenetre : taille 0 x 0
    c.on_mouse_move(10, 10)
    c.on_click(10, 10)
    c.on_render_start()
    assert c.points == [] and c.hover is None
    assert np.isnan(project_all([(0, 0, 0)], np.eye(4), 100, 0)).all()


def test_refresh_renders_the_window_once_without_overlay_render():
    w, c = _ctl("distance", [(0, 0, 0)])
    calls = []
    w._update_view_overlay = lambda *a, **k: calls.append(k)
    c.set_mode("distance")
    assert calls == [{"render": False}]


def test_dimension_color_follows_selection_color():
    w, c = _ctl("distance", [(0, 0, 0)])
    w.selection_color = (0.0, 1.0, 0.0)
    c.set_mode("distance")
    line, placed, hover, text = c._actors
    assert line.GetProperty().GetColor() == (0.0, 1.0, 0.0)
    assert text.GetTextProperty().GetColor() == (0.0, 1.0, 0.0)


def test_refresh_is_public_and_updates_text_after_unit_change():
    w, c = _ctl("distance", [(0, 0, 0), (3, 4, 0)])
    _click(w, c, (0, 0))
    _click(w, c, (3, 4))
    assert c._actors[3].GetInput() == "5.00 m"
    display_units.set_unit("length", "cm")
    c.refresh()
    assert c._actors[3].GetInput() == "500.00 cm"


def test_snap_symbols_are_circles_centered_on_the_nodes():
    w, c = _ctl("distance", [(0, 0, 0), (4, 0, 0)])
    _click(w, c, (0, 0))
    c.on_mouse_move(*_screen(w, 4, 0)[:2])   # survol du second noeud
    w._window.Render()
    placed = c._placed_pd.GetPoints()
    assert placed.GetNumberOfPoints() == 25   # centre + 24 points du cercle
    cx, cy = _screen(w, 0, 0)[:2]
    assert placed.GetPoint(0)[:2] == pytest.approx((cx, cy), abs=1e-6)
    assert max(math.hypot(placed.GetPoint(i)[0] - cx, placed.GetPoint(i)[1] - cy) for i in range(1, 25)) == pytest.approx(4)
    ring = c._hover_pd.GetPoints()
    hx, hy = _screen(w, 4, 0)[:2]
    assert ring.GetNumberOfPoints() == 24
    assert all(math.hypot(ring.GetPoint(i)[0] - hx, ring.GetPoint(i)[1] - hy) == pytest.approx(8) for i in range(24))
    assert c._hover_pd.GetNumberOfLines() == 24 and c._placed_pd.GetNumberOfPolys() == 24


def test_text_has_an_opaque_background_in_the_view_color():
    w, c = _ctl("distance", [(0, 0, 0), (4, 0, 0)])
    _click(w, c, (0, 0))
    _click(w, c, (4, 0))
    prop = c._actors[3].GetTextProperty()
    assert prop.GetBackgroundOpacity() == 1.0
    assert prop.GetBackgroundColor() == pytest.approx(tuple(viewer_config.VTK_BG))
    assert prop.GetFrameColor() == pytest.approx(tuple(viewer_config.VTK_BG))
    # points dessinés après le texte : ils restent visibles sur une cote courte
    props = list(w.renderer.GetViewProps())
    line, placed, hover, text = c._actors
    assert props.index(line) < props.index(text) < props.index(placed) < props.index(hover)


# --- frontieres des calculs
def test_project_all_pixels_and_depth_with_w_not_one():
    matrix = np.eye(4)
    matrix[3, 3] = 2.0
    out = project_all([(1.0, 0.5, 0.5)], matrix, 200, 100)
    assert out[0] == pytest.approx((150.0, 37.5, 0.25))


def test_project_all_w_zero_and_degenerate_view():
    matrix = np.eye(4)
    matrix[3, 3] = 0.0
    assert np.isnan(project_all([(1.0, 1.0, 1.0)], matrix, 200, 100)).all()
    assert np.isfinite(project_all([(0.0, 0.0, 0.0)], np.eye(4), 1, 1)).all()
    for size in ((0, 100), (200, 0)):
        assert np.isnan(project_all([(0.0, 0.0, 0.0)], np.eye(4), *size)).all()


def _screen_of(*dist_depth):
    return np.array([[d, 0.0, depth] for d, depth in dist_depth])


def test_nearest_node_radius_is_inclusive():
    assert nearest_node(_screen_of((5, 0.5)), 0, 0, 5) == 0


@pytest.mark.parametrize("second, expected", [
    ((9, 0.9), 0),    # exactement 1 px plus pres mais plus loin de la camera : pas remplace
    ((11, 0.1), 1),   # exactement 1 px plus loin mais plus proche de la camera : remplace
    ((10, 0.5), 0),   # meme profondeur : le premier reste
    ((10.5, 0.9), 0),  # plus loin et plus profond : pas remplace
])
def test_nearest_node_one_pixel_rule_boundaries(second, expected):
    assert nearest_node(_screen_of((10, 0.5), second), 0, 0, 20) == expected


# --- etats limites du controleur
def test_no_tool_means_no_actor_and_no_snap():
    w, c = _ctl(None, [(0, 0, 0)])
    assert c._actors is None
    c.on_mouse_move(*_screen(w, 0, 0)[:2])
    assert c.hover is None


def test_node_nearest_to_the_camera_wins_when_superimposed():
    w, c = _ctl("distance", [(0, 0, -3), (0, 0, 3)])   # camera en +z
    _click(w, c, (0, 0))
    assert c.points == [(0.0, 0.0, 3.0)]


def test_visibility_follows_what_there_is_to_show():
    w, c = _ctl("distance", [(0, 0, 0), (4, 0, 0)])
    line, placed, hover, text = c._actors
    shown = lambda: [bool(a.GetVisibility()) for a in c._actors]
    assert shown() == [False, False, False, False]
    assert not any(a.GetPickable() for a in c._actors)
    assert text.GetTextProperty().GetFrame()
    _click(w, c, (0, 0))
    assert shown() == [False, True, False, False]
    _click(w, c, (4, 0))
    assert shown() == [True, True, False, True]
    assert c._line_pd.GetNumberOfLines() == 1
    # la ligne reste en repere monde (elle suit la camera), les cercles sont en pixels
    assert line.GetMapper().GetTransformCoordinate() is not None
    assert placed.GetMapper().GetTransformCoordinate() is None
    assert hover.GetMapper().GetTransformCoordinate() is None


def _cells(cell_array):
    ids, out = vtk.vtkIdList(), []
    cell_array.InitTraversal()
    while cell_array.GetNextCell(ids):
        out.append([ids.GetId(i) for i in range(ids.GetNumberOfIds())])
    return out


@pytest.mark.parametrize("filled", [True, False])
def test_each_circle_uses_its_own_evenly_spaced_points(filled):
    pd = vtk.vtkPolyData()
    MeasureController._fill_circles(pd, [(0, 0), (100, 0)], 10, filled)
    cells = _cells(pd.GetPolys() if filled else pd.GetLines())
    assert len(cells) == 48
    chord = 2 * 10 * math.sin(math.pi / 24)
    for k, cell in enumerate(cells):
        center = (0, 0) if k < 24 else (100, 0)
        pts = [pd.GetPoint(i)[:2] for i in cell]
        if filled:
            assert pts[0] == pytest.approx(center)
        a, b = pts[-2:]
        assert math.dist(a, center) == pytest.approx(10) and math.dist(b, center) == pytest.approx(10)
        assert math.dist(a, b) == pytest.approx(chord)
    assert len({tuple(round(v, 6) for v in pd.GetPoint(i)[:2]) for i in range(pd.GetNumberOfPoints())}) == (
        50 if filled else 48)
