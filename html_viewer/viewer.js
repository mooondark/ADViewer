// Visionneuse de la page exportee : scene vtk.js, clic, masquage, panneaux.
import "@kitware/vtk.js/Rendering/Profiles/Geometry";
import vtkGenericRenderWindow from "@kitware/vtk.js/Rendering/Misc/GenericRenderWindow";
import vtkActor from "@kitware/vtk.js/Rendering/Core/Actor";
import vtkMapper from "@kitware/vtk.js/Rendering/Core/Mapper";
import vtkPolyData from "@kitware/vtk.js/Common/DataModel/PolyData";
import vtkDataArray from "@kitware/vtk.js/Common/Core/DataArray";
import { hiddenItems, nodeState, setChecked, takeTuples, visibleCells } from "./logic.js";

const ROLES = ["lines", "planars", "load_areas", "support_punctual", "support_linear", "support_planar"];
const TYPES = { Float32Array, Uint32Array, Int32Array, Uint8Array };
const VIEWS = {
  front: [[0, -1, 0], [0, 0, 1]],
  top: [[0, 0, 1], [0, 1, 0]],
  right: [[1, 0, 0], [0, 0, 1]],
  iso: [[1, -1, 1], [0, 0, 1]],
};
const CLICK_MOVE = 4;   // pixels CSS
const PICK_RADIUS = 4;  // pixels ecran

const payload = JSON.parse(document.getElementById("data").textContent);
const ui = payload.ui;
const view = document.getElementById("view");
const entries = [];
const hiddenRoles = new Set();
const roleBoxes = new Map();
let systems = [];
let props = {};
let selectedKey = null;
let grw, renderer, renderWindow, apiWindow, selector;

function make(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}

function checkbox(onChange) {
  const box = make("input");
  box.type = "checkbox";
  box.checked = true;
  box.addEventListener("change", () => onChange(box.checked));
  return box;
}

async function gunzip(b64) {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).arrayBuffer();
}

async function unpack(block) {
  return block && new TYPES[block.type](await gunzip(block.b64));
}

function cellArray(name, values) {
  return vtkDataArray.newInstance({ name, numberOfComponents: 3, values });
}

function roleOf(key) {
  return key && key.slice(0, key.lastIndexOf(":"));
}

// Couleurs par cellule : celles de section, la selection surlignee dans tous les acteurs de son role.
function paint() {
  const role = roleOf(selectedKey);
  const index = selectedKey && Number(selectedKey.slice(role.length + 1));
  const highlight = payload.colors.selection.map((c) => Math.round(c * 255));
  for (const e of entries) {
    let colors = e.colors;
    if (e.a.role === role && e.ids.includes(index)) {
      if (!colors) {
        const base = e.a.color.map((c) => Math.round(c * 255));
        colors = new Uint8Array(e.ids.length * 3).map((_, i) => base[i % 3]);
      } else {
        colors = colors.slice();
      }
      e.ids.forEach((id, k) => id === index && colors.set(highlight, k * 3));
    }
    e.pd.getCellData().setScalars(colors ? cellArray("colors", colors) : null);
    e.mapper.setScalarVisibility(!!colors);
    e.pd.modified();
  }
}

function render() {
  renderWindow.render();
}

function showProps() {
  const panel = document.getElementById("props");
  panel.replaceChildren();
  const sheet = selectedKey && props[selectedKey];
  if (!sheet) {
    panel.append(make("p", ui.html_page_no_selection));
    return;
  }
  panel.append(make("h3", sheet.title));
  for (const section of sheet.sections) {
    if (section.title) panel.append(make("h4", section.title));
    const table = make("table");
    for (const [label, kind, value] of section.rows) {
      const row = table.insertRow();
      row.insertCell().textContent = label;
      const cell = row.insertCell();
      if (kind === "bool") {
        const box = make("input");
        box.type = "checkbox";
        box.disabled = true;
        box.checked = value;
        cell.append(box);
      } else {
        cell.textContent = value;
      }
    }
    panel.append(table);
  }
  if (sheet.message) panel.append(make("p", sheet.message));
}

function select(key) {
  selectedKey = key;
  showProps();
  paint();
  render();
}

function applyVisibility() {
  const hidden = hiddenItems(systems);
  for (const e of entries) {
    const v = visibleCells(e.mesh, e.a.role, hidden, hiddenRoles);
    e.pd.getVerts().setData(v.verts);
    e.pd.getLines().setData(v.lines);
    e.pd.getPolys().setData(v.polys);
    e.ids = v.ids;
    e.colors = takeTuples(e.mesh.colors, v.order, 3);
    if (e.mesh.normals) e.pd.getCellData().setNormals(cellArray("Normals", takeTuples(e.mesh.normals, v.order, 3)));
    e.actor.setVisibility(v.order.length > 0);
  }
  if (selectedKey && (hidden.has(selectedKey) || hiddenRoles.has(roleOf(selectedKey)))) selectedKey = null;
  select(selectedKey);
}

function setTypeVisible(role, visible) {
  if (visible) hiddenRoles.delete(role);
  else hiddenRoles.add(role);
  if (roleBoxes.has(role)) roleBoxes.get(role).checked = visible;
  applyVisibility();
}

function refreshBoxes(nodes) {
  for (const node of nodes) {
    const state = nodeState(node);
    node.box.checked = state === "checked";
    node.box.indeterminate = state === "partial";
    refreshBoxes(node.children);
  }
}

function setSystemChecked(path, checked) {
  let node = systems[path[0]];
  for (const i of path.slice(1)) node = node.children[i];
  setChecked(node, checked);
  refreshBoxes(systems);
  applyVisibility();
}

function systemsList(nodes, path) {
  const list = make("ul");
  nodes.forEach((node, i) => {
    const nodePath = [...path, i];
    const item = make("li");
    const label = make("label");
    node.box = checkbox((checked) => setSystemChecked(nodePath, checked));
    node.box.dataset.path = nodePath.join(".");
    label.append(node.box, make("span", node.label));
    item.append(label);
    if (node.children.length) item.append(systemsList(node.children, nodePath));
    list.append(item);
  });
  return list;
}

function buildPanels() {
  const types = document.getElementById("types");
  for (const role of ROLES.filter((r) => entries.some((e) => e.a.role === r))) {
    const label = make("label");
    const box = checkbox((checked) => setTypeVisible(role, checked));
    roleBoxes.set(role, box);
    label.append(box, make("span", ui[`html_type_${role}`]));
    types.append(label);
  }
  document.getElementById("systems").append(systemsList(systems, []));
  refreshBoxes(systems);
}

function setView(name) {
  const camera = renderer.getActiveCamera();
  if (VIEWS[name]) {
    const [direction, up] = VIEWS[name];
    camera.setFocalPoint(0, 0, 0);
    camera.setPosition(...direction);
    camera.setViewUp(...up);
  }
  renderer.resetCamera();
  render();
}

function addActor(a, mesh) {
  const pd = vtkPolyData.newInstance();
  pd.getPoints().setData(mesh.points, 3);
  const mapper = vtkMapper.newInstance();
  mapper.setInputData(pd);
  mapper.setScalarModeToUseCellData();
  mapper.setColorModeToDirectScalars();
  const actor = vtkActor.newInstance();
  actor.setMapper(mapper);
  actor.setPickable(a.pickable);
  const p = actor.getProperty();
  p.setColor(...a.color);
  p.setOpacity(a.opacity);
  p.setRepresentation(a.representation);
  p.setLineWidth(a.lineWidth);
  p.setPointSize(a.pointSize);
  p.setEdgeVisibility(a.edge);
  p.setEdgeColor(...a.edgeColor);
  p.setLighting(a.lighting);
  p.setAmbient(a.ambient);
  p.setDiffuse(a.diffuse);
  p.setSpecular(a.specular);
  p.setSpecularPower(a.specularPower);
  if (a.phong) p.setInterpolationToPhong();
  renderer.addActor(actor);
  entries.push({ a, mesh, pd, mapper, actor, ids: mesh.element_index, colors: null });
}

// Pixels CSS depuis le coin haut gauche de #view <-> pixels ecran depuis le coin bas gauche.
function project(point) {
  const [x, y] = apiWindow.worldToDisplay(...point, renderer);
  const ratio = window.devicePixelRatio;
  return [x / ratio, (apiWindow.getSize()[1] - y) / ratio];
}

async function pick(x, y) {
  const ratio = window.devicePixelRatio;
  const [width, height] = apiWindow.getSize();
  const px = Math.round(x * ratio);
  const py = Math.round(height - y * ratio);
  const r = PICK_RADIUS;
  const data = await selector.getSourceDataAsync(
    renderer, Math.max(px - r, 0), Math.max(py - r, 0), Math.min(px + r, width - 1), Math.min(py + r, height - 1),
  );
  if (!data) return null;
  const offsets = [];
  for (let dx = -r; dx <= r; dx++) for (let dy = -r; dy <= r; dy++) offsets.push([dx, dy]);
  offsets.sort((a, b) => a[0] ** 2 + a[1] ** 2 - b[0] ** 2 - b[1] ** 2);
  for (const [dx, dy] of offsets) {
    const nodes = data.generateSelection(px + dx, py + dy, px + dx, py + dy);
    if (!nodes || !nodes.length) continue;
    const { prop, attributeID } = nodes[0].getProperties();
    const e = entries.find((entry) => entry.actor === prop);
    if (e && attributeID < e.ids.length) return `${e.a.role}:${e.ids[attributeID]}`;
  }
  return null;
}

function listenClicks() {
  let down = null;
  view.addEventListener("pointerdown", (event) => {
    down = event.button === 0 ? [event.clientX, event.clientY] : null;
  });
  view.addEventListener("pointerup", async (event) => {
    if (!down || Math.hypot(event.clientX - down[0], event.clientY - down[1]) >= CLICK_MOVE) return;
    down = null;
    const rect = view.getBoundingClientRect();
    select(await pick(event.clientX - rect.left, event.clientY - rect.top));
  });
}

async function init() {
  const probe = document.createElement("canvas");
  if (!(probe.getContext("webgl2") || probe.getContext("webgl"))) throw new Error("WebGL indisponible");
  const data = JSON.parse(new TextDecoder().decode(await gunzip(payload.data.b64)));
  props = data.props;
  systems = data.systems;
  const meshes = await Promise.all(payload.actors.map(async (a) => {
    const mesh = {};
    for (const key of ["points", "verts", "lines", "polys", "element_index", "colors", "normals"]) mesh[key] = await unpack(a[key]);
    return mesh;
  }));

  grw = vtkGenericRenderWindow.newInstance({ background: payload.colors.background });
  grw.setContainer(view);
  grw.resize();
  renderer = grw.getRenderer();
  renderWindow = grw.getRenderWindow();
  apiWindow = grw.getApiSpecificRenderWindow();
  selector = apiWindow.createSelector();
  selector.setFieldAssociation(1);   // cellules
  payload.actors.forEach((a, i) => addActor(a, meshes[i]));

  const c = payload.camera;
  const camera = renderer.getActiveCamera();
  camera.setPosition(...c.position);
  camera.setFocalPoint(...c.focalPoint);
  camera.setViewUp(...c.viewUp);
  camera.setParallelProjection(c.parallel);
  camera.setParallelScale(c.parallelScale);
  camera.setViewAngle(c.viewAngle);
  if (c.fit) renderer.resetCamera();
  else renderer.resetCameraClippingRange();

  buildPanels();
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => setView(button.dataset.view));
  }
  listenClicks();
  applyVisibility();
}

document.querySelectorAll("[data-ui]").forEach((el) => {
  el.textContent = ui[el.dataset.ui] ?? "";
});
for (const name of ["panel", "fg", "dim", "accent", "border"]) {
  if (payload.colors[name]) document.documentElement.style.setProperty(`--${name}`, payload.colors[name]);
}
const ready = init().catch((error) => {
  document.getElementById("error").textContent = ui.html_page_error;
  throw error;
});
window.ADV = {
  ready,
  pick,
  project,
  selected: () => selectedKey,
  setTypeVisible,
  setSystemChecked,
  counts: () => entries.map((e) => ({
    name: e.a.name,
    cells: e.pd.getNumberOfCells(),
    ids: e.ids.length,
    colors: e.pd.getCellData().getScalars()?.getNumberOfTuples() ?? null,
    normals: e.pd.getCellData().getNormals()?.getNumberOfTuples() ?? null,
  })),
};
