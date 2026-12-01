# -*- coding: utf-8 -*-
"""Export HTML du modele 3D : extraction en numpy de la scene affichee.

Le fichier part chez des clients : rien de masque dans le viewer (elements,
geometrie coupee, points inutilises) ne doit se retrouver dans le resultat.
"""

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

from viewer_widget import VTKViewerWidget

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


def _displayed_polydata(viewer, name, role, selection):
    """Copie de ce que l'acteur montre : couleurs, selection puis coupe. None si vide."""
    actor = getattr(viewer, name)
    mapper = actor.GetMapper()
    polydata = vtk.vtkPolyData()
    polydata.DeepCopy(mapper.GetInput())
    assert polydata.GetNumberOfStrips() == 0
    if not polydata.GetNumberOfCells():
        return None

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


def collect_scene(viewer, selection: set[tuple[str, int]] | None = None) -> list[dict]:
    """Une entree par acteur structurel visible ; selection = {(role, index)}, None = tout."""
    scene = []
    for name, role, pickable in _ACTORS:
        actor = getattr(viewer, name)
        if actor is None or not actor.GetVisibility():
            continue
        polydata = _displayed_polydata(viewer, name, role, selection)
        if polydata is None or not polydata.GetNumberOfCells():
            continue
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
    return scene


def present_items(scene: list[dict]) -> set[tuple[str, int]]:
    return {(entry["role"], int(i)) for entry in scene for i in np.unique(entry["element_index"])}


def exportable_selection(scene: list[dict], selected_items: list[dict]) -> set[tuple[str, int]]:
    """Elements selectionnes presents dans la scene, roles ramenes a ceux de la scene."""
    aliases = {alias: "lines" for alias in VTKViewerWidget._LINE_ROLE_ALIASES}
    aliases.update({alias: "planars" for alias in VTKViewerWidget._PLANAR_ROLE_ALIASES})
    wanted = {(aliases.get(item["role"], item["role"]), int(item["index"])) for item in selected_items}
    return wanted & present_items(scene)
