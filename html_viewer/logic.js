// Regles sans DOM ni vtk.js : cases des systemes, masquage des cellules, sommets du clic, mesures.

// Comme Qt.ItemIsAutoTristate : un parent reflete ses enfants, y compris ceux retires de l'export (pruned).
export function nodeState(node) {
  const states = [...node.children.map(nodeState), ...node.pruned];
  if (!states.length) return node.checked ? "checked" : "unchecked";
  return states.every((s) => s === states[0]) ? states[0] : "partial";
}

export function setChecked(node, checked) {
  node.checked = checked;
  node.pruned = node.pruned.map(() => (checked ? "checked" : "unchecked"));
  node.children.forEach((child) => setChecked(child, checked));
}

// Elements directs des noeuds decoches, sauf s'ils sont aussi dans un noeud coche ou partiel.
export function hiddenItems(systems) {
  const off = new Set();
  const on = new Set();
  const walk = (nodes) => nodes.forEach((node) => {
    const target = nodeState(node) === "unchecked" ? off : on;
    node.items.forEach((key) => target.add(key));
    walk(node.children);
  });
  walk(systems);
  return new Set([...off].filter((key) => !on.has(key)));
}

// Cellules dont l'index d'element passe keep, dans l'ordre verts, lines, polys ; order = index des cellules d'origine.
export function keepCells(mesh, keep) {
  const index = mesh.element_index;
  const order = [];
  const out = { order };
  let c = 0;
  for (const kind of ["verts", "lines", "polys"]) {
    const flat = mesh[kind];
    const kept = new Uint32Array(flat.length);
    let n = 0;
    for (let i = 0; i < flat.length; i += flat[i] + 1, c++) {
      if (!keep(index[c])) continue;
      for (let j = i; j <= i + flat[i]; j++) kept[n++] = flat[j];
      order.push(c);
    }
    out[kind] = kept.slice(0, n);
  }
  out.ids = takeTuples(index, order, 1);
  return out;
}

export function visibleCells(mesh, role, hiddenItems, hiddenRoles) {
  if (hiddenRoles.has(role)) return keepCells(mesh, () => false);
  const prefix = role + ":";
  const hidden = new Set([...hiddenItems].filter((key) => key.startsWith(prefix)).map((key) => Number(key.slice(prefix.length))));
  return keepCells(mesh, (id) => !hidden.has(id));
}

export function takeTuples(array, order, size) {
  if (!array) return null;
  const out = new array.constructor(order.length * size);
  for (let k = 0; k < order.length; k++) {
    for (let j = 0; j < size; j++) out[k * size + j] = array[order[k] * size + j];
  }
  return out;
}

// Fin (exclue) des sommets de chaque cellule dans le tampon non indexe de vtk.js, ou le clic lit
// gl_VertexID : regles CELL_COUNTERS de CellArrayBufferObject. representation : 0 points, 1 filaire, 2 surface.
export function vertexEnds(cells, representation) {
  const ends = [];
  let total = 0;
  for (const kind of ["verts", "lines", "polys"]) {
    const flat = cells[kind];
    for (let i = 0; i < flat.length; i += flat[i] + 1) {
      const n = flat[i];
      if (kind === "verts" || representation === 0) total += n;
      else if (kind === "lines") total += n > 1 ? 2 * (n - 1) : 0;
      else if (representation === 1) total += n > 2 ? 2 * n : 0;
      else total += n > 2 ? 3 * (n - 2) : 0;
      ends.push(total);
    }
  }
  return ends;
}

export function distance3(a, b) {
  return Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
}

export function delta(a, b) {
  return [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
}

// Angle en radians dans [0, pi] au point b entre ba et bc ; null si un cote est nul.
export function angleAt(a, b, c) {
  const u = delta(b, a);
  const v = delta(b, c);
  if (!Math.hypot(...u) || !Math.hypot(...v)) return null;
  const cross = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  return Math.atan2(Math.hypot(...cross), u[0] * v[0] + u[1] * v[1] + u[2] * v[2]);   // sans arc cosinus : pas de NaN
}

// screen : triplets x, y en pixels CSS, profondeur (projectAll) ; NaN (derriere la camera) n'est jamais retenu.
// A 1 px pres, le plus proche de la camera l'emporte : en vue de face parallele, le cadre avant, pas celui du fond.
export function nearestNode(screen, usable, x, y, radius) {
  let best = -1;
  let bestDistance = Infinity;
  let bestDepth = Infinity;
  for (let i = 0; i < usable.length; i++) {
    if (!usable[i]) continue;
    const square = (screen[3 * i] - x) ** 2 + (screen[3 * i + 1] - y) ** 2;
    if (!(square <= radius * radius)) continue;
    const distance = Math.sqrt(square);
    const depth = screen[3 * i + 2];
    if (distance < bestDistance - 1 || (distance <= bestDistance + 1 && depth < bestDepth)) {
      best = i;
      bestDistance = distance;
      bestDepth = depth;
    }
  }
  return best;
}

// links : paires (noeud, index de cle) ; un noeud sert si un de ses proprietaires est visible.
export function usableNodes(links, nodeCount, isVisibleKey) {
  const out = new Uint8Array(nodeCount);
  for (let i = 0; i < links.length; i += 2) {
    if (!out[links[i]] && isVisibleKey(links[i + 1])) out[links[i]] = 1;
  }
  return out;
}

// matrix : matrice composite en lignes (camera.getCompositeProjectionMatrix) ; sortie : x, y en pixels CSS depuis le
// coin haut gauche et profondeur z / w (plus petite = plus pres ; w vaut toujours 1 en parallele), NaN derriere la camera.
// out : tampon reutilise, de la taille de points, entierement reecrit.
export function projectAll(points, matrix, width, height, out = new Float32Array(points.length)) {
  const m = matrix;
  for (let i = 0; i < points.length; i += 3) {
    const x = points[i];
    const y = points[i + 1];
    const z = points[i + 2];
    const w = m[12] * x + m[13] * y + m[14] * z + m[15];
    out[i] = w > 0 ? ((m[0] * x + m[1] * y + m[2] * z + m[3]) / w + 1) * width / 2 : NaN;
    out[i + 1] = w > 0 ? (1 - (m[4] * x + m[5] * y + m[6] * z + m[7]) / w) * height / 2 : NaN;
    out[i + 2] = w > 0 ? (m[8] * x + m[9] * y + m[10] * z + m[11]) / w : NaN;
  }
  return out;
}

export function formatValue(value, format) {
  const text = (value * format.factor).toFixed(format.decimals);
  return `${Number(text) === 0 ? text.replace("-", "") : text} ${format.unit}`;   // pas de "-0.00"
}

// Premiere cellule dont la fin depasse le sommet ; ends.length si hors limites.
export function cellOfVertex(ends, vertex) {
  let lo = 0;
  let hi = ends.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (ends[mid] > vertex) hi = mid;
    else lo = mid + 1;
  }
  return lo;
}
