# -*- coding: utf-8 -*-
"""Outils de mesure branches dans le viewer : clics, surcouche, exclusion des modes, invalidation."""

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import vtk

import viewer_config
from measure import MeasureController
from test_structural_visibility import _viewer as _structural_viewer
from test_window_select_rect import _screen, _viewer as _base_viewer

NODES = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [10.0, 10.0, 0.0]])


class _Signal:
    def __init__(self, log):
        self.log = log

    def emit(self, value):
        self.log.append(value)


def _viewer():
    w = _base_viewer()
    w.signals = []
    w.measureModeChanged = _Signal(w.signals)
    w.flightModeChanged = types.SimpleNamespace(emit=lambda v: None)
    w.windowSelectModeChanged = types.SimpleNamespace(emit=lambda v: None)
    w.zoomWindowModeChanged = types.SimpleNamespace(emit=lambda v: None)
    w._measure = MeasureController(w)
    w._measure._cache = NODES
    w._measure_press = None
    w.selection_color = (1.0, 0.0, 0.0)
    w._has_model = True
    w._overlay_mouse_world_txt = "X : 0"
    w._current_view_label = lambda: "Vue"
    w._view_overlay_actor = vtk.vtkTextActor()
    w._plain_style = None
    w.interactor_style = types.SimpleNamespace(OnLeftButtonDown=lambda: w.signals.append("orbit"))
    w.cursors = []
    w.vtk_widget = types.SimpleNamespace(setFocus=lambda: None, setCursor=w.cursors.append,
                                         unsetCursor=lambda: w.cursors.append(None))
    w._hide_window_rect = lambda: None
    pos = [0, 0]
    w.interactor = types.SimpleNamespace(
        GetEventPosition=lambda: tuple(pos), GetControlKey=lambda: 0,
        SetInteractorStyle=lambda s: None, pos=pos, GetKeySym=lambda: w.key)
    w.key = ""
    w._on_selection_press = lambda x, y: w.signals.append("select")
    w._clip.on_box_changed = w._on_clip_box_changed
    w._clip.on_left_press = lambda x, y: False
    w._clip.on_left_release = lambda: False
    # vol : controleur factice
    flight = types.SimpleNamespace(active=False)
    flight.activate = lambda: setattr(flight, "active", True)
    flight.deactivate = lambda: setattr(flight, "active", False)
    w._flight = flight
    return w


def _click(w, x, y, release=None):
    w.interactor.pos[:] = [x, y]
    w._on_left_button_press(None, None)
    w.interactor.pos[:] = release or [x, y]
    w._on_left_button_release(None, None)


def _screen_xy(w, p):
    x, y = _screen(w, p[0], p[1])[:2]
    return int(round(x)), int(round(y))


def test_overlay_shows_measure_lines_under_coordinates():
    w = _viewer()
    w.set_measure_mode("distance")
    _click(w, *_screen_xy(w, NODES[0]))
    _click(w, *_screen_xy(w, NODES[1]))
    lines = w._view_overlay_actor.GetInput().split("\n")
    assert lines[:2] == ["Vue", "X : 0"]
    assert len(lines) == 3 and "10" in lines[2]


def test_stationary_click_adds_point_drag_does_not():
    w = _viewer()
    w.set_measure_mode("distance")
    x, y = _screen_xy(w, NODES[0])
    _click(w, x, y)
    assert len(w._measure.points) == 1
    w._measure.points = []
    _click(w, x, y, release=[x + 40, y])
    assert w._measure.points == []


def test_measure_press_does_not_select_but_orbits():
    w = _viewer()
    w.set_measure_mode("distance")
    w.signals.clear()
    _click(w, 100, 100)
    assert "select" not in w.signals and "orbit" in w.signals


def test_measure_click_on_pickable_element_keeps_selection():
    w = _viewer()
    del w._on_selection_press   # vraie methode de la classe
    w._selected_items = [{"role": "lines", "index": 7}]
    picked = []
    w._pick_selection_candidates = lambda x, y: picked.append((x, y)) or [{"role": "lines", "index": 0}]
    w.set_measure_mode("distance")
    _click(w, 100, 100)
    assert w._selected_items == [{"role": "lines", "index": 7}] and picked == []


def test_mouse_move_rerenders_only_when_hover_changes():
    w = _viewer()
    w.set_measure_mode("distance")
    renders = []
    w._measure.refresh = lambda: renders.append(1)
    x, y = _screen_xy(w, NODES[0])
    w.interactor.pos[:] = [x, y]
    w._on_measure_mouse_move(None, None)
    w._on_measure_mouse_move(None, None)
    assert w._measure.hover == (0.0, 0.0, 0.0) and renders == [1]
    w.interactor.pos[:] = [0, 299]
    w._on_measure_mouse_move(None, None)
    assert w._measure.hover is None and renders == [1, 1]


def test_escape_exits_measure_mode():
    w = _viewer()
    w.set_measure_mode("angle")
    w.key = "Escape"
    w._on_key_press(None, None)
    assert w._measure.mode is None


def test_measure_mode_signal_emits_mode_and_empty():
    w = _viewer()
    w.set_measure_mode("distance")
    w.set_measure_mode("distance")
    w.set_measure_mode(None)
    assert [s for s in w.signals if s in ("distance", "")] == ["distance", ""]


def test_activating_other_modes_turns_measure_off():
    for activate in ("set_flight_mode", "set_window_select_mode", "set_zoom_window_mode"):
        w = _viewer()
        w.set_measure_mode("distance")
        getattr(w, activate)(True)
        measure_signals = [s for s in w.signals if s in ("distance", "angle", "")]
        assert w._measure.mode is None and measure_signals == ["distance", ""]


def test_activating_measure_turns_other_modes_off():
    w = _viewer()
    w.set_flight_mode(True)
    w.set_measure_mode("distance")
    assert not w._flight.active
    w.set_window_select_mode(True)
    assert w._measure.mode is None
    w.set_measure_mode("angle")
    assert not w._window_select_mode
    w.set_zoom_window_mode(True)
    w.set_measure_mode("angle")
    assert not w._zoom_window_mode and w._measure.mode == "angle"


def test_init_wires_clip_box_change_to_the_viewer_handler():
    import viewer_widget
    src = __import__("inspect").getsource(viewer_widget.VTKViewerWidget.__init__)
    assert "_clip.on_box_changed = self._on_clip_box_changed" in src


def test_hiding_lines_invalidates_measure_nodes():
    w = _viewer()
    w._apply_visibility_state = lambda: None
    w._sync_minimap_visibility = lambda: None
    w.set_measure_mode("distance")
    _click(w, *_screen_xy(w, NODES[0]))
    assert w._measure._cache is not None and w._measure.points
    w.set_show_lines(False)
    assert w._measure._cache is None and w._measure.points == []


def test_activating_measure_focuses_the_view():
    w = _viewer()
    focused = []
    w.vtk_widget.setFocus = lambda: focused.append(1)
    w.set_measure_mode("distance")
    assert focused == [1]


def test_rebuild_and_clip_change_clear_measure():
    w = _viewer()
    w.set_measure_mode("distance")
    w._measure.points = [(0.0, 0.0, 0.0)]
    s = _structural_viewer()
    s._measure = w._measure
    s._rebuild_filtered_structural_actors()
    assert w._measure.points == []
    w._measure.points = [(0.0, 0.0, 0.0)]
    w._minimap = types.SimpleNamespace(set_clip_footprint=lambda box, color: None)
    w._clip.on_box_changed([0, 1, 0, 1, 0, 1])
    assert w._measure.points == []


def test_overlay_states_flight_no_model_and_mouse_coordinates():
    w = _viewer()
    actor = w._view_overlay_actor
    w._update_view_overlay(*_screen_xy(w, (10, 0)))
    assert actor.GetInput().split("\n")[1].startswith("X : 10.0")
    assert actor.GetVisibility()
    w._has_model = False
    w._update_view_overlay()
    assert not actor.GetVisibility()
    w._flight.activate()
    w._update_view_overlay()
    assert actor.GetVisibility()
    assert actor.GetInput() == viewer_config.tr_ui("flight_mode_overlay")
    w._view_overlay_actor = None
    w._update_view_overlay()   # sans acteur : rien a faire
