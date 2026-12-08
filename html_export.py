# -*- coding: utf-8 -*-
"""Export HTML du modele 3D : extraction en numpy de la scene affichee,
donnees jointes, page et ecriture.

Le fichier part chez des clients : rien de masque dans le viewer (elements,
geometrie coupee, points inutilises) ne doit se retrouver dans le resultat.
"""

import base64
import gzip
import html
import json
import os
import string
import tempfile

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

import display_units
from element_properties import property_sheet
from viewer_config import font_face_css
from viewer_widget import VTKViewerWidget, _PROFILE_MODES

# (attribut de l'acteur, role, cliquable)
_ACTORS = (
    ("_lines_actor", "lines", True),
    ("_profiles_actor", "lines", True),
    ("_planar_actor", "planars", True),
    ("_planar_faces_actor", "planars", True),
    ("_planar_edges_actor", "planars", False),
    ("_openings_actor", "planars", False),
    ("_load_areas_actor", "load_areas", True),
    ("_load_areas_faces_actor", "load_areas", True),
    ("_support_punctual_actor", "support_punctual", True),
    ("_support_linear_actor", "support_linear", True),
    ("_support_planar_actor", "support_planar", True),
    ("_support_planar_faces_actor", "support_planar", True),
)
_COLORS = "export_colors"
_LOAD_KINDS = ("punctual", "linear", "planar")
_LOAD_ROLES = tuple(f"{kind}_load" for kind in _LOAD_KINDS)
# Rendu filaire exporte en plus d'un mode profiles : acteurs propres au rendu profiles, et opacite des faces "faces cachees".
_PROFILES_ONLY = ("_profiles_actor", "_planar_edges_actor", "_load_areas_actor", "_support_planar_actor")
_FACE_BASE_OPACITY = {
    "_planar_faces_actor": "planar_faces_base_opacity",
    "_load_areas_faces_actor": "load_areas_faces_base_opacity",
    "_support_planar_faces_actor": "support_planar_faces_base_opacity",
}
_PROPS_KEYS = {
    "lines": "line_properties",
    "planars": "planar_properties",
    "load_areas": "load_area_properties",
    "support_punctual": "punctual_support_properties",
    "support_linear": "linear_support_properties",
    "support_planar": "planar_support_properties",
    "punctual_load": "punctual_loads",
    "linear_load": "linear_loads",
    "planar_load": "planar_loads",
}
_ARRAY_TYPES = {
    np.dtype(np.float32): "Float32Array",
    np.dtype(np.float64): "Float64Array",
    np.dtype(np.uint32): "Uint32Array",
    np.dtype(np.int32): "Int32Array",
    np.dtype(np.uint8): "Uint8Array",
}
# Les textes des titres et boutons (data-ui) sont poses par le script depuis payload.ui.
_PAGE = string.Template("""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src blob:">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title</title>
<style>
$fonts
html, body { margin: 0; height: 100%; }
body { display: flex; background: var(--panel); color: var(--fg); font: 13px "Be Vietnam Pro", "Segoe UI", sans-serif; }
main { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; }
h1 { margin: 0; padding: 8px 12px; font-size: 16px; overflow-wrap: anywhere; }
h2 { margin: 0 0 6px; font-size: 13px; color: var(--accent); }
#stage { position: relative; flex: 1; min-height: 0; }
#view { position: absolute; inset: 0; overflow: hidden; }
#error { position: absolute; top: 12px; left: 12px; right: 12px; padding: 12px; background: var(--panel); border: 1px solid var(--border); }
#error:empty { display: none; }
#toolbar { display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 12px; }
button { padding: 4px 12px; font: inherit; color: inherit; background: transparent; border: 1px solid var(--border); border-radius: 4px; cursor: pointer; }
button:hover, button:focus-visible { border-color: var(--accent); }
#toolbar button { padding: 3px 6px; }
#modes { display: flex; gap: 6px; margin-left: auto; }
#modes[hidden] { display: none; }
#toolbar img { display: block; width: 24px; height: 24px; }
#toolbar button[aria-pressed=true] { border-color: var(--accent); background: var(--border); }
#measure { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
#measure * { fill: none; stroke: var(--selection); stroke-width: 2px; }
#measure .point { fill: var(--selection); }
#measure text { fill: var(--ink); stroke: var(--background); stroke-width: 4px; paint-order: stroke; text-anchor: middle; font: bold 13px "Be Vietnam Pro", "Segoe UI", sans-serif; }
aside { flex: 0 1 auto; min-width: 0; display: flex; flex-direction: column; }
#left { width: 260px; }
#right { width: 320px; }
.splitter { flex: none; width: 5px; background: var(--border); cursor: col-resize; touch-action: none; }
.splitter:hover, .splitter:focus-visible { background: var(--accent); }
section { flex: 1; min-height: 0; overflow: auto; padding: 8px 12px; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
#left section:first-child { flex: none; max-height: 50%; }
ul { list-style: none; margin: 0; padding: 0; }
ul ul { margin-left: 5px; }
ul ul li { position: relative; padding-left: 12px; }
ul ul li::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; border-left: 1px dotted var(--dim); }
ul ul li:last-child::before { bottom: auto; height: 10px; }
ul ul li::after { content: ""; position: absolute; left: 0; top: 10px; width: 10px; border-top: 1px dotted var(--dim); }
.node { display: flex; align-items: flex-start; gap: 5px; }
.node label { min-width: 0; }
.toggle { flex: none; width: 11px; height: 11px; margin-top: 5px; }
ul ul span.toggle { height: 0; margin-top: 10px; margin-left: -2px; width: 13px; border-top: 1px dotted var(--dim); }
button.toggle { padding: 0; font-size: 11px; line-height: 8px; border-color: var(--dim); border-radius: 0; }
label { display: block; padding: 1px 0; }
input[type=checkbox] { margin: 0 6px 0 0; vertical-align: middle; accent-color: var(--accent); }
h3 { margin: 0 0 6px; font-size: 13px; }
h4 { margin: 10px 0 4px; font-size: 12px; color: var(--dim); }
table { width: 100%; border-collapse: collapse; }
td { padding: 2px 4px; border-bottom: 1px solid var(--border); vertical-align: top; }
#props p { color: var(--dim); }
</style>
</head>
<body>
<aside id="left">
<section><h2 data-ui="html_page_types"></h2><div id="types"></div></section>
<section><h2 data-ui="html_page_systems"></h2><div id="systems"></div></section>
</aside>
<div class="splitter" data-panel="left" role="separator" aria-orientation="vertical" tabindex="0"></div>
<main>
<h1>$title</h1>
<div id="stage">
<div id="view"></div>
<svg id="measure" aria-hidden="true"></svg>
<div id="error" role="alert"></div>
</div>
<div id="toolbar">
<button type="button" data-view="fit" data-ui="html_page_fit"></button>
<button type="button" data-view="front" data-ui="html_page_front"></button>
<button type="button" data-view="top" data-ui="html_page_top"></button>
<button type="button" data-view="right" data-ui="html_page_right"></button>
<button type="button" data-view="iso" data-ui="html_page_iso"></button>
<button type="button" data-measure="distance" data-ui="html_page_distance" aria-pressed="false"></button>
<button type="button" data-measure="angle" data-ui="html_page_angle" aria-pressed="false"></button>
<div id="modes" hidden>
<button type="button" data-mode="profiles" data-ui="html_page_view_profiles" aria-pressed="true"></button>
<button type="button" data-mode="wire" data-ui="html_page_view_wire" aria-pressed="false"></button>
</div>
</div>
</main>
<div class="splitter" data-panel="right" role="separator" aria-orientation="vertical" tabindex="0"></div>
<aside id="right">
<section><h2 data-ui="html_page_properties"></h2><div id="props"></div></section>
</aside>
<script type="application/json" id="data">$data</script>
<script>$bundle</script>
</body>
</html>
""")


def _cell_arrays(polydata):
    """Dans l'ordre des donnees de cellules."""
    return polydata.GetVerts(), polydata.GetLines(), polydata.GetPolys()


def _keep_cells(polydata, keep):
    """Nouveau polydata reduit aux cellules ou `keep` est vrai (points partages)."""
    out = vtk.vtkPolyData()
    out.SetPoints(polydata.GetPoints())
    start = 0
    for source, setter in zip(_cell_arrays(polydata), (out.SetVerts, out.SetLines, out.SetPolys)):
        sizes = np.diff(vtk_to_numpy(source.GetOffsetsArray()))
        mask = keep[start:start + len(sizes)]
        start += len(sizes)
        connectivity = vtk_to_numpy(source.GetConnectivityArray())[np.repeat(mask, sizes)]
        offsets = np.concatenate(([0], np.cumsum(sizes[mask])))
        cells = vtk.vtkCellArray()
        cells.SetData(
            numpy_to_vtkIdTypeArray(offsets.astype(np.int64), deep=1),
            numpy_to_vtkIdTypeArray(connectivity.astype(np.int64), deep=1),
        )
        setter(cells)
    data = polydata.GetCellData()
    for i in range(data.GetNumberOfArrays()):
        array = data.GetArray(i)
        subset = numpy_to_vtk(vtk_to_numpy(array)[keep], deep=1, array_type=array.GetDataType())
        subset.SetName(array.GetName())
        out.GetCellData().AddArray(subset)
    if data.GetNormals() is not None:
        out.GetCellData().SetActiveNormals(data.GetNormals().GetName())
    return out


def _select(viewer, polydata, role, selection):
    wanted = [index for selected_role, index in selection if selected_role == role]
    index = vtk_to_numpy(polydata.GetCellData().GetArray(viewer.ELEMENT_INDEX_ARRAY))
    keep = np.isin(index, wanted)
    return _keep_cells(polydata, keep) if keep.any() else None


def _clip(polydata, planes):
    """vtkClipPolyData melange les donnees de cellules si les types sont mixtes :
    un type a la fois."""
    append = vtk.vtkAppendPolyData()
    kinds = np.repeat([0, 1, 2], [cells.GetNumberOfCells() for cells in _cell_arrays(polydata)])
    for kind in np.unique(kinds):
        part = _keep_cells(polydata, kinds == kind)
        for i in range(planes.GetNumberOfItems()):
            if not part.GetNumberOfCells():
                break
            clipper = vtk.vtkClipPolyData()
            clipper.SetInputData(part)
            clipper.SetClipFunction(planes.GetItemAsObject(i))
            clipper.Update()
            part = clipper.GetOutput()
        if part.GetNumberOfCells():
            append.AddInputData(part)
    if not append.GetNumberOfInputConnections(0):
        return None
    append.Update()
    return append.GetOutput()


def _displayed_polydata(viewer, actor, name, role, selection):
    """Copie de ce que l'acteur montre : couleurs, selection puis coupe. None si vide."""
    mapper = actor.GetMapper()
    polydata = vtk.vtkPolyData()
    polydata.DeepCopy(mapper.GetInput())
    assert polydata.GetNumberOfStrips() == 0
    if not polydata.GetNumberOfCells():
        return None

    if role == "grid":   # repere : ni selection ni coupe, un seul index factice
        index = vtk.vtkIntArray()
        index.SetName(viewer.ELEMENT_INDEX_ARRAY)
        index.SetNumberOfTuples(polydata.GetNumberOfCells())
        index.FillComponent(0, 0)
        polydata.GetCellData().AddArray(index)
        return polydata

    # Les scalaires des profils portent le surlignage de selection : couleurs de base.
    if name == "_profiles_actor":
        colors = None if viewer._display_mode == "profiles_wire" else viewer._profiles_base_colors
    elif mapper.GetScalarVisibility():
        colors = polydata.GetCellData().GetArray("section_colors")
    else:
        colors = None
    if colors is not None:
        copy = vtk.vtkUnsignedCharArray()
        copy.DeepCopy(colors)
        copy.SetName(_COLORS)
        polydata.GetCellData().AddArray(copy)

    # Apres une erreur de construction, l'ancien acteur des profils peut montrer des elements masques depuis.
    if name == "_profiles_actor":
        polydata = _select(viewer, polydata, role, {(role, i) for i in viewer._filtered_line_indexes()})
        if polydata is None:
            return None

    if selection is not None:
        if name == "_planar_edges_actor":
            # Un bord partage ne porte l'index que d'une paroi : aretes recalculees.
            faces = viewer._planar_faces_actor
            if faces is None:
                return None
            faces = _select(viewer, faces.GetMapper().GetInput(), role, selection)
            polydata = viewer._build_planar_edges_polydata(faces)
        else:
            polydata = _select(viewer, polydata, role, selection)

    planes = mapper.GetClippingPlanes()
    if polydata is not None and planes is not None and planes.GetNumberOfItems():
        polydata = _clip(polydata, planes)
    return polydata


def _geometry(viewer, polydata):
    """Tableaux numpy, sans les points qu'aucune cellule ne reference."""
    flats, is_id = [], []
    for cells in _cell_arrays(polydata):
        legacy = vtk.vtkIdTypeArray()
        cells.ExportLegacyFormat(legacy)
        flat = vtk_to_numpy(legacy).copy()
        offsets = vtk_to_numpy(cells.GetOffsetsArray())
        mask = np.ones(len(flat), dtype=bool)
        mask[offsets[:-1] + np.arange(len(offsets) - 1)] = False   # les "n" de "n, i0, i1, ..."
        flats.append(flat)
        is_id.append(mask)
    used = np.unique(np.concatenate([flat[mask] for flat, mask in zip(flats, is_id)]))
    for flat, mask in zip(flats, is_id):
        flat[mask] = np.searchsorted(used, flat[mask])

    data = polydata.GetCellData()
    colors = data.GetArray(_COLORS)
    normals = data.GetNormals()
    verts, lines, polys = (flat.astype(np.uint32) for flat in flats)
    return {
        "points": vtk_to_numpy(polydata.GetPoints().GetData())[used].astype(np.float32),
        "verts": verts,
        "lines": lines,
        "polys": polys,
        "element_index": vtk_to_numpy(data.GetArray(viewer.ELEMENT_INDEX_ARRAY)).astype(np.int32),
        "colors": None if colors is None else vtk_to_numpy(colors).astype(np.uint8),
        "normals": None if normals is None else vtk_to_numpy(normals).astype(np.float32),
    }


def collect_scene(viewer, selection: set[tuple[str, int]] | None = None, loads: bool = False,
                  grid: bool = False, wire: bool = False) -> list[dict]:
    """Une entree par acteur visible ; selection = {(role, index)}, None = tout ; loads : y compris les charges ;
    grid : y compris la grille ; wire : en mode profiles, y compris le rendu "faces cachees" (champ modes)."""
    scene = []
    wire = wire and viewer._display_mode in _PROFILE_MODES

    def add(actor, name, role, pickable, hidden_ok=False, modes=None):
        if actor is None or not (hidden_ok or actor.GetVisibility()):
            return
        polydata = _displayed_polydata(viewer, actor, name, role, selection)
        if polydata is None or not polydata.GetNumberOfCells():
            return
        prop = actor.GetProperty()
        scene.append({
            "name": name,
            "role": role,
            "pickable": pickable,
            "color": list(prop.GetColor()),
            "opacity": prop.GetOpacity(),
            "representation": prop.GetRepresentation(),
            "lineWidth": prop.GetLineWidth(),
            "pointSize": prop.GetPointSize(),
            "edge": bool(prop.GetEdgeVisibility()),
            "edgeColor": list(prop.GetEdgeColor()),
            "lighting": bool(prop.GetLighting()),
            "ambient": prop.GetAmbient(),
            "diffuse": prop.GetDiffuse(),
            "specular": prop.GetSpecular(),
            "specularPower": prop.GetSpecularPower(),
            "phong": prop.GetInterpolation() == vtk.VTK_PHONG,
            **_geometry(viewer, polydata),
        })
        if wire:
            if name in _PROFILES_ONLY:
                modes = ["profiles"]
            if modes:
                scene[-1]["modes"] = modes
            if name in _FACE_BASE_OPACITY:
                scene[-1]["opacityWire"] = getattr(viewer, _FACE_BASE_OPACITY[name]) * viewer._transparency_factor()

    for name, role, pickable in _ACTORS:
        add(getattr(viewer, name), name, role, pickable)
    if wire:   # masques en mode profiles
        if viewer._show_lines:
            add(viewer._lines_actor, "_lines_actor", "lines", True, hidden_ok=True, modes=["wire"])
        if viewer._show_planars:
            add(viewer._openings_actor, "_openings_actor", "planars", False, hidden_ok=True, modes=["wire"])
    if loads:
        for kind in _LOAD_KINDS:
            for i, actor in enumerate(getattr(viewer, f"_{kind}_load_actors")):
                add(actor, f"_{kind}_load_actors[{i}]", f"{kind}_load", True)
    if grid:
        for i, actor in enumerate(viewer._grid_actors):
            add(actor, f"_grid_actors[{i}]", "grid", False)
    return scene


def present_items(scene: list[dict]) -> set[tuple[str, int]]:
    return {(entry["role"], int(i)) for entry in scene if entry["role"] != "grid" for i in np.unique(entry["element_index"])}


_NODE_LISTS = {
    "lines": "lines", "planars": "planars", "load_areas": "load_areas", "support_punctual": "punctual_supports",
    "support_linear": "linear_supports", "support_planar": "planar_supports",
}


def _element_nodes(role, element):
    if role == "support_punctual":
        return [element]
    if role in ("lines", "support_linear"):
        return list(element)
    nodes = list(element["outer"])
    for loop in element.get("openings") or []:
        nodes += loop
    return nodes


def collect_nodes(viewer, present: set[tuple[str, int]]) -> dict:
    """Noeuds des elements presents, hors boite de coupe, fusionnes a 1 mm ; links = (noeud, index dans keys)."""
    cells, points, keys, links = {}, [], [], []
    for role, index in sorted(present):
        found = set()
        for point in _element_nodes(role, viewer._model_data[_NODE_LISTS[role]][index]):
            if not viewer._clip.accepts_point(point):
                continue
            # shortcut: deux noeuds de part et d'autre d'une frontiere de cellule ne fusionnent pas, acceptable a 1 mm
            cell = tuple(round(float(c) / 1e-3) for c in point)
            if cell not in cells:
                cells[cell] = len(points)
                points.append([float(c) for c in point])
            found.add(cells[cell])
        if found:
            links += [(node, len(keys)) for node in sorted(found)]
            keys.append(_key(role, index))
    return {
        "points": np.array(points, dtype=np.float64).reshape(-1, 3),
        "links": np.array(links, dtype=np.int32).reshape(-1, 2),
        "keys": keys,
    }


def exportable_selection(scene: list[dict], selected_items: list[dict]) -> set[tuple[str, int]]:
    """Elements selectionnes presents dans la scene, roles ramenes a ceux de la scene."""
    aliases = {alias: "lines" for alias in VTKViewerWidget._LINE_ROLE_ALIASES}
    aliases.update({alias: "planars" for alias in VTKViewerWidget._PLANAR_ROLE_ALIASES})
    wanted = {(aliases.get(item["role"], item["role"]), int(item["index"])) for item in selected_items}
    return wanted & present_items(scene)


def _key(role, index):
    return "%s:%d" % (role, index)


def systems_payload(systems_tree: dict, direct_items: dict, present: set, label, unchecked=frozenset()) -> list[dict]:
    """Systemes qui contiennent un element present, avec leurs parents. unchecked : systemes decoches
    dans le viewer. Un enfant retire ne laisse que son etat (pruned), pour que le parent garde l'etat du viewer."""
    nodes = systems_tree.get("nodes") or {}

    def children_of(eid):
        children = nodes[eid].get("children") or []
        # systemes : ordre de l'arbre du viewer ; branche Chargement (cles en chaine) : ordre de load_tree
        return [c for c in (children if isinstance(eid, str) else sorted(children)) if c in nodes]

    def state(eid):
        # Qt.ItemIsAutoTristate : seules les feuilles ont un etat propre
        states = {state(c) for c in children_of(eid)}
        if not states:
            return "unchecked" if eid in unchecked else "checked"
        return states.pop() if len(states) == 1 else "partial"

    def build(eids):
        out = []
        for eid in eids:
            items = [_key(i["role"], i["index"]) for i in direct_items.get(eid) or [] if (i["role"], i["index"]) in present]
            kept, pruned = [], []
            for child in children_of(eid):
                built = build([child])
                kept += built
                if not built:
                    pruned.append(state(child))
            if items or kept:
                out.append({"label": label(nodes[eid]), "items": items, "children": kept,
                            "checked": state(eid) != "unchecked", "pruned": pruned})
        return out

    return build([eid for eid in systems_tree.get("roots") or [] if eid in nodes])


def load_case_node_key(case_eid) -> str:
    """Cle du noeud d'un cas de charge dans l'arbre de la page (chaine : pas de conflit avec les EID de systemes)."""
    return "case:%d" % int(case_eid)


def with_load_branch(systems_tree: dict, direct_items: dict, model_data: dict, root_label: str) -> tuple[dict, dict]:
    """Copies de l'arbre des systemes et de ses membres, augmentees de la branche Chargement > familles > cas."""
    load_tree = model_data.get("load_tree") or []
    if not load_tree:
        return systems_tree, direct_items
    nodes = dict(systems_tree.get("nodes") or {})
    direct = dict(direct_items)

    def add(key, label, children):
        nodes[key] = {"user_name": label, "name": label, "children": children}

    families = []
    for family in load_tree:
        cases = []
        for case in family["cases"]:
            key = load_case_node_key(case["eid"])
            user_id = case.get("user_id")
            add(key, f"{user_id} - {case['name']}" if user_id not in (None, "") else case["name"], [])
            direct[key] = [
                {"role": f"{kind}_load", "index": index}
                for kind in _LOAD_KINDS
                for index, load in enumerate(model_data.get(f"{kind}_loads") or [])
                if load.get("load_case_eid") == case["eid"]
            ]
            cases.append(key)
        key = "family:%d" % int(family["eid"])
        add(key, family["name"], cases)
        families.append(key)
    add("loads", root_label, families)
    return {**systems_tree, "nodes": nodes, "roots": list(systems_tree.get("roots") or []) + ["loads"]}, direct


def _pack_bytes(raw: bytes) -> str:
    return base64.b64encode(gzip.compress(raw, compresslevel=6)).decode("ascii")


def _pack(value):
    if not isinstance(value, np.ndarray):
        return value
    return {"type": _ARRAY_TYPES[value.dtype], "b64": _pack_bytes(value.tobytes())}


def build_payload(viewer, scene: list[dict], model_data: dict, *, fit: bool, title: str, ui: dict, colors: dict,
                  system_label, unchecked_systems=frozenset(), icons: dict | None = None,
                  loads_root_label: str = "", hide_loads: bool = False) -> dict:
    """Donnees de la page ; proprietes et systemes limites aux elements presents dans la scene."""
    present = present_items(scene)
    nodes = collect_nodes(viewer, {item for item in present if item[0] not in _LOAD_ROLES})
    data = {
        "nodeKeys": nodes.pop("keys"),   # compressees avec les proprietes, qui portent les memes cles
        "props": {
            _key(role, index): property_sheet(role, model_data[_PROPS_KEYS[role]][index])
            for role, index in sorted(present)
        },
        "systems": systems_payload(
            *with_load_branch(model_data.get("systems_tree") or {}, model_data.get("system_direct_items") or {},
                              model_data, loads_root_label),
            present, system_label, unchecked_systems,
        ),
    }
    camera = viewer.renderer.GetActiveCamera()
    measure = {}
    for kind in ("length", "angle"):
        unit, decimals = display_units.state_for(kind)
        measure[kind] = {"unit": display_units.label(unit), "factor": display_units.scale(kind), "decimals": decimals}
    return {
        "title": title,
        "icons": icons or {},
        "ui": ui,
        "colors": {
            **colors,
            "selection": list(viewer.selection_color),
            "background": list(viewer.renderer.GetBackground()),
        },
        "camera": {
            "position": list(camera.GetPosition()),
            "focalPoint": list(camera.GetFocalPoint()),
            "viewUp": list(camera.GetViewUp()),
            "parallel": bool(camera.GetParallelProjection()),
            "parallelScale": camera.GetParallelScale(),
            "viewAngle": camera.GetViewAngle(),
            "fit": fit,
        },
        "wire": any("modes" in entry for entry in scene),
        "hiddenTypes": list(_LOAD_ROLES) if hide_loads else [],   # types decoches a l'ouverture de la page
        "actors": [{key: _pack(value) for key, value in entry.items()} for entry in scene],
        "nodes": {key: _pack(value) for key, value in nodes.items()},
        "measure": measure,
        "data": {"b64": _pack_bytes(json.dumps(data, ensure_ascii=False).encode("utf-8"))},
    }


def render_html(payload: dict, bundle_js: str) -> str:
    """Page autonome. Aucun "<" dans les donnees, pour qu'un nom ne puisse pas fermer le bloc."""
    return _PAGE.substitute(
        title=html.escape(payload["title"]),
        fonts=font_face_css(),
        data=json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c"),
        bundle=bundle_js.replace("</script", "<\\/script"),
    )


def write_atomic(path: str, text: str) -> None:
    """Ecrit sans jamais laisser un fichier tronque (fichier temporaire unique puis remplacement)."""
    fd, tmp = tempfile.mkstemp(
        dir=os.path.dirname(os.path.abspath(path)), prefix=os.path.basename(path) + ".", suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
