// Visionneuse de la page exportee : scene vtk.js, clic, masquage, panneaux.
import "@kitware/vtk.js/Rendering/Profiles/Geometry";
import vtkGenericRenderWindow from "@kitware/vtk.js/Rendering/Misc/GenericRenderWindow";
import vtkActor from "@kitware/vtk.js/Rendering/Core/Actor";
import vtkMapper from "@kitware/vtk.js/Rendering/Core/Mapper";
import vtkPolyData from "@kitware/vtk.js/Common/DataModel/PolyData";
import vtkDataArray from "@kitware/vtk.js/Common/Core/DataArray";
import { cellOfVertex, hiddenItems, keepCells, nodeState, setChecked, takeTuples, vertexEnds, visibleCells } from "./logic.js";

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
// Reglages de ConstrainedOrbitStyle (viewer_widget.py) : degres par pixel ecran, elevation bornee.
const AZIMUTH_SPEED = 0.35;
const ELEVATION_SPEED = 0.25;
const MAX_ELEVATION = 85;
const ZOOM_FACTOR = 1.12;
const DOUBLE_CLICK_MS = 350;
const DOUBLE_CLICK_PIXELS = 6;
const PANEL_MIN = 160;   // pixels CSS
const VIEW_MIN = 200;
const KEY_STEP = 20;
// Si les donnees de la page sont illisibles, ses textes le sont aussi.
const FALLBACK_ERROR = "Impossible d'afficher le modèle. / Unable to display the model.";

const view = document.getElementById("view");
const entries = [];
const hiddenRoles = new Set();
const roleBoxes = new Map();
let payload, ui;
let systems = [];
let props = {};
let selectedKey = null;
let pickCount = 0;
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

function uniform(color, count) {
  const rgb = color.map((c) => Math.round(c * 255));
  const out = new Uint8Array(count * 3);
  for (let i = 0; i < out.length; i++) out[i] = rgb[i % 3];
  return out;
}

function roleOf(key) {
  return key && key.slice(0, key.lastIndexOf(":"));
}

// Cellules et donnees de cellules d'un polydata ; couleurs toujours presentes : tampon non indexe, cf. pick().
function setCells(pd, mesh, cells, colors) {
  pd.getVerts().setData(cells.verts);
  pd.getLines().setData(cells.lines);
  pd.getPolys().setData(cells.polys);
  pd.getCellData().setScalars(cellArray("colors", colors));
  if (mesh.normals) pd.getCellData().setNormals(cellArray("Normals", takeTuples(mesh.normals, cells.order, 3)));
  pd.modified();
}

// Surlignage dans des acteurs a part : les gros tampons ne sont pas touches au clic.
function highlight() {
  const role = roleOf(selectedKey);
  const index = selectedKey && Number(selectedKey.slice(role.length + 1));
  for (const e of entries) {
    const twin = e.twin;
    if (e.a.role !== role) {
      twin.actor.setVisibility(false);
      continue;
    }
    const cells = keepCells(e.mesh, (id) => id === index);
    setCells(twin.pd, e.mesh, cells, uniform(payload.colors.selection, cells.order.length));
    twin.actor.setVisibility(cells.order.length > 0);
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
  highlight();
  render();
}

function applyVisibility() {
  const hidden = hiddenItems(systems);
  let vertices = 0;
  for (const e of entries) {
    const v = visibleCells(e.mesh, e.a.role, hidden, hiddenRoles);
    setCells(e.pd, e.mesh, v, takeTuples(e.mesh.colors, v.order, 3) ?? uniform(e.a.color, v.order.length));
    e.ids = v.ids;
    e.ends = vertexEnds(v, e.a.representation);
    vertices = Math.max(vertices, e.ends.at(-1) ?? 0);
    e.actor.setVisibility(v.order.length > 0);
  }
  // Au-dela de 2^24 sommets, vtk.js ajoute la passe des 8 bits hauts.
  selector.setMaximumCellId(vertices - 1);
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

// Boite +/- d'une branche : comme dans le viewer, seules les racines sont depliees a l'ouverture.
function toggle(node, list, path) {
  const button = make("button");
  button.type = "button";
  button.className = "toggle";
  button.dataset.path = path.join(".");
  button.setAttribute("aria-label", node.label);
  const expand = (open) => {
    list.hidden = !open;
    button.textContent = open ? "-" : "+";
    button.setAttribute("aria-expanded", String(open));
  };
  button.addEventListener("click", () => expand(list.hidden));
  expand(path.length === 1);
  return button;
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
    const row = make("div");
    row.className = "node";
    const children = node.children.length ? systemsList(node.children, nodePath) : null;
    const mark = children ? toggle(node, children, nodePath) : make("span");
    mark.classList.add("toggle");
    row.append(mark, label);
    item.append(row);
    if (children) item.append(children);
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

function moved() {
  renderer.resetCameraClippingRange();
  render();
}

// Orbite autour de la cible, verticale conservee ; dx, dy en pixels CSS (y vers le bas).
function orbit(dx, dy) {
  const camera = renderer.getActiveCamera();
  const focal = camera.getFocalPoint();
  const [x, y, z] = camera.getPosition().map((v, k) => v - focal[k]);
  const radius = Math.hypot(x, y, z) || 1;
  const step = window.devicePixelRatio * Math.PI / 180;
  const limit = MAX_ELEVATION * Math.PI / 180;
  const azimuth = Math.atan2(y, x) - dx * AZIMUTH_SPEED * step;
  const elevation = Math.min(Math.max(Math.atan2(z, Math.hypot(x, y)) + dy * ELEVATION_SPEED * step, -limit), limit);
  const flat = radius * Math.cos(elevation);
  camera.setPosition(
    focal[0] + flat * Math.cos(azimuth), focal[1] + flat * Math.sin(azimuth), focal[2] + radius * Math.sin(elevation),
  );
  camera.setViewUp(0, 0, 1);
  camera.orthogonalizeViewUp();
  moved();
}

// Le point cible suit le curseur.
function pan(dx, dy) {
  const camera = renderer.getActiveCamera();
  const forward = camera.getDirectionOfProjection();
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = (a) => a.map((v) => v / (Math.hypot(...a) || 1));
  const right = unit(cross(forward, camera.getViewUp()));
  const up = unit(cross(right, forward));
  const span = camera.getParallelProjection()
    ? 2 * camera.getParallelScale()
    : 2 * camera.getDistance() * Math.tan(camera.getViewAngle() * Math.PI / 360);
  const motion = right.map((v, k) => (dy * up[k] - dx * v) * span / view.clientHeight);
  camera.setFocalPoint(...camera.getFocalPoint().map((v, k) => v + motion[k]));
  camera.setPosition(...camera.getPosition().map((v, k) => v + motion[k]));
  moved();
}

function zoom(factor) {
  const camera = renderer.getActiveCamera();
  if (camera.getParallelProjection()) camera.zoom(factor);
  else camera.dolly(factor);
  moved();
}

function fit() {
  const camera = renderer.getActiveCamera();
  // Vue de dessus ou de dessous : Z est l'axe de visee, la verticale actuelle reste.
  if (Math.abs(camera.getDirectionOfProjection()[2]) < 0.999) {
    camera.setViewUp(0, 0, 1);
    camera.orthogonalizeViewUp();
  }
  renderer.resetCamera();
  render();
}

// Gauche : orbite ; milieu : deplacement, double clic : ajuster ; molette : zoom ; deux doigts : zoom et deplacement.
function listenNavigation() {
  const pointers = new Map();
  let middle = null;
  view.style.touchAction = "none";
  view.addEventListener("contextmenu", (event) => event.preventDefault());
  view.addEventListener("mousedown", (event) => {
    if (event.button === 1) event.preventDefault();   // defilement automatique du navigateur
  });
  view.addEventListener("wheel", (event) => {
    event.preventDefault();
    // Un cran vaut 100, ou 100 divise par l'echelle de l'ecran selon le navigateur : borne a un cran.
    const delta = event.deltaMode ? Math.sign(event.deltaY) : event.deltaY * window.devicePixelRatio / 100;
    const notches = Math.max(-1, Math.min(1, delta));
    zoom(ZOOM_FACTOR ** -notches);
  }, { passive: false });
  view.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 && event.button !== 1) return;
    const { clientX: x, clientY: y } = event;
    if (event.button === 1) {
      const double = middle && event.timeStamp - middle.time <= DOUBLE_CLICK_MS
        && Math.abs(x - middle.x) <= DOUBLE_CLICK_PIXELS && Math.abs(y - middle.y) <= DOUBLE_CLICK_PIXELS;
      middle = double ? null : { x, y, time: event.timeStamp };
      if (double) {
        fit();
        return;
      }
    }
    pointers.set(event.pointerId, { x, y, turn: event.button === 0 });
  });
  window.addEventListener("pointermove", (event) => {
    const pointer = pointers.get(event.pointerId);
    if (!pointer) return;
    if (!event.buttons) {   // relache hors de la fenetre
      pointers.delete(event.pointerId);
      return;
    }
    const dx = event.clientX - pointer.x;
    const dy = event.clientY - pointer.y;
    const other = [...pointers.values()].find((p) => p !== pointer);
    if (other) {
      const before = Math.hypot(pointer.x - other.x, pointer.y - other.y);
      const after = Math.hypot(event.clientX - other.x, event.clientY - other.y);
      if (before && after) zoom(after / before);
      pan(dx / 2, dy / 2);
    } else if (pointer.turn) orbit(dx, dy);
    else pan(dx, dy);
    pointer.x = event.clientX;
    pointer.y = event.clientY;
  });
  for (const type of ["pointerup", "pointercancel"]) {
    window.addEventListener(type, (event) => pointers.delete(event.pointerId));
  }
}

function makeActor(a, pd) {
  const mapper = vtkMapper.newInstance();
  mapper.setInputData(pd);
  mapper.setScalarModeToUseCellData();
  mapper.setColorModeToDirectScalars();
  // Sinon chaque clic reconstruit deux fois les tampons de tous les acteurs ; pick() traduit lui-meme les ids.
  mapper.setPopulateSelectionSettings(false);
  const actor = vtkActor.newInstance();
  actor.setMapper(mapper);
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
  return { pd, mapper, actor };
}

function addActor(a, mesh) {
  const pd = vtkPolyData.newInstance();
  pd.getPoints().setData(mesh.points, 3);
  const base = makeActor(a, pd);
  base.actor.setPickable(a.pickable);
  if (a.edge) base.mapper.setRelativeCoincidentTopologyPolygonOffsetParameters(2, 0);   // defaut de vtk.js
  entries.push({ a, mesh, ...base, ids: mesh.element_index });
}

// Apres tous les acteurs de base : opaque, un peu plus epais, decale vers la camera comme dans le viewer Qt.
function addTwin(e) {
  const pd = vtkPolyData.newInstance();
  pd.setPoints(e.pd.getPoints());   // memes coordonnees et meme recentrage que la base
  const twin = makeActor({ ...e.a, color: payload.colors.selection, opacity: 1, lineWidth: e.a.lineWidth + 1, pointSize: e.a.pointSize + 1 }, pd);
  twin.actor.setPickable(false);
  twin.actor.setVisibility(false);
  twin.mapper.setRelativeCoincidentTopologyPolygonOffsetParameters(-4, -4);
  twin.mapper.setRelativeCoincidentTopologyLineOffsetParameters(-4, -4);
  twin.mapper.setRelativeCoincidentTopologyPointOffsetParameters(-4, -4);
  e.twin = twin;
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
    // attributeID = sommet du tampon (gl_VertexID), pas une cellule
    const { prop, attributeID } = nodes[0].getProperties();
    const e = entries.find((entry) => entry.actor === prop);
    const cell = e ? cellOfVertex(e.ends, attributeID) : -1;
    if (e && cell < e.ids.length) return `${e.a.role}:${e.ids[cell]}`;
  }
  return null;
}

// Volets redimensionnables : glisser la separation, ou les fleches quand elle a le focus.
function listenSplitters() {
  const splitters = [...document.querySelectorAll(".splitter")];
  for (const splitter of splitters) {
    const panel = document.getElementById(splitter.dataset.panel);
    const sign = splitter.dataset.panel === "left" ? 1 : -1;
    const resize = (width) => {
      const taken = [...document.querySelectorAll("aside")].filter((a) => a !== panel).reduce((sum, a) => sum + a.offsetWidth, 0)
        + splitters.reduce((sum, s) => sum + s.offsetWidth, 0);
      panel.style.width = `${Math.max(PANEL_MIN, Math.min(width, window.innerWidth - taken - VIEW_MIN))}px`;
    };
    let start = null;
    splitter.setAttribute("aria-label", panel.querySelector("h2").textContent);
    splitter.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.preventDefault();   // pas de selection de texte pendant le glisser
      splitter.setPointerCapture(event.pointerId);
      start = { x: event.clientX, width: panel.offsetWidth };
    });
    splitter.addEventListener("pointermove", (event) => {
      if (start) resize(start.width + sign * (event.clientX - start.x));
    });
    splitter.addEventListener("lostpointercapture", () => {
      start = null;
    });
    splitter.addEventListener("keydown", (event) => {
      const step = { ArrowLeft: -KEY_STEP, ArrowRight: KEY_STEP }[event.key];
      if (!step) return;
      event.preventDefault();
      resize(panel.offsetWidth + sign * step);
    });
  }
  new ResizeObserver(() => grw.resize()).observe(view);
}

function listenClicks() {
  let down = null;
  view.addEventListener("pointerdown", (event) => {
    down = event.button === 0 && event.isPrimary ? [event.clientX, event.clientY] : null;   // pas au second doigt
  });
  view.addEventListener("pointerup", async (event) => {
    if (!down || Math.hypot(event.clientX - down[0], event.clientY - down[1]) >= CLICK_MOVE) return;
    down = null;
    const rect = view.getBoundingClientRect();
    const count = ++pickCount;
    const key = await pick(event.clientX - rect.left, event.clientY - rect.top);
    if (count === pickCount) select(key);   // un clic plus recent l'emporte
  });
}

async function init() {
  payload = JSON.parse(document.getElementById("data").textContent);
  ui = payload.ui;
  document.querySelectorAll("[data-ui]").forEach((el) => {
    el.textContent = ui[el.dataset.ui] ?? "";
  });
  for (const name of ["panel", "fg", "dim", "accent", "border"]) {
    if (payload.colors[name]) document.documentElement.style.setProperty(`--${name}`, payload.colors[name]);
  }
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
  grw.getInteractor().unbindEvents();   // navigation du viewer a la place de celle de vtk.js
  renderer = grw.getRenderer();
  renderWindow = grw.getRenderWindow();
  apiWindow = grw.getApiSpecificRenderWindow();
  selector = apiWindow.createSelector();
  selector.setFieldAssociation(1);   // cellules
  // Reglage global de vtk.js : decalages globaux nuls pour ne pas alourdir le rendu de la base,
  // celui des aretes repris par acteur (addActor), celui du surlignage relatif (addTwin).
  vtkMapper.setResolveCoincidentTopologyToPolygonOffset();
  vtkMapper.setResolveCoincidentTopologyPolygonOffsetParameters(0, 0);
  vtkMapper.setResolveCoincidentTopologyLineOffsetParameters(0, 0);
  vtkMapper.setResolveCoincidentTopologyPointOffsetParameters(0, 0);
  payload.actors.forEach((a, i) => addActor(a, meshes[i]));
  entries.forEach(addTwin);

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
    const icon = payload.icons[button.dataset.view];
    if (!icon) continue;   // sans icone, le libelle reste
    const image = make("img");
    image.src = icon;
    image.alt = "";
    button.title = button.textContent;
    button.setAttribute("aria-label", button.textContent);
    button.replaceChildren(image);
  }
  listenClicks();
  listenNavigation();
  listenSplitters();
  applyVisibility();
}

const ready = init().catch((error) => {
  document.getElementById("error").textContent = ui?.html_page_error || FALLBACK_ERROR;
  throw error;
});
window.ADV = {
  ready,
  pick,
  project,
  selected: () => selectedKey,
  camera: () => {
    const c = renderer.getActiveCamera();
    return {
      position: c.getPosition(), focalPoint: c.getFocalPoint(), viewUp: c.getViewUp(), parallelScale: c.getParallelScale(),
    };
  },
  setTypeVisible,
  setSystemChecked,
  counts: () => entries.map((e) => ({
    name: e.a.name,
    cells: e.pd.getNumberOfCells(),
    ids: e.ids.length,
    colors: e.pd.getCellData().getScalars()?.getNumberOfTuples() ?? null,
    normals: e.pd.getCellData().getNormals()?.getNumberOfTuples() ?? null,
    highlighted: e.twin.actor.getVisibility() ? e.twin.pd.getNumberOfCells() : 0,
  })),
  // controle : un clic ne doit modifier aucun acteur de base
  baseState: () => entries.map((e) => [e.pd.getMTime(), e.mapper.getMTime(), e.actor.getMTime(), e.mapper.getPopulateSelectionSettings()]),
};
