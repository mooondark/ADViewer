# -*- coding: utf-8 -*-
"""
viewer_widget.py
Widget VTK 3D : interactor style contraint, rendu des éléments structuraux,
sélection/picking, filtres, isolation et diagrammes de résultats.

Dépend de :
  - viewer_config (constantes, couleurs de thème)
"""

import os
import math
import time
import hashlib
from functools import partial
from typing import NamedTuple

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
from PySide6.QtCore import Qt, Signal, QSize, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QVBoxLayout

import viewer_config as _cfg
import display_units as du
import scene_light as _scene_light
import flight_navigation as _flight_nav
import minimap as _minimap
import measure as _measure
import clip_box as _clip_box
import grid as _grid
import model_check_view as _mcv
from viewer_config import (
    LINEAR_LOAD_COLOR, LINEAR_LOAD_SCALE, LINEAR_LOAD_LINE_WIDTH,
    PLANAR_LOAD_COLOR, PLANAR_LOAD_SCALE, PLANAR_LOAD_LINE_WIDTH,
    PUNCTUAL_LOAD_LINE_WIDTH, AUTO_LOAD_SCALE_RATIO,
    BG, PANEL, BORDER, ACCENT, ACCENT2, WARN, ERROR_COL,
    FG, FG_DIM, VTK_BG,
    LINEAR_LINE_WIDTH, PLANAR_LINE_WIDTH, OPENING_LINE_WIDTH, LOAD_AREA_LINE_WIDTH,
    SUPPORT_PUNCTUAL_SIZE, SUPPORT_PUNCTUAL_LINE_WIDTH,
    SUPPORT_LINEAR_LINE_WIDTH, SUPPORT_PLANAR_LINE_WIDTH,
    INITIAL_TRANSPARENCY_PERCENT,
    INITIAL_PROFILES_TRANSPARENCY_PERCENT,
    DEFAULT_VIEW_PROJECTION,
    MESH_LINE_WIDTH,
    MESH_COLOR,
    PUNCTUAL_LOAD_COLOR,
    PUNCTUAL_LOAD_SCALE,
    _DARK_VTK_BG,
)

from ad_model_data import _build_ad_local_axes, _cross_vector3, _normalize_vector3, _rotate_vector_around_axis
from section_geometry import profile_polygon
from load_lines import LoadLines, TIP_RATIO, resultant as _resultant

_PROFILE_MODES = ("profiles_hidden", "profiles_full", "profiles_wire")
_WIRE3D_COLOR = (0.25, 0.25, 0.25)
_WIRE3D_FACE_OPACITY = 0.01  # > 0 : vtkCellPicker ignore les acteurs d'opacite nulle
_ALL_DISPLAY_MODES = ("wireframe", "hidden_faces", "wire_hidden", "full") + _PROFILE_MODES
_PICK_TOLERANCE = 0.0035        # tolerance de vtkCellPicker, en fraction de la diagonale de la fenetre
_PRESELECT_MIN_CELLS = 5000     # au-dela, le clic ne teste que les cellules proches du pixel
# Tirs d'un clic autour du pixel : le pixel, puis les 8 directions a 2, 4, 6 et 8 pixels
_PICK_OFFSETS = (
    (0, 0),
    (2, 0), (-2, 0), (0, 2), (0, -2), (2, 2), (-2, 2), (2, -2), (-2, -2),
    (4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (-4, 4), (4, -4), (-4, -4),
    (6, 0), (-6, 0), (0, 6), (0, -6),
    (8, 0), (-8, 0), (0, 8), (0, -8),
)


def _poly2_area(loop):
    """Aire (valeur absolue) d'un polygone 2D ferme implicitement."""
    a = 0.0
    n = len(loop)
    for i in range(n):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return abs(a) * 0.5


def _seg_intersects_rect(ax, ay, bx, by, xmin, ymin, xmax, ymax):
    """Liang-Barsky : True si le segment [a,b] touche le rectangle axis-aligned
    (contact ou recouvrement, segment entierement interieur inclus)."""
    dx = bx - ax
    dy = by - ay
    p = (-dx, dx, -dy, dy)
    q = (ax - xmin, xmax - ax, ay - ymin, ymax - ay)
    u1, u2 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if pi == 0.0:
            if qi < 0.0:
                return False
        else:
            t = qi / pi
            if pi < 0.0:
                if t > u2:
                    return False
                if t > u1:
                    u1 = t
            else:
                if t < u1:
                    return False
                if t < u2:
                    u2 = t
    return u1 <= u2


_FACE_ROLES = ("planars", "load_areas", "support_planar")   # cellules fermees : le dernier bord rejoint le premier


def _cell_inside(screen_points, rect) -> bool:
    x0, y0, x1, y1 = rect
    return all(x0 <= sx <= x1 and y0 <= sy <= y1 for sx, sy in screen_points)


def _cell_touches(screen_points, closed: bool, rect) -> bool:
    """Un point : dedans ; sinon un bord de la cellule coupe le rectangle."""
    if len(screen_points) == 1:
        return _cell_inside(screen_points, rect)
    n = len(screen_points)
    edges = range(n if closed else n - 1)
    return any(_seg_intersects_rect(*screen_points[e], *screen_points[(e + 1) % n], *rect) for e in edges)


def _window_selected_keys(cells, rect, crossing: bool) -> list:
    """Cles (role, index) choisies par une fenetre de selection.

    cells : (cle, points ecran ou None si non projetable, cellule fermee). Un
    element est pris si toutes ses cellules sont dans le rectangle, ou, en
    selection croisee (tracee de droite a gauche), si l'une d'elles le touche.
    """
    all_in = {}
    touched = set()
    for key, screen_points, closed in cells:
        if screen_points is None:
            all_in[key] = False
            continue
        all_in[key] = all_in.get(key, True) and _cell_inside(screen_points, rect)
        if crossing and key not in touched and _cell_touches(screen_points, closed, rect):
            touched.add(key)
    return sorted(key for key, inside in all_in.items() if inside or key in touched)


def _merge_window_selection(current, keys, additive: bool) -> list:
    """Nouvelle selection ; en mode additif, ajoutee a la suite de l'actuelle sans doublon."""
    new_items = [{"role": role, "index": index} for role, index in keys]
    if not additive:
        return new_items
    have = {(it["role"], it["index"]) for it in current}
    return list(current) + [it for it in new_items if (it["role"], it["index"]) not in have]


def _nearest_hits(ray_hits) -> list:
    """Un candidat par element : le tir le plus proche du pixel, puis le plus proche
    de la camera. ray_hits : ((dx, dy), touche ou None)."""
    found = {}
    for (dx, dy), hit in ray_hits:
        if hit is None:
            continue
        key = (hit["role"], int(hit["index"]))
        dist2 = dx * dx + dy * dy
        current = found.get(key)
        if current is None or (dist2, hit["depth"]) < (current["distance2"], current["depth"]):
            hit["distance2"] = dist2
            found[key] = hit
    return list(found.values())


def _cell_points(pd, pts, cid) -> list:
    cell = pd.GetCell(cid)
    return [pts.GetPoint(cell.GetPointId(k)) for k in range(cell.GetNumberOfPoints())]


class _DiagramGeometry(NamedTuple):
    u: tuple            # direction de la poutre
    normal: tuple       # direction dans laquelle les valeurs positives sont tracees
    scale_height: float
    samples: list       # [{"value", "abscissa", "base", "tip"}]
    min_val: float
    max_val: float


def _is_vertical_displacement(title: str) -> bool:
    """Titre "Deplacements - dz" ou "- d" : diagramme trace vers le bas."""
    family, sep, component = str(title or "").strip().lower().partition("-")
    return family.strip() in ("déplacements", "deplacements") and sep and component.strip() in ("dz", "d")


def _diagram_normal(p1, p2, u, line_property, title):
    line_property = line_property if isinstance(line_property, dict) else {}
    local_axes = line_property.get("local_axes") or {}
    normal = _normalize_vector3(local_axes.get("z")) if isinstance(local_axes, dict) else None
    if normal is None:
        # p1 != p2 : les axes reconstruits ont toujours une normale valide
        rebuilt = _build_ad_local_axes(p1, p2, line_property.get("section_orientation_angle_rad", 0.0))
        normal = _normalize_vector3(rebuilt["z"])
    normal = _normalize_vector3(_rotate_vector_around_axis(normal, u, -math.pi / 2.0)) or normal
    if _is_vertical_displacement(title):
        normal = (-normal[0], -normal[1], -normal[2])
    return normal


def _diagram_samples(p1, u, normal, length, series, scale_height) -> list:
    values = [float((entry or {}).get("value", 0.0)) for entry in series]
    max_abs = max(abs(v) for v in values)
    amplitude_scale = (scale_height / max_abs) if max_abs > 1e-12 else 0.0
    samples = []
    for entry, value in zip(series, values):
        abscissa = max(0.0, min(length, float((entry or {}).get("abscissa", 0.0))))
        base = tuple(p1[i] + u[i] * abscissa for i in range(3))
        tip = tuple(base[i] + normal[i] * value * amplitude_scale for i in range(3))
        samples.append({"value": value, "abscissa": abscissa, "base": base, "tip": tip})
    return samples


def _linear_diagram_geometry(line_points, series, title, line_property, scale_factor):
    """Geometrie d'un diagramme filaire, None si la poutre ou la serie est inexploitable."""
    if not isinstance(line_points, (list, tuple)) or len(line_points) != 2:
        return None
    if not isinstance(series, list) or len(series) < 2:
        return None
    try:
        p1 = tuple(float(v) for v in line_points[0])
        p2 = tuple(float(v) for v in line_points[1])
    except Exception:
        return None
    axis = tuple(p2[i] - p1[i] for i in range(3))
    length = math.sqrt(sum(c * c for c in axis))
    if length <= 1e-9:
        return None
    u = tuple(c / length for c in axis)
    normal = _diagram_normal(p1, p2, u, line_property, title)
    scale_height = max(0.25, 0.15 * length) * max(1e-6, float(scale_factor))
    samples = _diagram_samples(p1, u, normal, length, series, scale_height)
    values = [sample["value"] for sample in samples]
    return _DiagramGeometry(u, normal, scale_height, samples, min(values), max(values))


def _format_diagram_value(value: float, decimals, unit: str) -> str:
    """Valeur d'etiquette ; sous la precision affichee, "+0" / "-0" garde le signe."""
    dec = 3 if decimals is None else int(decimals)
    if dec >= 1 and abs(value) < 10.0 ** (-dec):
        formatted = "+0" if value >= 0.0 else "-0"
    else:
        formatted = f"{value:.{dec}f}"
    unit = str(unit or "").strip()
    return f"{formatted} {unit}" if unit else formatted


def _diagram_label_samples(samples) -> list:
    """Echantillons etiquetes : le min et le max, ou une seule valeur si elles sont egales.
    Le second element vaut la couleur imposee, None = couleur du degrade."""
    min_sample = min(samples, key=lambda item: item["value"])
    max_sample = max(samples, key=lambda item: item["value"])
    if abs(max_sample["value"] - min_sample["value"]) <= 1e-12:
        return [(max_sample, (0.85, 0.0, 0.0))]
    return [(min_sample, None), (max_sample, None)]


def _diagram_polyline(points_list):
    points = vtk.vtkPoints()
    cells = vtk.vtkCellArray()
    polyline = vtk.vtkPolyLine()
    polyline.GetPointIds().SetNumberOfIds(len(points_list))
    for i, pt in enumerate(points_list):
        polyline.GetPointIds().SetId(i, points.InsertNextPoint(*pt))
    cells.InsertNextCell(polyline)
    poly = vtk.vtkPolyData()
    poly.SetPoints(points)
    poly.SetLines(cells)
    return poly


def _color_array():
    colors = vtk.vtkUnsignedCharArray()
    colors.SetName("Colors")
    colors.SetNumberOfComponents(3)
    return colors


def _diagram_stems(samples, rgb_of):
    """Un segment base -> pointe par echantillon, colore selon sa valeur."""
    pts = vtk.vtkPoints()
    cells = vtk.vtkCellArray()
    colors = _color_array()
    for sample in samples:
        line = vtk.vtkLine()
        line.GetPointIds().SetId(0, pts.InsertNextPoint(*sample["base"]))
        line.GetPointIds().SetId(1, pts.InsertNextPoint(*sample["tip"]))
        cells.InsertNextCell(line)
        colors.InsertNextTuple3(*rgb_of(sample["value"]))
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetLines(cells)
    poly.GetCellData().SetScalars(colors)
    return poly


def _diagram_fill(samples, rgb_of):
    """Bande triangulee entre la poutre et le diagramme, couleurs aux sommets."""
    n = len(samples)
    pts = vtk.vtkPoints()
    colors = _color_array()
    for key in ("base", "tip"):
        for sample in samples:
            pts.InsertNextPoint(*sample[key])
            colors.InsertNextTuple3(*rgb_of(sample["value"]))
    cells = vtk.vtkCellArray()
    for i in range(n - 1):
        for ids in ((i, n + i, n + i + 1), (i, n + i + 1, i + 1)):
            tri = vtk.vtkTriangle()
            for k, pid in enumerate(ids):
                tri.GetPointIds().SetId(k, pid)
            cells.InsertNextCell(tri)
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetPolys(cells)
    poly.GetPointData().SetScalars(colors)
    return poly


def _diagram_colored_actor(polydata, line_width=1.0, opacity=1.0, use_point_colors=False):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(polydata)
    if use_point_colors:
        mapper.SetScalarModeToUsePointData()
    else:
        mapper.SetScalarModeToUseCellData()
    mapper.SetColorModeToDirectScalars()
    mapper.ScalarVisibilityOn()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.PickableOff()
    prop = actor.GetProperty()
    prop.SetOpacity(opacity)
    prop.SetLineWidth(line_width)
    return actor


def _invert_selection_items(selected_items, universe_keys):
    current = {(it["role"], int(it["index"])) for it in selected_items}
    return [{"role": role, "index": index} for (role, index) in sorted(set(universe_keys) - current)]


def _indexes_by_role(selection) -> dict:
    """{role: [index, ...]} des items {role, index} d'une selection, index negatifs ignores."""
    by_role = {}
    for entry in selection or []:
        index = int(entry.get("index", -1))
        if index >= 0:
            by_role.setdefault(str(entry.get("role") or "").strip(), []).append(index)
    return by_role


def _visible_indexes(role: str, count: int, isolated_by_role, hidden):
    """Index du modele visibles parmi `count` elements d'un role : isoles s'il y a
    une isolation (isolated_by_role non None), moins les masques ; None = tous."""
    if isolated_by_role is not None:
        indexes = [i for i in isolated_by_role.get(role, []) if 0 <= i < count]
    elif hidden:
        indexes = range(count)
    else:
        return None
    return [i for i in indexes if (role, i) not in hidden]


def _isolated_load_indexes(indexes, loads, visible_cases) -> list:
    """Charges isolees existantes dont le cas est visible (visible_cases None = tous)."""
    return [
        i for i in indexes
        if 0 <= i < len(loads) and (visible_cases is None or loads[i].get("load_case_eid") in visible_cases)
    ]


class ConstrainedOrbitStyle(vtk.vtkInteractorStyleUser):
    def __init__(self, parent=None):
        super().__init__()
        self._mode = None
        self._last_pos = (0, 0)
        self._azimuth_speed = 0.35
        self._elevation_speed = 0.25
        self._zoom_factor = 1.12
        self._min_elev_deg = -85.0
        self._max_elev_deg = 85.0
        self._middle_double_click_interval = 0.35
        self._middle_double_click_tolerance = 6
        self._last_middle_press_time = 0.0
        self._last_middle_press_pos = None

        self.AddObserver("LeftButtonPressEvent", self._on_left_press)
        self.AddObserver("LeftButtonReleaseEvent", self._on_left_release)
        self.AddObserver("MiddleButtonPressEvent", self._on_middle_press)
        self.AddObserver("MiddleButtonReleaseEvent", self._on_middle_release)
        self.AddObserver("MouseMoveEvent", self._on_mouse_move)
        self.AddObserver("MouseWheelForwardEvent", self._on_wheel_forward)
        self.AddObserver("MouseWheelBackwardEvent", self._on_wheel_backward)

    def _interactor(self):
        return self.GetInteractor()

    def _update_renderer_from_event(self):
        interactor = self._interactor()
        if not interactor:
            return None
        x, y = interactor.GetEventPosition()
        renderer = self.FindPokedRenderer(x, y)
        if renderer:
            self.SetCurrentRenderer(renderer)
            return renderer
        return self.GetCurrentRenderer()

    def _renderer(self):
        renderer = self.GetCurrentRenderer()
        if renderer:
            return renderer
        return self._update_renderer_from_event()

    def _display_to_world(self, renderer, x, y, z):
        renderer.SetDisplayPoint(float(x), float(y), float(z))
        renderer.DisplayToWorld()
        world = renderer.GetWorldPoint()
        if not world or abs(world[3]) < 1e-12:
            return None
        return (world[0] / world[3], world[1] / world[3], world[2] / world[3])

    def _orbit(self, dx, dy):
        renderer = self._renderer()
        if not renderer:
            return

        camera = renderer.GetActiveCamera()
        fx, fy, fz = camera.GetFocalPoint()
        px, py, pz = camera.GetPosition()

        vx = px - fx
        vy = py - fy
        vz = pz - fz

        radius = math.sqrt(vx * vx + vy * vy + vz * vz)
        if radius < 1e-9:
            radius = 1.0

        azimuth = math.atan2(vy, vx)
        horiz = math.sqrt(vx * vx + vy * vy)
        elevation = math.atan2(vz, horiz)

        azimuth += math.radians(-dx * self._azimuth_speed)
        elevation += math.radians(-dy * self._elevation_speed)

        min_e = math.radians(self._min_elev_deg)
        max_e = math.radians(self._max_elev_deg)
        elevation = max(min(elevation, max_e), min_e)

        cos_e = math.cos(elevation)
        new_x = fx + radius * cos_e * math.cos(azimuth)
        new_y = fy + radius * cos_e * math.sin(azimuth)
        new_z = fz + radius * math.sin(elevation)

        camera.SetPosition(new_x, new_y, new_z)
        camera.SetFocalPoint(fx, fy, fz)
        camera.SetViewUp(0.0, 0.0, 1.0)
        camera.OrthogonalizeViewUp()

        renderer.ResetCameraClippingRange()
        self._interactor().Render()

    def _pan(self, x, y, last_x, last_y):
        renderer = self._renderer()
        if not renderer:
            return

        camera = renderer.GetActiveCamera()
        fx, fy, fz = camera.GetFocalPoint()
        px, py, pz = camera.GetPosition()

        renderer.SetWorldPoint(fx, fy, fz, 1.0)
        renderer.WorldToDisplay()
        focal_display = renderer.GetDisplayPoint()
        focal_depth = focal_display[2]

        old_world = self._display_to_world(renderer, last_x, last_y, focal_depth)
        new_world = self._display_to_world(renderer, x, y, focal_depth)
        if old_world is None or new_world is None:
            return

        motion = (
            old_world[0] - new_world[0],
            old_world[1] - new_world[1],
            old_world[2] - new_world[2],
        )

        view_up = camera.GetViewUp()
        camera.SetFocalPoint(fx + motion[0], fy + motion[1], fz + motion[2])
        camera.SetPosition(px + motion[0], py + motion[1], pz + motion[2])
        if view_up is not None and len(view_up) >= 3:
            camera.SetViewUp(float(view_up[0]), float(view_up[1]), float(view_up[2]))
        camera.OrthogonalizeViewUp()

        renderer.ResetCameraClippingRange()
        self._interactor().Render()

    def _zoom(self, factor):
        renderer = self._renderer()
        if not renderer:
            return

        camera = renderer.GetActiveCamera()
        if camera.GetParallelProjection():
            camera.Zoom(factor)
        else:
            camera.Dolly(factor)

        renderer.ResetCameraClippingRange()
        self._interactor().Render()

    def _fit_current_renderer(self):
        renderer = self._renderer()
        if not renderer:
            return

        camera = renderer.GetActiveCamera()
        # Vue de dessus ou de dessous : Z est l'axe de visee, la verticale actuelle reste.
        if abs(camera.GetDirectionOfProjection()[2]) < 0.999:
            camera.SetViewUp(0.0, 0.0, 1.0)
        camera.OrthogonalizeViewUp()
        renderer.ResetCamera()
        renderer.ResetCameraClippingRange()
        self._interactor().Render()

    def _on_left_press(self, obj, event):
        renderer = self._update_renderer_from_event()
        if not renderer:
            return
        self._mode = "orbit"
        self._last_pos = self._interactor().GetEventPosition()

    def _on_left_release(self, obj, event):
        self._mode = None

    def _on_middle_press(self, obj, event):
        renderer = self._update_renderer_from_event()
        if not renderer:
            return

        interactor = self._interactor()
        pos = interactor.GetEventPosition()
        now = time.monotonic()

        is_double_click = False
        if self._last_middle_press_pos is not None:
            dt = now - self._last_middle_press_time
            dx = pos[0] - self._last_middle_press_pos[0]
            dy = pos[1] - self._last_middle_press_pos[1]
            if (
                dt <= self._middle_double_click_interval
                and abs(dx) <= self._middle_double_click_tolerance
                and abs(dy) <= self._middle_double_click_tolerance
            ):
                is_double_click = True

        self._last_middle_press_time = now
        self._last_middle_press_pos = pos

        if is_double_click:
            self._mode = None
            self._fit_current_renderer()
            self._last_middle_press_time = 0.0
            self._last_middle_press_pos = None
            return

        self._mode = "pan"
        self._last_pos = pos

    def _on_middle_release(self, obj, event):
        self._mode = None

    def _on_mouse_move(self, obj, event):
        if not self._mode:
            return

        interactor = self._interactor()
        x, y = interactor.GetEventPosition()
        last_x, last_y = self._last_pos
        dx = x - last_x
        dy = y - last_y

        if self._mode == "orbit":
            self._orbit(dx, dy)
        elif self._mode == "pan":
            self._pan(x, y, last_x, last_y)

        self._last_pos = (x, y)

    def _on_wheel_forward(self, obj, event):
        self._update_renderer_from_event()
        self._zoom(self._zoom_factor)

    def _on_wheel_backward(self, obj, event):
        self._update_renderer_from_event()
        self._zoom(1.0 / self._zoom_factor)


class VTKViewerWidget(QFrame):
    # Émet la liste complète des items sélectionnés : [{"role": str, "index": int}, ...]
    # Liste vide = aucune sélection.
    selectionChanged = Signal(list)
    # Emis quand le mode "selection par fenetre" est active/desactive.
    windowSelectModeChanged = Signal(bool)
    # Emis a la fin d'une selection par fenetre : liste finale [{"role","index"}, ...].
    windowSelectionDone = Signal(list)
    # Emis quand le mode "zoom fenetre" est active/desactive.
    zoomWindowModeChanged = Signal(bool)
    # Emis quand le mode "Navigation" (camera libre) est active/desactive.
    flightModeChanged = Signal(bool)
    # Emis quand l'outil de mesure change : "distance", "angle" ou "" (aucun).
    measureModeChanged = Signal(str)
    clipBoxChanged = Signal(bool)
    contextMenuRequested = Signal()
    ELEMENT_INDEX_ARRAY = "element_index"

    def __init__(self, parent=None):
        super().__init__(parent)
        # Construits avant tout le reste : apply_theme() (ci-dessous) declenche
        # _apply_view_overlay_theme(), qui accede deja a _flight et _minimap
        # (cf. bug corrige lors du refactor Navigation - l'ordre compte).
        self._flight = _flight_nav.FlightController(self)
        self._minimap = _minimap.MinimapController(self)
        self._clip = _clip_box.ClipBoxController(self)
        self._measure = _measure.MeasureController(self)
        self._measure_press = None
        self._clip.on_box_changed = self._on_clip_box_changed
        self.apply_theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.vtk_widget = QVTKRenderWindowInteractor(self)
        layout.addWidget(self.vtk_widget)

        self.renderer = vtk.vtkRenderer()
        self._anomaly_overlay = _mcv.AnomalyOverlay(self.renderer)
        self._active_anomaly = None
        self._anomaly_emit = False
        self.renderer.SetBackground(*_cfg.VTK_BG)

        self.render_window = self.vtk_widget.GetRenderWindow()
        self.render_window.AddRenderer(self.renderer)

        self.interactor = self.render_window.GetInteractor()
        self.interactor_style = ConstrainedOrbitStyle()
        self.interactor_style.SetDefaultRenderer(self.renderer)
        self.interactor.SetInteractorStyle(self.interactor_style)

        self._actors = []
        self._pickable_actors = {}
        self._selection_overlay_actors = []
        self._diagram_overlay_actors = []
        self._diagram_label_actors = []
        self._selected_item = None       # compatibilité (premier item ou None)
        self._selected_items = []        # liste complète : [{"role": str, "index": int}, ...]
        self._selection_candidates = []
        self._selection_candidate_keys = []
        self._selection_cycle_index = -1
        self._model_data = {
            "lines": [],
            "planars": [],
            "load_areas": [],
            "punctual_supports": [],
            "linear_supports": [],
            "planar_supports": [],
        }

        self._lines_actor = None
        self._profiles_actor = None
        self._profiles_base_pd = None
        self._profiles_base_colors = None
        self._planar_actor = None
        self._planar_faces_actor = None
        self._planar_edges_actor = None
        self._openings_actor = None
        self._load_areas_actor = None
        self._load_areas_faces_actor = None
        self._support_punctual_actor = None
        self._support_linear_actor = None
        self._support_planar_actor = None
        self._support_planar_faces_actor = None
        self._support_planar_centroid_actor = None
        self._mesh_actor = None
        self._mesh_nodes: list = []
        self._mesh_by_eid: dict = {}

        # Charges ponctuelles
        self._punctual_load_actors: list = []   # liste d'acteurs (un groupe par charge)
        self._punctual_load_data: list = []     # liste des dicts bruts (pos, fx, fy, fz, ...)
        self._punctual_load_case_filter: set | None = None  # EID des cas visibles (arbre Systemes), None = tous
        self._show_punctual_loads = False
        self.punctual_load_scale = float(PUNCTUAL_LOAD_SCALE)
        self.punctual_load_color = tuple(PUNCTUAL_LOAD_COLOR)
        self.punctual_load_line_width = float(PUNCTUAL_LOAD_LINE_WIDTH)
        self.load_auto_scale = True
        self._model_extent = 0.0
        self.punctual_load_count = 0

        self._linear_load_actors: list = []
        self._linear_load_data: list = []
        self._linear_load_case_filter: set | None = None
        self._show_linear_loads = False
        self.linear_load_scale = float(LINEAR_LOAD_SCALE)
        self.linear_load_color = tuple(LINEAR_LOAD_COLOR)
        self.linear_load_line_width = float(LINEAR_LOAD_LINE_WIDTH)
        self.linear_load_count = 0

        self._planar_load_actors: list = []
        self._planar_load_data: list = []
        self._planar_load_case_filter: set | None = None
        self._show_planar_loads = False
        self.planar_load_scale = float(PLANAR_LOAD_SCALE)
        self.planar_load_color = tuple(PLANAR_LOAD_COLOR)
        self.planar_load_line_width = float(PLANAR_LOAD_LINE_WIDTH)
        self.planar_load_count = 0

        self._show_lines = True
        self._show_planars = True
        self._show_load_areas = True
        self._show_support_punctual = True
        self._show_support_linear = True
        self._show_support_planar = True
        self._show_marker = True
        self._show_grid = True
        self._grid_step = (1.0, 1.0)
        self._grid_base = None
        self._grid_actors = []
        self._show_mesh = False
        self._show_punctual_loads = False
        self._show_linear_loads = False
        self._show_planar_loads = False
        self._color_by_section = False
        self._profiles_wire_applied = False
        self._planar_thickness_enabled = False
        self._section_color_map = {}
        self._display_mode = "wire_hidden"

        self.lines_count = 0
        self.planars_count = 0
        self.load_areas_count = 0
        self.support_punctual_count = 0
        self.support_linear_count = 0
        self.support_planar_count = 0

        self._support_punctual_points = []
        self._support_punctual_indexes = None  # indexes modèle si isolation active, sinon None

        self.linear_line_width = LINEAR_LINE_WIDTH
        self.planar_line_width = PLANAR_LINE_WIDTH
        self.opening_line_width = OPENING_LINE_WIDTH
        self.load_area_line_width = LOAD_AREA_LINE_WIDTH

        self.support_punctual_size = SUPPORT_PUNCTUAL_SIZE
        self.support_punctual_line_width = SUPPORT_PUNCTUAL_LINE_WIDTH
        self.support_linear_line_width = SUPPORT_LINEAR_LINE_WIDTH
        self.support_planar_line_width = SUPPORT_PLANAR_LINE_WIDTH

        self.linear_color = (0.57, 0.72, 1.0)
        self.planar_color = (0.20, 0.75, 0.45)
        self.opening_color = (1.0, 0.55, 0.25)
        self.load_area_color = (0.65, 0.65, 0.72)
        self.support_punctual_color = (1.0, 0.92, 0.20)
        self.support_linear_color = (1.0, 1.0, 0.0)
        self.support_planar_color = (1.0, 0.92, 0.20)
        self.selection_color = (1.0, 0.0, 0.0)
        self.selection_line_width = 3.5
        self.mesh_color = MESH_COLOR
        self.mesh_line_width = MESH_LINE_WIDTH

        self._transparency_percent = INITIAL_TRANSPARENCY_PERCENT
        self._profiles_transparency_percent = INITIAL_PROFILES_TRANSPARENCY_PERCENT
        self.planar_faces_base_opacity = 0.35
        self.load_areas_faces_base_opacity = 0.30
        self.support_planar_faces_base_opacity = 0.35
        self._filter_section_names = None
        self._filter_thickness_names = None
        self._filter_material_names = None
        self._isolated_selection = []   # liste de {"role","index"} — vide = pas d'isolation
        self._hidden_items = set()      # {(role, index)} masques via les cases de l'arbre Systemes
        self._linear_result_scale_factor = 1.0
        self._projection_mode = DEFAULT_VIEW_PROJECTION

        self.orientation_widget = None

        # Overlay coin haut-gauche : vue courante + position 3D de la souris.
        self._has_model = False
        self._view_overlay_actor = None
        self._overlay_mouse_world_txt = "X : --   Y : --   Z : --"

        self.setFocusPolicy(Qt.StrongFocus)
        self.vtk_widget.setFocusPolicy(Qt.StrongFocus)

        self._build_scene_base()
        self.renderer.GetActiveCamera().AddObserver("ModifiedEvent", self._on_camera_orient_labels)
        self.set_projection_mode(self._projection_mode)
        self.set_isometric_view()

        for seq, additive in (("Tab", False), ("Ctrl+Tab", True)):
            sc = QShortcut(QKeySequence(seq), self.vtk_widget)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(lambda a=additive: self._cycle_selection(a))
        self.interactor.AddObserver("RightButtonPressEvent", self._on_right_button_press, 1.0)
        self.interactor.AddObserver("RightButtonReleaseEvent", self._on_right_button_release, 1.0)
        self._left_press_tag = self.interactor.AddObserver("LeftButtonPressEvent", self._on_left_button_press, 1.0)
        self.interactor.AddObserver("LeftButtonReleaseEvent", self._on_left_button_release, 1.0)
        self.interactor.AddObserver("KeyPressEvent", self._on_key_press, 1.0)
        self.interactor.AddObserver("KeyReleaseEvent", self._on_key_release, 1.0)
        self.interactor.AddObserver("MouseMoveEvent", self._on_window_select_mouse_move, 0.5)
        self.interactor.AddObserver("MouseMoveEvent", self._on_flight_mouse_move, 0.5)
        self.interactor.AddObserver("MouseMoveEvent", self._on_clip_mouse_move, 0.6)
        self.interactor.AddObserver("MouseMoveEvent", self._on_measure_mouse_move, 0.55)
        self._clip_hover_cursor = False
        self.interactor.AddObserver("MouseMoveEvent", self._on_overlay_mouse_move, 0.0)

        # Position du dernier press gauche — pour distinguer clic de glisser
        self._left_press_pos = None
        self._left_press_ctrl = False

        # Mode "selection par fenetre" : clic point 1, deplacement, clic point 2.
        self._window_select_mode = False
        self._plain_style = None
        self._win_pt1 = None
        self._window_rect_actor = None
        self._window_rect_pd = None

        # Mode "zoom fenetre" : meme interaction que la selection par fenetre,
        # mais le 2e clic recadre la camera sur le rectangle trace.
        self._zoom_window_mode = False
        self._zoom_win_pt1 = None

        self.vtk_widget.Initialize()
        self.vtk_widget.Start()

    def apply_theme(self):
        self.setStyleSheet(f"border:1px solid {_cfg.BORDER};")
        if hasattr(self, "_diagram_label_actors"):
            is_dark_theme = tuple(_cfg.VTK_BG) == tuple(_cfg._DARK_VTK_BG)
            label_color = (1.0, 1.0, 1.0) if is_dark_theme else None
            for actor in self._diagram_label_actors:
                if actor is None:
                    continue
                try:
                    text_prop = actor.GetTextProperty()
                except Exception:
                    continue
                if text_prop is None:
                    continue
                if label_color is None:
                    base_color = getattr(actor, '_diagram_original_color', None)
                    if base_color is None:
                        continue
                    text_prop.SetColor(*base_color)
                else:
                    text_prop.SetColor(*label_color)
        self._apply_view_overlay_theme()
        if hasattr(self, "renderer") and self.renderer is not None:
            self.renderer.SetBackground(*_cfg.VTK_BG)
            if hasattr(self, "render_window") and self.render_window is not None:
                self.render_window.Render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_minimap") and self._minimap is not None:
            self._minimap.update_viewport()

    def save_screenshot(self, path: str, scale: int = 1, target_size=None):
        with self._clip.gizmos_hidden():
            self._save_screenshot_impl(path, scale=scale, target_size=target_size)

    def _save_screenshot_impl(self, path: str, scale: int = 1, target_size=None):
        """Enregistre le rendu VTK courant dans un fichier PNG.

        target_size, si fourni (largeur, hauteur), impose une taille de
        sortie exacte en pixels (rendu hors ecran), independamment de la
        taille/du ratio de la fenetre 3D visible. Sinon, `scale` agrandit
        la fenetre visible par un facteur entier (rendu en mosaique).
        """
        if self.render_window is None:
            raise RuntimeError("Fenetre de rendu VTK indisponible.")

        if target_size is not None:
            self._save_screenshot_exact_size(path, target_size)
            return

        try:
            scale = int(scale)
        except (TypeError, ValueError):
            scale = 1
        scale = max(1, scale)

        # Sauvegarde de l'etat camera : le rendu en mosaique (SetScale > 1)
        # modifie la camera et les parametres de tuile de la fenetre, et VTK
        # ne les restaure pas toujours -> vue "zoomee" tant qu'aucun rendu
        # complet n'a eu lieu.
        camera = self.renderer.GetActiveCamera() if self.renderer is not None else None
        cam_backup = None
        if camera is not None:
            cam_backup = vtk.vtkCamera()
            cam_backup.DeepCopy(camera)

        self.render_window.Render()
        w2i = vtk.vtkWindowToImageFilter()
        w2i.SetInput(self.render_window)
        if scale > 1:
            w2i.SetScale(scale)
        # RGB (sans canal alpha) : sinon le fond est capture en transparent et
        # l'image apparait sombre/noire dans la plupart des visionneuses.
        w2i.SetInputBufferTypeToRGB()
        w2i.ReadFrontBufferOff()
        w2i.Update()

        writer = vtk.vtkPNGWriter()
        writer.SetFileName(path)
        writer.SetInputConnection(w2i.GetOutputPort())
        try:
            writer.Write()
        finally:
            # Restauration explicite de la fenetre et de la camera.
            self.render_window.SetTileScale(1)
            self.render_window.SetTileViewport(0.0, 0.0, 1.0, 1.0)
            if camera is not None and cam_backup is not None:
                camera.DeepCopy(cam_backup)
                if self.renderer is not None:
                    self.renderer.ResetCameraClippingRange()
            self.render_window.Render()

    def _save_screenshot_exact_size(self, path: str, target_size):
        """Rend la scene dans une fenetre VTK hors ecran de taille exacte.

        Le renderer est detache temporairement de la fenetre visible et
        rattache a une fenetre offscreen `target_size`, pour ne jamais
        redimensionner la fenetre affichee a l'ecran.
        """
        width, height = int(target_size[0]), int(target_size[1])
        if self.renderer is None:
            raise RuntimeError("Renderer VTK indisponible.")

        offscreen = vtk.vtkRenderWindow()
        offscreen.SetOffScreenRendering(1)
        offscreen.SetSize(width, height)

        minimap = self._minimap
        with_minimap = minimap.visible and minimap.renderer is not None
        self.render_window.RemoveRenderer(self.renderer)
        offscreen.AddRenderer(self.renderer)
        if with_minimap:
            self.render_window.RemoveRenderer(minimap.renderer)
            offscreen.SetNumberOfLayers(minimap.LAYER + 1)
            offscreen.AddRenderer(minimap.renderer)
            minimap.set_export_viewport(width, height, height / max(1, self.height()))
        try:
            offscreen.Render()
            w2i = vtk.vtkWindowToImageFilter()
            w2i.SetInput(offscreen)
            w2i.SetInputBufferTypeToRGB()
            w2i.ReadFrontBufferOff()
            w2i.Update()

            writer = vtk.vtkPNGWriter()
            writer.SetFileName(path)
            writer.SetInputConnection(w2i.GetOutputPort())
            writer.Write()
        finally:
            offscreen.RemoveRenderer(self.renderer)
            self.render_window.AddRenderer(self.renderer)
            if with_minimap:
                offscreen.RemoveRenderer(minimap.renderer)
                self.render_window.AddRenderer(minimap.renderer)
                minimap.update_viewport()
            self.render_window.Render()

    def _actor_key(self, actor):
        return actor.GetAddressAsString("") if actor is not None else ""

    def _style_for_role(self, role: str):
        mapping = {
            "lines": (self.linear_color, self.linear_line_width),
            "planars": (self.planar_color, self.planar_line_width),
            "load_areas": (self.load_area_color, self.load_area_line_width),
            "support_punctual": (self.support_punctual_color, self.support_punctual_line_width),
            "support_linear": (self.support_linear_color, self.support_linear_line_width),
            "support_planar": (self.support_planar_color, self.support_planar_line_width),
            "punctual_load": (self.punctual_load_color, 1.0),
            "linear_load": (self.linear_load_color, 1.0),
            "planar_load": (self.planar_load_color, 1.0),
        }
        return mapping.get(role, ((1.0, 1.0, 1.0), 1.0))

    def _line_section_name(self, source_idx: int) -> str:
        props = self._model_data.get("line_properties") or []
        if 0 <= source_idx < len(props):
            prop = props[source_idx]
            if isinstance(prop, dict):
                section_name = str(prop.get("section") or "").strip()
                if section_name:
                    return section_name
                rows = prop.get("rows") or []
                for i in range(0, max(0, len(rows) - 1), 2):
                    label = str(rows[i] or "").strip().lower()
                    if label == "section":
                        value = str(rows[i + 1] or "").strip()
                        if value:
                            return value
        return "Section inconnue"

    def _make_section_color(self, section_name: str):
        key = str(section_name or "Section inconnue").strip() or "Section inconnue"
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return (
            80 + digest[0] % 156,
            80 + digest[1] % 156,
            80 + digest[2] % 156,
        )

    def _get_section_color(self, section_name: str):
        color = self._section_color_map.get(section_name)
        if color is None:
            color = self._make_section_color(section_name)
            self._section_color_map[section_name] = color
        return color

    def set_color_by_section(self, enabled: bool):
        self._color_by_section = bool(enabled)
        if self._color_by_section:
            self._section_color_map = {}
        self._rebuild_filtered_structural_actors()

    def set_planar_thickness_enabled(self, enabled: bool):
        self._planar_thickness_enabled = bool(enabled)
        self._rebuild_planar_faces_actor()
        self._apply_visibility_state()
        if self.render_window is not None:
            self.render_window.Render()


    def _base_face_color_opacity(self, role: str):
        if role == "planars":
            return self.planar_color, self.planar_faces_base_opacity * self._transparency_factor()
        if role == "load_areas":
            return self.load_area_color, self.load_areas_faces_base_opacity * self._transparency_factor()
        if role == "support_planar":
            return self.support_planar_color, self.support_planar_faces_base_opacity * self._transparency_factor()
        return self.selection_color, max(0.18, 0.30 * self._transparency_factor())

    def _register_pickable_actor(self, actor, role: str):
        if actor is None:
            return
        self._pickable_actors[self._actor_key(actor)] = {"actor": actor, "role": role}

    def _unregister_pickable_actor(self, actor):
        if actor is None:
            return
        self._pickable_actors.pop(self._actor_key(actor), None)

    def _add_actor(self, actor, role: str | None = None, pickable: bool = False):
        if actor is None:
            return None
        self.renderer.AddActor(actor)
        self._actors.append(actor)
        self._clip.apply_to_actor(actor)
        if pickable and role:
            self._register_pickable_actor(actor, role)
        return actor

    def _remove_actor(self, actor):
        if actor is None:
            return
        self._unregister_pickable_actor(actor)
        if actor in self._selection_overlay_actors:
            self._selection_overlay_actors.remove(actor)
        if actor in self._diagram_overlay_actors:
            self._diagram_overlay_actors.remove(actor)
        if actor in self._actors:
            self._actors.remove(actor)
        self.renderer.RemoveActor(actor)

    def _replace_actor(self, attr_name: str, actor, role: str | None = None, pickable: bool = False):
        old_actor = getattr(self, attr_name)
        if old_actor is not None:
            self._remove_actor(old_actor)
        setattr(self, attr_name, self._add_actor(actor, role=role, pickable=pickable))

    def _make_int_array(self):
        arr = vtk.vtkIntArray()
        arr.SetName(self.ELEMENT_INDEX_ARRAY)
        return arr

    def _make_polydata_actor(self, polydata, color, line_width=1.0, opacity=1.0):
        if polydata is None or polydata.GetNumberOfCells() == 0:
            return None
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(polydata)
        section_colors = polydata.GetCellData().GetArray("section_colors")
        if section_colors is not None:
            mapper.SetScalarModeToUseCellData()
            mapper.SetColorModeToDirectScalars()
            mapper.ScalarVisibilityOn()
        else:
            mapper.ScalarVisibilityOff()
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOn()
        prop = actor.GetProperty()
        prop.SetColor(*color)
        prop.SetOpacity(opacity)
        prop.SetLineWidth(line_width)
        return actor

    def _make_surface_actor(self, polydata, color, opacity):
        actor = self._make_polydata_actor(polydata, color, line_width=1.0, opacity=opacity)
        if actor is not None:
            prop = actor.GetProperty()
            prop.SetRepresentationToSurface()
            prop.EdgeVisibilityOff()
            prop.SetInterpolationToPhong()
            prop.SetAmbient(0.20)
            prop.SetDiffuse(0.85)
            prop.SetSpecular(0.08)
            prop.SetSpecularPower(18.0)
        return actor

    def _make_wire_actor(self, polydata, color, line_width):
        actor = self._make_polydata_actor(polydata, color, line_width=line_width, opacity=1.0)
        if actor is not None:
            actor.GetProperty().SetRepresentationToSurface()
        return actor

    def _polygon_local_frame(self, outer):
        """Repere local (normale, u, v) d'un polygone 3D : normale via le
        premier triangle non degenere du contour, u le long du premier
        segment non degenere, v = normal x u. Fallbacks identiques si le
        contour est trop degenere pour en tirer un axe (polygone a 2 points
        distincts, etc.)."""
        normal = None
        for i in range(1, len(outer) - 1):
            ax, ay, az = outer[0]
            bx, by, bz = outer[i]
            cx, cy, cz = outer[i + 1]
            ux, uy, uz = bx - ax, by - ay, bz - az
            vx, vy, vz = cx - ax, cy - ay, cz - az
            normal = _normalize_vector3((uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx))
            if normal is not None:
                break
        if normal is None:
            normal = (0.0, 0.0, 1.0)

        u_vec = None
        for i in range(len(outer)):
            p1 = outer[i]
            p2 = outer[(i + 1) % len(outer)]
            u_vec = _normalize_vector3((p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]))
            if u_vec is not None:
                break
        if u_vec is None:
            fallback = (1.0, 0.0, 0.0) if abs(normal[0]) < 0.9 else (0.0, 1.0, 0.0)
            proj = fallback[0] * normal[0] + fallback[1] * normal[1] + fallback[2] * normal[2]
            u_vec = _normalize_vector3((fallback[0] - proj * normal[0], fallback[1] - proj * normal[1], fallback[2] - proj * normal[2])) or (1.0, 0.0, 0.0)

        v_vec = _normalize_vector3((
            normal[1] * u_vec[2] - normal[2] * u_vec[1],
            normal[2] * u_vec[0] - normal[0] * u_vec[2],
            normal[0] * u_vec[1] - normal[1] * u_vec[0],
        )) or (0.0, 1.0, 0.0)

        return normal, u_vec, v_vec

    def _compute_planar_support_centroid_info(self, item: dict):
        if not isinstance(item, dict):
            return None
        outer = list(item.get("outer") or [])
        openings = list(item.get("openings") or [])
        if len(outer) < 3:
            return None

        poly = self._build_surface_polydata_with_openings(outer, openings)
        area_sum = 0.0
        cx = cy = cz = 0.0

        if poly is not None and poly.GetNumberOfCells() > 0:
            for cell_id in range(poly.GetNumberOfCells()):
                cell = poly.GetCell(cell_id)
                if cell is None or cell.GetNumberOfPoints() < 3:
                    continue
                p0 = poly.GetPoint(cell.GetPointId(0))
                for i in range(1, cell.GetNumberOfPoints() - 1):
                    p1 = poly.GetPoint(cell.GetPointId(i))
                    p2 = poly.GetPoint(cell.GetPointId(i + 1))
                    ax, ay, az = p0
                    bx, by, bz = p1
                    cx2, cy2, cz2 = p2
                    ux, uy, uz = bx - ax, by - ay, bz - az
                    vx, vy, vz = cx2 - ax, cy2 - ay, cz2 - az
                    cross_x = uy * vz - uz * vy
                    cross_y = uz * vx - ux * vz
                    cross_z = ux * vy - uy * vx
                    area = 0.5 * math.sqrt(cross_x * cross_x + cross_y * cross_y + cross_z * cross_z)
                    if area <= 1e-12:
                        continue
                    tri_cx = (ax + bx + cx2) / 3.0
                    tri_cy = (ay + by + cy2) / 3.0
                    tri_cz = (az + bz + cz2) / 3.0
                    cx += tri_cx * area
                    cy += tri_cy * area
                    cz += tri_cz * area
                    area_sum += area

        if area_sum > 1e-12:
            center = (cx / area_sum, cy / area_sum, cz / area_sum)
        else:
            sx = sum(float(pt[0]) for pt in outer)
            sy = sum(float(pt[1]) for pt in outer)
            sz = sum(float(pt[2]) for pt in outer)
            count = float(len(outer))
            center = (sx / count, sy / count, sz / count)

        _normal, u_vec, v_vec = self._polygon_local_frame(outer)

        size = max(0.10, float(self.support_punctual_size))

        return {
            "point": center,
            "u": u_vec,
            "v": v_vec,
            "size": size,
            "x": float(center[0]),
            "y": float(center[1]),
            "z": float(center[2]),
        }

    def get_planar_support_centroid_info(self, index: int):
        items = self._model_data.get("planar_supports", [])
        if 0 <= int(index) < len(items):
            return self._compute_planar_support_centroid_info(items[int(index)])
        return None

    def _build_centroid_cross_polydata(self, center, u_vec, v_vec, size: float):
        try:
            cx, cy, cz = float(center[0]), float(center[1]), float(center[2])
        except Exception:
            return None
        u_vec = _normalize_vector3(u_vec) or (1.0, 0.0, 0.0)
        v_vec = _normalize_vector3(v_vec) or (0.0, 1.0, 0.0)
        half = max(0.01, float(size) * 0.5)

        points = vtk.vtkPoints()
        cells = vtk.vtkCellArray()

        segments = [
            ((cx - u_vec[0] * half, cy - u_vec[1] * half, cz - u_vec[2] * half),
             (cx + u_vec[0] * half, cy + u_vec[1] * half, cz + u_vec[2] * half)),
            ((cx - v_vec[0] * half, cy - v_vec[1] * half, cz - v_vec[2] * half),
             (cx + v_vec[0] * half, cy + v_vec[1] * half, cz + v_vec[2] * half)),
        ]

        pid = 0
        for p1, p2 in segments:
            points.InsertNextPoint(*p1)
            points.InsertNextPoint(*p2)
            line = vtk.vtkLine()
            line.GetPointIds().SetId(0, pid)
            line.GetPointIds().SetId(1, pid + 1)
            cells.InsertNextCell(line)
            pid += 2

        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetLines(cells)
        return poly

    def clear_planar_support_result_centroid(self, render: bool = True):
        if self._support_planar_centroid_actor is not None:
            self._remove_actor(self._support_planar_centroid_actor)
            self._support_planar_centroid_actor = None
            if render:
                self.renderer.ResetCameraClippingRange()
                self.render_window.Render()

    def show_planar_support_result_centroid(self, centroid_info):
        self.clear_planar_support_result_centroid(render=False)
        if not isinstance(centroid_info, dict):
            self.render_window.Render()
            return
        poly = self._build_centroid_cross_polydata(
            centroid_info.get("point"),
            centroid_info.get("u"),
            centroid_info.get("v"),
            float(centroid_info.get("size", 0.10) or 0.10),
        )
        actor = self._make_wire_actor(poly, self.selection_color, self.support_planar_line_width)
        if actor is not None:
            actor.PickableOff()
            self._support_planar_centroid_actor = self._add_actor(actor, role=None, pickable=False)
            self._apply_visibility_state()
        else:
            self.render_window.Render()

    def _build_lines_polydata(self, lines, element_indexes=None, include_section_colors=True):
        points = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        elem_ids = self._make_int_array()
        pid = 0
        mapped_indexes = list(element_indexes or [])
        section_colors = vtk.vtkUnsignedCharArray()
        section_colors.SetName("section_colors")
        section_colors.SetNumberOfComponents(3)
        has_section_colors = False

        for idx, seg in enumerate(lines or []):
            if not seg or len(seg) != 2:
                continue
            p1, p2 = seg
            points.InsertNextPoint(*p1)
            points.InsertNextPoint(*p2)
            line = vtk.vtkLine()
            line.GetPointIds().SetId(0, pid)
            line.GetPointIds().SetId(1, pid + 1)
            cells.InsertNextCell(line)
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx
            elem_ids.InsertNextValue(int(source_idx))
            if self._color_by_section and include_section_colors:
                rgb = self._get_section_color(self._line_section_name(source_idx))
                section_colors.InsertNextTuple3(*rgb)
                has_section_colors = True
            pid += 2

        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetLines(cells)
        poly.GetCellData().AddArray(elem_ids)
        if has_section_colors:
            poly.GetCellData().SetScalars(section_colors)
        return poly

    def _build_support_points_polydata(self, points_list, element_indexes=None):
        points = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        elem_ids = self._make_int_array()
        mapped_indexes = list(element_indexes or [])

        for idx, pt in enumerate(points_list or []):
            if not isinstance(pt, (list, tuple)) or len(pt) < 3:
                continue
            pid = points.InsertNextPoint(float(pt[0]), float(pt[1]), float(pt[2]))
            vertex = vtk.vtkVertex()
            vertex.GetPointIds().SetId(0, pid)
            cells.InsertNextCell(vertex)
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx
            elem_ids.InsertNextValue(int(source_idx))

        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetVerts(cells)
        poly.GetCellData().AddArray(elem_ids)
        return poly

    def _make_support_points_actor(self, points_list, role: str = "support_punctual", element_indexes=None):
        poly = self._build_support_points_polydata(points_list, element_indexes=element_indexes)
        if poly is None or poly.GetNumberOfPoints() == 0:
            return None
        actor = self._make_polydata_actor(poly, self.support_punctual_color, line_width=self.support_punctual_line_width, opacity=1.0)
        if actor is not None:
            prop = actor.GetProperty()
            prop.SetRepresentationToPoints()
            prop.SetPointSize(max(1.0, float(self.support_punctual_size) * 10.0))
            prop.RenderPointsAsSpheresOn()
        return actor

    def _build_loops_wire_polydata(self, items, openings: bool = False, element_indexes=None):
        points = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        elem_ids = self._make_int_array()
        pid = 0
        mapped_indexes = list(element_indexes or [])

        for idx, item in enumerate(items or []):
            loops = item.get("openings", []) if openings else [item.get("outer")]
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx
            for loop in loops:
                loop = list(loop or [])
                if len(loop) < 2:
                    continue
                ids = []
                for pt in loop:
                    points.InsertNextPoint(*pt)
                    ids.append(pid)
                    pid += 1
                for i in range(len(ids)):
                    line = vtk.vtkLine()
                    line.GetPointIds().SetId(0, ids[i])
                    line.GetPointIds().SetId(1, ids[(i + 1) % len(ids)])
                    cells.InsertNextCell(line)
                    elem_ids.InsertNextValue(int(source_idx))

        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetLines(cells)
        poly.GetCellData().AddArray(elem_ids)
        return poly

    def _build_surface_polydata_with_openings(self, outer, openings=None):
        outer = list(outer or [])
        openings = list(openings or [])
        if len(outer) < 3:
            return None

        if not openings:
            # Pas de trou : pas besoin de vtkContourTriangulator (evite un
            # Update() par capuchon, x2 par element x5800 sur un gros modele ->
            # gain majeur en mode Profiles). Un contour convexe reste un polygone
            # unique ; un contour concave (I, H, L, T...) doit etre decoupe, sinon
            # l'affichage le triangule en eventail et l'extremite est deformee.
            if self._polygon_is_convex(outer):
                return self._single_polygon_polydata(outer)
            triangulated = self._triangulated_polygon_polydata(outer)
            return triangulated if triangulated is not None else self._single_polygon_polydata(outer)

        points = vtk.vtkPoints()
        lines = vtk.vtkCellArray()
        pid = 0
        loops = [outer]
        for hole in openings:
            if len(hole) >= 3:
                loops.append(list(reversed(hole)))

        for loop in loops:
            n = len(loop)
            if n < 3:
                continue
            ids = []
            for pt in loop:
                points.InsertNextPoint(*pt)
                ids.append(pid)
                pid += 1
            polyline = vtk.vtkPolyLine()
            polyline.GetPointIds().SetNumberOfIds(n + 1)
            for i, point_id in enumerate(ids):
                polyline.GetPointIds().SetId(i, point_id)
            polyline.GetPointIds().SetId(n, ids[0])
            lines.InsertNextCell(polyline)

        contour = vtk.vtkPolyData()
        contour.SetPoints(points)
        contour.SetLines(lines)

        triangulator = vtk.vtkContourTriangulator()
        triangulator.SetInputData(contour)
        triangulator.Update()

        out = vtk.vtkPolyData()
        out.ShallowCopy(triangulator.GetOutput())
        if out.GetNumberOfCells() > 0:
            return out

        return self._single_polygon_polydata(outer)

    @staticmethod
    def _polygon_is_convex(points, tol=1e-9):
        n = len(points)
        if n <= 3:
            return True
        nx = ny = nz = 0.0
        for i in range(n):
            x0, y0, z0 = points[i]
            x1, y1, z1 = points[(i + 1) % n]
            nx += (y0 - y1) * (z0 + z1)
            ny += (z0 - z1) * (x0 + x1)
            nz += (x0 - x1) * (y0 + y1)
        nnorm = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nnorm < 1e-18:
            return True
        sign = 0
        for i in range(n):
            a, b, c = points[i], points[(i + 1) % n], points[(i + 2) % n]
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - b[0], c[1] - b[1], c[2] - b[2]
            d = (uy * vz - uz * vy) * nx + (uz * vx - ux * vz) * ny + (ux * vy - uy * vx) * nz
            scale = math.sqrt(ux * ux + uy * uy + uz * uz) * math.sqrt(vx * vx + vy * vy + vz * vz) * nnorm
            if abs(d) <= tol * scale:
                continue  # sommets alignes
            current = 1 if d > 0 else -1
            if sign == 0:
                sign = current
            elif current != sign:
                return False
        return True

    @staticmethod
    def _triangulated_polygon_polydata(outer):
        """Contour simple (sans trou), eventuellement concave, decoupe en
        triangles par vtkPolygon.Triangulate ; None si le decoupage echoue."""
        n = len(outer)
        polygon = vtk.vtkPolygon()
        polygon.GetPoints().SetNumberOfPoints(n)
        polygon.GetPointIds().SetNumberOfIds(n)
        points = vtk.vtkPoints()
        for i, pt in enumerate(outer):
            polygon.GetPoints().SetPoint(i, *pt)
            polygon.GetPointIds().SetId(i, i)
            points.InsertNextPoint(*pt)
        ids = vtk.vtkIdList()
        if not polygon.Triangulate(0, ids, vtk.vtkPoints()) or ids.GetNumberOfIds() < 3:
            return None
        cells = vtk.vtkCellArray()
        for k in range(0, ids.GetNumberOfIds() - 2, 3):
            cells.InsertNextCell(3)
            for j in range(3):
                cells.InsertCellPoint(ids.GetId(k + j))
        out = vtk.vtkPolyData()
        out.SetPoints(points)
        out.SetPolys(cells)
        return out

    @staticmethod
    def _single_polygon_polydata(outer):
        """Polydata a une seule cellule polygone (contour simple, sans trou)."""
        points = vtk.vtkPoints()
        polygon = vtk.vtkPolygon()
        polygon.GetPointIds().SetNumberOfIds(len(outer))
        for i, pt in enumerate(outer):
            points.InsertNextPoint(*pt)
            polygon.GetPointIds().SetId(i, i)

        polys = vtk.vtkCellArray()
        polys.InsertNextCell(polygon)
        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetPolys(polys)
        return poly

    def _build_faces_polydata(self, items, element_indexes=None):
        append = vtk.vtkAppendPolyData()
        appended = False
        mapped_indexes = list(element_indexes or [])

        for idx, item in enumerate(items or []):
            poly = self._build_surface_polydata_with_openings(item.get("outer"), item.get("openings", []))
            if poly is None or poly.GetNumberOfCells() == 0:
                continue
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx
            elem_ids = self._make_int_array()
            for _ in range(poly.GetNumberOfCells()):
                elem_ids.InsertNextValue(int(source_idx))
            poly.GetCellData().AddArray(elem_ids)
            append.AddInputData(poly)
            appended = True

        if not appended:
            return None

        append.Update()

        clean = vtk.vtkCleanPolyData()
        clean.SetInputConnection(append.GetOutputPort())
        clean.Update()

        normals = vtk.vtkPolyDataNormals()
        normals.SetInputConnection(clean.GetOutputPort())
        normals.ComputePointNormalsOff()
        normals.ComputeCellNormalsOn()
        normals.ConsistencyOn()
        # Pas d'AutoOrientNormalsOn ici : verifie empiriquement peu fiable,
        # meme sur une simple face fermee (peut inverser un triangle au hasard).
        normals.SplittingOff()
        normals.Update()

        out = vtk.vtkPolyData()
        out.ShallowCopy(normals.GetOutput())
        return out

    def _build_planar_thickness_polydata(self, items, thicknesses=None, eccentricities=None, element_indexes=None):
        """Comme _build_faces_polydata, mais chaque panneau devient un solide
        epaissi (loft entre le plan -epaisseur/2 et +epaisseur/2 autour du
        plan de reference, decale de l'excentrement le long de la normale
        locale) au lieu d'une face plane sans epaisseur. Reutilise le loft
        deja utilise pour les solides de profils filaires (_loft_solid_polydata),
        qui gere deja les trous (openings) et les parois."""
        append = vtk.vtkAppendPolyData()
        appended = False
        mapped_indexes = list(element_indexes or [])
        thick_list = list(thicknesses or [])
        ecc_list = list(eccentricities or [])

        for idx, item in enumerate(items or []):
            outer = list((item or {}).get("outer") or [])
            if len(outer) < 3:
                continue
            openings = [list(h) for h in ((item or {}).get("openings") or []) if len(h) >= 3]
            thickness = float(thick_list[idx]) if idx < len(thick_list) else 0.0
            eccentricity = float(ecc_list[idx]) if idx < len(ecc_list) else 0.0
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx

            normal, u_vec, v_vec = self._polygon_local_frame(outer)
            origin = outer[0]

            def _project(pt, _origin=origin, _u=u_vec, _v=v_vec):
                dx, dy, dz = pt[0] - _origin[0], pt[1] - _origin[1], pt[2] - _origin[2]
                return (dx * _u[0] + dy * _u[1] + dz * _u[2],
                        dx * _v[0] + dy * _v[1] + dz * _v[2])

            loops2d = [[_project(p) for p in outer]]
            for hole in openings:
                loops2d.append([_project(p) for p in hole])

            half = thickness / 2.0

            def _mk_to3d(offset, _origin=origin, _u=u_vec, _v=v_vec, _n=normal):
                def to3d(p2):
                    w, d = p2
                    return (_origin[0] + w * _u[0] + d * _v[0] + offset * _n[0],
                            _origin[1] + w * _u[1] + d * _v[1] + offset * _n[1],
                            _origin[2] + w * _u[2] + d * _v[2] + offset * _n[2])
                return to3d

            pd = self._loft_solid_polydata(
                loops2d, _mk_to3d(eccentricity - half),
                loops2d, _mk_to3d(eccentricity + half),
                int(source_idx),
            )
            if pd is not None and pd.GetNumberOfCells() > 0:
                append.AddInputData(pd)
                appended = True

        if not appended:
            return None

        append.Update()
        out = vtk.vtkPolyData()
        out.ShallowCopy(append.GetOutput())
        return out if out.GetNumberOfCells() > 0 else None

    def _tag_cells(self, polydata, source_idx: int):
        elem_ids = self._make_int_array()
        for _ in range(polydata.GetNumberOfCells()):
            elem_ids.InsertNextValue(int(source_idx))
        polydata.GetCellData().AddArray(elem_ids)
        return polydata

    def _profile_walls_polydata(self, loops0, loops1, to3d_start, to3d_end, source_idx: int):
        points = vtk.vtkPoints()
        polys = vtk.vtkCellArray()
        elem_ids = self._make_int_array()
        pid = 0
        for k in range(min(len(loops0), len(loops1))):
            ring0 = [to3d_start(p) for p in loops0[k]]
            ring1 = [to3d_end(p) for p in loops1[k]]
            n = min(len(ring0), len(ring1))
            if n < 3:
                continue
            for i in range(n):
                j = (i + 1) % n
                for v in (ring0[i], ring0[j], ring1[j], ring1[i]):
                    points.InsertNextPoint(*v)
                quad = vtk.vtkQuad()
                for m in range(4):
                    quad.GetPointIds().SetId(m, pid + m)
                polys.InsertNextCell(quad)
                elem_ids.InsertNextValue(int(source_idx))
                pid += 4
        if polys.GetNumberOfCells() == 0:
            return None
        pd = vtk.vtkPolyData()
        pd.SetPoints(points)
        pd.SetPolys(polys)
        pd.GetCellData().AddArray(elem_ids)
        return pd

    @staticmethod
    def _section_frame(start, end):
        """Repere de section (u = largeur / axe local y, v = hauteur / axe local
        z) identique a celui de l'export IFC afin de ne pas inverser les profils
        non bi-symetriques : u = normalize(up_ref x beam_dir), v = beam_dir x u.
        """
        beam = _normalize_vector3((end[0] - start[0], end[1] - start[1], end[2] - start[2])) or (1.0, 0.0, 0.0)
        up = (0.0, 0.0, 1.0)
        if abs(beam[0] * up[0] + beam[1] * up[1] + beam[2] * up[2]) > 0.999:
            up = (1.0, 0.0, 0.0)
        u = _normalize_vector3(_cross_vector3(up, beam)) or (1.0, 0.0, 0.0)
        v = _normalize_vector3(_cross_vector3(beam, u)) or (0.0, 0.0, 1.0)
        return u, v

    def _loft_solid_polydata(self, loops_a, to3d_a, loops_b, to3d_b, source_idx: int):
        """Solide ferme entre deux jeux de boucles (loops_a a une station,
        loops_b a une autre) : 2 capuchons + parois. loops[0] = contour,
        loops[1:] = trous. Un capuchon degenere (points colineaires) est ignore
        (cas du coin de jarret cote contact, ecrase a plat)."""
        append = vtk.vtkAppendPolyData()
        added = False
        for to3d, loops in ((to3d_a, loops_a), (to3d_b, loops_b)):
            if _poly2_area(loops[0]) < 1e-9:
                continue  # contour ecrase (cote contact d'un jarret) : pas de capuchon
            outer3d = [to3d(p) for p in loops[0]]
            holes3d = [[to3d(p) for p in loops[k]] for k in range(1, len(loops))]
            cap = self._build_surface_polydata_with_openings(outer3d, holes3d)
            if cap is not None and cap.GetNumberOfCells() > 0:
                append.AddInputData(self._tag_cells(cap, source_idx))
                added = True
        walls = self._profile_walls_polydata(loops_a, loops_b, to3d_a, to3d_b, source_idx)
        if walls is not None:
            append.AddInputData(walls)
            added = True
        if not added:
            return None
        append.Update()
        out = vtk.vtkPolyData()
        out.ShallowCopy(append.GetOutput())
        return out if out.GetNumberOfCells() > 0 else None

    @staticmethod
    def _profile_pieces(section, contour_cache):
        """Pieces (loops_a, t_a, loops_b, t_b) d'un filaire : profil de base (ou
        elements d'un profil compose) de t=0 a t=1, plus les coins de jarret.
        Boucles 2D NON transformees (ni rotation ni excentrement) : la
        transformation est appliquee par instance dans _build_profiles_polydata."""
        combined = section.get("combined")
        if combined:
            combined_end = section.get("combined_end") or combined
            if len(combined_end) != len(combined):
                combined_end = combined
            return [([pa], 0.0, [pb], 1.0) for pa, pb in zip(combined, combined_end)]

        def _contour(dims):
            key = repr(dims)
            if key not in contour_cache:
                contour_cache[key] = profile_polygon(dims)
            return contour_cache[key]

        def _loops(contour):
            return [contour["outer"]] + list(contour.get("holes") or [])

        contour0 = _contour(section.get("dims"))
        if not contour0 or len(contour0.get("outer") or []) < 3:
            return []
        dims_end = section.get("dims_end")
        contour1 = _contour(dims_end) if dims_end else contour0
        if (not contour1
                or len(contour1.get("outer") or []) != len(contour0["outer"])
                or len(contour1.get("holes") or []) != len(contour0.get("holes") or [])):
            contour1 = contour0
        pieces = [(_loops(contour0), 0.0, _loops(contour1), 1.0)]
        for h in section.get("haunches") or []:
            pieces.append(([h["poly_start"]], float(h["t_start"]), [h["poly_end"]], float(h["t_end"])))
        return pieces

    def _profile_template(self, loops_a, loops_b):
        """Gabarit d'une piece : (pts2d (P,2), side (P,) [True = station b],
        conn (K,), sizes (C,)), ou None sans cellule. Points : boucles de a puis
        de b. Cellules : capuchon a, capuchon b, parois - meme ordre et meme sens
        que l'ancienne construction par element, dont vtkPolyDataNormals
        (ConsistencyOn) herite l'orientation."""
        pts, side, index = [], [], []
        for s, loops in enumerate((loops_a, loops_b)):
            ids_s = []
            for loop in loops:
                ids = []
                for x, y in loop:
                    ids.append(len(pts))
                    pts.append((float(x), float(y)))
                    side.append(bool(s))
                ids_s.append(ids)
            index.append(ids_s)

        conn, sizes = [], []
        for s, loops in enumerate((loops_a, loops_b)):
            if _poly2_area(loops[0]) < 1e-9:
                continue  # contour ecrase (cote contact d'un jarret) : pas de capuchon
            # vtkPoints est en float32 : les points du decoupage se retrouvent
            # par leurs coordonnees arrondies en float32.
            lookup = {}
            for k, loop in enumerate(loops):
                for i, (x, y) in enumerate(loop):
                    lookup.setdefault((float(np.float32(x)), float(np.float32(y))), index[s][k][i])
            cap = self._build_surface_polydata_with_openings(
                [(float(x), float(y), 0.0) for x, y in loops[0]],
                [[(float(x), float(y), 0.0) for x, y in loop] for loop in loops[1:]],
            )
            if cap is None:
                continue
            for c in range(cap.GetNumberOfCells()):
                ids = cap.GetCell(c).GetPointIds()
                n = ids.GetNumberOfIds()
                for m in range(n):
                    p = cap.GetPoint(ids.GetId(m))
                    conn.append(lookup[(p[0], p[1])])
                sizes.append(n)

        for k in range(min(len(loops_a), len(loops_b))):
            ra, rb = index[0][k], index[1][k]
            n = min(len(ra), len(rb))
            if n < 3:
                continue
            for i in range(n):
                j = (i + 1) % n
                conn.extend((ra[i], ra[j], rb[j], rb[i]))
                sizes.append(4)

        if not sizes:
            return None
        return (np.asarray(pts, dtype=np.float64), np.asarray(side, dtype=bool),
                np.asarray(conn, dtype=np.int64), np.asarray(sizes, dtype=np.int64))

    def _build_profiles_polydata(self, lines, line_sections, element_indexes=None, progress_cb=None):
        """progress_cb(done, total), si fourni, est appele a chaque palier de
        pourcentage franchi (utilise par BuildProfilesWorker pour la barre de
        progression lors du switch vers un mode Profiles).

        Construction en bloc : un gabarit (points 2D + connectivite) par forme
        de piece, puis passage en 3D vectorise (numpy) de toutes les pieces qui
        le partagent. Repere, angle, excentrement et stations restent calcules
        en scalaire, et le passage 3D garde l'ordre d'operations
        (base + x*u) + y*v : coordonnees identiques bit a bit a l'ancienne
        construction par element (la soudure a tolerance 0 en depend)."""
        # lu une seule fois : l'option peut changer pendant BuildProfilesWorker
        color_by_section = self._color_by_section
        mapped_indexes = list(element_indexes or [])
        sections = list(line_sections or [])
        total = len(lines or [])
        last_pct = -1
        contour_cache, templates, groups = {}, {}, {}
        params, src, rgbs = [], [], []   # par instance (piece d'un element), dans l'ordre
        for idx, seg in enumerate(lines or []):
            if not seg or len(seg) != 2:
                continue
            section = sections[idx] if idx < len(sections) else None
            if not isinstance(section, dict):
                continue
            source_idx = int(mapped_indexes[idx] if idx < len(mapped_indexes) else idx)
            start, end = seg
            ang = float(section.get("angle_rad") or 0.0)  # deja en radians (API AD)
            ca, sa = (1.0, 0.0) if abs(ang) < 1e-12 else (math.cos(ang), math.sin(ang))
            off = section.get("offset") or [0.0, 0.0]
            ox, oy = float(off[0]), float(off[1])
            u_axis, v_axis = self._section_frame(start, end)
            first = len(params)
            for loops_a, t_a, loops_b, t_b in self._profile_pieces(section, contour_cache):
                key = repr((loops_a, loops_b))
                if key not in templates:
                    templates[key] = self._profile_template(loops_a, loops_b)
                if templates[key] is None:
                    continue
                base_a = [start[k] + (end[k] - start[k]) * t_a for k in range(3)]
                base_b = [start[k] + (end[k] - start[k]) * t_b for k in range(3)]
                groups.setdefault(key, []).append(len(params))
                params.append((ca, sa, ox, oy, *u_axis, *v_axis, *base_a, *base_b))
                src.append(source_idx)
            if color_by_section and len(params) > first:
                rgb = self._get_section_color(self._line_section_name(source_idx))
                rgbs.extend([rgb] * (len(params) - first))
            if progress_cb is not None and total:
                pct = (idx + 1) * 100 // total
                if pct != last_pct:
                    last_pct = pct
                    progress_cb(idx + 1, total)
        if not params:
            return None

        par = np.asarray(params, dtype=np.float64)
        src = np.asarray(src, dtype=np.int32)
        inst_tpl = [None] * len(params)
        for key, ids in groups.items():
            for i in ids:
                inst_tpl[i] = templates[key]
        n_pts = np.array([t[0].shape[0] for t in inst_tpl], dtype=np.int64)
        n_conn = np.array([t[2].size for t in inst_tpl], dtype=np.int64)
        n_cells = np.array([t[3].size for t in inst_tpl], dtype=np.int64)
        pt_start = np.cumsum(n_pts) - n_pts
        conn_start = np.cumsum(n_conn) - n_conn
        cell_start = np.cumsum(n_cells) - n_cells

        points = np.empty((int(n_pts.sum()), 3), dtype=np.float64)
        conn_all = np.empty(int(n_conn.sum()), dtype=np.int64)
        sizes_all = np.empty(int(n_cells.sum()), dtype=np.int64)
        elem_all = np.empty(int(n_cells.sum()), dtype=np.int32)
        rgb_src = np.asarray(rgbs).astype(np.uint8) if color_by_section else None
        rgb_all = np.empty((int(n_cells.sum()), 3), dtype=np.uint8) if color_by_section else None
        for key, ids in groups.items():
            ids = np.asarray(ids, dtype=np.int64)
            pts2d, side, conn, sizes = templates[key]
            p = par[ids]
            ca, sa, ox, oy = p[:, 0:1], p[:, 1:2], p[:, 2:3], p[:, 3:4]
            u, v, base_a, base_b = p[:, 4:7], p[:, 7:10], p[:, 10:13], p[:, 13:16]
            x, y = pts2d[:, 0], pts2d[:, 1]
            xr = (x * ca - y * sa) + ox                     # (M, P)
            yr = (x * sa + y * ca) + oy
            base = np.where(side[None, :, None], base_b[:, None, :], base_a[:, None, :])
            pts3 = (base + xr[..., None] * u[:, None, :]) + yr[..., None] * v[:, None, :]
            points[(pt_start[ids][:, None] + np.arange(len(pts2d))).ravel()] = pts3.reshape(-1, 3)
            conn_all[(conn_start[ids][:, None] + np.arange(conn.size)).ravel()] = \
                (conn[None, :] + pt_start[ids][:, None]).ravel()
            cpos = (cell_start[ids][:, None] + np.arange(sizes.size)).ravel()
            sizes_all[cpos] = np.tile(sizes, len(ids))
            elem_all[cpos] = np.repeat(src[ids], sizes.size)
            if rgb_all is not None:
                rgb_all[cpos] = np.repeat(rgb_src[ids], sizes.size, axis=0)

        vtk_points = vtk.vtkPoints()
        vtk_points.SetData(numpy_to_vtk(points.astype(np.float32), deep=True))  # float32 comme vtkPoints par defaut
        polys = vtk.vtkCellArray()
        offsets = np.concatenate(([0], np.cumsum(sizes_all))).astype(np.int64)
        polys.SetData(numpy_to_vtkIdTypeArray(offsets, deep=True), numpy_to_vtkIdTypeArray(conn_all, deep=True))
        merged = vtk.vtkPolyData()
        merged.SetPoints(vtk_points)
        merged.SetPolys(polys)
        elem_ids = numpy_to_vtk(elem_all, deep=True, array_type=vtk.VTK_INT)
        elem_ids.SetName(self.ELEMENT_INDEX_ARRAY)
        merged.GetCellData().AddArray(elem_ids)
        if rgb_all is not None:
            colors = numpy_to_vtk(rgb_all, deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
            colors.SetName("section_colors")
            merged.GetCellData().SetScalars(colors)

        # Capuchons et parois sont construits comme des morceaux de polydata
        # distincts (points non partages, meme aux aretes communes) : sans
        # soudure, ConsistencyOn ne peut harmoniser le sens des normales qu'a
        # l'interieur de chaque morceau isole, jamais entre eux - d'ou des
        # faces noires/mal eclairees aleatoires. vtkCleanPolyData soude les
        # points geometriquement coincidents (tolerance exacte : ils viennent
        # de la meme formule to3d()) pour que chaque profil devienne un seul
        # solide connecte, sur lequel ConsistencyOn peut alors se propager
        # correctement.
        clean = vtk.vtkCleanPolyData()
        clean.SetInputData(merged)
        clean.PointMergingOn()
        clean.SetTolerance(0.0)
        clean.Update()

        normals = vtk.vtkPolyDataNormals()
        normals.SetInputConnection(clean.GetOutputPort())
        normals.ComputePointNormalsOff()
        normals.ComputeCellNormalsOn()
        normals.ConsistencyOn()
        # Pas d'AutoOrientNormalsOn : peu fiable, meme sur un solide ferme et
        # soude (verifie empiriquement - inverse parfois une face au hasard).
        # ConsistencyOn seul rend le sens uniforme sur tout le solide soude,
        # mais ce sens uniforme se trouve etre vers l'interieur (verifie
        # empiriquement) - FlipNormalsOn corrige ca globalement.
        normals.FlipNormalsOn()
        normals.SplittingOff()
        normals.Update()

        out = vtk.vtkPolyData()
        out.ShallowCopy(normals.GetOutput())
        return out

    def _build_punctual_supports_polydata(self, support_points, element_indexes=None):
        points = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        elem_ids = self._make_int_array()
        pid = 0
        size = self.support_punctual_size
        mapped_indexes = list(element_indexes or [])

        for idx, point in enumerate(support_points or []):
            if not point or len(point) != 3:
                continue
            source_idx = mapped_indexes[idx] if idx < len(mapped_indexes) else idx
            cx, cy, cz = point
            half = size * 0.5
            base_z = cz - size
            local_pts = [
                (cx - half, cy - half, base_z),
                (cx + half, cy - half, base_z),
                (cx + half, cy + half, base_z),
                (cx - half, cy + half, base_z),
                (cx, cy, cz),
            ]
            ids = []
            for pt in local_pts:
                points.InsertNextPoint(*pt)
                ids.append(pid)
                pid += 1
            edges = [
                (0, 1), (1, 2), (2, 3), (3, 0),
                (0, 4), (1, 4), (2, 4), (3, 4),
            ]
            for a, b in edges:
                line = vtk.vtkLine()
                line.GetPointIds().SetId(0, ids[a])
                line.GetPointIds().SetId(1, ids[b])
                cells.InsertNextCell(line)
                elem_ids.InsertNextValue(int(source_idx))

        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetLines(cells)
        poly.GetCellData().AddArray(elem_ids)
        return poly

    def _get_actor_polydata(self, actor):
        if actor is None or actor.GetMapper() is None:
            return None
        mapper = actor.GetMapper()
        mapper.Update()
        return mapper.GetInput()

    def _preselect_pickable(self, x: int, y: int, reach: int):
        """_pickable_actors ou chaque gros maillage de polygones est remplace par les
        seules cellules qu'un tir a moins de reach pixels de (x, y) peut toucher :
        vtkCellPicker teste sinon toutes les cellules une a une, a chaque tir."""
        camera = self.renderer.GetActiveCamera()
        width, height = self.renderer.GetSize()
        composite = camera.GetCompositeProjectionTransformMatrix(self.renderer.GetTiledAspectRatio(), -1.0, 1.0)
        matrix = np.array([[composite.GetElement(r, c) for c in range(4)] for r in range(4)])
        focal_w = abs(matrix[3, :3] @ camera.GetFocalPoint() + matrix[3, 3])
        tolerance = _PICK_TOLERANCE * math.hypot(width, height)   # pixels, a la profondeur du point focal
        result = {}
        for key, info in self._pickable_actors.items():
            result[key] = info
            actor = info["actor"]
            if actor is None or not actor.GetVisibility():
                continue
            polydata = self._get_actor_polydata(actor)
            if (polydata is None or polydata.GetNumberOfCells() <= _PRESELECT_MIN_CELLS
                    or polydata.GetNumberOfPolys() != polydata.GetNumberOfCells()):
                continue
            index = polydata.GetCellData().GetArray(self.ELEMENT_INDEX_ARRAY)
            if index is None:
                continue

            clip = vtk_to_numpy(polydata.GetPoints().GetData()) @ matrix[:, :3].T + matrix[:, 3]
            behind = clip[:, 3] <= 1e-9
            w = np.where(behind, 1.0, clip[:, 3])
            sx = (clip[:, 0] / w * 0.5 + 0.5) * width
            sy = (clip[:, 1] / w * 0.5 + 0.5) * height
            # Plus pres que le point focal, la tolerance de VTK couvre plus de pixels.
            # shortcut: marge x1,5 ; VTK accroche parfois un triangle tres allonge bien plus
            # loin du curseur (vu a 38 px), ignore ici. Elargir si un element manque au Tab.
            margin = reach + 2.0 + 1.5 * tolerance * np.maximum(1.0, focal_w / w)

            offsets = vtk_to_numpy(polydata.GetPolys().GetOffsetsArray())
            points = vtk_to_numpy(polydata.GetPolys().GetConnectivityArray())
            starts = offsets[:-1]
            near = ((np.minimum.reduceat((sx - margin)[points], starts) <= x)
                    & (np.maximum.reduceat((sx + margin)[points], starts) >= x)
                    & (np.minimum.reduceat((sy - margin)[points], starts) <= y)
                    & (np.maximum.reduceat((sy + margin)[points], starts) >= y))
            near |= np.logical_or.reduceat(behind[points], starts)

            sizes = np.diff(offsets)
            cells = vtk.vtkCellArray()
            cells.SetData(
                numpy_to_vtkIdTypeArray(np.concatenate(([0], np.cumsum(sizes[near]))).astype(np.int64), deep=1),
                numpy_to_vtkIdTypeArray(points[np.repeat(near, sizes)].astype(np.int64), deep=1),
            )
            near_index = numpy_to_vtk(vtk_to_numpy(index)[near], deep=1, array_type=index.GetDataType())
            near_index.SetName(self.ELEMENT_INDEX_ARRAY)
            subset = vtk.vtkPolyData()
            subset.SetPoints(polydata.GetPoints())
            subset.SetPolys(cells)
            subset.GetCellData().AddArray(near_index)

            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(subset)
            planes = actor.GetMapper().GetClippingPlanes()
            if planes is not None:
                mapper.SetClippingPlanes(planes)
            proxy = vtk.vtkActor()
            proxy.SetMapper(mapper)
            proxy.SetProperty(actor.GetProperty())
            result[key] = {"actor": proxy, "role": info["role"], "source": actor, "cell_ids": np.flatnonzero(near)}
        return result

    def _cell_picker(self, actors, exclude_keys):
        """(picker, acteurs testes) : cle de l'acteur -> (cle selectionnable, infos)."""
        picker = vtk.vtkCellPicker()
        picker.SetTolerance(_PICK_TOLERANCE)
        picker.PickFromListOn()
        picker.InitializePickList()

        listed = {}
        for key, info in actors.items():
            actor = info["actor"]
            if key not in (exclude_keys or ()) and actor is not None and actor.GetVisibility():
                picker.AddPickList(actor)
                listed[self._actor_key(actor)] = (key, info)
        return picker, listed

    def _element_index_at(self, actor, cell_id: int):
        polydata = self._get_actor_polydata(actor)
        arr = None if polydata is None else polydata.GetCellData().GetArray(self.ELEMENT_INDEX_ARRAY)
        if arr is None or cell_id >= arr.GetNumberOfTuples():
            return None
        return int(arr.GetTuple1(cell_id))

    def _picked_element(self, picker, listed):
        """Element sous le tir reussi du picker, None si la cellule n'en designe aucun."""
        actor = picker.GetActor()
        cell_id = int(picker.GetCellId())
        if actor is None or cell_id < 0:
            return None
        found = listed.get(self._actor_key(actor))
        if not found:
            return None
        element_index = self._element_index_at(actor, cell_id)
        if element_index is None:
            return None
        actor_key, info = found
        if "source" in info:   # maillage reduit : revenir a l'acteur et a la cellule d'origine
            actor, cell_id = info["source"], int(info["cell_ids"][cell_id])
        return {"role": info["role"], "index": element_index, "actor": actor, "cell_id": cell_id, "key": actor_key}

    def _get_pick_hit(self, x: int, y: int, exclude_keys=None, actors=None):
        picker, listed = self._cell_picker(self._pickable_actors if actors is None else actors, exclude_keys)
        if not listed or not picker.Pick(x, y, 0, self.renderer):
            return None
        hit = self._picked_element(picker, listed)
        pos = picker.GetPickPosition()
        if hit is None or not self._clip.accepts_point(pos):
            return None
        cam = self.renderer.GetActiveCamera().GetPosition()
        depth = sum((p - c) ** 2 for p, c in zip(pos, cam))
        return {**hit, "depth": depth, "pos": pos}

    def _get_pick_hit_stack(self, x: int, y: int, max_layers: int = 12, actors=None):
        """Pick avant-vers-arrière : renvoie tous les éléments sous le pixel,
        du plus proche au plus lointain, en retirant l'acteur touché entre
        chaque passe. Permet d'atteindre un élément masqué par une face
        surfacique."""
        hits = []
        exclude = set()
        for _ in range(max_layers):
            hit = self._get_pick_hit(x, y, exclude_keys=exclude, actors=actors)
            if hit is None:
                break
            hits.append(hit)
            exclude.add(hit["key"])
        return hits

    def _ray_hits(self, x: int, y: int, peel: bool):
        """((dx, dy), touche) pour chaque tir ; en mode peel, le tir central
        traverse les elements empiles."""
        actors = self._preselect_pickable(x, y, max(abs(v) for offset in _PICK_OFFSETS for v in offset))
        for offset in _PICK_OFFSETS:
            if peel and offset == (0, 0):
                for hit in self._get_pick_hit_stack(x, y, actors=actors):
                    yield offset, hit
            else:
                yield offset, self._get_pick_hit(x + offset[0], y + offset[1], actors=actors)

    def _pick_selection_candidates(self, x: int, y: int):
        peel = self._display_mode in ("hidden_faces", "wire_hidden", "profiles_hidden", "profiles_wire")
        results = _nearest_hits(self._ray_hits(x, y, peel))
        order = ("distance2", "depth", "role", "index") if peel else ("distance2", "role", "index")
        results.sort(key=lambda item: tuple(item[name] for name in order))
        for index in self._anomaly_overlay.pick(x, y):
            results.append({"role": "anomaly", "index": int(index), "depth": 0.0, "distance2": 0})
        return results

    def _clear_selection_overlay(self):
        for actor in list(self._selection_overlay_actors):
            self._remove_actor(actor)
        self._selection_overlay_actors = []

    def _selected_role_visible(self, role: str, face: bool = False):
        mode = self._display_mode
        show_faces = mode in ("hidden_faces", "wire_hidden", "full") or mode in _PROFILE_MODES
        show_planar_wire = mode in ("wireframe", "wire_hidden")
        if role == "lines":
            return self._show_lines
        if role == "planars":
            return self._show_planars and (show_faces if face else show_planar_wire)
        if role == "load_areas":
            return self._show_load_areas and (show_faces if face else show_planar_wire)
        if role == "support_punctual":
            return self._show_support_punctual
        if role == "support_linear":
            return self._show_support_linear
        if role == "support_planar":
            return self._show_support_planar and (show_faces if face else show_planar_wire)
        if role == "punctual_load":
            return self._show_punctual_loads
        if role == "linear_load":
            return self._show_linear_loads
        if role == "planar_load":
            return self._show_planar_loads
        return True

    # Role -> (methode qui construit son recouvrement, cle des donnees du modele)
    _SELECTION_OVERLAYS = {
        "lines": ("_line_selection_overlay", "lines"),
        "planars": ("_planar_selection_overlay", "planars"),
        "load_areas": ("_area_selection_overlay", "load_areas"),
        "support_planar": ("_area_selection_overlay", "planar_supports"),
        "support_punctual": ("_support_point_selection_overlay", "punctual_supports"),
        "support_linear": ("_support_line_selection_overlay", "linear_supports"),
        "punctual_load": ("_load_selection_overlay", None),
        "linear_load": ("_load_selection_overlay", None),
        "planar_load": ("_load_selection_overlay", None),
    }

    def _make_selection_overlay_actors(self, role: str, index: int):
        method_name, data_key = self._SELECTION_OVERLAYS.get(role, (None, None))
        if method_name is None:
            return []
        if data_key is not None:
            items = self._model_data.get(data_key, [])
            if not 0 <= index < len(items):
                return []
            target = items[index]
        else:
            target = role
        line_width = max(self.selection_line_width, self._style_for_role(role)[1] + 1.0)
        return [actor for actor in getattr(self, method_name)(target, index, line_width) if actor]

    def _selection_wire(self, polydata, line_width):
        return self._make_wire_actor(polydata, self.selection_color, line_width)

    def _selection_face(self, polydata):
        return self._make_surface_actor(polydata, self.selection_color, max(0.18, 0.30 * self._transparency_factor()))

    def _selection_outline(self, item, line_width):
        loop = {"outer": item.get("outer"), "openings": item.get("openings", [])}
        return self._selection_wire(self._build_loops_wire_polydata([loop], openings=False), line_width)

    def _line_selection_overlay(self, line, index, line_width):
        # En mode profils la selection est rendue en recolorant les cellules
        # de _profiles_actor (cf. _rebuild_profiles_actor), pas par un overlay.
        if self._display_mode in _PROFILE_MODES:
            return []
        return [self._selection_wire(self._build_lines_polydata([line], include_section_colors=False), line_width)]

    def _planar_selection_overlay(self, item, index, line_width):
        openings = {"outer": [], "openings": item.get("openings", [])}
        opening_actor = self._selection_wire(self._build_loops_wire_polydata([openings], openings=True), line_width)
        face_actor = self._selection_face(self._planar_selection_face_polydata(item, index))
        if face_actor:
            # Le recouvrement est geometriquement coincident avec la
            # face de base (plate, ou solide epaissi) : sans decalage,
            # le z-fighting le fait perdre a la face de base et le
            # recouvrement devient invisible - surtout marque quand la
            # surface est quasi perpendiculaire a la camera (ex: une
            # toiture vue de dessus, contrairement a un mur vu de biais).
            face_actor.GetMapper().SetResolveCoincidentTopologyToPolygonOffset()
            face_actor.GetMapper().SetRelativeCoincidentTopologyPolygonOffsetParameters(-4, -4)
        return [self._selection_outline(item, line_width), opening_actor, face_actor]

    def _planar_selection_face_polydata(self, item, index):
        if not (self._planar_thickness_enabled and self._display_mode in _PROFILE_MODES):
            return self._build_faces_polydata([item])
        # Le recouvrement de selection doit suivre la meme geometrie
        # (solide epaissi) que _planar_faces_actor, sinon une face
        # plate au plan de reference se retrouve enterree a
        # l'interieur du solide opaque et devient invisible.
        thicknesses = self._model_data.get("planar_thicknesses", []) or []
        eccentricities = self._model_data.get("planar_eccentricities", []) or []
        thickness = float(thicknesses[index]) if index < len(thicknesses) else 0.0
        eccentricity = float(eccentricities[index]) if index < len(eccentricities) else 0.0
        return self._build_planar_thickness_polydata([item], [thickness], [eccentricity])

    def _area_selection_overlay(self, item, index, line_width):
        """Parois et appuis surfaciques : contour et face."""
        return [self._selection_outline(item, line_width), self._selection_face(self._build_faces_polydata([item]))]

    def _support_point_selection_overlay(self, point, index, line_width):
        return [self._selection_wire(self._build_punctual_supports_polydata([point]), line_width)]

    def _support_line_selection_overlay(self, line, index, line_width):
        return [self._selection_wire(self._build_lines_polydata([line]), line_width)]

    def _load_selection_overlay(self, role, index, line_width):
        # Charge redessinee en couleur de selection, normalisee sur les charges
        # actives (meme filtre de cas) pour coincider avec la charge affichee
        kind = role[:-len("_load")]
        loads = getattr(self, f"_{kind}_load_data")
        if not 0 <= index < len(loads):
            return []
        case = getattr(self, f"_{kind}_load_case_filter")
        active = [ld for ld in loads if case is None or ld.get("load_case_eid") in case]
        extra = {} if kind == "punctual" else {"global_data": loads}
        actor_pairs = getattr(self, f"_build_{kind}_load_actors")(
            [loads[index]],
            self.effective_load_scale(kind),
            self.selection_color,
            line_width=max(line_width, getattr(self, f"{kind}_load_line_width") + 1.0),
            norm_loads=active,
            **extra,
        )
        return [actor for actor, _ in actor_pairs]

    def _refresh_selection_overlay(self):
        self._clear_selection_overlay()
        for item in self._selected_items:
            overlays = self._make_selection_overlay_actors(item["role"], item["index"])
            for actor in overlays:
                self.renderer.AddActor(actor)
                self._actors.append(actor)
                self._clip.apply_to_actor(actor)
                self._selection_overlay_actors.append(actor)
        # En mode profils : recolorer (echange de scalaires, sans reconstruction).
        if self._display_mode in _PROFILE_MODES:
            self._apply_profiles_selection_colors()
        self._apply_visibility_state()

    def _orient_diagram_label(self, actor):
        """Place le texte d'une etiquette de diagramme vers l'exterieur, cote
        ecran : un vtkBillboardTextActor3D dessine son texte au-dessus de
        l'ancre et centre, ce qui recouvre le diagramme quand l'etiquette est
        en dessous ou sur le cote."""
        outward = getattr(actor, "_diagram_outward", None)
        if outward is None or self.renderer is None:
            return

        def to_display(point):
            self.renderer.SetWorldPoint(point[0], point[1], point[2], 1.0)
            self.renderer.WorldToDisplay()
            d = self.renderer.GetDisplayPoint()
            return d[0], d[1]

        pos = actor.GetPosition()
        x0, y0 = to_display(pos)
        x1, y1 = to_display((pos[0] + outward[0], pos[1] + outward[1], pos[2] + outward[2]))
        dx, dy = x1 - x0, y1 - y0
        tangent = getattr(actor, "_diagram_tangent", None)
        if tangent is not None:
            # Au point extreme la courbe est tangente a l'axe de l'element : on
            # ne garde de la direction "exterieure" que sa part perpendiculaire a
            # cette tangente (a l'ecran), pour que le texte reste du bon cote.
            tx, ty = to_display((pos[0] + tangent[0], pos[1] + tangent[1], pos[2] + tangent[2]))
            tx, ty = tx - x0, ty - y0
            tnorm = math.hypot(tx, ty)
            if tnorm > 1e-6:
                tx, ty = tx / tnorm, ty / tnorm
                along = dx * tx + dy * ty
                px, py = dx - along * tx, dy - along * ty
                if math.hypot(px, py) > 1e-6 * max(1.0, math.hypot(dx, dy)):
                    dx, dy = px, py
        tp = actor.GetTextProperty()
        if math.hypot(dx, dy) < 1e-6:
            dx, dy = 0.0, 1.0
        # Le texte est ancre par son coin le plus proche du diagramme : la boite
        # reste entierement dans le quadrant "exterieur", meme quand la courbe
        # est oblique a l'ecran.
        if abs(dx) > 0.3 * abs(dy):
            tp.SetJustificationToLeft() if dx > 0 else tp.SetJustificationToRight()
        else:
            tp.SetJustificationToCentered()
        if abs(dy) > 0.3 * abs(dx):
            tp.SetVerticalJustificationToBottom() if dy >= 0 else tp.SetVerticalJustificationToTop()
        else:
            tp.SetVerticalJustificationToCentered()

    def _on_camera_orient_labels(self, obj, event):
        for actor in self._diagram_label_actors:
            self._orient_diagram_label(actor)

    def clear_result_diagram(self):
        for actor in list(self._diagram_overlay_actors):
            self._remove_actor(actor)
        self._diagram_overlay_actors = []
        self._diagram_label_actors = []
        if hasattr(self, "render_window") and self.render_window is not None:
            self.render_window.Render()

    @staticmethod
    def _diagram_value_to_color(value: float, min_val: float, max_val: float):
        """Mappe une valeur scalaire vers une couleur style Advance Design.

        Bleu foncé = valeur minimale du diagramme (quel que soit son signe)
        Rouge      = valeur maximale du diagramme (quel que soit son signe)

        Ainsi un diagramme entièrement positif aura quand même son min en bleu
        et son max en rouge.
        """
        # Palette : bleu foncé → bleu clair → cyan → vert → jaune → orange → rouge
        stops = [
            (0.0, (0.0,  0.0,  0.55)),
            (0.2, (0.0,  0.50, 1.0)),
            (0.4, (0.0,  0.85, 0.85)),
            (0.5, (0.30, 0.85, 0.30)),
            (0.6, (1.0,  0.85, 0.0)),
            (0.8, (1.0,  0.45, 0.0)),
            (1.0, (0.85, 0.0,  0.0)),
        ]
        span = max_val - min_val
        if span < 1e-12:
            # Toutes les valeurs identiques → couleur médiane (vert)
            return (0.30, 0.85, 0.30)
        t = max(0.0, min(1.0, (value - min_val) / span))
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                alpha = (t - t0) / (t1 - t0) if (t1 - t0) > 1e-12 else 0.0
                return (
                    c0[0] + alpha * (c1[0] - c0[0]),
                    c0[1] + alpha * (c1[1] - c0[1]),
                    c0[2] + alpha * (c1[2] - c0[2]),
                )
        return stops[-1][1]

    def _add_diagram_label(self, sample, color, geometry: _DiagramGeometry, unit, decimals):
        """Etiquette de valeur posee juste au-dela de la pointe, cote exterieur du diagramme."""
        value = sample["value"]
        sign = 1.0 if value >= 0.0 else -1.0
        offset = max(0.03, geometry.scale_height * 0.06) * sign
        normal = geometry.normal
        actor = vtkBillboardTextActor3D()
        actor.SetInput(_format_diagram_value(value, decimals, unit))
        actor.SetPosition(*(float(sample["tip"][i]) + normal[i] * offset for i in range(3)))
        text_prop = actor.GetTextProperty()
        text_prop.SetFontSize(16)
        text_prop.BoldOn()
        _cfg.apply_vtk_font(text_prop)
        is_dark_theme = tuple(_cfg.VTK_BG) == tuple(_cfg._DARK_VTK_BG)
        text_prop.SetColor(*((1.0, 1.0, 1.0) if is_dark_theme else color))
        actor._diagram_original_color = tuple(color)
        actor._diagram_outward = (normal[0] * sign, normal[1] * sign, normal[2] * sign)
        actor._diagram_tangent = geometry.u
        self._orient_diagram_label(actor)
        actor.PickableOff()
        return self._add_actor(actor)

    def _build_linear_diagram_actors(self, line_points, series, title: str = "", line_property: dict = None, unit: str = "", decimals=None):
        """Construit et ajoute au renderer les acteurs VTK d'un diagramme filaire.

        Retourne la liste des acteurs créés (overlay + labels), sans toucher aux
        listes _diagram_overlay_actors / _diagram_label_actors existantes.
        Cela permet d'appeler cette méthode de manière additive.
        """
        geometry = _linear_diagram_geometry(
            line_points, series, title, line_property, getattr(self, "_linear_result_scale_factor", 1.0))
        if geometry is None:
            return []
        samples = geometry.samples

        def color_of(value):
            return self._diagram_value_to_color(value, geometry.min_val, geometry.max_val)

        def rgb_of(value):
            r, g, b = color_of(value)
            return int(r * 255), int(g * 255), int(b * 255)

        fill_actor = _diagram_colored_actor(_diagram_fill(samples, rgb_of), opacity=0.82, use_point_colors=True)
        fill_actor.GetProperty().SetRepresentationToSurface()
        fill_actor.GetProperty().LightingOff()
        stems_actor = _diagram_colored_actor(_diagram_stems(samples, rgb_of), line_width=1.2)
        baseline_actor = self._make_wire_actor(
            _diagram_polyline([sample["base"] for sample in samples]), (0.35, 0.35, 0.35), 1.5)
        diagram_actor = self._make_wire_actor(
            _diagram_polyline([sample["tip"] for sample in samples]), (0.10, 0.10, 0.10), max(1.5, self.linear_line_width))
        baseline_actor.PickableOff()
        diagram_actor.PickableOff()
        actors = [self._add_actor(actor) for actor in (fill_actor, stems_actor, baseline_actor, diagram_actor)]

        labels = [
            self._add_diagram_label(sample, color or color_of(sample["value"]), geometry, unit, decimals)
            for sample, color in _diagram_label_samples(samples)
        ]
        # Enregistrer les labels dans la liste officielle (pour apply_theme, etc.)
        self._diagram_label_actors.extend(labels)
        return actors + labels

    def set_linear_result_diagram(self, line_points, series, title: str = "", line_property: dict = None, unit: str = "", decimals=None):
        """Remplace le diagramme courant (clear + reconstruction d'un seul élément)."""
        self.clear_result_diagram()
        actors = self._build_linear_diagram_actors(line_points, series, title, line_property, unit=unit, decimals=decimals)
        self._diagram_overlay_actors = actors
        self.render_window.Render()

    def add_linear_result_diagram(self, line_points, series, title: str = "", line_property: dict = None, unit: str = "", decimals=None):
        """Ajoute un diagramme filaire SANS effacer les diagrammes existants.

        Utilisé pour la sélection multiple de filaires : chaque filaire est
        chargé séquentiellement et superposé dans la vue.
        Les acteurs sont ajoutés directement au renderer, puis enregistrés
        dans _diagram_overlay_actors pour que clear_result_diagram() les retire.
        """
        actors = self._build_linear_diagram_actors(line_points, series, title, line_property, unit=unit, decimals=decimals)
        self._diagram_overlay_actors.extend(actors)
        self.render_window.Render()

    def clear_selection(self):
        self._selected_item = None
        self._selected_items = []
        self._selection_candidates = []
        self._selection_candidate_keys = []
        self._selection_cycle_index = -1
        self.selectionChanged.emit([])
        self._refresh_selection_overlay()

    def set_selection_style(self, selection_color, selection_line_width: float):
        self.selection_color = tuple(float(v) for v in selection_color)
        self.selection_line_width = max(0.1, float(selection_line_width))
        self._refresh_selection_overlay()

    def _select_item(self, role: str, index: int, additive: bool = False):
        """Sélectionne un élément. Si additive=True (Ctrl), ajoute/retire de la sélection."""
        if role == "anomaly":
            return self.select_anomaly(int(index))
        new_item = {"role": role, "index": int(index)}
        key = (role, int(index))
        if additive:
            existing_keys = [(item["role"], item["index"]) for item in self._selected_items]
            if key in existing_keys:
                # Retirer l'item de la sélection
                self._selected_items = [it for it in self._selected_items if (it["role"], it["index"]) != key]
            else:
                self._selected_items.append(new_item)
        else:
            self._selected_items = [new_item]
        # _selected_item = premier item pour compatibilité
        self._selected_item = self._selected_items[0] if self._selected_items else None
        self.selectionChanged.emit(list(self._selected_items))
        self._refresh_selection_overlay()
        return True

    def _cycle_selection(self, additive: bool = False):
        """Tab : passe a l'element suivant sous le curseur (Ctrl+Tab : ajoute a la selection)."""
        if self._window_select_mode or self._zoom_window_mode:
            return
        x, y = self.interactor.GetEventPosition()
        candidates = self._pick_selection_candidates(x, y)
        if not candidates:
            return
        candidate_keys = [(c["role"], int(c["index"])) for c in candidates]
        if not additive and candidate_keys == self._selection_candidate_keys:
            self._selection_cycle_index = (self._selection_cycle_index + 1) % len(candidates)
        else:
            self._selection_candidates = candidates
            self._selection_candidate_keys = candidate_keys
            self._selection_cycle_index = 0
        selected = candidates[self._selection_cycle_index]
        self._select_item(selected["role"], selected["index"], additive=additive)

    def _on_right_button_press(self, obj, event):
        if self._flight.active:
            self._flight.on_right_button_press()
            return
        if self._window_select_mode:
            self.set_window_select_mode(False)   # clic droit = annuler
            return
        if self._zoom_window_mode:
            self.set_zoom_window_mode(False)     # clic droit = annuler
            return
        self.vtk_widget.setFocus()
        self.contextMenuRequested.emit()

    def _on_right_button_release(self, obj, event):
        if self._flight.active:
            self._flight.on_right_button_release()

    def _on_clip_box_changed(self, box):
        self._minimap.set_clip_footprint(box, self._clip.box_color)
        self._measure.invalidate()

    def _on_left_button_press(self, obj, event):
        if self._clip.on_left_press(*self.interactor.GetEventPosition()):
            self.vtk_widget.setFocus()
            self.interactor.GetCommand(self._left_press_tag).SetAbortFlag(1)
            return
        self.vtk_widget.setFocus()
        x, y = self.interactor.GetEventPosition()
        if self._measure.mode:
            self._measure_press = (x, y)
            self.interactor_style.OnLeftButtonDown()  # l'orbite reste possible
            return
        if self._window_select_mode or self._zoom_window_mode:
            self._on_rectangle_click((x, y))
        else:
            self._on_selection_press(x, y)

    def _on_rectangle_click(self, point):
        """Selection ou zoom fenetre : point 1, puis point 2 -> action et fin du mode."""
        self._left_press_pos = None         # neutralise _on_left_button_release
        selecting = self._window_select_mode
        first_attr = "_win_pt1" if selecting else "_zoom_win_pt1"
        first = getattr(self, first_attr)
        if first is None:
            setattr(self, first_attr, point)
        elif selecting:
            self._window_select_from_rect(first, point, bool(self.interactor.GetControlKey()))
            self.set_window_select_mode(False)
        else:
            self._zoom_to_rect(first, point)
            self.set_zoom_window_mode(False)

    def _on_selection_press(self, x: int, y: int):
        ctrl = bool(self.interactor.GetControlKey())
        self._left_press_pos = (x, y)
        self._left_press_ctrl = ctrl
        candidates = self._pick_selection_candidates(x, y)
        if candidates:
            self._selection_candidates = candidates
            self._selection_candidate_keys = [(c["role"], int(c["index"])) for c in candidates]
            self._selection_cycle_index = 0
            selected = candidates[0]
            self._select_item(selected["role"], selected["index"], additive=ctrl)
            self._left_press_pos = None   # deja pointe : inutile de recommencer au relachement
            return
        # Zone vide : ne pas déselectionner ici — attendre le release
        # pour distinguer clic simple (déselectionner) de glisser (orbite).
        # En mode Navigation, interactor_style (orbite) est detache de
        # l'interactor (GetInteractor() renvoie None) : l'appeler plante VTK
        # (deref C++ d'un pointeur nul). L'orbite n'a de toute facon aucun
        # sens pendant le vol, la camera etant deja pilotee par ce mode.
        if not self._flight.active:
            self.interactor_style.OnLeftButtonDown()

    def _on_left_button_release(self, obj, event):
        if self._clip.on_left_release():
            return
        if self._window_select_mode or self._zoom_window_mode:
            return
        x, y = self.interactor.GetEventPosition()
        if self._measure.mode and self._measure_press:
            self._release_measure(x, y)
        else:
            self._release_selection(x, y)

    @staticmethod
    def _is_stationary(press_pos, x, y) -> bool:
        """Clic (et non glisser) : le pointeur a bouge d'au plus 3 px depuis l'appui."""
        return abs(x - press_pos[0]) <= 3 and abs(y - press_pos[1]) <= 3

    def _release_measure(self, x: int, y: int):
        press_pos, self._measure_press = self._measure_press, None
        if self._is_stationary(press_pos, x, y):
            self._measure.on_click(x, y)

    def _release_selection(self, x: int, y: int):
        press_pos, self._left_press_pos = self._left_press_pos, None
        if press_pos is None:
            return
        if self._is_stationary(press_pos, x, y) and not self._left_press_ctrl:
            # Clic dans zone vide sans Ctrl et sans mouvement → déselectionner
            candidates = self._pick_selection_candidates(x, y)
            if not candidates:
                self.clear_selection()

    def _on_clip_mouse_move(self, obj, event):
        x, y = self.interactor.GetEventPosition()
        self._clip.on_mouse_move(x, y)
        hovering = self._clip.hover_key is not None
        if hovering != self._clip_hover_cursor:
            self._clip_hover_cursor = hovering
            if hovering:
                self.vtk_widget.setCursor(Qt.PointingHandCursor)
            else:
                self.vtk_widget.unsetCursor()

    def _on_key_press(self, obj, event):
        key = self.interactor.GetKeySym() if self.interactor is not None else ""
        if self._flight.active:
            self._flight.on_key_press(key)
            return
        if key in ("Escape", "escape"):
            if self._measure.mode:
                self.set_measure_mode(None)
                return
            if self._window_select_mode:
                self.set_window_select_mode(False)
                return
            if self._zoom_window_mode:
                self.set_zoom_window_mode(False)
                return
            self.clear_selection()
            return

    def _on_key_release(self, obj, event):
        if not self._flight.active:
            return
        key = self.interactor.GetKeySym() if self.interactor is not None else ""
        self._flight.on_key_release(key)

    def _ensure_plain_style(self):
        """Cree paresseusement le style d'interaction neutre partage par les
        modes selection-fenetre / zoom-fenetre / Navigation. L'observateur
        CharEvent no-op empeche vtkInteractorStyleUser d'executer ses
        raccourcis clavier VTK par defaut (w/s changent la representation
        des acteurs, q/e emettent ExitEvent), qui corrompraient le rendu."""
        if self._plain_style is None:
            self._plain_style = vtk.vtkInteractorStyleUser()
            self._plain_style.SetDefaultRenderer(self.renderer)
            self._plain_style.AddObserver("CharEvent", lambda o, e: None)
        return self._plain_style

    def set_window_select_mode(self, active: bool):
        """Active/desactive la selection par fenetre : clic point 1, deplacement
        (rectangle pointille), clic point 2 -> selection puis fin du mode.
        gauche->droite : entites entierement comprises.
        droite->gauche : entites comprises + intersectees."""
        self._set_rect_mode("_window_select_mode", "_win_pt1", active, self.windowSelectModeChanged)

    def _set_rect_mode(self, mode_attr: str, point_attr: str, active, changed_signal):
        """Active/desactive un mode "rectangle" (selection ou zoom fenetre) ; les
        deux modes et le mode vol s'excluent."""
        active = bool(active)
        if active == getattr(self, mode_attr):
            return
        if active:
            self.set_measure_mode(None)
            for other_attr, set_other in (("_window_select_mode", self.set_window_select_mode),
                                          ("_zoom_window_mode", self.set_zoom_window_mode)):
                if other_attr != mode_attr and getattr(self, other_attr):
                    set_other(False)
            if self._flight.active:
                self.set_flight_mode(False)
        setattr(self, mode_attr, active)
        setattr(self, point_attr, None)
        if active:
            self.interactor.SetInteractorStyle(self._ensure_plain_style())
            self.vtk_widget.setCursor(Qt.CrossCursor)
        else:
            self.interactor.SetInteractorStyle(self.interactor_style)
            self.vtk_widget.unsetCursor()
            self._hide_window_rect()
        changed_signal.emit(active)

    def set_measure_mode(self, mode):
        """Active l'outil de mesure ("distance" ou "angle") ; None le coupe. Exclusif
        avec selection fenetre, zoom fenetre et vol."""
        mode = mode or None
        if mode == self._measure.mode:
            return
        if mode:
            self.set_window_select_mode(False)
            self.set_zoom_window_mode(False)
            self.set_flight_mode(False)
        self._measure_press = None
        self._measure.set_mode(mode)
        if mode:
            self.vtk_widget.setFocus()  # pour que Echap marche juste apres le clic ruban
            self.vtk_widget.setCursor(Qt.CrossCursor)
        else:
            self.vtk_widget.unsetCursor()
        self.measureModeChanged.emit(mode or "")

    def _on_measure_mouse_move(self, obj, event):
        if self._measure.mode:
            self._measure.on_mouse_move(*self.interactor.GetEventPosition())

    def _on_flight_mouse_move(self, obj, event):
        if not self._flight.active:
            return
        self._flight.on_mouse_move()

    def _on_window_select_mouse_move(self, obj, event):
        if self._window_select_mode:
            pt1 = self._win_pt1
        elif self._zoom_window_mode:
            pt1 = self._zoom_win_pt1
        else:
            return
        if pt1 is None:
            return
        x, y = self.interactor.GetEventPosition()
        self._update_window_rect(pt1, (x, y))

    def set_zoom_window_mode(self, active: bool):
        """Active/desactive le zoom fenetre : clic point 1, deplacement (rectangle
        pointille), clic point 2 -> recadrage camera sur le rectangle puis fin
        du mode."""
        self._set_rect_mode("_zoom_window_mode", "_zoom_win_pt1", active, self.zoomWindowModeChanged)

    def _rect_depth(self, x0, y0, x1, y1):
        """Profondeur ecran mediane de la geometrie dessinee dans le rectangle, None
        si rien. Le fond vaut 1 et les surcouches 2D (texte, rectangle pointille) 0 ;
        le repere d'angle a son propre tampon de profondeur."""
        width, height = self.render_window.GetSize()
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(width - 1, int(x1)), min(height - 1, int(y1))
        if x1 < x0 or y1 < y0:
            return None
        buffer = vtk.vtkFloatArray()
        self.render_window.GetZbufferData(x0, y0, x1, y1, buffer)
        z = vtk_to_numpy(buffer).reshape(y1 - y0 + 1, x1 - x0 + 1).copy()
        widget = self.orientation_widget
        if widget is not None and widget.GetEnabled():
            vx0, vy0, vx1, vy1 = widget.GetViewport()
            z[max(0, int(vy0 * height) - y0):max(0, math.ceil(vy1 * height) + 1 - y0),
              max(0, int(vx0 * width) - x0):max(0, math.ceil(vx1 * width) + 1 - x0)] = 1.0
        drawn = z[(z > 0.0) & (z < 1.0)]
        return float(np.median(drawn)) if drawn.size else None

    def _display_depth(self, point) -> float:
        self.renderer.SetWorldPoint(point[0], point[1], point[2], 1.0)
        self.renderer.WorldToDisplay()
        return self.renderer.GetDisplayPoint()[2]

    def _unproject(self, x: float, y: float, depth: float):
        self.renderer.SetDisplayPoint(float(x), float(y), depth)
        self.renderer.DisplayToWorld()
        wx, wy, wz, ww = self.renderer.GetWorldPoint()
        if ww != 0.0:
            wx, wy, wz = wx / ww, wy / ww, wz / ww
        return wx, wy, wz

    def _zoom_target_depth(self, x0, y0, x1, y1) -> float:
        """Profondeur ecran visee par le zoom : celle du point focal, ou en perspective
        (decalage et echelle en dependent) celle de la geometrie du rectangle."""
        camera = self.renderer.GetActiveCamera()
        if not camera.GetParallelProjection():
            drawn = self._rect_depth(x0, y0, x1, y1)
            if drawn is not None:
                return drawn
            # Les faces translucides n'ecrivent pas de profondeur : pointer au centre.
            hit = self._get_pick_hit(round((x0 + x1) / 2.0), round((y0 + y1) / 2.0))
            if hit is not None:
                return self._display_depth(hit["pos"])
        return self._display_depth(camera.GetFocalPoint())

    def _apply_zoom_factor(self, factor: float):
        camera = self.renderer.GetActiveCamera()
        if camera.GetParallelProjection():
            camera.Zoom(factor)
            return
        # Pas plus pres que 0,5 % de la taille de la scene : le plan proche (~0,1 %
        # du plan lointain) couperait la zone visee.
        bounds = self.renderer.ComputeVisiblePropBounds()
        closest = max(0.005 * math.dist(bounds[0::2], bounds[1::2]), 1e-6)
        camera.Dolly(min(factor, max(1.0, camera.GetDistance() / closest)))

    def _zoom_to_rect(self, p0, p1):
        """Recadre la camera sur le rectangle ecran (p0, p1). Portage de la
        logique caméra de vtkInteractorStyleRubberBandZoom : translation pour
        amener le centre du rectangle au centre de la vue, puis facteur de zoom."""
        x0, x1 = sorted((p0[0], p1[0]))
        y0, y1 = sorted((p0[1], p1[1]))
        w = x1 - x0
        h = y1 - y0
        if w < 3 and h < 3:
            return
        ren = self.renderer
        cam = ren.GetActiveCamera()
        size = ren.GetSize()
        if min(size) <= 0:
            return

        pos = cam.GetPosition()
        depth = self._zoom_target_depth(x0, y0, x1, y1)
        wr = self._unproject((x0 + x1) / 2.0, (y0 + y1) / 2.0, depth)
        wc = self._unproject(size[0] / 2.0, size[1] / 2.0, depth)
        # Point focal a la profondeur visee : Dolly(factor) agrandit alors d'exactement factor.
        cam.SetFocalPoint(*wr)
        cam.SetPosition(*(p + r - c for p, r, c in zip(pos, wr, wc)))

        self._apply_zoom_factor(min(size[0] / max(w, 1), size[1] / max(h, 1)))   # tout le rectangle reste visible
        ren.ResetCameraClippingRange()
        self.render_window.Render()
        self._update_view_overlay()

    def _ensure_window_rect_actor(self):
        if self._window_rect_actor is not None:
            return
        pts = vtk.vtkPoints()
        pts.SetNumberOfPoints(4)
        lines = vtk.vtkCellArray()
        lines.InsertNextCell(5)
        for i in (0, 1, 2, 3, 0):
            lines.InsertCellPoint(i)
        pd = vtk.vtkPolyData()
        pd.SetPoints(pts)
        pd.SetLines(lines)
        coord = vtk.vtkCoordinate()
        coord.SetCoordinateSystemToDisplay()
        mapper = vtk.vtkPolyDataMapper2D()
        mapper.SetInputData(pd)
        mapper.SetTransformCoordinate(coord)
        actor = vtk.vtkActor2D()
        actor.SetMapper(mapper)
        actor.SetPickable(False)
        actor.SetVisibility(False)
        prop = actor.GetProperty()
        is_dark = tuple(_cfg.VTK_BG) == tuple(_cfg._DARK_VTK_BG)
        prop.SetColor(*((0.95, 0.95, 0.95) if is_dark else (0.10, 0.10, 0.10)))
        prop.SetLineWidth(1.0)
        # ponytail: pointilles via vtkProperty2D ; trait plein si le backend GL
        # ignore le stipple.
        prop.SetLineStipplePattern(0xF0F0)
        prop.SetLineStippleRepeatFactor(1)
        self._window_rect_pd = pd
        self._window_rect_actor = actor
        self.renderer.AddViewProp(actor)

    def _update_window_rect(self, p1, p2):
        self._ensure_window_rect_actor()
        (x1, y1), (x2, y2) = p1, p2
        pts = self._window_rect_pd.GetPoints()
        pts.SetPoint(0, x1, y1, 0.0)
        pts.SetPoint(1, x2, y1, 0.0)
        pts.SetPoint(2, x2, y2, 0.0)
        pts.SetPoint(3, x1, y2, 0.0)
        pts.Modified()
        self._window_rect_pd.Modified()
        self._window_rect_actor.SetVisibility(True)
        self.render_window.Render()

    def _hide_window_rect(self):
        if self._window_rect_actor is not None and self._window_rect_actor.GetVisibility():
            self._window_rect_actor.SetVisibility(False)
            self.render_window.Render()

    def _visible_pickable_cells(self):
        """(role, index d'element, points()) des cellules des acteurs pickables visibles ;
        points() lit les points monde de la cellule a la demande."""
        for info in self._pickable_actors.values():
            actor = info["actor"]
            if actor is None or not actor.GetVisibility():
                continue
            pd = self._get_actor_polydata(actor)
            if pd is None:
                continue
            arr = pd.GetCellData().GetArray(self.ELEMENT_INDEX_ARRAY)
            pts = pd.GetPoints()
            if arr is None or pts is None:
                continue
            for cid in range(pd.GetNumberOfCells()):
                yield info["role"], int(arr.GetTuple1(cid)), partial(_cell_points, pd, pts, cid)

    def _screen_projector(self):
        """Fonction point monde -> point ecran (None derriere la camera), None sans camera."""
        cam = self.renderer.GetActiveCamera()
        if cam is None:
            return None
        w, h = self.renderer.GetSize()
        m = cam.GetCompositeProjectionTransformMatrix(self.renderer.GetTiledAspectRatio(), -1.0, 1.0)

        def project(pt):
            o = m.MultiplyPoint((pt[0], pt[1], pt[2], 1.0))
            if abs(o[3]) < 1e-9:
                return None
            return ((o[0] / o[3] * 0.5 + 0.5) * w, (o[1] / o[3] * 0.5 + 0.5) * h)

        return project

    def _projected_pickable_cells(self, project):
        """(cle, points ecran ou None, cellule fermee) des parties visibles (boite de coupe)."""
        # shortcut: boucle python O(cellules) par selection-fenetre ; OK jusqu'a ~100k
        # cellules. Passer a vtk.util.numpy_support (projection vectorisee) au-dela.
        for role, index, points in self._visible_pickable_cells():
            world = self._clip.visible_part(points())
            if not world:
                continue
            screen = [project(pt) for pt in world]
            closed = len(world) >= 3 and role in _FACE_ROLES
            yield (role, index), (None if None in screen else screen), closed

    def _window_select_from_rect(self, p0, p1, additive):
        x0, x1 = sorted((p0[0], p1[0]))
        y0, y1 = sorted((p0[1], p1[1]))

        # Rectangle degenere (simple clic) -> picking ponctuel classique.
        if (x1 - x0) < 3 and (y1 - y0) < 3:
            cands = self._pick_selection_candidates(int(round(p1[0])), int(round(p1[1])))
            if cands:
                self._select_item(cands[0]["role"], cands[0]["index"], additive=additive)
            elif not additive:
                self.clear_selection()
            self.windowSelectionDone.emit(list(self._selected_items))
            return

        project = self._screen_projector()
        if project is None:
            return
        crossing = p1[0] < p0[0]   # trace de droite a gauche => inclut les intersectees
        keys = _window_selected_keys(self._projected_pickable_cells(project), (x0, y0, x1, y1), crossing)
        self._selected_items = _merge_window_selection(self._selected_items, keys, additive)
        self._selected_item = self._selected_items[0] if self._selected_items else None
        self._selection_candidates = []
        self._selection_candidate_keys = []
        self._selection_cycle_index = -1
        self.selectionChanged.emit(list(self._selected_items))
        self._refresh_selection_overlay()
        self.windowSelectionDone.emit(list(self._selected_items))

    def _selectable_element_keys(self):
        """Elements selectionnables : ceux des acteurs pickables visibles, hors
        elements entierement coupes par la boite de coupe."""
        keys = set()
        clip_active = self._clip.active
        for role, index, points in self._visible_pickable_cells():
            key = (role, index)
            if key in keys or (clip_active and not self._clip.visible_part(points())):
                continue
            keys.add(key)
        return keys

    def invert_selection(self):
        """Inverse la selection : sans selection ne fait rien (None) ; sinon
        l'ancienne selection est retiree et tous les autres elements
        selectionnables sont selectionnes. Retourne les nouveaux items."""
        if not self._selected_items:
            return None
        items = _invert_selection_items(self._selected_items, self._selectable_element_keys())
        self.set_selected_items(items)
        return items

    def get_selected_items(self) -> list:
        """Retourne la liste des items actuellement sélectionnés : [{"role", "index"}, ...]."""
        return list(self._selected_items)

    def set_selected_items(self, items: list):
        """Remplace la sélection courante par la liste d'items fournie : [{"role", "index"}, ...]."""
        valid = []
        for item in (items or []):
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").strip()
            index = int(item.get("index", -1))
            if role and index >= 0:
                valid.append({"role": role, "index": index})
        self._selected_items = valid
        self._selected_item = valid[0] if valid else None
        self._selection_candidates = []
        self._selection_candidate_keys = []
        self._selection_cycle_index = -1
        self.selectionChanged.emit(list(self._selected_items))
        self._refresh_selection_overlay()

    # Delegues vers scene_light.py (extrait pour isoler ce sous-ensemble
    # autonome) : signatures et comportement inchanges pour les appelants
    # (main_window.py, tests/test_scene_light.py).
    scene_light_default_azimuth_elevation = staticmethod(_scene_light.default_azimuth_elevation)
    _position_to_azimuth_elevation = staticmethod(_scene_light.position_to_azimuth_elevation)
    _azimuth_elevation_to_position = staticmethod(_scene_light.azimuth_elevation_to_position)

    def set_scene_light(self, intensity: float, azimuth_deg: float, elevation_deg: float):
        if self.scene_light is None:
            return
        self.scene_light.SetIntensity(float(intensity))
        self.scene_light.SetPosition(*self._azimuth_elevation_to_position(azimuth_deg, elevation_deg))
        self.render_window.Render()

    def show_scene_light_gizmo(self, position):
        self._scene_light_gizmo.show(position)

    def hide_scene_light_gizmo(self):
        self._scene_light_gizmo.hide()

    def set_flight_mode(self, active: bool):
        """Active/desactive le mode Navigation (camera libre). Meme schema que
        set_window_select_mode/set_zoom_window_mode : drapeau d'etat + bascule
        vers un style d'interaction neutre pendant le mode. Logique complete
        dans flight_navigation.FlightController."""
        active = bool(active)
        if active == self._flight.active:
            return
        if active:
            self.set_measure_mode(None)
            self._flight.activate()
        else:
            self._flight.deactivate()
        self.flightModeChanged.emit(active)

    def _clippable_actors(self):
        actors = list(self._actors)
        mesh = self._mesh_actor
        if mesh is not None and mesh not in actors:
            actors.append(mesh)
        return actors

    def _clip_edge_sources(self):
        sources = []
        candidates = []
        if self._show_lines:
            candidates.append(self._profiles_actor if self._display_mode in _PROFILE_MODES else self._lines_actor)
        if self._show_planars:
            candidates.append(self._planar_faces_actor)
        if self._show_support_planar:
            candidates.append(self._support_planar_faces_actor)
        for actor in candidates:
            pd = self._get_actor_polydata(actor)
            if pd is not None:
                sources.append(pd)
        return sources

    def _clip_activation_bounds(self):
        if self._selected_items and self._selection_overlay_actors:
            union = [math.inf, -math.inf, math.inf, -math.inf, math.inf, -math.inf]
            for actor in self._selection_overlay_actors:
                b = actor.GetBounds()
                if b is None or b[0] > b[1]:
                    continue
                for i in range(3):
                    union[2 * i] = min(union[2 * i], b[2 * i])
                    union[2 * i + 1] = max(union[2 * i + 1], b[2 * i + 1])
            if union[0] <= union[1]:
                return union
        return self._get_visible_bounds()

    def set_clip_box_active(self, active: bool):
        active = bool(active)
        if active == self._clip.active:
            return
        if active:
            self._clip.activate(self._clip_activation_bounds())
        else:
            self._clip.deactivate()
        self.clipBoxChanged.emit(self._clip.active)

    def is_clip_box_active(self) -> bool:
        return self._clip.active

    def set_clip_box_frame_visible(self, visible: bool):
        self._clip.set_frame_visible(visible)

    def set_clip_box_style(self, box_color, edge_color, edge_width=None):
        self._clip.set_style(box_color, edge_color, edge_width)

    def get_clip_box_edge_width(self) -> float:
        return self._clip.edge_width

    def get_clip_box_style(self):
        return self._clip.box_color, self._clip.edge_color

    def set_clip_box_margin(self, pct: float):
        self._clip.margin_pct = max(0.0, float(pct))

    def get_clip_box_margin(self) -> float:
        return self._clip.margin_pct

    def set_minimap_visible(self, visible: bool):
        self._minimap.set_visible(visible)

    def set_minimap_corner(self, corner: str):
        self._minimap.set_corner(corner)

    def set_minimap_size(self, size: str):
        self._minimap.set_size(size)

    def get_display_counts(self):
        return {
            "lines": self.lines_count,
            "planars": self.planars_count,
            "load_areas": self.load_areas_count,
            "support_punctual": self.support_punctual_count,
            "support_linear": self.support_linear_count,
            "support_planar": self.support_planar_count,
            "punctual_loads": self.punctual_load_count,
            "linear_loads": self.linear_load_count,
            "planar_loads": self.planar_load_count,
        }

    # Valeurs par defaut re-exposees depuis scene_light.py (main_window.py les
    # lit via self.viewer.SCENE_LIGHT_DEFAULT_*).
    SCENE_LIGHT_DEFAULT_POSITION = _scene_light.DEFAULT_POSITION
    SCENE_LIGHT_DEFAULT_INTENSITY = _scene_light.DEFAULT_INTENSITY

    def _build_scene_base(self):
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetFocalPoint(0, 0, 0)
        self.scene_light = light
        self.renderer.AddLight(light)
        self._scene_light_gizmo = _scene_light.SceneLightGizmo(self.renderer, self.render_window)
        az, el = self.scene_light_default_azimuth_elevation()
        self.set_scene_light(self.SCENE_LIGHT_DEFAULT_INTENSITY, az, el)
        self._setup_corner_axes()
        self._setup_view_overlay()
        self._flight.setup_overlay()
        self._minimap.setup()

    def _setup_view_overlay(self):
        actor = vtk.vtkTextActor()
        actor.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport()
        actor.GetPositionCoordinate().SetValue(0.012, 0.985)
        actor.SetTextScaleModeToNone()
        actor.SetPickable(False)
        actor.SetVisibility(False)
        tp = actor.GetTextProperty()
        _cfg.apply_vtk_font(tp)
        tp.SetFontSize(12)
        tp.SetJustificationToLeft()
        tp.SetVerticalJustificationToTop()
        tp.SetLineSpacing(1.2)
        tp.ShadowOff()
        self._view_overlay_actor = actor
        self.renderer.AddViewProp(actor)
        self._apply_view_overlay_theme()

    def _apply_view_overlay_theme(self):
        is_dark = tuple(_cfg.VTK_BG) == tuple(_cfg._DARK_VTK_BG)
        color = (0.92, 0.94, 0.98) if is_dark else (0.12, 0.16, 0.22)
        actor = getattr(self, "_view_overlay_actor", None)
        if actor is not None:
            actor.GetTextProperty().SetColor(*color)
        self._flight.apply_overlay_theme(color)
        self._minimap.apply_theme(color)

    def _current_view_label(self) -> str:
        cam = self.renderer.GetActiveCamera() if self.renderer is not None else None
        if cam is None:
            return _cfg.tr_ui("view_label_user")
        dop = cam.GetDirectionOfProjection()
        norm = math.sqrt(dop[0] * dop[0] + dop[1] * dop[1] + dop[2] * dop[2])
        if norm < 1e-9:
            return _cfg.tr_ui("view_label_user")
        d = (dop[0] / norm, dop[1] / norm, dop[2] / norm)
        tol = 1.0e-3
        named = (
            ((0.0, 1.0, 0.0), "view_label_front"),
            ((0.0, -1.0, 0.0), "view_label_back"),
            ((1.0, 0.0, 0.0), "view_label_left"),
            ((-1.0, 0.0, 0.0), "view_label_right"),
            ((0.0, 0.0, -1.0), "view_label_top"),
            ((0.0, 0.0, 1.0), "view_label_bottom"),
        )
        for axis, key in named:
            if d[0] * axis[0] + d[1] * axis[1] + d[2] * axis[2] >= 1.0 - tol:
                return _cfg.tr_ui(key)
        iso = 1.0 / math.sqrt(3.0)
        if d[0] * (-iso) + d[1] * iso + d[2] * (-iso) >= 1.0 - tol:
            return _cfg.tr_ui("view_label_iso")
        return _cfg.tr_ui("view_label_user")

    def _update_view_overlay(self, display_x=None, display_y=None, render: bool = True):
        actor = getattr(self, "_view_overlay_actor", None)
        if actor is None:
            return

        if self._flight.active:
            self._show_view_overlay(actor, _cfg.tr_ui("flight_mode_overlay"), render)
            return

        if not self._has_model:
            self._hide_view_overlay(actor, render)
            return

        if display_x is not None and display_y is not None and self.renderer is not None:
            self._overlay_mouse_world_txt = self._mouse_world_text(display_x, display_y)

        self._show_view_overlay(actor, "\n".join([self._current_view_label(), self._overlay_mouse_world_txt,
                                                  *self._measure.overlay_lines()]), render)

    def _mouse_world_text(self, display_x, display_y) -> str:
        picker = vtk.vtkWorldPointPicker()
        picker.Pick(float(display_x), float(display_y), 0.0, self.renderer)
        wx, wy, wz = picker.GetPickPosition()
        n = du.decimals("length")
        return (
            f"X : {du.conv(wx, 'length'):.{n}f}   "
            f"Y : {du.conv(wy, 'length'):.{n}f}   "
            f"Z : {du.conv(wz, 'length'):.{n}f} {du.unit('length')}"
        )

    def _hide_view_overlay(self, actor, render: bool):
        if actor.GetVisibility():
            actor.SetVisibility(False)
            if render and self.render_window is not None:
                self.render_window.Render()

    def _show_view_overlay(self, actor, text: str, render: bool):
        actor.SetInput(text)
        if not actor.GetVisibility():
            actor.SetVisibility(True)
        if render and self.render_window is not None:
            self.render_window.Render()

    def _on_overlay_mouse_move(self, obj, event):
        if not self._has_model or self.interactor is None:
            return
        x, y = self.interactor.GetEventPosition()
        self._update_view_overlay(x, y)

    def _setup_corner_axes(self):
        axes = vtk.vtkAxesActor()
        axes.SetShaftTypeToLine()
        axes.SetTotalLength(1.0, 1.0, 1.0)
        axes.SetCylinderRadius(0.03)
        axes.SetConeRadius(0.10)
        axes.SetSphereRadius(0.12)
        axes.SetXAxisLabelText("X")
        axes.SetYAxisLabelText("Y")
        axes.SetZAxisLabelText("Z")
        axes.GetXAxisCaptionActor2D().SetWidth(0.10)
        axes.GetXAxisCaptionActor2D().SetHeight(0.10)
        axes.GetYAxisCaptionActor2D().SetWidth(0.10)
        axes.GetYAxisCaptionActor2D().SetHeight(0.10)
        axes.GetZAxisCaptionActor2D().SetWidth(0.10)
        axes.GetZAxisCaptionActor2D().SetHeight(0.10)
        for caption in (axes.GetXAxisCaptionActor2D(), axes.GetYAxisCaptionActor2D(), axes.GetZAxisCaptionActor2D()):
            _cfg.apply_vtk_font(caption.GetCaptionTextProperty())

        widget = vtk.vtkOrientationMarkerWidget()
        widget.SetOrientationMarker(axes)
        widget.SetInteractor(self.interactor)
        widget.SetViewport(*self._ORIENTATION_WIDGET_VIEWPORT_BOTTOM_LEFT)
        widget.SetEnabled(1)
        widget.InteractiveOff()
        self.orientation_widget = widget

    _ORIENTATION_WIDGET_VIEWPORT_BOTTOM_LEFT = (0.02, 0.02, 0.12, 0.12)
    _ORIENTATION_WIDGET_VIEWPORT_BOTTOM_RIGHT = (0.88, 0.02, 0.98, 0.12)

    def _sync_orientation_widget_corner(self):
        """Le trieder d'axes passe dans le coin oppose quand la minicarte
        occupe son coin habituel (bas-gauche), pour eviter qu'ils se
        superposent."""
        if self.orientation_widget is None:
            return
        if self._minimap.visible and self._minimap.corner == "bottom_left":
            self.orientation_widget.SetViewport(*self._ORIENTATION_WIDGET_VIEWPORT_BOTTOM_RIGHT)
        else:
            self.orientation_widget.SetViewport(*self._ORIENTATION_WIDGET_VIEWPORT_BOTTOM_LEFT)

    def clear_scene(self):
        self.set_measure_mode(None)
        self._measure.invalidate()
        if self._clip.active:
            self._clip.deactivate()
            self.clipBoxChanged.emit(False)
        self._has_model = False
        self._update_view_overlay(render=False)
        self._minimap.clear_geometry()
        self.lines_count = 0
        self.planars_count = 0
        self.load_areas_count = 0
        self.support_punctual_count = 0
        self.support_linear_count = 0
        self.support_planar_count = 0

        for actor in list(self._actors) + self._grid_actors:
            self.renderer.RemoveActor(actor)
        self._actors = []
        self._grid_actors = []
        self._grid_base = None
        self._pickable_actors = {}
        self._selection_overlay_actors = []
        self._diagram_overlay_actors = []
        self._selected_item = None
        self._selected_items = []
        self._selection_candidates = []
        self._selection_candidate_keys = []
        self._selection_cycle_index = -1

        self._lines_actor = None
        self._profiles_actor = None
        self._profiles_base_pd = None
        self._profiles_base_colors = None
        self._planar_actor = None
        self._planar_faces_actor = None
        self._planar_edges_actor = None
        self._openings_actor = None
        self._load_areas_actor = None
        self._load_areas_faces_actor = None
        self._support_punctual_actor = None
        self._support_linear_actor = None
        self._support_planar_actor = None
        self._support_planar_faces_actor = None
        self._support_planar_centroid_actor = None
        self._support_punctual_points = []
        self._support_punctual_indexes = None
        self._punctual_load_actors = []
        self._punctual_load_data = []
        self.punctual_load_count = 0
        self._linear_load_actors = []
        self._linear_load_data = []
        self.linear_load_count = 0
        self._planar_load_actors = []
        self._planar_load_data = []
        self.planar_load_count = 0
        self._model_data = {
            "lines": [],
            "line_properties": [],
            "planars": [],
            "planar_eids": [],
            "planar_properties": [],
            "load_areas": [],
            "punctual_supports": [],
            "linear_supports": [],
            "planar_supports": [],
        }
        self._filter_section_names = None
        self._filter_thickness_names = None
        self._filter_material_names = None
        self._isolated_selection = []
        self._hidden_items = set()
        self._anomaly_overlay.set_isolation(None)
        self._apply_visibility_state()

    def focus_bounds(self, bounds):
        """Cadre la camera sur une boite (xmin, xmax, ymin, ymax, zmin, zmax)
        sans changer sa direction de visee."""
        model = self._get_visible_bounds()
        if model is not None:
            # VTK place le plan proche a ~1 % du plan lointain (taille du modele) :
            # une boite trop petite mettrait la camera en deca et couperait la vue.
            diag = math.sqrt(sum((model[2 * i + 1] - model[2 * i]) ** 2 for i in range(3)))
            bounds = _clip_box.expand_bounds(bounds, 0.0, min_size=0.06 * diag)
        self.renderer.ResetCamera(*bounds)
        self.renderer.ResetCameraClippingRange()
        self.render_window.Render()
        self._update_view_overlay()

    def zoom_to_selection(self):
        union = [math.inf, -math.inf, math.inf, -math.inf, math.inf, -math.inf]
        for actor in self._selection_overlay_actors:
            b = actor.GetBounds()
            if b is None or b[0] > b[1]:
                continue
            for i in range(3):
                union[2 * i] = min(union[2 * i], b[2 * i])
                union[2 * i + 1] = max(union[2 * i + 1], b[2 * i + 1])
        if union[0] > union[1]:
            return
        self.focus_bounds(union)

    # --- Controle modele : anomalies ---
    def set_anomalies(self, anomalies, thresholds):
        self._anomaly_overlay.set_anomalies(anomalies, thresholds)
        self._active_anomaly = None
        self.render_window.Render()

    def clear_anomalies(self):
        self._anomaly_overlay.clear()
        self._active_anomaly = None
        self.render_window.Render()

    def set_anomalies_visible(self, visible: bool):
        self._anomaly_overlay.set_visible(visible)
        self.render_window.Render()

    def anomalies_visible(self) -> bool:
        return self._anomaly_overlay.is_visible()

    def select_anomaly(self, index: int):
        """Selectionne une anomalie : ses elements entrent dans la selection
        ordinaire et son symbole est renforce."""
        anomaly = self._anomaly_overlay.anomaly(index)
        if anomaly is None:
            return False
        items = [{"role": role, "index": int(i)} for role, i in anomaly.items]
        self._active_anomaly = index
        self._anomaly_overlay.set_active(index)
        self._selected_items = items
        self._selected_item = items[0] if items else None
        self._anomaly_emit = True
        try:
            self.selectionChanged.emit(list(items))
        finally:
            self._anomaly_emit = False
        self._refresh_selection_overlay()
        return True

    def active_anomaly_index(self):
        return self._active_anomaly

    def consume_anomaly_selection(self):
        """A appeler en tete du gestionnaire selectionChanged. Renvoie l'index
        de l'anomalie si l'evenement vient de select_anomaly ; sinon oublie
        l'anomalie active (symbole remis a l'etat normal) et renvoie None."""
        if self._anomaly_emit:
            return self._active_anomaly
        if self._active_anomaly is not None:
            self._active_anomaly = None
            self._anomaly_overlay.set_active(None)
            self.render_window.Render()
        return None

    def focus_anomaly(self, index: int):
        bounds = self._anomaly_overlay.bounds(index)
        if bounds is not None:
            self.focus_bounds(bounds)

    def fit_view(self):
        cam = self.renderer.GetActiveCamera()
        direction = cam.GetDirectionOfProjection()
        view_up = cam.GetViewUp()
        try:
            dot = abs(
                float(direction[0]) * float(view_up[0])
                + float(direction[1]) * float(view_up[1])
                + float(direction[2]) * float(view_up[2])
            )
        except Exception:
            dot = 0.0
        if dot > 0.999:
            if abs(float(direction[2])) > 0.9:
                cam.SetViewUp(0.0, 1.0, 0.0)
            else:
                cam.SetViewUp(0.0, 0.0, 1.0)
        cam.OrthogonalizeViewUp()
        self._reset_camera_to_framing()
        self.renderer.ResetCameraClippingRange()
        self.render_window.Render()
        self._update_view_overlay()

    def _get_visible_bounds(self):
        bounds = [0.0] * 6
        with self._anomaly_overlay.suspended():
            self.renderer.ComputeVisiblePropBounds(bounds)
        if bounds[0] > bounds[1] or bounds[2] > bounds[3] or bounds[4] > bounds[5]:
            return None
        if not all(math.isfinite(v) for v in bounds):
            return None
        return bounds

    def _framing_bounds(self):
        return list(self._clip.box) if self._clip.active else self._get_visible_bounds()

    def _reset_camera_to_framing(self):
        bounds = self._framing_bounds()
        if bounds is None:
            self.renderer.ResetCamera()
        else:
            self.renderer.ResetCamera(*bounds)

    def set_projection_mode(self, mode: str):
        normalized = str(mode or DEFAULT_VIEW_PROJECTION).strip().lower()
        if normalized not in ("perspective", "orthogonal"):
            normalized = DEFAULT_VIEW_PROJECTION
        self._projection_mode = normalized
        camera = self.renderer.GetActiveCamera() if self.renderer is not None else None
        if camera is not None:
            camera.SetParallelProjection(normalized == "orthogonal")
            self.renderer.ResetCameraClippingRange()
            if self.render_window is not None:
                self.render_window.Render()

    def get_projection_mode(self) -> str:
        return str(getattr(self, "_projection_mode", DEFAULT_VIEW_PROJECTION) or DEFAULT_VIEW_PROJECTION)

    def set_isometric_view(self):
        bounds = self._framing_bounds()
        if bounds is None:
            cx, cy, cz = 0.0, 0.0, 0.0
            radius = 10.0
        else:
            xmin, xmax, ymin, ymax, zmin, zmax = bounds
            cx = 0.5 * (xmin + xmax)
            cy = 0.5 * (ymin + ymax)
            cz = 0.5 * (zmin + zmax)
            dx = xmax - xmin
            dy = ymax - ymin
            dz = zmax - zmin
            diag = math.sqrt(dx * dx + dy * dy + dz * dz)
            radius = max(diag, 1.0)

        cam = self.renderer.GetActiveCamera()
        cam.SetFocalPoint(cx, cy, cz)
        cam.SetPosition(cx + radius, cy - radius, cz + radius)
        cam.SetViewUp(0.0, 0.0, 1.0)
        cam.OrthogonalizeViewUp()
        self._reset_camera_to_framing()
        self.renderer.ResetCameraClippingRange()
        self.render_window.Render()
        self._update_view_overlay()

    def _set_axis_view(self, direction, up=(0.0, 0.0, 1.0)):
        bounds = self._framing_bounds()
        if bounds is None:
            cx, cy, cz = 0.0, 0.0, 0.0
            radius = 10.0
        else:
            xmin, xmax, ymin, ymax, zmin, zmax = bounds
            cx = 0.5 * (xmin + xmax)
            cy = 0.5 * (ymin + ymax)
            cz = 0.5 * (zmin + zmax)
            dx = xmax - xmin
            dy = ymax - ymin
            dz = zmax - zmin
            diag = math.sqrt(dx * dx + dy * dy + dz * dz)
            radius = max(diag, 1.0)

        cam = self.renderer.GetActiveCamera()
        cam.SetFocalPoint(cx, cy, cz)
        cam.SetPosition(
            cx + direction[0] * radius,
            cy + direction[1] * radius,
            cz + direction[2] * radius,
        )
        cam.SetViewUp(*up)
        cam.OrthogonalizeViewUp()
        self._reset_camera_to_framing()
        self.renderer.ResetCameraClippingRange()
        self.render_window.Render()
        self._update_view_overlay()

    def set_front_view(self):
        self._set_axis_view((0.0, -1.0, 0.0), up=(0.0, 0.0, 1.0))

    def set_back_view(self):
        self._set_axis_view((0.0, 1.0, 0.0), up=(0.0, 0.0, 1.0))

    def set_left_view(self):
        self._set_axis_view((-1.0, 0.0, 0.0), up=(0.0, 0.0, 1.0))

    def set_right_view(self):
        self._set_axis_view((1.0, 0.0, 0.0), up=(0.0, 0.0, 1.0))

    def set_top_view(self):
        self._set_axis_view((0.0, 0.0, 1.0), up=(0.0, 1.0, 0.0))

    def set_bottom_view(self):
        self._set_axis_view((0.0, 0.0, -1.0), up=(0.0, -1.0, 0.0))

    def _transparency_factor(self):
        p = max(0, min(100, int(self._transparency_percent)))
        return max(0.0, min(1.0, 1.0 - (p / 100.0)))

    def _set_transparency(self, attr: str, percent: int):
        setattr(self, attr, max(0, min(100, int(percent))))
        self._apply_face_opacity_state()
        self.render_window.Render()

    def set_faces_transparency(self, percent: int):
        self._set_transparency("_transparency_percent", percent)

    def set_profiles_transparency(self, percent: int):
        """Opacite des solides de profils, appliquee seulement en mode
        Profilés + Faces cachées."""
        self._set_transparency("_profiles_transparency_percent", percent)

    def _apply_face_opacity_state(self):
        if self._display_mode == "profiles_wire":
            # faces invisibles mais toujours dans la liste de picking (acteur visible)
            planar_opacity = _WIRE3D_FACE_OPACITY
            load_area_opacity = _WIRE3D_FACE_OPACITY
            support_planar_opacity = _WIRE3D_FACE_OPACITY
            selection_face_opacity = 0.40
        elif self._display_mode in ("full", "profiles_full"):
            planar_opacity = 1.0
            load_area_opacity = 1.0
            support_planar_opacity = 1.0
            selection_face_opacity = 0.40
        else:
            factor = self._transparency_factor()
            planar_opacity = self.planar_faces_base_opacity * factor
            load_area_opacity = self.load_areas_faces_base_opacity * factor
            support_planar_opacity = self.support_planar_faces_base_opacity * factor
            selection_face_opacity = max(0.18, 0.30 * factor)

        if self._planar_faces_actor:
            self._planar_faces_actor.GetProperty().SetOpacity(planar_opacity)
        if self._load_areas_faces_actor:
            self._load_areas_faces_actor.GetProperty().SetOpacity(load_area_opacity)
        if self._support_planar_faces_actor:
            self._support_planar_faces_actor.GetProperty().SetOpacity(support_planar_opacity)
        if self._profiles_actor:
            # solides des filaires : opacite pilotee par le slider dedie
            # "Transparence profilés", uniquement en "Profilés + Faces cachées" ;
            # opaques en "Profilés + Rendu plein".
            if self._display_mode == "profiles_hidden":
                p = max(0, min(100, int(self._profiles_transparency_percent)))
                self._profiles_actor.GetProperty().SetOpacity(1.0 - p / 100.0)
            else:
                self._profiles_actor.GetProperty().SetOpacity(1.0)
        for actor in self._selection_overlay_actors:
            if actor.GetProperty() is not None and actor.GetProperty().GetOpacity() < 1.0:
                actor.GetProperty().SetOpacity(selection_face_opacity)

    def set_colors(
        self,
        linear_color,
        planar_color,
        opening_color,
        load_area_color,
        support_punctual_color,
        support_linear_color,
        support_planar_color
    ):
        self.linear_color = tuple(float(v) for v in linear_color)
        self.planar_color = tuple(float(v) for v in planar_color)
        self.opening_color = tuple(float(v) for v in opening_color)
        self.load_area_color = tuple(float(v) for v in load_area_color)
        self.support_punctual_color = tuple(float(v) for v in support_punctual_color)
        self.support_linear_color = tuple(float(v) for v in support_linear_color)
        self.support_planar_color = tuple(float(v) for v in support_planar_color)

        if self._lines_actor:
            self._lines_actor.GetProperty().SetColor(*self.linear_color)
        if self._planar_actor:
            self._planar_actor.GetProperty().SetColor(*self.planar_color)
        if self._planar_faces_actor:
            self._planar_faces_actor.GetProperty().SetColor(*self.planar_color)
        if self._openings_actor:
            self._openings_actor.GetProperty().SetColor(*self.opening_color)
        if self._load_areas_actor:
            self._load_areas_actor.GetProperty().SetColor(*self.load_area_color)
        if self._load_areas_faces_actor:
            self._load_areas_faces_actor.GetProperty().SetColor(*self.load_area_color)
        if self._support_punctual_actor:
            self._support_punctual_actor.GetProperty().SetColor(*self.support_punctual_color)
        if self._support_linear_actor:
            self._support_linear_actor.GetProperty().SetColor(*self.support_linear_color)
        if self._support_planar_actor:
            self._support_planar_actor.GetProperty().SetColor(*self.support_planar_color)
        if self._support_planar_faces_actor:
            self._support_planar_faces_actor.GetProperty().SetColor(*self.support_planar_color)
        if self._support_planar_centroid_actor:
            self._support_planar_centroid_actor.GetProperty().SetColor(*self.selection_color)

        self._refresh_selection_overlay()

    def _apply_visibility_state(self):
        mode = self._display_mode
        profile_mode = mode in _PROFILE_MODES
        # profiles_hidden se comporte comme hidden_faces, profiles_full comme full
        show_faces = mode in ("hidden_faces", "wire_hidden", "full") or profile_mode
        show_planar_wire = mode in ("wireframe", "wire_hidden")
        show_openings = mode in ("wireframe", "hidden_faces", "wire_hidden")
        wire3d = mode == "profiles_wire"
        show_aux_wire = show_planar_wire or wire3d
        self.renderer.SetUseHiddenLineRemoval(0 if mode in ("profiles_full", "profiles_wire") else (1 if show_faces else 0))

        if self._lines_actor:
            self._lines_actor.SetVisibility(1 if (self._show_lines and not profile_mode) else 0)
        if self._profiles_actor:
            self._profiles_actor.SetVisibility(1 if (self._show_lines and profile_mode) else 0)
            # arretes visibles en rendu plein, pas en faces cachees
            self._profiles_actor.GetProperty().SetEdgeVisibility(1 if mode == "profiles_full" else 0)
            prop = self._profiles_actor.GetProperty()
            if wire3d:
                prop.SetRepresentationToWireframe()
                prop.LightingOff()
            else:
                prop.SetRepresentationToSurface()
                prop.LightingOn()
            prop.SetColor(*(_WIRE3D_COLOR if wire3d else self.linear_color))
            if wire3d != self._profiles_wire_applied:
                self._profiles_wire_applied = wire3d
                self._apply_profiles_selection_colors()
        if self._planar_actor:
            self._planar_actor.SetVisibility(1 if (self._show_planars and show_planar_wire) else 0)
        if self._planar_faces_actor:
            self._planar_faces_actor.SetVisibility(1 if (self._show_planars and show_faces) else 0)
        if self._planar_edges_actor:
            self._planar_edges_actor.SetVisibility(1 if (self._show_planars and mode in ("profiles_full", "profiles_wire")) else 0)
            self._planar_edges_actor.GetProperty().SetColor(*(_WIRE3D_COLOR if wire3d else (0.0, 0.0, 0.0)))
        if self._openings_actor:
            self._openings_actor.SetVisibility(1 if (self._show_planars and show_openings) else 0)
        if self._load_areas_actor:
            self._load_areas_actor.SetVisibility(1 if (self._show_load_areas and show_aux_wire) else 0)
        if self._load_areas_faces_actor:
            self._load_areas_faces_actor.SetVisibility(1 if (self._show_load_areas and show_faces) else 0)
        if self._support_punctual_actor:
            self._support_punctual_actor.SetVisibility(1 if self._show_support_punctual else 0)
        if self._support_linear_actor:
            self._support_linear_actor.SetVisibility(1 if self._show_support_linear else 0)
        if self._support_planar_actor:
            self._support_planar_actor.SetVisibility(1 if (self._show_support_planar and show_aux_wire) else 0)
        if self._support_planar_faces_actor:
            self._support_planar_faces_actor.SetVisibility(1 if (self._show_support_planar and show_faces) else 0)
        if self._support_planar_centroid_actor:
            self._support_planar_centroid_actor.SetVisibility(1 if self._show_support_planar else 0)

        for actor in self._selection_overlay_actors:
            opacity = actor.GetProperty().GetOpacity() if actor.GetProperty() is not None else 1.0
            face_like = opacity < 1.0
            role = self._selected_item["role"] if self._selected_item else ""
            actor.SetVisibility(1 if self._selected_role_visible(role, face=face_like) else 0)
        self._clip.refresh_edges()

        if self._mesh_actor:
            self._mesh_actor.SetVisibility(1 if self._show_mesh else 0)

        self._apply_face_opacity_state()
        self.render_window.Render()

    def _set_visible_flag(self, attr: str, visible: bool):
        """Helper commun : met a jour un attribut de visibilite et applique l'etat."""
        setattr(self, attr, visible)
        self._apply_visibility_state()
        self._measure.invalidate()  # les noeuds accrochables dependent de la visibilite

    def _sync_minimap_visibility(self):
        self._minimap.apply_visibility(
            self._show_lines, self._show_planars,
            self._show_support_punctual, self._show_support_linear, self._show_support_planar,
        )

    def set_show_lines(self, visible: bool):
        self._set_visible_flag("_show_lines", visible)
        self._sync_minimap_visibility()

    def set_show_planars(self, visible: bool):
        self._set_visible_flag("_show_planars", visible)
        self._sync_minimap_visibility()

    def set_show_load_areas(self, visible: bool):
        self._set_visible_flag("_show_load_areas", visible)

    def set_show_support_punctual(self, visible: bool):
        self._set_visible_flag("_show_support_punctual", visible)
        self._sync_minimap_visibility()

    def set_show_support_linear(self, visible: bool):
        self._set_visible_flag("_show_support_linear", visible)
        self._sync_minimap_visibility()

    def set_show_support_planar(self, visible: bool):
        self._set_visible_flag("_show_support_planar", visible)
        self._sync_minimap_visibility()

    def set_show_marker(self, visible: bool):
        self._show_marker = visible
        if self.orientation_widget:
            if visible:
                self.orientation_widget.SetEnabled(1)
                self.orientation_widget.InteractiveOff()
            else:
                self.orientation_widget.SetEnabled(0)
        self.render_window.Render()

    def _rebuild_grid(self):
        for actor in self._grid_actors:
            self.renderer.RemoveActor(actor)
        self._grid_actors = []
        if self._grid_base is not None:
            for major, opacity, width in ((False, 0.35, 1.0), (True, 0.7, 1.5)):
                mapper = vtk.vtkPolyDataMapper()
                mapper.SetInputData(_grid.build_polydata(self._grid_base, *self._grid_step, major))
                actor = vtk.vtkActor()
                actor.SetMapper(mapper)
                prop = actor.GetProperty()
                prop.SetColor(0.5, 0.5, 0.5)
                prop.SetOpacity(opacity)
                prop.SetLineWidth(width)
                prop.LightingOff()
                actor.PickableOff()
                actor.UseBoundsOff()  # hors cadrage camera
                actor.SetVisibility(self._show_grid)
                self.renderer.AddActor(actor)
                self._grid_actors.append(actor)
        if self.render_window is not None:
            self.render_window.Render()

    def _update_grid_extent(self, visible_data):
        """Etendue XY de la grille sur les elements visibles (systemes, isolation, filtres) ;
        le Z reste celui du modele entier (repere de hauteur)."""
        if self._grid_base is None:
            return
        base = _grid.grid_base(visible_data, self._clip.margin_pct)
        if base is None:
            return
        base["z"] = self._grid_base["z"]
        self._grid_base = base
        self._rebuild_grid()

    def set_show_grid(self, visible: bool):
        self._show_grid = bool(visible)
        for actor in self._grid_actors:
            actor.SetVisibility(self._show_grid)
        if self.render_window is not None:
            self.render_window.Render()

    def get_show_grid(self) -> bool:
        return self._show_grid

    def set_grid_step(self, step_x: float, step_y: float):
        self._grid_step = (max(_grid.MIN_STEP, float(step_x)), max(_grid.MIN_STEP, float(step_y)))
        self._rebuild_grid()

    def get_grid_step(self):
        return self._grid_step

    def set_show_mesh(self, visible: bool):
        self._show_mesh = visible
        self._apply_visibility_state()

    def set_mesh_style(self, color, line_width: float):
        self.mesh_color = tuple(float(v) for v in color)
        self.mesh_line_width = max(0.1, float(line_width))
        if self._mesh_actor:
            self._mesh_actor.GetProperty().SetColor(*self.mesh_color)
            self._mesh_actor.GetProperty().SetLineWidth(self.mesh_line_width)
            self.render_window.Render()

    def load_mesh(self, nodes, connectivity):
        """Construit l'acteur de maillage FEM à partir des noeuds et de la connectivité.

        Args:
            nodes: liste de (x, y, z) — positions des noeuds.
            connectivity: liste de listes d'indices de noeuds.
                Les indices peuvent être base-0 ou base-1 (convention FEM AD) ;
                la détection est automatique (si le max dépasse len(nodes)-1
                on suppose base-1 et on soustrait 1).
        """
        if self._mesh_actor is not None:
            self.renderer.RemoveActor(self._mesh_actor)
            self._mesh_actor = None

        if not nodes or not connectivity:
            self.render_window.Render()
            return

        n_pts = len(nodes)

        # Détection base-0 vs base-1 : si au moins un indice >= n_pts, c'est base-1
        max_idx = max((idx for face in connectivity for idx in face), default=0)
        offset = 1 if max_idx >= n_pts else 0

        pts = vtk.vtkPoints()
        for x, y, z in nodes:
            pts.InsertNextPoint(float(x), float(y), float(z))

        cells = vtk.vtkCellArray()
        valid_faces = 0
        for face in connectivity:
            adjusted = [int(idx) - offset for idx in face]
            # Écarte les faces avec des indices hors limites
            if any(i < 0 or i >= n_pts for i in adjusted):
                continue
            n = len(adjusted)
            if n == 3:
                tri = vtk.vtkTriangle()
                for i, idx in enumerate(adjusted):
                    tri.GetPointIds().SetId(i, idx)
                cells.InsertNextCell(tri)
            elif n == 4:
                quad = vtk.vtkQuad()
                for i, idx in enumerate(adjusted):
                    quad.GetPointIds().SetId(i, idx)
                cells.InsertNextCell(quad)
            else:
                poly = vtk.vtkPolygon()
                poly.GetPointIds().SetNumberOfIds(n)
                for i, idx in enumerate(adjusted):
                    poly.GetPointIds().SetId(i, idx)
                cells.InsertNextCell(poly)
            valid_faces += 1

        if valid_faces == 0:
            self.render_window.Render()
            return

        pd = vtk.vtkPolyData()
        pd.SetPoints(pts)
        pd.SetPolys(cells)

        edges = vtk.vtkExtractEdges()
        edges.SetInputData(pd)
        edges.Update()

        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(edges.GetOutputPort())

        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*self.mesh_color)
        actor.GetProperty().SetLineWidth(self.mesh_line_width)
        actor.SetVisibility(1 if self._show_mesh else 0)

        self._mesh_actor = actor
        self.renderer.AddActor(actor)
        self._clip.apply_to_actor(actor)
        self.render_window.Render()

    def set_display_mode(self, mode: str):
        if mode not in _ALL_DISPLAY_MODES:
            mode = "wireframe"
        # (Re)construire ou retirer _profiles_actor uniquement si on franchit la
        # frontiere des modes profils ; sinon un simple refresh de visibilite.
        crossed = (self._display_mode in _PROFILE_MODES) != (mode in _PROFILE_MODES)
        self._display_mode = mode
        if crossed:
            self._rebuild_filtered_structural_actors()
        else:
            self._apply_visibility_state()

    def apply_display_state(
        self,
        show_lines: bool,
        show_planars: bool,
        show_load_areas: bool,
        show_support_punctual: bool,
        show_support_linear: bool,
        show_support_planar: bool,
        show_marker: bool,
        display_mode: str,
        transparency_percent: int,
        profiles_transparency_percent: int = INITIAL_PROFILES_TRANSPARENCY_PERCENT,
    ) -> None:
        """Applique en une seule passe l'intégralité de l'état d'affichage.

        Utilisé au chargement du modèle pour éviter les 9 appels set_*
        séquentiels qui déclenchaient chacun _apply_visibility_state() →
        _apply_face_opacity_state() → Render(). On affecte ici tous les
        attributs privés, puis on appelle _apply_visibility_state() une seule
        fois — qui enchaîne _apply_face_opacity_state() et Render() en fin
        d'exécution.

        Les méthodes set_show_*() / set_display_mode() / set_faces_transparency()
        restent inchangées pour les interactions utilisateur en temps réel.
        """
        # Normaliser le display_mode avant toute affectation
        if display_mode not in _ALL_DISPLAY_MODES:
            display_mode = "wireframe"
        _old_mode = self._display_mode

        # Affecter tous les attributs de visibilité sans déclencher de rendu
        self._show_lines             = show_lines
        self._show_planars           = show_planars
        self._show_load_areas        = show_load_areas
        self._show_support_punctual  = show_support_punctual
        self._show_support_linear    = show_support_linear
        self._show_support_planar    = show_support_planar
        self._show_marker            = show_marker
        self._display_mode           = display_mode
        self._transparency_percent   = max(0, min(100, int(transparency_percent)))
        self._profiles_transparency_percent = max(0, min(100, int(profiles_transparency_percent)))

        # Appliquer l'orientation_widget (logique propre à show_marker,
        # normalement dans set_show_marker)
        if self.orientation_widget:
            if show_marker:
                self.orientation_widget.SetEnabled(1)
                self.orientation_widget.InteractiveOff()
            else:
                self.orientation_widget.SetEnabled(0)

        # Un seul appel — il enchaîne _apply_face_opacity_state() + Render().
        # Entrer/sortir d'un mode profils exige de (re)construire _profiles_actor.
        if (_old_mode in _PROFILE_MODES) != (self._display_mode in _PROFILE_MODES):
            self._rebuild_filtered_structural_actors()
        else:
            self._apply_visibility_state()

    def set_line_widths(self, linear_width: float, planar_width: float, opening_width: float, load_area_width: float):
        self.linear_line_width = max(0.1, float(linear_width))
        self.planar_line_width = max(0.1, float(planar_width))
        self.opening_line_width = max(0.1, float(opening_width))
        self.load_area_line_width = max(0.1, float(load_area_width))

        if self._lines_actor:
            self._lines_actor.GetProperty().SetLineWidth(self.linear_line_width)
        if self._planar_actor:
            self._planar_actor.GetProperty().SetLineWidth(self.planar_line_width)
        if self._openings_actor:
            self._openings_actor.GetProperty().SetLineWidth(self.opening_line_width)
        if self._load_areas_actor:
            self._load_areas_actor.GetProperty().SetLineWidth(self.load_area_line_width)

        self._refresh_selection_overlay()

    def set_support_styles(
        self,
        punctual_size: float,
        punctual_line_width: float,
        linear_line_width: float,
        planar_line_width: float
    ):
        self.support_punctual_size = max(0.05, float(punctual_size))
        self.support_punctual_line_width = max(0.1, float(punctual_line_width))
        self.support_linear_line_width = max(0.1, float(linear_line_width))
        self.support_planar_line_width = max(0.1, float(planar_line_width))

        if self._support_linear_actor:
            self._support_linear_actor.GetProperty().SetLineWidth(self.support_linear_line_width)
        if self._support_planar_actor:
            self._support_planar_actor.GetProperty().SetLineWidth(self.support_planar_line_width)
        if self._support_planar_centroid_actor:
            self._support_planar_centroid_actor.GetProperty().SetLineWidth(self.support_planar_line_width)

        if self._support_punctual_points:
            actor = self._make_wire_actor(
                self._build_punctual_supports_polydata(
                    self._support_punctual_points,
                    element_indexes=getattr(self, "_support_punctual_indexes", None),
                ),
                self.support_punctual_color,
                self.support_punctual_line_width,
            )
            self._replace_actor("_support_punctual_actor", actor, role="support_punctual", pickable=True)

        self._apply_visibility_state()
        self._refresh_selection_overlay()

    # ------------------------------------------------------------------
    # Charges ponctuelles — rendu VTK
    # ------------------------------------------------------------------

    def _make_load_line_actor(self, polydata, color, line_width):
        actor = self._make_polydata_actor(polydata, color, line_width=line_width)
        if actor is not None:
            actor.GetProperty().LightingOff()
        return actor

    def _make_load_fill_actor(self, polydata, color):
        actor = self._make_polydata_actor(polydata, color, opacity=0.18)
        if actor is not None:
            prop = actor.GetProperty()
            prop.SetAmbient(0.5)
            prop.SetDiffuse(0.5)
            prop.BackfaceCullingOff()
        return actor

    def _build_punctual_load_lines(self, loads: list, scale: float, case_filter=None,
                                   norm_loads: list = None, progress_cb=None):
        """Geometrie en lignes des charges ponctuelles : une fleche resultante par
        charge (tete au point d'application), longueur proportionnelle a |F|/F_max,
        et un arc par composante de moment non nulle, rayon proportionnel a |M|/M_max.
        Retourne une vtkPolyData de lignes ou None.

        F_max/M_max sont calcules sur norm_loads (defaut : charges actives).
        """
        active = [ld for ld in (loads or []) if case_filter is None or ld.get("load_case_eid") in case_filter]
        if not active:
            return None
        index_of = {id(ld): i for i, ld in enumerate(self._punctual_load_data)}
        norm = active if norm_loads is None else norm_loads
        f_max = max((_resultant(ld, ("fx", "fy", "fz")) for ld in norm), default=0.0)
        m_max = max((abs(float(ld.get(c) or 0.0)) for ld in norm for c in ("mx", "my", "mz")), default=0.0)

        lines = LoadLines(self.ELEMENT_INDEX_ARRAY)
        max_tip = TIP_RATIO * scale
        for ld in active:
            idx = index_of.get(id(ld), 0)
            ox, oy, oz = ld["pos"]
            f_res = _resultant(ld, ("fx", "fy", "fz"))
            if f_max > 1e-9 and f_res > 1e-9:
                d = tuple(float(ld.get(c) or 0.0) / f_res for c in ("fx", "fy", "fz"))
                length = f_res / f_max * scale
                lines.add_arrow((ox - d[0]*length, oy - d[1]*length, oz - d[2]*length), d, length, max_tip, idx)
            if m_max > 1e-9:
                for axis, comp in enumerate(("mx", "my", "mz")):
                    m = float(ld.get(comp) or 0.0)
                    if abs(m) >= 1e-9:
                        lines.add_moment_arc((ox, oy, oz), axis, abs(m) / m_max * scale, 1 if m > 0 else -1, idx)
            if progress_cb is not None:
                progress_cb()
        return lines.to_polydata()

    def _build_punctual_load_polydata_batch(self, loads: list, scale: float,
                                             case_filter=None, progress_cb=None):
        """Version thread-safe pour BuildLoadsWorker : {'arrows': lignes ou None}."""
        return {"arrows": self._build_punctual_load_lines(loads, scale, case_filter=case_filter,
                                                          progress_cb=progress_cb)}

    def _build_punctual_load_actors(self, loads: list, scale: float, color: tuple, case_filter=None,
                                    line_width: float = 1.5, norm_loads: list = None) -> list:
        """Acteur de lignes des charges ponctuelles ; liste de (actor, -1)."""
        actor = self._make_load_line_actor(
            self._build_punctual_load_lines(loads, scale, case_filter=case_filter, norm_loads=norm_loads),
            color, line_width)
        return [(actor, -1)] if actor else []

    def load_punctual_loads(self, loads: list):
        """Stocke les données de charges ponctuelles et reconstruit le rendu si visible."""
        self._punctual_load_data = list(loads or [])
        self.punctual_load_count = len(self._punctual_load_data)
        self._rebuild_punctual_load_actors()

    def _replace_load_actors(self, kind: str, loads: list, case_filter):
        """Remplace les acteurs de charges d'un type par ceux de `loads` (rien si
        le type est masque ou sans charge)."""
        for actor in getattr(self, f"_{kind}_load_actors"):
            self._remove_actor(actor)
        actors = []
        setattr(self, f"_{kind}_load_actors", actors)
        if not loads or not getattr(self, f"_show_{kind}_loads"):
            return
        data = getattr(self, f"_{kind}_load_data")
        extra = {} if kind == "punctual" else {"global_data": data}
        actor_index_pairs = getattr(self, f"_build_{kind}_load_actors")(
            loads,
            self.effective_load_scale(kind),
            getattr(self, f"{kind}_load_color"),
            case_filter=case_filter,
            line_width=getattr(self, f"{kind}_load_line_width"),
            **extra,
        )
        for actor, _idx in actor_index_pairs:
            self._add_actor(actor, role=f"{kind}_load", pickable=True)
            actors.append(actor)

    def _rebuild_load_actors(self, kind: str):
        """Efface et reconstruit tous les acteurs de charges d'un type."""
        self._replace_load_actors(kind, getattr(self, f"_{kind}_load_data"), getattr(self, f"_{kind}_load_case_filter"))
        self.render_window.Render()

    def _rebuild_punctual_load_actors(self):
        self._rebuild_load_actors("punctual")

    def set_show_punctual_loads(self, visible: bool):
        self._show_punctual_loads = visible
        self._rebuild_punctual_load_actors()

    def set_punctual_load_scale(self, scale: float):
        self.punctual_load_scale = max(0.1, float(scale))
        if self._show_punctual_loads and self._punctual_load_data:
            self._rebuild_punctual_load_actors()

    def set_punctual_load_style(self, color: tuple, line_width: float):
        """Applique couleur et epaisseur de trait (px) aux charges ponctuelles."""
        self.punctual_load_color = tuple(float(v) for v in color)
        self.punctual_load_line_width = max(0.1, float(line_width))
        if self._show_punctual_loads and self._punctual_load_data:
            self._rebuild_punctual_load_actors()

    # ------------------------------------------------------------------
    # Charges linéaires
    # ------------------------------------------------------------------

    def _build_linear_load_lines(self, loads: list, scale: float, case_filter=None,
                                 global_data: list = None, norm_loads: list = None, progress_cb=None):
        """Geometrie en lignes des charges lineaires : peigne de fleches le long de
        la barre (tete sur la barre), ligne de contour par les queues, arcs de
        moment aux memes points. Retourne une vtkPolyData de lignes ou None.

        F_max/M_max sont calcules sur norm_loads (defaut : charges actives).
        """
        active = [ld for ld in (loads or []) if case_filter is None or ld.get("load_case_eid") in case_filter]
        if not active:
            return None
        ref = global_data if global_data is not None else self._linear_load_data
        index_of = {id(ld): i for i, ld in enumerate(ref)}

        NB_SEGMENTS = 8

        f_max = 0.0
        m_max = 0.0
        for ld in (active if norm_loads is None else norm_loads):
            c_max = max(abs(float(ld.get("coeff1") or 1.0)), abs(float(ld.get("coeff2") or 1.0)))
            f_max = max(f_max, _resultant(ld, ("fx", "fy", "fz")) * c_max)
            m_max = max(m_max, _resultant(ld, ("mx", "my", "mz")) * c_max)

        lines = LoadLines(self.ELEMENT_INDEX_ARRAY)
        max_tip = TIP_RATIO * scale
        for ld in active:
            idx = index_of.get(id(ld), 0)
            p0, p1 = ld["pt_start"], ld["pt_end"]
            c1 = float(ld.get("coeff1") or 1.0)
            c2 = float(ld.get("coeff2") or 1.0)
            f_res = _resultant(ld, ("fx", "fy", "fz"))
            m_res = _resultant(ld, ("mx", "my", "mz"))
            moments = [float(ld.get(c) or 0.0) for c in ("mx", "my", "mz")]
            has_force = f_max > 1e-9 and f_res > 1e-9
            has_moment = m_max > 1e-9 and m_res > 1e-9
            if has_force:
                f_dir = tuple(float(ld.get(c) or 0.0) / f_res for c in ("fx", "fy", "fz"))

            tails = []
            for i in range(NB_SEGMENTS + 1):
                t = i / NB_SEGMENTS
                p = (p0[0] + t*(p1[0] - p0[0]), p0[1] + t*(p1[1] - p0[1]), p0[2] + t*(p1[2] - p0[2]))
                coeff = c1 + t * (c2 - c1)
                if has_force:
                    length = f_res * abs(coeff) / f_max * scale
                    d = f_dir if coeff >= 0 else (-f_dir[0], -f_dir[1], -f_dir[2])
                    tail = (p[0] - d[0]*length, p[1] - d[1]*length, p[2] - d[2]*length)
                    tails.append(tail)
                    lines.add_arrow(tail, d, length, max_tip, idx)
                elif has_moment:
                    tails.append(p)
                if has_moment and m_res * abs(coeff) > 1e-9:
                    radius = m_res * abs(coeff) / m_max * scale
                    for axis, m in enumerate(moments):
                        if abs(m) > 1e-9:
                            lines.add_moment_arc(p, axis, radius, 1 if m * coeff >= 0 else -1, idx)
            lines.add_polyline(tails, idx)
            if progress_cb is not None:
                progress_cb()
        return lines.to_polydata()

    def _build_linear_load_actors(self, loads: list, scale: float, color: tuple,
                                   case_filter=None, line_width: float = 1.5,
                                   global_data: list = None, norm_loads: list = None) -> list:
        """Acteur de lignes des charges lineaires ; liste de (actor, -1)."""
        actor = self._make_load_line_actor(
            self._build_linear_load_lines(loads, scale, case_filter=case_filter,
                                          global_data=global_data, norm_loads=norm_loads),
            color, line_width)
        return [(actor, -1)] if actor else []

    def _build_linear_load_polydata_batch(self, loads: list, scale: float,
                                           case_filter=None, global_data: list = None,
                                           progress_cb=None) -> dict:
        """Version thread-safe pour BuildLoadsWorker : {'arrows': lignes ou None}."""
        return {"arrows": self._build_linear_load_lines(loads, scale, case_filter=case_filter,
                                                        global_data=global_data, progress_cb=progress_cb)}

    def load_linear_loads(self, loads: list):
        """Stocke les données de charges linéaires et reconstruit le rendu si visible."""
        self._linear_load_data = list(loads or [])
        self.linear_load_count = len(self._linear_load_data)
        self._rebuild_linear_load_actors()

    def _rebuild_linear_load_actors(self):
        self._rebuild_load_actors("linear")

    def set_show_linear_loads(self, visible: bool):
        self._show_linear_loads = visible
        self._rebuild_linear_load_actors()

    def set_linear_load_scale(self, scale: float):
        self.linear_load_scale = max(0.1, float(scale))
        if self._show_linear_loads and self._linear_load_data:
            self._rebuild_linear_load_actors()

    def set_linear_load_style(self, color: tuple, line_width: float):
        """Applique couleur et epaisseur de trait (px) aux charges lineaires."""
        self.linear_load_color = tuple(float(v) for v in color)
        self.linear_load_line_width = max(0.1, float(line_width))
        if self._show_linear_loads and self._linear_load_data:
            self._rebuild_linear_load_actors()

    def _build_planar_load_lines(self, loads: list, scale: float, case_filter=None,
                                 global_data: list = None, norm_loads: list = None, progress_cb=None):
        """Geometrie en lignes des charges surfaciques : une fleche par sommet,
        contour ferme par les queues, et remplissage semi-transparent entre le
        polygone et le contour. Retourne (lignes, remplissage), chacun ou None.

        F_max est calcule sur norm_loads (defaut : charges actives).
        """
        active = [ld for ld in (loads or []) if case_filter is None or ld.get("load_case_eid") in case_filter]
        if not active:
            return None, None
        ref = global_data if global_data is not None else self._planar_load_data
        index_of = {id(ld): i for i, ld in enumerate(ref)}

        def coeffs(ld):
            return float(ld.get("coeff1") or 1.0), float(ld.get("coeff2") or 1.0), float(ld.get("coeff3") or 1.0)

        f_max = 0.0
        for ld in (active if norm_loads is None else norm_loads):
            f_res = _resultant(ld, ("fx", "fy", "fz"))
            c1, c2, c3 = coeffs(ld)
            pts = ld.get("pts") or []
            if len(pts) >= 3:
                c_max = max(abs(self._interpolate_planar_coeff(pt, pts, c1, c2, c3)) for pt in pts)
            else:
                c_max = max(abs(c1), abs(c2), abs(c3))
            f_max = max(f_max, f_res * c_max)

        lines = LoadLines(self.ELEMENT_INDEX_ARRAY)
        max_tip = TIP_RATIO * scale
        fill_pts = vtk.vtkPoints()
        fill_polys = vtk.vtkCellArray()
        fill_ids = self._make_int_array()
        for ld in active:
            if progress_cb is not None:
                progress_cb()
            idx = index_of.get(id(ld), 0)
            pts = ld.get("pts") or []
            if len(pts) < 3:
                continue
            f_res = _resultant(ld, ("fx", "fy", "fz"))
            if f_max < 1e-9 or f_res < 1e-9:
                continue
            c1, c2, c3 = coeffs(ld)
            f_dir = (float(ld.get("fx") or 0.0) / f_res, float(ld.get("fy") or 0.0) / f_res, float(ld.get("fz") or 0.0) / f_res)
            tails = []
            for pt in pts:
                coeff = self._interpolate_planar_coeff(pt, pts, c1, c2, c3)
                length = f_res * abs(coeff) / f_max * scale
                d = f_dir if coeff >= 0 else (-f_dir[0], -f_dir[1], -f_dir[2])
                tail = (pt[0] - d[0]*length, pt[1] - d[1]*length, pt[2] - d[2]*length)
                tails.append(tail)
                lines.add_arrow(tail, d, length, max_tip, idx)
            lines.add_polyline(tails, idx, closed=True)
            n = len(pts)
            for i in range(n):
                j = (i + 1) % n
                quad = [fill_pts.InsertNextPoint(*p) for p in (pts[i], pts[j], tails[j], tails[i])]
                for tri in ((quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])):
                    fill_polys.InsertNextCell(3, tri)
                    fill_ids.InsertNextValue(idx)

        fill_pd = None
        if fill_polys.GetNumberOfCells():
            fill_pd = vtk.vtkPolyData()
            fill_pd.SetPoints(fill_pts)
            fill_pd.SetPolys(fill_polys)
            fill_pd.GetCellData().AddArray(fill_ids)
        return lines.to_polydata(), fill_pd

    def _build_planar_load_actors(self, loads: list, scale: float, color: tuple,
                                   case_filter=None, line_width: float = 1.5,
                                   global_data: list = None, norm_loads: list = None) -> list:
        """Acteurs de lignes + remplissage des charges surfaciques ; liste de (actor, -1)."""
        lines_pd, fill_pd = self._build_planar_load_lines(loads, scale, case_filter=case_filter,
                                                          global_data=global_data, norm_loads=norm_loads)
        actors = [self._make_load_line_actor(lines_pd, color, line_width), self._make_load_fill_actor(fill_pd, color)]
        return [(actor, -1) for actor in actors if actor]

    @staticmethod
    def _interpolate_planar_coeff(pt, pts, c1, c2, c3) -> float:
        """Interpole le coefficient de variation au point pt par le plan defini
        par les 3 premiers points du polygone avec les coefficients c1/c2/c3.

        Si le plan est degenere (points colineaires), retourne la moyenne des 3
        coefficients.
        """
        import math
        if len(pts) < 3:
            return (c1 + c2 + c3) / 3.0

        p0 = pts[0]
        p1 = pts[1]
        p2 = pts[2]

        # Vecteurs du plan
        v1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        v2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])

        # Norme de chaque vecteur
        n1 = math.sqrt(v1[0]**2 + v1[1]**2 + v1[2]**2)
        n2 = math.sqrt(v2[0]**2 + v2[1]**2 + v2[2]**2)

        if n1 < 1e-12 or n2 < 1e-12:
            return (c1 + c2 + c3) / 3.0

        # Chercher les coordonnees barycentriques du point dans le triangle p0/p1/p2
        # par projection dans le plan
        # Systeme : pt = p0 + alpha*v1 + beta*v2
        # Resoudre par moindres carres (dot product)
        d = pt[0] - p0[0], pt[1] - p0[1], pt[2] - p0[2]

        # Matrice 2x2 : [[v1.v1, v1.v2],[v1.v2, v2.v2]]
        a11 = v1[0]*v1[0] + v1[1]*v1[1] + v1[2]*v1[2]
        a12 = v1[0]*v2[0] + v1[1]*v2[1] + v1[2]*v2[2]
        a22 = v2[0]*v2[0] + v2[1]*v2[1] + v2[2]*v2[2]
        b1  = d[0]*v1[0]  + d[1]*v1[1]  + d[2]*v1[2]
        b2  = d[0]*v2[0]  + d[1]*v2[1]  + d[2]*v2[2]

        det = a11*a22 - a12*a12
        if abs(det) < 1e-18:
            return (c1 + c2 + c3) / 3.0

        alpha = (b1*a22 - b2*a12) / det
        beta  = (b2*a11 - b1*a12) / det

        # Le coefficient au point = interpolation lineaire :
        # coeff(p0) = c1, coeff(p1) = c2, coeff(p2) = c3
        return c1 + alpha * (c2 - c1) + beta * (c3 - c1)

    def _build_planar_load_polydata_batch(self, loads: list, scale: float,
                                           case_filter=None, global_data: list = None,
                                           progress_cb=None) -> dict:
        """Version thread-safe pour BuildLoadsWorker : {'arrows': lignes, 'fill': remplissage}."""
        lines_pd, fill_pd = self._build_planar_load_lines(loads, scale, case_filter=case_filter,
                                                          global_data=global_data, progress_cb=progress_cb)
        return {"arrows": lines_pd, "fill": fill_pd}

    def apply_loads_polydata_batch(self, batch: dict):
        """Applique les polydata pre-construits (depuis un worker) au renderer.

        Doit etre appele depuis le thread principal.
        batch = {
          'punctual_action'/'linear_action'/'planar_action': 'build'|'keep'|'clear',
          'punctual': {'arrows': vtkPolyData|None},               # si action == 'build'
          'linear':   {'arrows': vtkPolyData|None},
          'planar':   {'arrows': vtkPolyData|None, 'fill': vtkPolyData|None},
          'punctual_color': tuple, 'linear_color': tuple, 'planar_color': tuple,
        }
        'keep' : le type n'a pas change (ni visibilite ni donnees) -> acteurs
        existants laisses tels quels, pas de reconstruction.
        'clear' : type masque -> acteurs existants retires.
        'build' (defaut, retro-compatible) : reconstruction habituelle.
        """
        for kind, role in (("punctual", "punctual_load"), ("linear", "linear_load"), ("planar", "planar_load")):
            action = batch.get(f"{kind}_action", "build")
            actors = getattr(self, f"_{kind}_load_actors")
            if action == "keep":
                continue
            for actor in actors:
                self._remove_actor(actor)
            actors.clear()
            if action != "build" or not getattr(self, f"_show_{kind}_loads"):
                continue
            color = batch.get(f"{kind}_color", getattr(self, f"{kind}_load_color"))
            data = batch.get(kind, {})
            new_actors = [
                self._make_load_line_actor(data.get("arrows"), color, getattr(self, f"{kind}_load_line_width")),
                self._make_load_fill_actor(data.get("fill"), color),
            ]
            for actor in new_actors:
                if actor:
                    self._add_actor(actor, role=role, pickable=True)
                    actors.append(actor)

        self.render_window.Render()


    def load_planar_loads(self, loads: list):
        """Stocke les donnees de charges surfaciques et reconstruit le rendu si visible."""
        self._planar_load_data = list(loads or [])
        self.planar_load_count = len(self._planar_load_data)
        self._rebuild_planar_load_actors()

    def _rebuild_planar_load_actors(self):
        self._rebuild_load_actors("planar")

    def set_show_planar_loads(self, visible: bool):
        self._show_planar_loads = visible
        self._rebuild_planar_load_actors()

    def set_planar_load_scale(self, scale: float):
        self.planar_load_scale = max(0.1, float(scale))
        if self._show_planar_loads and self._planar_load_data:
            self._rebuild_planar_load_actors()

    def set_planar_load_style(self, color: tuple, line_width: float):
        """Applique couleur et epaisseur de trait (px) aux charges surfaciques."""
        self.planar_load_color = tuple(float(v) for v in color)
        self.planar_load_line_width = max(0.1, float(line_width))
        if self._show_planar_loads and self._planar_load_data:
            self._rebuild_planar_load_actors()

    def load_model(self, model_data: dict):
        self.clear_scene()
        self._has_model = True
        self._section_color_map = {}

        self._model_data = {
            "lines": list(model_data.get("lines", [])),
            "line_eids": list(model_data.get("line_eids", [])),
            "line_properties": list(model_data.get("line_properties", [])),
            "line_sections": list(model_data.get("line_sections", []) or []),
            "planars": list(model_data.get("planars", [])),
            "planar_eids": list(model_data.get("planar_eids", [])),
            "planar_properties": list(model_data.get("planar_properties", [])),
            "planar_thicknesses": list(model_data.get("planar_thicknesses", []) or []),
            "planar_eccentricities": list(model_data.get("planar_eccentricities", []) or []),
            "load_areas": list(model_data.get("load_areas", [])),
            "punctual_supports": list(model_data.get("punctual_supports", [])),
            "punctual_support_eids": list(model_data.get("punctual_support_eids", [])),
            "linear_supports": list(model_data.get("linear_supports", [])),
            "linear_support_eids": list(model_data.get("linear_support_eids", [])),
            "planar_supports": list(model_data.get("planar_supports", [])),
            "planar_support_eids": list(model_data.get("planar_support_eids", [])),
        }
        self._support_punctual_points = list(self._model_data["punctual_supports"])
        self._support_punctual_indexes = None
        self._hidden_items = set()

        # Charges ponctuelles — désactivé à chaque nouveau chargement
        self._show_punctual_loads = False
        self._punctual_load_data = list(model_data.get("punctual_loads", []) or [])
        self.punctual_load_count = int(model_data.get("punctual_load_count", len(self._punctual_load_data)) or 0)
        self._punctual_load_case_filter = None

        # Charges linéaires — désactivé à chaque nouveau chargement
        self._show_linear_loads = False
        self._linear_load_data = list(model_data.get("linear_loads", []) or [])
        self.linear_load_count = int(model_data.get("linear_load_count", len(self._linear_load_data)) or 0)
        self._linear_load_case_filter = None

        self.lines_count = int(model_data.get("linear_count", len(self._model_data["lines"])) or 0)
        self.planars_count = int(model_data.get("planar_count", len(self._model_data["planars"])) or 0)
        self.load_areas_count = int(model_data.get("load_area_count", len(self._model_data["load_areas"])) or 0)
        self.support_punctual_count = int(model_data.get("punctual_support_count", len(self._model_data["punctual_supports"])) or 0)
        self.support_linear_count = int(model_data.get("linear_support_count", len(self._model_data["linear_supports"])) or 0)
        self.support_planar_count = int(model_data.get("planar_support_count", len(self._model_data["planar_supports"])) or 0)

        self._rebuild_filtered_structural_actors()

        self._apply_visibility_state()
        self.set_line_widths(
            self.linear_line_width,
            self.planar_line_width,
            self.opening_line_width,
            self.load_area_line_width,
        )
        self.set_support_styles(
            self.support_punctual_size,
            self.support_punctual_line_width,
            self.support_linear_line_width,
            self.support_planar_line_width,
        )
        self.set_colors(
            self.linear_color,
            self.planar_color,
            self.opening_color,
            self.load_area_color,
            self.support_punctual_color,
            self.support_linear_color,
            self.support_planar_color,
        )
        self.set_faces_transparency(self._transparency_percent)
        self.set_show_marker(self._show_marker)
        self._minimap.clear_geometry()
        self._minimap.build_geometry()
        self._update_model_extent()
        self._grid_base = _grid.grid_base(self._model_data, self._clip.margin_pct)
        self._rebuild_grid()
        self.set_isometric_view()

    def _update_model_extent(self):
        """Plus grande dimension (m) de la boite englobante des filaires et surfaciques."""
        pts = [p for seg in self._model_data.get("lines", []) for p in seg]
        pts += [p for item in self._model_data.get("planars", []) for p in (item.get("outer") or [])]
        self._model_extent = max((max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3)), default=0.0) if pts else 0.0

    def effective_load_scale(self, kind: str) -> float:
        """Longueur (m) de la plus forte charge du type : fraction de la taille du modele
        en echelle automatique, sinon l'echelle manuelle du type."""
        if self.load_auto_scale and self._model_extent > 0:
            return AUTO_LOAD_SCALE_RATIO * self._model_extent
        return getattr(self, f"{kind}_load_scale")

    _LINE_ROLE_ALIASES = {"lines", "line", "linear", "element_linear"}
    _PLANAR_ROLE_ALIASES = {"planars", "planar", "element_planar"}

    def _filtered_element_indexes(self, role, props_key, role_aliases, filters):
        """Index visibles des filaires ou surfaciques : les isoles s'il y a une isolation
        (les filtres sont alors ignores), sinon ceux qui passent tous les filtres
        ((cle de propriete, noms admis ou None), ...) ; moins les elements masques."""
        items = list(self._model_data.get(props_key, []))
        if not items:
            return []
        if self._isolated_selection:
            isolated = {
                index
                for isolated_role, indexes in _indexes_by_role(self._isolated_selection).items()
                if isolated_role in role_aliases
                for index in indexes
                if index < len(items)
            }
            return self._without_hidden(role, sorted(isolated))
        indexes = [
            idx for idx, props in enumerate(items)
            if all(names is None or str((props or {}).get(key, "N/A")) in names for key, names in filters)
        ]
        return self._without_hidden(role, indexes)

    def _filtered_line_indexes(self):
        filters = (("section", self._filter_section_names), ("material", self._filter_material_names))
        return self._filtered_element_indexes("lines", "line_properties", self._LINE_ROLE_ALIASES, filters)

    def _filtered_planar_indexes(self):
        filters = (("thickness", self._filter_thickness_names), ("material", self._filter_material_names))
        return self._filtered_element_indexes("planars", "planar_properties", self._PLANAR_ROLE_ALIASES, filters)

    def _without_hidden(self, role, indexes):
        hidden = self._hidden_items
        return [i for i in indexes if (role, i) not in hidden] if hidden else indexes

    def _select_items_by_indexes(self, items, indexes):
        source = list(items or [])
        return [source[int(idx)] for idx in indexes if 0 <= int(idx) < len(source)]

    def _build_planar_edges_polydata(self, faces_pd):
        if faces_pd is None or faces_pd.GetNumberOfCells() == 0:
            return None
        merge = vtk.vtkCleanPolyData()
        merge.SetInputData(faces_pd)
        merge.Update()
        fe = vtk.vtkFeatureEdges()
        fe.SetInputData(merge.GetOutput())
        fe.BoundaryEdgesOn()
        fe.FeatureEdgesOn()
        fe.ManifoldEdgesOff()
        fe.NonManifoldEdgesOn()
        fe.SetFeatureAngle(10.0)
        fe.Update()
        out = vtk.vtkPolyData()
        out.DeepCopy(fe.GetOutput())
        return out if out.GetNumberOfCells() > 0 else None

    def _rebuild_planar_faces_actor(self):
        """Reconstruit uniquement l'acteur des faces surfaciques (plat, ou
        epaissi si _planar_thickness_enabled et mode Profiles), sans toucher
        aux autres acteurs. Separee de _rebuild_filtered_structural_actors
        pour pouvoir etre appelee seule depuis main_window._on_profiles_build_ready
        (fin du worker de construction des profils filaires) sans re-declencher
        ce dernier, qui a son propre pipeline pour _profiles_actor/_profiles_base_pd."""
        planar_indexes = self._filtered_planar_indexes()
        filtered_planars = self._select_items_by_indexes(self._model_data.get("planars", []), planar_indexes)
        if self._planar_thickness_enabled and self._display_mode in _PROFILE_MODES:
            filtered_thicknesses = self._select_items_by_indexes(self._model_data.get("planar_thicknesses", []) or [], planar_indexes)
            filtered_eccentricities = self._select_items_by_indexes(self._model_data.get("planar_eccentricities", []) or [], planar_indexes)
            planar_faces_pd = self._build_planar_thickness_polydata(
                filtered_planars, filtered_thicknesses, filtered_eccentricities, element_indexes=planar_indexes,
            )
        else:
            planar_faces_pd = self._build_faces_polydata(filtered_planars, element_indexes=planar_indexes)
        self._replace_actor(
            "_planar_faces_actor",
            self._make_surface_actor(planar_faces_pd, self.planar_color, self.planar_faces_base_opacity),
            role="planars",
            pickable=True,
        )
        self._replace_actor(
            "_planar_edges_actor",
            self._make_wire_actor(self._build_planar_edges_polydata(planar_faces_pd), (0.0, 0.0, 0.0), 1.0),
        )

    def _rebuild_profiles_actor(self, line_indexes=None, filtered_lines=None, filtered_line_sections=None, synchronous=True):
        """Reconstruit le solide des profils (couteux : tous les elements). La
        selection ne passe PAS par ici : elle ne fait qu'echanger le tableau de
        couleurs par cellule via _apply_profiles_selection_colors().

        synchronous=False : si l'affichage est en mode Profiles, ne reconstruit
        PAS ici (laisse l'acteur existant tel quel) - l'appelant relance la
        construction en arriere-plan (BuildProfilesWorker + barre de
        progression) pour eviter de geler l'UI sur un gros modele."""
        self._profiles_base_pd = None
        self._profiles_base_colors = None
        if self._display_mode not in _PROFILE_MODES:
            self._replace_actor("_profiles_actor", None, role="lines", pickable=True)
            return
        if not synchronous:
            return
        if line_indexes is None:
            line_indexes = self._filtered_line_indexes()
        if filtered_lines is None:
            filtered_lines = self._select_items_by_indexes(self._model_data.get("lines", []), line_indexes)
        if filtered_line_sections is None:
            filtered_line_sections = self._select_items_by_indexes(
                self._model_data.get("line_sections", []) or [], line_indexes
            )
        base_pd = self._build_profiles_polydata(filtered_lines, filtered_line_sections, element_indexes=line_indexes)
        self._apply_profiles_build_result(base_pd)

    def _apply_profiles_build_result(self, base_pd):
        """Cree/remplace l'acteur des profils a partir d'un polydata deja
        construit. Extrait de _rebuild_profiles_actor pour etre reutilisable
        par le callback de BuildProfilesWorker (switch de mode asynchrone)."""
        self._profiles_base_pd = base_pd
        self._profiles_base_colors = None
        if base_pd is not None:
            sc = base_pd.GetCellData().GetArray("section_colors")   # present si color_by_section
            if sc is not None:
                self._profiles_base_colors = vtk.vtkUnsignedCharArray()
                self._profiles_base_colors.DeepCopy(sc)
        self._replace_actor(
            "_profiles_actor",
            self._make_surface_actor(base_pd, self.linear_color, 1.0),
            role="lines",
            pickable=True,
        )
        self._apply_profiles_selection_colors()

    def _profiles_color_target(self):
        """(mapper, polydata, index des elements par cellule) des profils, None si rien a colorer."""
        actor = self._profiles_actor
        pd = self._profiles_base_pd
        if actor is None or pd is None or actor.GetMapper() is None or not pd.GetNumberOfCells():
            return None
        idx_arr = pd.GetCellData().GetArray(self.ELEMENT_INDEX_ARRAY)
        return None if idx_arr is None else (actor.GetMapper(), pd, idx_arr)

    def _selection_cell_colors(self, idx_arr, base, selected):
        """Tableau des couleurs par cellule : celles de base, selection surlignee."""
        if base is not None:
            rgb = vtk_to_numpy(base).copy()
        else:
            plain = _WIRE3D_COLOR if self._display_mode == "profiles_wire" else self.linear_color
            rgb = np.tile(np.array([round(c * 255.0) for c in plain], dtype=np.uint8), (idx_arr.GetNumberOfTuples(), 1))
        rgb[np.isin(vtk_to_numpy(idx_arr), list(selected))] = [round(c * 255.0) for c in self.selection_color]
        colors = numpy_to_vtk(rgb, deep=1, array_type=vtk.VTK_UNSIGNED_CHAR)
        colors.SetName("section_colors")
        return colors

    def _apply_profiles_selection_colors(self):
        """Applique la couleur de selection aux cellules des elements filaires
        selectionnes, en mutant le tableau de scalaires du polydata cache (pas de
        reconstruction geometrique). Restaure les couleurs de base sinon. Ne
        declenche pas de rendu : l'appelant s'en charge."""
        target = self._profiles_color_target()
        if target is None:
            return
        mapper, pd, idx_arr = target
        selected = {int(it["index"]) for it in self._selected_items if it.get("role") == "lines"}
        # Couleurs de section, ou None (toujours None en Filaire 3D)
        base = None if self._display_mode == "profiles_wire" else self._profiles_base_colors
        colors = self._selection_cell_colors(idx_arr, base, selected) if selected else base

        pd.GetCellData().SetScalars(colors)
        if colors is None:
            mapper.ScalarVisibilityOff()
        else:
            mapper.SetScalarModeToUseCellData()
            mapper.SetColorModeToDirectScalars()
            mapper.ScalarVisibilityOn()
        pd.Modified()

    # (role, cle des donnees du modele, attribut compteur) des elements hors filaires/surfaciques
    _STRUCTURE_ITEMS = (
        ("load_areas", "load_areas", "load_areas_count"),
        ("support_punctual", "punctual_supports", "support_punctual_count"),
        ("support_linear", "linear_supports", "support_linear_count"),
        ("support_planar", "planar_supports", "support_planar_count"),
    )

    def _rebuild_isolated_load_actors(self, kind: str, indexes: list):
        """Remplace les acteurs de charges d'un type par ceux des seules charges isolees."""
        data = getattr(self, f"_{kind}_load_data")
        self._replace_load_actors(kind, [data[i] for i in indexes], None)   # deja filtre par index

    def _rebuild_load_actors_for_isolation(self, isolated_by_role):
        for kind in ("punctual", "linear", "planar"):
            if isolated_by_role is None:
                getattr(self, f"_rebuild_{kind}_load_actors")()
                continue
            indexes = _isolated_load_indexes(
                isolated_by_role.get(f"{kind}_load", []),
                getattr(self, f"_{kind}_load_data"),
                getattr(self, f"_{kind}_load_case_filter"),
            )
            self._rebuild_isolated_load_actors(kind, indexes)

    def _visible_structure_items(self, isolated_by_role) -> dict:
        """{role: (elements visibles, index du modele ou None)} des parois et appuis."""
        visible = {}
        for role, data_key, count_attr in self._STRUCTURE_ITEMS:
            items = list(self._model_data.get(data_key, []) or [])
            indexes = _visible_indexes(role, len(items), isolated_by_role, self._hidden_items)
            if indexes is not None:
                items = [items[i] for i in indexes]
            setattr(self, count_attr, len(items))
            visible[role] = (items, indexes)
        return visible

    def _rebuild_filtered_structural_actors(self, rebuild_profiles=True):
        line_indexes = self._filtered_line_indexes()
        planar_indexes = self._filtered_planar_indexes()
        filtered_lines = self._select_items_by_indexes(self._model_data.get("lines", []), line_indexes)
        filtered_line_sections = self._select_items_by_indexes(self._model_data.get("line_sections", []) or [], line_indexes)
        filtered_planars = self._select_items_by_indexes(self._model_data.get("planars", []), planar_indexes)
        # None = pas d'isolation ; sinon les index du modele isoles, par role
        isolated_by_role = _indexes_by_role(self._isolated_selection) if self._isolated_selection else None

        self._rebuild_load_actors_for_isolation(isolated_by_role)
        visible = self._visible_structure_items(isolated_by_role)
        load_areas, load_area_indexes = visible["load_areas"]
        punctual_supports, punctual_support_indexes = visible["support_punctual"]
        linear_supports, linear_support_indexes = visible["support_linear"]
        planar_supports, planar_support_indexes = visible["support_planar"]
        self._update_grid_extent({
            "lines": filtered_lines, "planars": filtered_planars, "load_areas": load_areas,
            "punctual_supports": punctual_supports, "linear_supports": linear_supports,
            "planar_supports": planar_supports,
        })

        self.lines_count = len(filtered_lines)
        self.planars_count = len(filtered_planars)
        self._support_punctual_points = list(punctual_supports)
        self._support_punctual_indexes = punctual_support_indexes

        self._replace_actor(
            "_lines_actor",
            self._make_wire_actor(self._build_lines_polydata(filtered_lines, element_indexes=line_indexes), self.linear_color, self.linear_line_width),
            role="lines",
            pickable=True,
        )
        self._rebuild_profiles_actor(line_indexes, filtered_lines, filtered_line_sections, synchronous=rebuild_profiles)
        self._replace_actor(
            "_planar_actor",
            self._make_wire_actor(self._build_loops_wire_polydata(filtered_planars, element_indexes=planar_indexes), self.planar_color, self.planar_line_width),
            role="planars",
            pickable=True,
        )
        self._rebuild_planar_faces_actor()
        self._replace_actor(
            "_openings_actor",
            self._make_wire_actor(self._build_loops_wire_polydata(filtered_planars, openings=True, element_indexes=planar_indexes), self.opening_color, self.opening_line_width),
            role="planars",
            pickable=False,
        )
        self._replace_actor(
            "_load_areas_actor",
            self._make_wire_actor(self._build_loops_wire_polydata(load_areas, element_indexes=load_area_indexes), self.load_area_color, self.load_area_line_width),
            role="load_areas",
            pickable=True,
        )
        self._replace_actor(
            "_load_areas_faces_actor",
            self._make_surface_actor(self._build_faces_polydata(load_areas, element_indexes=load_area_indexes), self.load_area_color, self.load_areas_faces_base_opacity),
            role="load_areas",
            pickable=True,
        )
        self._replace_actor(
            "_support_punctual_actor",
            self._make_wire_actor(self._build_punctual_supports_polydata(punctual_supports, element_indexes=punctual_support_indexes), self.support_punctual_color, self.support_punctual_line_width),
            role="support_punctual",
            pickable=True,
        )
        self._replace_actor(
            "_support_linear_actor",
            self._make_wire_actor(self._build_lines_polydata(linear_supports, element_indexes=linear_support_indexes, include_section_colors=False), self.support_linear_color, self.support_linear_line_width),
            role="support_linear",
            pickable=True,
        )
        self._replace_actor(
            "_support_planar_actor",
            self._make_wire_actor(self._build_loops_wire_polydata(planar_supports, element_indexes=planar_support_indexes), self.support_planar_color, self.support_planar_line_width),
            role="support_planar",
            pickable=True,
        )
        self._replace_actor(
            "_support_planar_faces_actor",
            self._make_surface_actor(self._build_faces_polydata(planar_supports, element_indexes=planar_support_indexes), self.support_planar_color, self.support_planar_faces_base_opacity),
            role="support_planar",
            pickable=True,
        )
        # Le centroide d'un resultat d'appui surfacique ne reste que si un appui surfacique est isole
        if not (isolated_by_role or {}).get("support_planar"):
            self.clear_planar_support_result_centroid()
        self._apply_visibility_state()
        self._measure.invalidate()
        self.renderer.ResetCameraClippingRange()
        self.render_window.Render()

    def set_structural_filters(self, section_names=None, thickness_names=None, material_names=None, rebuild_profiles=True):
        """rebuild_profiles=False : ne reconstruit pas immediatement le solide
        des profils (coûteux) meme si l'affichage est en mode Profiles -
        l'appelant est alors responsable de relancer la construction en
        arriere-plan (cf. main_window._refresh_profiles_if_needed) pour
        garder la barre de progression et ne pas geler l'UI."""
        self._filter_section_names = None if section_names is None else set(str(v) for v in section_names)
        self._filter_thickness_names = None if thickness_names is None else set(str(v) for v in thickness_names)
        self._filter_material_names = None if material_names is None else set(str(v) for v in material_names)
        self._rebuild_filtered_structural_actors(rebuild_profiles=rebuild_profiles)

    def set_isolated_selection(self, selection, rebuild_profiles=True):
        """Isole un ou plusieurs éléments.

        Accepte :
        - None  → annule l'isolation
        - dict  {"role": str, "index": int} → isole un seul élément (compatibilité)
        - list  [{"role": str, "index": int}, ...] → isole plusieurs éléments

        rebuild_profiles=False : voir set_structural_filters.
        """
        if selection is None:
            self._isolated_selection = []
        elif isinstance(selection, dict):
            role = str(selection.get("role") or "").strip()
            index = int(selection.get("index", -1))
            self._isolated_selection = [{"role": role, "index": index}] if role and index >= 0 else []
        elif isinstance(selection, list):
            valid = []
            for item in selection:
                if isinstance(item, dict):
                    role = str(item.get("role") or "").strip()
                    index = int(item.get("index", -1))
                    if role and index >= 0:
                        valid.append({"role": role, "index": index})
            self._isolated_selection = valid
        else:
            self._isolated_selection = []
        self._anomaly_overlay.set_isolation(self._isolated_selection)
        self._rebuild_filtered_structural_actors(rebuild_profiles=rebuild_profiles)

    def set_hidden_items(self, items, rebuild_profiles=True):
        """Masque les items {role, index} donnes (cases decochees de l'arbre Systemes)."""
        self._hidden_items = {(item["role"], item["index"]) for item in items or []}
        self._rebuild_filtered_structural_actors(rebuild_profiles=rebuild_profiles)

    def has_isolated_selection(self) -> bool:
        return bool(self._isolated_selection)

    def get_isolated_selection(self) -> list:
        """Retourne une copie de la liste des éléments actuellement isolés."""
        return [dict(item) for item in (self._isolated_selection or [])]

    def get_visible_planar_eids(self) -> list:
        """Retourne les EIDs des éléments surfaciques actuellement visibles (filtres + isolation)."""
        indexes = self._filtered_planar_indexes()
        all_eids = list(self._model_data.get("planar_eids", []) or [])
        return [int(all_eids[i]) for i in indexes if 0 <= i < len(all_eids) and all_eids[i] is not None]

    def get_visible_linear_eids(self) -> list:
        """Retourne les EIDs des éléments filaires actuellement visibles (filtres + isolation)."""
        indexes = self._filtered_line_indexes()
        all_eids = list(self._model_data.get("line_eids", []) or [])
        return [int(all_eids[i]) for i in indexes if 0 <= i < len(all_eids) and all_eids[i] is not None]

    def refresh_mesh(self, all_nodes: list, all_connectivity_by_eid: dict):
        """Reconstruit le maillage VTK en ne gardant que les éléments visibles.

        Args:
            all_nodes: liste complète de (x, y, z) — positions de tous les nœuds FEM.
            all_connectivity_by_eid: dict {eid: [[n0,n1,n2], ...]} — faces par EID.
        """
        visible_planar = set(self.get_visible_planar_eids())
        visible_linear = set(self.get_visible_linear_eids())
        visible = visible_planar | visible_linear

        filtered_connectivity = []
        for eid, faces in (all_connectivity_by_eid or {}).items():
            if int(eid) in visible:
                filtered_connectivity.extend(faces)

        # S'assurer que le flag est activé avant de (re)construire l'acteur,
        # puisque load_mesh utilise _show_mesh pour fixer la visibilité initiale.
        self._show_mesh = True
        self.load_mesh(all_nodes, filtered_connectivity)

    def set_linear_result_scale_factor(self, scale_factor: float):
        try:
            value = float(scale_factor)
        except Exception:
            value = 1.0
        self._linear_result_scale_factor = max(0.1, min(10.0, value))

    def sizeHint(self):
        return QSize(900, 600)

    def minimumSizeHint(self):
        return QSize(400, 300)

