# -*- coding: utf-8 -*-
"""Outils de mesure : calculs purs, portage de html_viewer/logic.js."""

import math

import numpy as np
import vtk

import display_units as du
import viewer_config as _cfg
from viewer_config import tr_ui


def distance3(a, b):
    return math.dist(a, b)


def delta(a, b):
    return (b[0] - a[0], b[1] - a[1], b[2] - a[2])


def angle_at(a, b, c):
    """Angle en radians dans [0, pi] au point b entre ba et bc ; None si un cote est nul."""
    u = np.subtract(a, b, dtype=float)
    v = np.subtract(c, b, dtype=float)
    if not u.any() or not v.any():
        return None
    return float(math.atan2(np.linalg.norm(np.cross(u, v)), np.dot(u, v)))


def project_all(points, matrix, width, height):
    """(n, 3) -> x, y en pixels (origine en haut a gauche), profondeur ; NaN si w <= 0."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    if width <= 0 or height <= 0:
        return np.full((len(p), 3), np.nan)
    m = np.asarray(matrix, dtype=float)
    clip = np.hstack([p, np.ones((len(p), 1))]) @ m.T
    w = clip[:, 3]
    ok = w > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.stack([
            (clip[:, 0] / w + 1) * width / 2,
            (1 - clip[:, 1] / w) * height / 2,
            clip[:, 2] / w,
        ], axis=1)
    out[~ok] = np.nan
    return out


def nearest_node(screen, x, y, radius):
    """Indice du noeud le plus proche de (x, y) dans le rayon, -1 si aucun.
    A 1 px pres, le plus proche de la camera l'emporte."""
    best, best_d, best_depth = -1, math.inf, math.inf
    d = np.hypot(screen[:, 0] - x, screen[:, 1] - y)
    for i in np.flatnonzero(d <= radius):  # NaN ignores : comparaison fausse
        if d[i] < best_d - 1 or (d[i] <= best_d + 1 and screen[i, 2] < best_depth):
            best, best_d, best_depth = int(i), d[i], screen[i, 2]
    return best


_POINTS_NEEDED = {"distance": 2, "angle": 3}
_SNAP_RADIUS = 12  # pixels, comme le viewer HTML
_POINT_RADIUS = 4  # pixels, comme le cercle plein du viewer HTML
_HOVER_RADIUS = 8  # pixels, anneau du noeud survole
_CIRCLE_SEGMENTS = 24
_TEXT_HALO = 4  # pixels de marge autour du texte, couleur du fond
_TEXT_OFFSET = {"distance": 8, "angle": 14}  # pixels au-dessus du point, comme le viewer HTML


class MeasureController:
    """Etat et cotation VTK des outils de mesure (distance, angle) sur les noeuds du modele."""

    def __init__(self, viewer):
        self.viewer = viewer
        self.mode = None
        self.points = []   # coordonnees monde
        self.hover = None
        self._cache = None
        self._actors = None

    # --- etat
    def set_mode(self, mode):
        self.mode = mode
        self.points, self.hover = [], None
        if mode is not None and self._actors is None:
            self._create_actors()
        self.refresh()

    def invalidate(self):
        self._cache = None
        self.points, self.hover = [], None
        if self.mode is not None:
            self.refresh()

    def on_mouse_move(self, x, y):
        node = self._snap(x, y)
        if node != self.hover:
            self.hover = node
            self.refresh()

    def on_click(self, x, y):
        node = self._snap(x, y)
        if node is None:
            return
        if len(self.points) == _POINTS_NEEDED[self.mode]:
            self.points = []
        self.points.append(node)
        self.refresh()

    def _nodes(self):
        if self._cache is None:
            import html_export  # import circulaire avec viewer_widget
            scene = html_export.collect_scene(self.viewer)
            present = {i for i in html_export.present_items(scene) if i[0] not in html_export._LOAD_ROLES}
            self._cache = html_export.collect_nodes(self.viewer, present)["points"]
        return self._cache

    def _project(self, points):
        ren = self.viewer.renderer
        width, height = ren.GetSize()
        m = ren.GetActiveCamera().GetCompositeProjectionTransformMatrix(ren.GetTiledAspectRatio(), -1, 1)
        matrix = [[m.GetElement(i, j) for j in range(4)] for i in range(4)]
        return project_all(points, matrix, width, height), height

    def _snap(self, x, y):
        nodes = self._nodes()
        if self.mode is None or not len(nodes):
            return None
        screen, height = self._project(nodes)
        # VTK : origine en bas a gauche ; project_all : en haut a gauche
        i = nearest_node(screen, x, height - y, _SNAP_RADIUS)
        return None if i < 0 else tuple(float(c) for c in nodes[i])

    # --- texte
    def _value_text(self, kind, value):
        return f"{du.conv(value, kind):.{du.decimals(kind)}f}"

    def _measures(self):
        """(texte de la valeur, ligne de surcouche) d'une mesure terminee."""
        p = self.points
        length = lambda v: f"{self._value_text('length', v)} {du.unit('length')}"
        if self.mode == "distance":
            d = delta(p[0], p[1])
            value = length(distance3(p[0], p[1]))
            axes = "   ".join(f"{tr_ui(k)} : {length(c)}" for k, c in zip(
                ("html_page_delta_x", "html_page_delta_y", "html_page_delta_z"), d))
            return value, f"{tr_ui('html_page_distance')} : {value}   {axes}"
        a = angle_at(p[0], p[1], p[2])
        value = "-" if a is None else f"{self._value_text('angle', a)} {du.unit('angle')}"
        return value, (f"{tr_ui('html_page_angle')} : {value}   {tr_ui('html_page_side_1')} : "
                       f"{length(distance3(p[1], p[0]))}   {tr_ui('html_page_side_2')} : {length(distance3(p[1], p[2]))}")

    def overlay_lines(self):
        if self.mode is None:
            return []
        if len(self.points) < _POINTS_NEEDED[self.mode]:
            return [f"{tr_ui('html_page_' + self.mode)} : {tr_ui('html_page_measure_hint')}"]
        return [self._measures()[1]]

    # --- cotation VTK
    def _create_actors(self):
        viewer = self.viewer

        def actor2d(world=True):
            pd = vtk.vtkPolyData()
            mapper = vtk.vtkPolyDataMapper2D()
            mapper.SetInputData(pd)
            if world:   # sinon coordonnees ecran : les cercles sont recalcules a chaque rendu
                coord = vtk.vtkCoordinate()
                coord.SetCoordinateSystemToWorld()
                mapper.SetTransformCoordinate(coord)
            actor = vtk.vtkActor2D()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(*viewer.selection_color)
            actor.GetProperty().SetLineWidth(2.0)
            return actor, pd

        line, self._line_pd = actor2d()
        placed, self._placed_pd = actor2d(False)
        hover, self._hover_pd = actor2d(False)
        text = vtk.vtkTextActor()
        # position = point monde (reference) + decalage en pixels ecran : le texte reste au-dessus du point
        self._text_anchor = vtk.vtkCoordinate()
        self._text_anchor.SetCoordinateSystemToWorld()
        text.GetPositionCoordinate().SetCoordinateSystemToDisplay()
        text.GetPositionCoordinate().SetReferenceCoordinate(self._text_anchor)
        prop = text.GetTextProperty()
        prop.SetColor(*viewer.selection_color)
        prop.SetFontSize(16)
        prop.SetBold(True)
        prop.SetBackgroundOpacity(1.0)   # fond opaque : la ligne ne traverse pas le texte (halo du viewer HTML)
        prop.SetFrame(True)
        prop.SetFrameWidth(_TEXT_HALO)
        prop.SetJustificationToCentered()
        prop.SetVerticalJustificationToBottom()
        self._actors = [line, placed, hover, text]
        self._wanted = [False] * 4
        for actor in self._actors:
            actor.SetPickable(False)
            actor.SetVisibility(False)
        # ordre de dessin : ligne, texte (son fond masque la ligne), puis points par-dessus
        for actor in (line, text, placed, hover):
            viewer.renderer.AddViewProp(actor)
        viewer.renderer.AddObserver("StartEvent", lambda *_: self.on_render_start())

    @staticmethod
    def _fill_line(pd, points):
        pts = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        for p in points:
            pts.InsertNextPoint(*p)
        if len(points) >= 2:
            cells.InsertNextCell(len(points), list(range(len(points))))
        pd.SetPoints(pts)
        pd.SetLines(cells)
        pd.Modified()

    @staticmethod
    def _fill_circles(pd, centers, radius, filled):
        """Cercles en pixels ecran : disque (eventail de triangles) ou anneau (polyligne fermee)."""
        pts = vtk.vtkPoints()
        cells = vtk.vtkCellArray()
        for cx, cy in centers:
            first = pts.GetNumberOfPoints()
            if filled:
                pts.InsertNextPoint(cx, cy, 0)
            for k in range(_CIRCLE_SEGMENTS):
                a = 2 * math.pi * k / _CIRCLE_SEGMENTS
                pts.InsertNextPoint(cx + radius * math.cos(a), cy + radius * math.sin(a), 0)
            ring = first + 1 if filled else first
            for k in range(_CIRCLE_SEGMENTS):
                nxt = ring + (k + 1) % _CIRCLE_SEGMENTS
                if filled:
                    cells.InsertNextCell(3, [first, ring + k, nxt])
                else:
                    cells.InsertNextCell(2, [ring + k, nxt])
        pd.SetPoints(pts)
        if filled:
            pd.SetPolys(cells)
        else:
            pd.SetLines(cells)
        pd.Modified()

    def _place_text(self, text):
        value, _ = self._measures()
        p = self.points
        at = np.mean([p[0], p[1]], axis=0) if self.mode == "distance" else p[1]
        text.SetInput(value)
        self._text_anchor.SetValue(*at)
        text.GetPositionCoordinate().SetValue(0, _TEXT_OFFSET[self.mode])

    def refresh(self):
        viewer = self.viewer
        if self._actors is not None:
            line, placed, hover, text = self._actors
            for actor in (line, placed, hover):
                actor.GetProperty().SetColor(*viewer.selection_color)
            text.GetTextProperty().SetColor(*viewer.selection_color)
            text.GetTextProperty().SetBackgroundColor(*_cfg.VTK_BG)
            text.GetTextProperty().SetFrameColor(*_cfg.VTK_BG)
            complete = self.mode is not None and len(self.points) == _POINTS_NEEDED[self.mode]
            self._fill_line(self._line_pd, self.points)
            if complete:
                self._place_text(text)
            on = self.mode is not None
            self._wanted = [on and len(self.points) >= 2, on and bool(self.points),
                            on and self.hover is not None, complete]
            self.on_render_start()
        viewer._update_view_overlay(render=False)
        window = viewer.renderer.GetRenderWindow()
        if window is not None:
            window.Render()

    def on_render_start(self):
        if self._actors is None:
            return
        shown = [p for p in (*self.points, self.hover) if p is not None]
        behind = False
        if shown:
            screen, height = self._project(shown)
            behind = bool(np.isnan(screen).any())
            if not behind:
                # project_all : origine en haut a gauche ; VTK : en bas a gauche
                flat = [(x, height - y) for x, y, _ in screen]
                n = len(self.points)
                self._fill_circles(self._placed_pd, flat[:n], _POINT_RADIUS, True)
                self._fill_circles(self._hover_pd, flat[n:], _HOVER_RADIUS, False)
        for actor, wanted in zip(self._actors, self._wanted):
            actor.SetVisibility(wanted and not behind)
