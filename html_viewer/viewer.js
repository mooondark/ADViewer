// Visionneuse de la page exportee : scene vtk.js, clic, masquage, panneaux.
import "@kitware/vtk.js/Rendering/Profiles/Geometry";
import vtkGenericRenderWindow from "@kitware/vtk.js/Rendering/Misc/GenericRenderWindow";
import vtkActor from "@kitware/vtk.js/Rendering/Core/Actor";
import vtkMapper from "@kitware/vtk.js/Rendering/Core/Mapper";
import vtkPolyData from "@kitware/vtk.js/Common/DataModel/PolyData";
import vtkDataArray from "@kitware/vtk.js/Common/Core/DataArray";
import {
  angleAt, cellOfVertex, delta, distance3, formatValue, hiddenItems, keepCells, nearestNode, nodeState, projectAll, setChecked, takeTuples,
  usableNodes, vertexEnds, visibleCells,
} from "./logic.js";

const ROLES = ["lines", "planars", "load_areas", "support_punctual", "support_linear", "support_planar",
  "punctual_load", "linear_load", "planar_load", "grid"];
const TYPES = { Float32Array, Float64Array, Uint32Array, Int32Array, Uint8Array };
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
const SNAP_RADIUS = 12;   // pixels CSS
const MEASURE_POINTS = { distance: 2, angle: 3 };
const SVG = "http://www.w3.org/2000/svg";
// Si les donnees de la page sont illisibles, ses textes le sont aussi.
const FALLBACK_ERROR = "Impossible d'afficher le modèle. / Unable to display the model.";

const view = document.getElementById("view");
const measureLayer = document.getElementById("measure");
const entries = [];
const hiddenRoles = new Set();
const roleBoxes = new Map();
let payload, ui;
let systems = [];
let props = {};
let selectedKey = null;
let renderMode = "profiles";   // "wire" : rendu faces cachees, si la page l'embarque (payload.wire)
const modeHidden = (e) => e.a.modes && !e.a.modes.includes(renderMode);
let pickCount = 0;
let grw, renderer, renderWindow, apiWindow, selector;
let modelNodes, usable, projected;   // projected : tampon de projectAll pour tous les noeuds
let measureMode = null;
let measurePoints = [];   // index de noeuds
let hover = -1;
let cursor = null;   // derniere position du pointeur sur la vue, pixels CSS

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
    if (e.a.role !== role || modeHidden(e)) {
      twin.actor.setVisibility(false);
      continue;
    }
    const cells = keepCells(e.mesh, (id) => id === index);
    setCells(twin.pd, e.mesh, cells, uniform(payload.colors.selection, cells.order.length));
    twin.actor.setVisibility(cells.order.length > 0);
  }
}

// La camera a pu bouger sous un pointeur immobile (molette, ajustement) : le survol est recalcule.
function render() {
  renderWindow.render();
  if (measureMode && cursor) hover = snapIndex(...cursor);
  drawMeasure();
}

function nodeAt(index) {
  return Array.from(modelNodes.points.subarray(3 * index, 3 * index + 3));
}

// Une seule matrice pour tous les points ; voir projectAll.
function projectPoints(points, out) {
  const [width, height] = apiWindow.getSize();
  const ratio = window.devicePixelRatio;
  const matrix = renderer.getActiveCamera().getCompositeProjectionMatrix(width / height, -1, 1);
  return projectAll(points, matrix, width / ratio, height / ratio, out);
}

// Noeud utilisable le plus proche du point (pixels CSS de #view), ou -1.
function snapIndex(x, y) {
  return nearestNode(projectPoints(modelNodes.points, projected), usable, x, y, SNAP_RADIUS);
}

// Pixels CSS d'un noeud, null derriere la camera : jamais de NaN dans le SVG.
function screenOf(index) {
  const [x, y] = projectPoints(modelNodes.points.subarray(3 * index, 3 * index + 3));
  return Number.isNaN(x) ? null : [x, y];
}

function svgNode(tag, attributes, text) {
  const el = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) el.setAttribute(name, value);
  if (text !== undefined) el.textContent = text;
  measureLayer.append(el);
}

// Cotation redessinee apres chaque rendu : elle suit la camera et la taille de la vue.
// Un point derriere la camera n'a pas de place a l'ecran : ni son cercle, ni ses traits, ni un texte qui en depend.
function drawMeasure() {
  measureLayer.replaceChildren();
  if (!measureMode) return;
  const screen = measurePoints.map(screenOf);
  // distance : un trait ; angle : traits du point intermediaire vers chaque extremite
  for (const [from, to] of measureMode === "distance" ? [[0, 1]] : [[1, 0], [1, 2]]) {
    if (screen[from] && screen[to]) {
      svgNode("line", { x1: screen[from][0], y1: screen[from][1], x2: screen[to][0], y2: screen[to][1] });
    }
  }
  if (screen.length === MEASURE_POINTS[measureMode]) {
    const [a, b] = screen;
    const at = measureMode === "distance" ? a && b && [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 8] : b && [b[0], b[1] - 14];
    if (at) svgNode("text", { x: at[0], y: at[1] }, measureText());
  }
  for (const [cx, cy] of screen.filter(Boolean)) svgNode("circle", { cx, cy, r: 4, class: "point" });
  const over = hover >= 0 && screenOf(hover);
  if (over) svgNode("circle", { cx: over[0], cy: over[1], r: 8 });
}

// Valeur de la mesure terminee ; "-" si l'angle est indefini (un cote nul).
function measureText() {
  const points = measurePoints.map(nodeAt);
  if (measureMode === "distance") return formatValue(distance3(...points), payload.measure.length);
  const angle = angleAt(...points);
  return angle === null ? "-" : formatValue(angle, payload.measure.angle);
}

function showMeasure(panel) {
  panel.append(make("h3", ui[`html_page_${measureMode}`]));
  const points = measurePoints.map(nodeAt);
  if (points.length < MEASURE_POINTS[measureMode]) {
    panel.append(make("p", ui.html_page_measure_hint));
    return;
  }
  const length = (value) => formatValue(value, payload.measure.length);
  let rows;
  if (measureMode === "distance") {
    rows = [[ui.html_page_distance, length(distance3(...points))]];
    delta(...points).forEach((d, k) => rows.push([ui[`html_page_delta_${"xyz"[k]}`], length(d)]));
  } else {
    rows = [[ui.html_page_angle, measureText()], [ui.html_page_side_1, length(distance3(points[1], points[0]))],
      [ui.html_page_side_2, length(distance3(points[1], points[2]))]];
  }
  const table = make("table");
  for (const [label, value] of rows) {
    const row = table.insertRow();
    row.insertCell().textContent = label;
    row.insertCell().textContent = value;
  }
  panel.append(table);
}

// Un seul outil a la fois ; changer d'outil ou le quitter efface la mesure.
function setMeasure(mode) {
  measureMode = mode;
  measurePoints = [];
  hover = -1;
  pickCount++;   // un pointage en cours ne selectionne plus
  for (const button of document.querySelectorAll("[data-measure]")) {
    button.setAttribute("aria-pressed", String(button.dataset.measure === mode));
  }
  showProps();
  drawMeasure();
}

function addMeasurePoint(index) {
  if (index < 0) return;   // aucun noeud a portee
  if (measurePoints.length === MEASURE_POINTS[measureMode]) measurePoints = [];
  measurePoints.push(index);
  showProps();
  drawMeasure();
}

function showProps() {
  const panel = document.getElementById("props");
  panel.replaceChildren();
  if (measureMode) {
    showMeasure(panel);
    return;
  }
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
    const v = modeHidden(e) ? keepCells(e.mesh, () => false) : visibleCells(e.mesh, e.a.role, hidden, hiddenRoles);
    e.actor.getProperty().setOpacity(renderMode === "wire" && e.a.opacityWire !== undefined ? e.a.opacityWire : e.a.opacity);
    setCells(e.pd, e.mesh, v, takeTuples(e.mesh.colors, v.order, 3) ?? uniform(e.a.color, v.order.length));
    e.ids = v.ids;
    e.ends = vertexEnds(v, e.a.representation);
    vertices = Math.max(vertices, e.ends.at(-1) ?? 0);
    e.actor.setVisibility(v.order.length > 0);
  }
  // Au-dela de 2^24 sommets, vtk.js ajoute la passe des 8 bits hauts.
  selector.setMaximumCellId(vertices - 1);
  const visibleKeys = modelNodes.keys.map((key) => !hidden.has(key) && !hiddenRoles.has(roleOf(key)));
  usable = usableNodes(modelNodes.links, modelNodes.points.length / 3, (k) => visibleKeys[k]);
  hover = -1;
  if (selectedKey && (hidden.has(selectedKey) || hiddenRoles.has(roleOf(selectedKey)))) selectedKey = null;
  select(selectedKey);
}

function setRenderMode(mode) {
  renderMode = mode;
  for (const button of document.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }
  applyVisibility();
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
    if (payload.hiddenTypes?.includes(role)) {
      box.checked = false;
      hiddenRoles.add(role);
    }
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

// La grille est hors cadrage : ses limites sont ajoutees ici, sinon ses parties eloignees sont coupees.
function clipRange() {
  const b = renderer.computeVisiblePropBounds();
  for (const e of entries) {
    if (e.a.role !== "grid" || !e.actor.getVisibility()) continue;
    const g = e.actor.getBounds();
    for (let k = 0; k < 3; k++) {
      b[2 * k] = Math.min(b[2 * k], g[2 * k]);
      b[2 * k + 1] = Math.max(b[2 * k + 1], g[2 * k + 1]);
    }
  }
  renderer.resetCameraClippingRange(b);
}

function moved() {
  clipRange();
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
  if (a.role === "grid") base.actor.setUseBounds(false);   // repere : hors cadrage, comme dans le viewer Qt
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
  new ResizeObserver(() => {
    grw.resize();   // rend sans passer par render()
    drawMeasure();
  }).observe(view);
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
    if (measureMode) {
      addMeasurePoint(snapIndex(event.clientX - rect.left, event.clientY - rect.top));
      return;
    }
    const count = ++pickCount;
    const key = await pick(event.clientX - rect.left, event.clientY - rect.top);
    if (count === pickCount) select(key);   // un clic plus recent l'emporte
  });
}

// Outils de mesure : survol du noeud accrochable, Echap pour quitter.
function listenMeasure() {
  view.addEventListener("pointermove", (event) => {
    const rect = view.getBoundingClientRect();
    cursor = [event.clientX - rect.left, event.clientY - rect.top];
    if (!measureMode || event.buttons) return;   // pendant la navigation, render() s'en charge
    const index = snapIndex(...cursor);
    if (index === hover) return;
    hover = index;
    drawMeasure();
  });
  view.addEventListener("pointerleave", () => {
    cursor = null;
    hover = -1;
    drawMeasure();
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && measureMode) setMeasure(null);
  });
}

async function init() {
  payload = JSON.parse(document.getElementById("data").textContent);
  ui = payload.ui;
  document.querySelectorAll("[data-ui]").forEach((el) => {
    el.textContent = ui[el.dataset.ui] ?? "";
  });
  const style = document.documentElement.style;
  for (const name of ["panel", "fg", "dim", "accent", "border"]) {
    if (payload.colors[name]) style.setProperty(`--${name}`, payload.colors[name]);
  }
  // Cotation : couleur de selection, texte contraste sur le fond de la vue.
  const rgb = (color) => `rgb(${color.map((c) => Math.round(c * 255))})`;
  const background = payload.colors.background;
  style.setProperty("--selection", rgb(payload.colors.selection));
  style.setProperty("--background", rgb(background));
  style.setProperty("--ink", 0.299 * background[0] + 0.587 * background[1] + 0.114 * background[2] > 0.5 ? "#000" : "#fff");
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
  modelNodes = { points: await unpack(payload.nodes.points), links: await unpack(payload.nodes.links), keys: data.nodeKeys };
  projected = new Float32Array(modelNodes.points.length);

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
  else clipRange();

  buildPanels();
  document.getElementById("modes").hidden = !payload.wire;
  for (const button of document.querySelectorAll("[data-view], [data-measure], [data-mode]")) {
    const { view: name, measure, mode } = button.dataset;
    button.addEventListener("click", () => (mode ? setRenderMode(mode) : name ? setView(name) : setMeasure(measureMode === measure ? null : measure)));
    const icon = payload.icons[name ?? measure ?? `mode_${mode}`];
    if (!icon) continue;   // sans icone, le libelle reste
    const image = make("img");
    image.src = icon;
    image.alt = "";
    button.title = button.textContent;
    button.setAttribute("aria-label", button.textContent);
    button.replaceChildren(image);
  }
  listenClicks();
  listenMeasure();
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
  setRenderMode,
  setSystemChecked,
  setMeasure,
  snap: (x, y) => {
    const index = snapIndex(x, y);
    return index < 0 ? null : nodeAt(index);
  },
  measurement: () => ({ mode: measureMode, points: measurePoints.map(nodeAt) }),
  // controle : la plage de decoupe couvre-t-elle toute la grille (profondeur de ses coins le long de la visee) ?
  clipInfo: () => {
    clipRange();
    const camera = renderer.getActiveCamera();
    const [near, far] = camera.getClippingRange();
    const o = camera.getPosition(), d = camera.getDirectionOfProjection();
    const depths = [];
    for (const e of entries.filter((x) => x.a.role === "grid")) {
      const g = e.actor.getBounds();
      for (const x of [g[0], g[1]]) for (const y of [g[2], g[3]]) for (const z of [g[4], g[5]]) {
        depths.push((x - o[0]) * d[0] + (y - o[1]) * d[1] + (z - o[2]) * d[2]);
      }
    }
    return { near, far, min: Math.min(...depths), max: Math.max(...depths) };
  },
  counts: () => entries.map((e) => ({
    name: e.a.name,
    cells: e.pd.getNumberOfCells(),
    ids: e.ids.length,
    colors: e.pd.getCellData().getScalars()?.getNumberOfTuples() ?? null,
    normals: e.pd.getCellData().getNormals()?.getNumberOfTuples() ?? null,
    highlighted: e.twin.actor.getVisibility() ? e.twin.pd.getNumberOfCells() : 0,
    useBounds: e.actor.getUseBounds(),
  })),
  // controle : un clic ne doit modifier aucun acteur de base
  baseState: () => entries.map((e) => [e.pd.getMTime(), e.mapper.getMTime(), e.actor.getMTime(), e.mapper.getPopulateSelectionSettings()]),
};
