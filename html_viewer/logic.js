// Regles sans DOM ni vtk.js : cases des systemes, masquage des cellules, sommets du clic.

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
