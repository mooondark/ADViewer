// Regles sans DOM ni vtk.js : cases des systemes et masquage des cellules.

// Comme Qt.ItemIsAutoTristate : un parent reflete ses enfants.
export function nodeState(node) {
  if (!node.children.length) return node.checked === false ? "unchecked" : "checked";
  const states = new Set(node.children.map(nodeState));
  return states.size === 1 && !states.has("partial") ? [...states][0] : "partial";
}

export function setChecked(node, checked) {
  node.checked = checked;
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

// Cellules gardees, dans l'ordre verts, lines, polys ; order = index des cellules d'origine.
export function visibleCells(mesh, role, hiddenItems, hiddenRoles) {
  const roleHidden = hiddenRoles.has(role);
  const prefix = role + ":";
  const hidden = new Set([...hiddenItems].filter((key) => key.startsWith(prefix)).map((key) => Number(key.slice(prefix.length))));
  const index = mesh.element_index;
  const order = [];
  const out = { order };
  let c = 0;
  for (const kind of ["verts", "lines", "polys"]) {
    const flat = mesh[kind];
    const kept = new Uint32Array(roleHidden ? 0 : flat.length);
    let n = 0;
    for (let i = 0; i < flat.length; i += flat[i] + 1, c++) {
      if (roleHidden || hidden.has(index[c])) continue;
      for (let j = i; j <= i + flat[i]; j++) kept[n++] = flat[j];
      order.push(c);
    }
    out[kind] = kept.subarray(0, n);
  }
  out.ids = takeTuples(index, order, 1);
  return out;
}

export function takeTuples(array, order, size) {
  if (!array) return null;
  const out = new array.constructor(order.length * size);
  for (let k = 0; k < order.length; k++) {
    for (let j = 0; j < size; j++) out[k * size + j] = array[order[k] * size + j];
  }
  return out;
}
