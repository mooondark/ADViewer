// Controles de la visionneuse sur les pages d'essai (trois modes d'affichage) : node check.js [page.html]
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const zlib = require("node:zlib");
const puppeteer = require("puppeteer-core");

const BROWSERS = [
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
];
const HOSTILE = "</script><img src=x onerror=window.hacked=1>";
const MODES = ["profiles_hidden", "profiles_wire", "wireframe"];
const TYPES = { Float32Array, Float64Array, Uint32Array, Int32Array, Uint8Array };
const OUT = path.join(os.tmpdir(), "adv-check");

function gunzip(block) {
  return zlib.gunzipSync(Buffer.from(block.b64, "base64"));
}

function unpack(block) {
  return new TYPES[block.type](new Uint8Array(gunzip(block)).buffer);   // copie alignee
}

function pack(array) {
  return { type: array.constructor.name, b64: zlib.gzipSync(Buffer.from(array.buffer)).toString("base64") };
}

function readPage(file) {
  const page = fs.readFileSync(file, "utf8");
  const start = page.indexOf(">", page.indexOf('<script type="application/json" id="data">')) + 1;
  const payload = JSON.parse(page.slice(start, page.indexOf("</script>", start)));
  return { payload, data: JSON.parse(gunzip(payload.data).toString("utf8")) };
}

// Copie de la page avec d'autres donnees, "<" echappe comme render_html.
function writeCopy(file, name, payload) {
  const html = fs.readFileSync(file, "utf8");
  const start = html.indexOf(">", html.indexOf('<script type="application/json" id="data">')) + 1;
  const copy = path.join(OUT, name);
  const json = JSON.stringify(payload).replaceAll("<", String.fromCharCode(92) + "u003c");
  fs.writeFileSync(copy, html.slice(0, start) + json + html.slice(html.indexOf("</script>", start)));
  return copy;
}

// Point a viser par element, sur sa cellule la plus proche de son centre : centre d'une face pleine,
// milieu du premier segment d'une ligne ou d'une face en filaire (le centre d'un contour est vide).
function targets(payload) {
  const cells = new Map();
  for (const actor of payload.actors.filter((a) => a.pickable && (!a.modes || a.modes.includes("profiles")))) {
    const points = unpack(actor.points);
    const index = unpack(actor.element_index);
    let c = 0;
    for (const kind of ["verts", "lines", "polys"]) {
      const flat = unpack(actor[kind]);
      const onEdge = kind === "lines" || (kind === "polys" && actor.representation === 1);
      for (let i = 0; i < flat.length; i += flat[i] + 1, c++) {
        const ids = onEdge ? [flat[i + 1], flat[i + 2]] : flat.slice(i + 1, i + 1 + flat[i]);
        const p = [0, 1, 2].map((k) => ids.reduce((sum, id) => sum + points[id * 3 + k], 0) / ids.length);
        const key = `${actor.role}:${index[c]}`;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push(p);
      }
    }
  }
  const out = new Map();
  for (const [key, list] of cells) {
    const mean = [0, 1, 2].map((k) => list.reduce((s, p) => s + p[k], 0) / list.length);
    const dist = (p) => p.reduce((s, v, k) => s + (v - mean[k]) ** 2, 0);
    out.set(key, list.reduce((best, p) => (dist(p) < dist(best) ? p : best)));
  }
  return out;
}

// Regles sans navigateur, sur logic.js tel quel (import ESM depuis son texte).
async function checkLogic() {
  const source = fs.readFileSync(path.join(__dirname, "logic.js"), "utf8");
  const logic = await import("data:text/javascript," + encodeURIComponent(source));
  const cells = {
    verts: Uint32Array.of(1, 0, 2, 1, 2),
    lines: Uint32Array.of(3, 0, 1, 2, 1, 3),
    polys: Uint32Array.of(4, 0, 1, 2, 3, 2, 0, 1, 3, 0, 1, 2),
  };
  // sommets : verts n ; lignes 2(n-1) ; faces 3(n-2) en surface, 2n en filaire, n en points ; degenerees 0
  assert.deepEqual(logic.vertexEnds(cells, 2), [1, 3, 7, 7, 13, 13, 16]);
  assert.deepEqual(logic.vertexEnds(cells, 1), [1, 3, 7, 7, 15, 15, 21]);
  assert.deepEqual(logic.vertexEnds(cells, 0), [1, 3, 6, 7, 11, 13, 16]);
  const ends = logic.vertexEnds(cells, 2);
  assert.deepEqual([0, 1, 2, 3, 6, 7, 12, 13, 15, 16].map((v) => logic.cellOfVertex(ends, v)), [0, 1, 1, 2, 2, 4, 4, 6, 6, 7]);

  // etats du viewer : parent avec un enfant retire coche et un enfant garde decoche -> partiel
  const leaf = (items, checked) => ({ label: "", items, children: [], checked, pruned: [] });
  const tree = [{ label: "", items: ["lines:0"], children: [leaf(["lines:1"], false)], checked: true, pruned: ["checked"] }];
  assert.equal(logic.nodeState(tree[0]), "partial");
  assert.deepEqual([...logic.hiddenItems(tree)], ["lines:1"]);
  logic.setChecked(tree[0], false);
  assert.equal(logic.nodeState(tree[0]), "unchecked");
  assert.deepEqual([...logic.hiddenItems(tree)].sort(), ["lines:0", "lines:1"]);
  logic.setChecked(tree[0].children[0], true);
  assert.equal(logic.nodeState(tree[0]), "partial");
  assert.deepEqual([...logic.hiddenItems(tree)], []);

  // mesures
  assert.equal(logic.distance3([0, 0, 0], [3, 4, 0]), 5);
  assert.deepEqual(logic.delta([1, 2, 3], [4, 6, 3]), [3, 4, 0]);
  const screen = Float32Array.of(0, 0, 0, 10, 0, 0, 3, 4, 0, NaN, NaN, NaN);
  const all = Uint8Array.of(1, 1, 1, 1);
  assert.equal(logic.nearestNode(screen, all, 9, 1, 12), 1);
  assert.equal(logic.nearestNode(screen, all, 50, 50, 12), -1);
  assert.equal(logic.nearestNode(screen, Uint8Array.of(1, 0, 1, 1), 9, 1, 12), 2);
  // a 1 px pres, le plus proche de la camera l'emporte, dans les deux ordres ; au-dela, le plus proche a l'ecran
  const three = Uint8Array.of(1, 1, 1);
  assert.equal(logic.nearestNode(Float32Array.of(5, 5, 0.5, 5, 5, -0.2, 5.5, 5, 0.9), three, 5, 5, 12), 1);
  assert.equal(logic.nearestNode(Float32Array.of(5, 5, -0.2, 5, 5, 0.5, 5.5, 5, 0.9), three, 5, 5, 12), 0);
  assert.equal(logic.nearestNode(Float32Array.of(5, 5.8, -0.9, 5, 5, 0.5, 9, 5, -1), three, 5, 5, 12), 0);
  assert.equal(logic.nearestNode(Float32Array.of(5, 5, 0.5, 8, 5, -0.9), Uint8Array.of(1, 1), 5, 5, 12), 0);
  // un noeud a deux proprietaires dont un seul visible reste utilisable
  assert.deepEqual([...logic.usableNodes(Int32Array.of(0, 0, 1, 0, 1, 1, 2, 1), 3, (k) => k === 0)], [1, 1, 0]);
  assert.equal(logic.formatValue(6.4, { unit: "m", factor: 1, decimals: 2 }), "6.40 m");
  assert.equal(logic.formatValue(6.4, { unit: "mm", factor: 1000, decimals: 0 }), "6400 mm");
  assert.equal(logic.formatValue(-0.001, { unit: "m", factor: 1, decimals: 2 }), "0.00 m");
  // matrice en lignes comme getCompositeProjectionMatrix ; pixels CSS depuis le coin haut gauche
  const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  assert.deepEqual([...logic.projectAll(Float64Array.of(0.5, -0.5, 0.25, -1, 1, 0), identity, 200, 100)], [150, 75, 0.25, 0, 0, 0]);
  const shifted = identity.map((v, i) => (i === 3 ? 1 : v));
  assert.deepEqual([...logic.projectAll(Float64Array.of(0, 0, 0), shifted, 200, 100)], [200, 50, 0]);
  const behind = identity.map((v, i) => (i === 15 ? 0 : v));
  assert.ok(logic.projectAll(Float64Array.of(0, 0, 0), behind, 200, 100).every(Number.isNaN));
  // profondeur z / w, pas w
  const halved = identity.map((v, i) => (i === 15 ? 2 : v));
  assert.deepEqual([...logic.projectAll(Float64Array.of(0, 0, 0.5), halved, 200, 100)], [100, 50, 0.25]);
  // tampon reutilise : entierement reecrit, rien ne reste d'un appel precedent
  const buffer = new Float32Array(6);
  assert.equal(logic.projectAll(Float64Array.of(0.5, -0.5, 0.25, -1, 1, 0), identity, 200, 100, buffer), buffer);
  logic.projectAll(Float64Array.of(0, 0, 0, 0, 0, 0), behind, 200, 100, buffer);
  assert.ok(buffer.every(Number.isNaN));
  assert.equal(logic.angleAt([1, 0, 0], [0, 0, 0], [0, 1, 0]), Math.PI / 2);
  assert.equal(logic.angleAt([1, 0, 0], [0, 0, 0], [-1, 0, 0]), Math.PI);
  assert.equal(logic.angleAt([1, 0, 0], [0, 0, 0], [2, 0, 0]), 0);
  assert.equal(logic.angleAt([1, 0, 0], [0, 0, 0], [0, 0, 0]), null);
  assert.equal(logic.angleAt([0, 0, 0], [0, 0, 0], [1, 0, 0]), null);
  // vecteurs presque colineaires : l'arc cosinus ne doit jamais sortir de [-1, 1] (NaN)
  assert.ok(Number.isFinite(logic.angleAt([0.1, 0.2, 0.3], [0, 0, 0], [0.2, 0.4, 0.6])));
}

async function launch() {
  const executablePath = BROWSERS.find((p) => fs.existsSync(p));
  assert.ok(executablePath, "Edge ou Chrome introuvable");
  return puppeteer.launch({
    executablePath, headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"],
  });
}

function makeFixture(mode) {
  fs.mkdirSync(OUT, { recursive: true });
  const file = path.join(OUT, `${mode}.html`);
  const env = { ...process.env };
  delete env.QT_QPA_PLATFORM;   // le viewer reel a besoin de la plateforme windows
  const run = spawnSync("python", [path.join(__dirname, "make_fixture.py"), file, mode], { env, stdio: "inherit" });
  assert.equal(run.status, 0, "make_fixture.py");
  return file;
}

// Donnees illisibles : message lisible, meme sans les textes de la page.
async function checkCorrupted(browser, file) {
  const broken = path.join(OUT, "corrompu.html");
  const page = fs.readFileSync(file, "utf8");
  const start = page.indexOf(">", page.indexOf('<script type="application/json" id="data">')) + 1;
  fs.writeFileSync(broken, page.slice(0, start) + '{"ui": ' + page.slice(page.indexOf("</script>", start)));
  const tab = await browser.newPage();
  await tab.goto(pathToFileURL(broken).href);
  const failed = await tab.evaluate(() => window.ADV.ready.then(() => false, () => true));
  assert.ok(failed);
  assert.match(await tab.$eval("#error", (el) => el.textContent), /Unable to display the model/);
  await tab.close();
  console.log("check OK : donnees illisibles");
}

// Volets : Types et Systemes a gauche, Proprietes a droite, redimensionnables ; la vue suit.
async function checkPanels(page, key) {
  const layout = () => page.evaluate(() => {
    const box = (id) => document.getElementById(id).getBoundingClientRect().toJSON();
    const canvas = document.querySelector("#view canvas");
    return {
      left: box("left"), view: box("view"), right: box("right"), window: innerWidth,
      canvas: [canvas.width, canvas.height], ratio: devicePixelRatio,
      inLeft: ["types", "systems"].every((id) => document.querySelector(`#left #${id}`)),
      inRight: !!document.querySelector("#right #props"),
    };
  });
  const resized = () => page.waitForFunction(() => {
    const view = document.getElementById("view");
    return Math.abs(view.querySelector("canvas").width - view.clientWidth * devicePixelRatio) <= 1;
  }, { timeout: 3000 });
  const grab = async (panel, dx) => {
    const r = await page.$eval(`.splitter[data-panel="${panel}"]`, (el) => el.getBoundingClientRect().toJSON());
    const x = r.left + r.width / 2;
    const y = r.top + r.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + dx, y, { steps: 4 });
    await page.mouse.up();
    await resized();
  };
  const close = (a, b, label) => assert.ok(Math.abs(a - b) <= 1.5, `${label} : ${a} au lieu de ${b}`);

  const a = await layout();
  assert.ok(a.inLeft && a.inRight);
  assert.ok(a.left.right <= a.view.left && a.view.right <= a.right.left);
  const camera = await page.evaluate(() => ADV.camera());
  await grab("left", 80);
  const b = await layout();
  close(b.left.width, a.left.width + 80, "volet gauche");
  close(b.view.width, a.view.width - 80, "vue");
  close(b.right.width, a.right.width, "volet droit inchange");
  await grab("right", -60);
  const c = await layout();
  close(c.right.width, a.right.width + 60, "volet droit");
  close(c.left.width, b.left.width, "volet gauche inchange");
  close(c.canvas[0], c.view.width * c.ratio, "canvas largeur");
  close(c.canvas[1], c.view.height * c.ratio, "canvas hauteur");
  assert.deepEqual(await page.evaluate(() => ADV.camera()), camera, "redimensionner ne tourne pas la vue");
  // le clic reste juste apres redimensionnement (vue retrecie : on recadre avant de viser)
  await page.click('[data-view="iso"]');
  const [px, py] = await page.evaluate((p) => ADV.project(p), key[1]);
  await page.mouse.click(c.view.left + px, c.view.top + py);
  await page.waitForFunction((k) => ADV.selected() === k, { timeout: 3000 }, key[0]);
  // bornes : un volet garde 160 px, la vue 200 px
  await grab("left", -2000);
  close((await layout()).left.width, 160, "minimum");
  await grab("left", 2000);
  close((await layout()).view.width, 200, "vue minimale");
  // clavier
  await grab("left", -2000);
  await page.focus('.splitter[data-panel="left"]');
  await page.keyboard.press("ArrowRight");
  await resized();
  close((await layout()).left.width, 180, "fleche");
  assert.ok(await page.$$eval(".splitter", (list) => list.every((el) => el.getAttribute("aria-label"))));
  // fenetre etroite : les volets cedent, rien ne deborde
  await page.setViewport({ width: 420, height: 600, deviceScaleFactor: 1.5 });
  await resized();
  assert.ok((await layout()).right.right <= 421, "debordement");
}

async function checkPage(browser, file) {
  const { payload, data } = readPage(file);
  const centers = targets(payload);
  const roles = new Map(payload.actors.map((a) => [a.name, a.role]));
  const page = await browser.newPage();
  const errors = [];
  const requests = [];
  page.on("console", (msg) => msg.type() === "error" && errors.push(msg.text()));
  page.on("pageerror", (error) => errors.push(error.message));
  const cdp = await page.createCDPSession();
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", {
    offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1,
  });
  cdp.on("Network.requestWillBeSent", (e) => requests.push(e.request.url));
  cdp.on("Network.webSocketCreated", (e) => requests.push(e.url));
  await page.evaluateOnNewDocument(() => {
    window.cspViolations = [];
    document.addEventListener("securitypolicyviolation", (e) => window.cspViolations.push(e.violatedDirective));
  });
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
  await page.goto(pathToFileURL(file).href);

  // chargement
  await page.evaluate(() => window.ADV.ready);
  assert.deepEqual(errors, []);
  assert.deepEqual(await page.evaluate(() => window.cspViolations), []);
  assert.equal(await page.$eval("#error", (el) => el.textContent), "");
  await page.screenshot({ path: file.replace(/\.html$/, ".png") });

  // boutons de vue et de mesure : icone du viewer, libelle en infobulle et pour les lecteurs d'ecran
  const buttons = await page.$$eval("#toolbar button", (list) => list.map((b) => [
    b.dataset.view ?? b.dataset.measure ?? `view_${b.dataset.mode}`, b.querySelector("img")?.naturalWidth > 0, b.textContent, b.title, b.getAttribute("aria-label"),
  ]));
  assert.deepEqual(buttons, ["fit", "front", "top", "right", "iso", "distance", "angle", "view_profiles", "view_wire"].map((name) => {
    const label = payload.ui[`html_page_${name}`];
    return [name, true, "", label, label];
  }));
  // les deux boutons de rendu sont a droite, a l'ecart des autres
  const gap = await page.evaluate(() => {
    const box = (el) => el.getBoundingClientRect();
    const modes = box(document.getElementById("modes")), angle = box(document.querySelector('[data-measure="angle"]'));
    return { modes: modes.width > 0, apart: modes.left - angle.right, right: box(document.getElementById("toolbar")).right - modes.right };
  });
  if (payload.wire) assert.ok(gap.modes && gap.apart > 40 && gap.right < 20, JSON.stringify(gap));

  const view = await page.$eval("#view", (el) => {
    const r = el.getBoundingClientRect();
    return { x: r.left, y: r.top };
  });
  const project = (key) => page.evaluate((p) => ADV.project(p), centers.get(key));
  const pick = async (key) => page.evaluate(([x, y]) => ADV.pick(x, y), await project(key));
  const selected = () => page.evaluate(() => ADV.selected());
  const counts = () => page.evaluate(() => ADV.counts());
  const baseState = () => page.evaluate(() => ADV.baseState());
  const click = async (x, y, expected) => {
    await page.mouse.click(view.x + x, view.y + y);
    await page.waitForFunction((k) => ADV.selected() === k, { timeout: 3000 }, expected).catch(() => {});
    assert.equal(await selected(), expected);
  };
  // clic reel sur l'element, surligne dans ses seuls acteurs, sans toucher aux acteurs de base
  const clickKey = async (key) => {
    const before = await baseState();
    await click(...(await project(key)), key);
    assert.deepEqual(await baseState(), before, `${key} : acteurs de base modifies par le clic`);
    for (const c of await counts()) assert.ok(c.highlighted === 0 || roles.get(c.name) === key.split(":")[0], c.name);
    assert.ok((await counts()).some((c) => c.highlighted > 0), `${key} non surligne`);
  };
  const props = () => page.$eval("#props", (el) => el.textContent);
  const box = (p) => page.$eval(`#systems input[data-path="${p}"]`, (el) => [el.checked, el.indeterminate]);

  // ouverture : etats du viewer (Secondaire decoche, Appuis partiel), aucun element masque
  assert.ok((await baseState()).every((s) => s[3] === false));
  assert.deepEqual(await box("1"), [false, true]);
  assert.deepEqual(await box("1.0"), [false, false]);
  assert.ok(!(await page.$eval("#systems", (el) => el.textContent)).includes("Vide"));

  // types de charges decoches a l'ouverture (page du mode filaire) : masques, puis reactives par leur case
  assert.deepEqual(payload.hiddenTypes, file.endsWith("wireframe.html") ? ["punctual_load", "linear_load", "planar_load"] : []);
  if (payload.hiddenTypes.length) {
    const loadBox = () => page.$$eval("#types label", (ls) => ls.map((l) => [l.textContent, l.querySelector("input").checked]));
    assert.deepEqual((await loadBox()).filter(([, on]) => !on), [[payload.ui.html_type_punctual_load, false]]);
    const shown = async () => (await counts()).filter((c) => roles.get(c.name) === "punctual_load").some((c) => c.cells > 0);
    assert.ok(!(await shown()));
    await page.click("#types label:has(input:not(:checked)) input");
    assert.ok(await shown());
  }

  // clic
  const keys = [...centers.keys()].sort();
  assert.deepEqual(keys, ["lines:0", "lines:1", "lines:2", "planars:0", "punctual_load:0", "support_punctual:0"]);
  for (const key of keys) {
    await clickKey(key);
    assert.equal(await page.$eval("#props h3", (el) => el.textContent), data.props[key].title);
  }
  const before = await baseState();
  await click(3, 3, null);
  assert.deepEqual(await baseState(), before);
  assert.ok((await counts()).every((c) => c.highlighted === 0));
  assert.equal(await props(), payload.ui.html_page_no_selection);

  // deux clics rapproches : le dernier l'emporte
  const [x1, y1] = await project("lines:0");
  const [x2, y2] = await project("lines:2");
  await page.evaluate(([a, b]) => {
    const target = document.getElementById("view");   // pas le canvas : l'interacteur vtk.js n'est pas concerne
    for (const [x, y] of [a, b]) {
      const init = { bubbles: true, button: 0, clientX: x, clientY: y, pointerId: 1, isPrimary: true };
      target.dispatchEvent(new PointerEvent("pointerdown", init));
      target.dispatchEvent(new PointerEvent("pointerup", init));
    }
  }, [[view.x + x1, view.y + y1], [view.x + x2, view.y + y2]]);
  await page.waitForFunction(() => ADV.selected() !== null, { timeout: 3000 });
  await new Promise((r) => setTimeout(r, 200));
  assert.equal(await selected(), "lines:2");

  // type masque
  await clickKey("lines:0");
  await page.evaluate(() => ADV.setTypeVisible("lines", false));
  for (const c of await counts()) if (roles.get(c.name) === "lines") assert.equal(c.cells, 0, c.name);
  for (const key of ["lines:0", "lines:1", "lines:2"]) assert.ok(!String(await pick(key)).startsWith("lines:"), key);
  assert.equal(await selected(), null);
  assert.equal(await props(), payload.ui.html_page_no_selection);
  assert.ok((await counts()).every((c) => c.highlighted === 0));
  await page.evaluate(() => ADV.setTypeVisible("lines", true));
  assert.equal(await pick("lines:0"), "lines:0");

  // charges : leur type puis leur cas (Chargement [2] > famille [2,0] > cas [2,0,0]) les masquent
  const loadCells = async () => (await counts()).filter((c) => roles.get(c.name) === "punctual_load").map((c) => c.cells);
  assert.ok((await loadCells()).some((n) => n > 0));
  await page.evaluate(() => ADV.setTypeVisible("punctual_load", false));
  assert.ok((await loadCells()).every((n) => n === 0));
  await page.evaluate(() => ADV.setTypeVisible("punctual_load", true));
  await page.evaluate(() => ADV.setSystemChecked([2, 0, 0], false));
  assert.ok((await loadCells()).every((n) => n === 0));
  await page.evaluate(() => ADV.setSystemChecked([2, 0, 0], true));
  assert.equal(await pick("punctual_load:0"), "punctual_load:0");

  // grille : hors cadrage, son type la masque
  const gridCells = async () => (await counts()).filter((c) => roles.get(c.name) === "grid");
  assert.ok((await gridCells()).length === 2 && (await gridCells()).every((c) => c.cells > 0 && !c.useBounds));
  await page.evaluate(() => ADV.setTypeVisible("grid", false));
  assert.ok((await gridCells()).every((c) => c.cells === 0));
  await page.evaluate(() => ADV.setTypeVisible("grid", true));
  assert.ok((await gridCells()).every((c) => c.cells > 0));

  const clip = await page.evaluate(() => ADV.clipInfo());
  assert.ok(clip.far >= clip.max - 1e-6, JSON.stringify(clip));   // le plan proche est borne par vtk (1 % du lointain)

  // rendu filaire (modes profiles seulement) : profils masques, lignes affichees, selection conservee
  const modeCells = async (name) => (await counts()).find((c) => c.name === name)?.cells;
  assert.equal(await page.$eval("#modes", (el) => el.hidden), !payload.wire);
  if (payload.wire) {
    assert.ok((await modeCells("_profiles_actor")) > 0 && (await modeCells("_lines_actor")) === 0);
    await clickKey("lines:1");
    await page.click('#modes [data-mode="wire"]');
    assert.ok((await modeCells("_profiles_actor")) === 0 && (await modeCells("_lines_actor")) > 0);
    assert.equal(await selected(), "lines:1");
    assert.ok((await counts()).some((c) => c.name === "_lines_actor" && c.highlighted > 0));
    assert.deepEqual(await page.$$eval("#modes button", (bs) => bs.map((b) => b.getAttribute("aria-pressed"))), ["false", "true"]);
    await page.evaluate(() => ADV.setRenderMode("profiles"));
    assert.ok((await modeCells("_profiles_actor")) > 0 && (await modeCells("_lines_actor")) === 0);
    assert.ok((await counts()).some((c) => c.name === "_profiles_actor" && c.highlighted > 0));
  }

  // systemes : Structure [0] > Niveau 1 [0,0] (lines:0, lines:1), nom hostile [0,1] (lines:1, planars:0)
  await clickKey("lines:0");
  await page.evaluate(() => ADV.setSystemChecked([0, 0], false));
  assert.equal(await selected(), null);
  assert.notEqual(await pick("lines:0"), "lines:0");
  for (const key of ["lines:1", "lines:2", "planars:0", "support_punctual:0"]) await clickKey(key);   // cellules decalees
  assert.deepEqual(await box("0.0"), [false, false]);
  assert.deepEqual(await box("0"), [false, true]);
  await page.evaluate(() => ADV.setSystemChecked([0], false));
  assert.deepEqual(await box("0"), [false, false]);
  assert.deepEqual(await box("0.0"), [false, false]);
  assert.deepEqual(await box("0.1"), [false, false]);
  for (const key of ["lines:1", "planars:0"]) assert.notEqual(await pick(key), key);
  for (const key of ["lines:2", "support_punctual:0"]) await clickKey(key);

  // alignement, avec une selection surlignee
  await clickKey("lines:2");
  const masked = await counts();
  if (payload.actors.some((a) => a.normals)) assert.ok(masked.some((c) => c.normals !== null));
  assert.ok(masked.some((c) => c.cells > 0));
  for (const c of masked) {
    assert.equal(c.ids, c.cells, c.name);
    assert.equal(c.colors, c.cells, `${c.name} colors`);
    assert.ok(c.normals === null || c.normals === c.cells, `${c.name} normals`);
  }
  await page.evaluate(() => ADV.setSystemChecked([0], true));
  assert.deepEqual(await box("0"), [true, false]);
  for (const key of keys) assert.equal(await pick(key), key);

  // systemes du viewer : Appuis [1] (support_punctual:0) > Secondaire [1,0] (lines:1) et un enfant retire coche
  await page.evaluate(() => ADV.setSystemChecked([1, 0], true));
  assert.deepEqual(await box("1"), [true, false]);
  await page.evaluate(() => ADV.setSystemChecked([1, 0], false));
  assert.deepEqual(await box("1"), [false, true]);
  assert.equal(await pick("support_punctual:0"), "support_punctual:0");
  await page.evaluate(() => ADV.setSystemChecked([1], false));
  assert.deepEqual(await box("1"), [false, false]);
  assert.notEqual(await pick("support_punctual:0"), "support_punctual:0");
  assert.equal(await pick("lines:1"), "lines:1");   // aussi dans Structure, cochee
  await page.evaluate(() => ADV.setSystemChecked([1], true));
  assert.deepEqual(await box("1"), [true, false]);
  assert.deepEqual(await box("1.0"), [true, false]);
  for (const key of keys) assert.equal(await pick(key), key);

  // nom hostile
  assert.ok((await page.$eval("#systems", (el) => el.textContent)).includes(HOSTILE));
  assert.equal(await page.evaluate(() => typeof window.hacked), "undefined");
  assert.equal(await page.evaluate(() => document.querySelectorAll("img:not(#toolbar img)").length), 0);

  await checkPanels(page, ["support_punctual:0", centers.get("support_punctual:0")]);

  // reseau, erreurs sur toute la session
  assert.deepEqual(requests.filter((url) => /^(https?|wss?):/i.test(url)), []);
  assert.deepEqual(errors, []);
  await page.close();
  console.log("check OK :", file);
}

// Navigation identique au viewer (ConstrainedOrbitStyle), en projection parallele puis perspective.
async function checkCamera(browser, file, parallel) {
  const copy = path.join(OUT, `camera_${parallel}.html`);
  const html = fs.readFileSync(file, "utf8");
  fs.writeFileSync(copy, html.replace(/"parallel": ?(true|false)/, `"parallel": ${parallel}`));
  assert.equal(readPage(copy).payload.camera.parallel, parallel);
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
  await page.goto(pathToFileURL(copy).href);
  await page.evaluate(() => window.ADV.ready);
  const r = await page.$eval("#view", (el) => el.getBoundingClientRect().toJSON());
  const cx = r.left + r.width / 2;
  const cy = r.top + r.height / 2;
  const camera = () => page.evaluate(() => ADV.camera());
  const spherical = (c) => {
    const [x, y, z] = c.position.map((v, k) => v - c.focalPoint[k]);
    const deg = 180 / Math.PI;
    return { radius: Math.hypot(x, y, z), azimuth: Math.atan2(y, x) * deg, elevation: Math.atan2(z, Math.hypot(x, y)) * deg };
  };
  const close = (a, b, label, tolerance = 1e-3) => assert.ok(Math.abs(a - b) < tolerance, `${label} : ${a} au lieu de ${b}`);
  const turn = (a) => ((a % 360) + 540) % 360 - 180;
  const drag = async (from, to, button = "left") => {
    await page.mouse.move(...from);
    await page.mouse.down({ button });
    await page.mouse.move(...to);
    await page.mouse.up({ button });
  };
  // horizontal : 0,35 degre par pixel ecran, elevation, rayon et cible inchanges, verticale conservee
  const c0 = await camera();
  await drag([cx, cy], [cx + 100, cy]);
  const c1 = await camera();
  close(turn(spherical(c1).azimuth - spherical(c0).azimuth), turn(-100 * 1.5 * 0.35), "azimut");
  close(spherical(c1).elevation, spherical(c0).elevation, "elevation");
  close(spherical(c1).radius / spherical(c0).radius, 1, "rayon");
  c1.focalPoint.forEach((v, k) => close(v, c0.focalPoint[k], "cible"));
  const az = spherical(c1).azimuth * Math.PI / 180;
  close(-Math.sin(az) * c1.viewUp[0] + Math.cos(az) * c1.viewUp[1], 0, "roulis");
  assert.ok(c1.viewUp[2] > 0);
  assert.equal(await page.evaluate(() => ADV.selected()), null);
  // vertical : vers le bas on monte, bornes a +/- 85 degres
  await drag([cx, cy], [cx, cy + 20]);
  close(spherical(await camera()).elevation, spherical(c1).elevation + 20 * 1.5 * 0.25, "elevation glissee");
  await drag([cx, r.top + 5], [cx, r.bottom - 5]);
  close(spherical(await camera()).elevation, 85, "borne haute");
  await drag([cx, r.bottom - 5], [cx, r.top + 5]);
  close(spherical(await camera()).elevation, -85, "borne basse");
  await page.click('[data-view="iso"]');
  // bouton du milieu : le point cible suit le curseur, la direction ne change pas
  const p0 = await camera();
  const before = await page.evaluate((p) => ADV.project(p), p0.focalPoint);
  await drag([cx, cy], [cx + 60, cy + 40], "middle");
  const p1 = await camera();
  const after = await page.evaluate((p) => ADV.project(p), p0.focalPoint);
  close(after[0] - before[0], 60, "deplacement x", 1);
  close(after[1] - before[1], 40, "deplacement y", 1);
  close(spherical(p1).azimuth, spherical(p0).azimuth, "azimut deplace");
  close(spherical(p1).elevation, spherical(p0).elevation, "elevation deplacee");
  // molette : un cran = 1,12
  const size = (c) => (parallel ? c.parallelScale : spherical(c).radius);
  await page.mouse.move(cx, cy);
  await page.mouse.wheel({ deltaY: -100 });
  await page.waitForFunction((v) => JSON.stringify(ADV.camera()) !== v, {}, JSON.stringify(p1));
  const z1 = await camera();
  close(size(p1) / size(z1), 1.12, "zoom avant");
  await page.mouse.wheel({ deltaY: 100 });
  await page.waitForFunction((v) => JSON.stringify(ADV.camera()) !== v, {}, JSON.stringify(z1));
  close(size(await camera()) / size(p1), 1, "zoom arriere");
  // double clic du milieu : ajuste, meme depuis la vue de dessus
  for (const name of ["iso", "top"]) {
    await page.click(`[data-view="${name}"]`);
    const fitted = await camera();
    await drag([cx, cy], [cx + 80, cy + 30], "middle");
    await new Promise((done) => setTimeout(done, 400));
    for (let i = 0; i < 2; i++) await drag([cx, cy], [cx, cy], "middle");
    const again = await camera();
    again.focalPoint.forEach((v, k) => close(v, fitted.focalPoint[k], `ajustement ${name}`));
    assert.ok([...again.position, ...again.viewUp].every(Number.isFinite), `camera ${name}`);
  }
  // tactile : deux doigts qui s'ecartent zooment, sans selectionner
  await page.click('[data-view="iso"]');
  const t0 = await camera();
  await page.evaluate(([x, y]) => {
    const fire = (type, id, px) => document.getElementById("view").dispatchEvent(new PointerEvent(type, {
      bubbles: true, pointerType: "touch", pointerId: id, isPrimary: id === 11, button: 0, buttons: 1, clientX: px, clientY: y,
    }));
    fire("pointerdown", 11, x - 50);
    fire("pointerdown", 12, x + 50);
    fire("pointermove", 11, x - 100);
    fire("pointermove", 12, x + 100);
    fire("pointerup", 11, x - 100);
    fire("pointerup", 12, x + 100);
  }, [cx, cy]);
  close(size(t0) / size(await camera()), 2, "pincement");
  assert.equal(await page.evaluate(() => ADV.selected()), null);
  // ni menu du navigateur au clic droit, ni raccourcis clavier de vtk.js
  assert.ok(await page.evaluate(() => !document.getElementById("view").dispatchEvent(
    new MouseEvent("contextmenu", { bubbles: true, cancelable: true }),
  )), "menu contextuel");
  const k0 = await camera();
  await page.mouse.move(cx, cy);
  for (const key of ["r", "w", "s"]) await page.keyboard.press(key);
  assert.deepEqual(await camera(), k0);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`check OK : navigation (${parallel ? "parallele" : "perspective"})`);
}

// Arbre des systemes comme dans le viewer : racines depliees, sous-systemes repliables.
async function checkTree(browser, file) {
  const { payload, data } = readPage(file);
  data.systems[0].children[0].children.push({ label: "Sous-niveau", items: [], children: [], checked: true, pruned: [] });
  payload.data.b64 = zlib.gzipSync(JSON.stringify(data)).toString("base64");
  const copy = writeCopy(file, "arbre.html", payload);
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewport({ width: 1280, height: 800 });
  await page.goto(pathToFileURL(copy).href);
  await page.evaluate(() => window.ADV.ready);
  const toggle = (p) => `#systems button[data-path="${p}"]`;
  const shown = (p) => page.$eval(`#systems input[data-path="${p}"]`, (el) => el.checkVisibility());
  const open = (p) => page.$eval(toggle(p), (el) => [el.getAttribute("aria-expanded"), el.textContent]);
  const boxes = () => page.$$eval("#systems input", (list) => list.map((el) => [el.checked, el.indeterminate]));

  // ouverture : racines depliees, le reste replie ; pas de bouton sur une feuille
  assert.deepEqual(await open("0"), ["true", "-"]);
  assert.deepEqual(await open("0.0"), ["false", "+"]);
  assert.deepEqual([await shown("0.0"), await shown("0.1"), await shown("0.0.0")], [true, true, false]);
  for (const leaf of ["0.1", "0.0.0", "1.0"]) assert.equal(await page.$(toggle(leaf)), null, leaf);
  assert.ok(await page.$$eval("#systems button", (list) => list.every((el) => el.getAttribute("aria-label"))));
  const states = await boxes();
  const cells = await page.evaluate(() => ADV.counts());
  await page.click(toggle("0.0"));
  assert.deepEqual(await open("0.0"), ["true", "-"]);
  assert.ok(await shown("0.0.0"));
  // replier la racine garde l'etat des branches
  await page.click(toggle("0"));
  assert.deepEqual([await shown("0"), await shown("0.0"), await shown("0.0.0")], [true, false, false]);
  await page.focus(toggle("0"));
  await page.keyboard.press("Enter");
  assert.ok(await shown("0.0.0"));
  assert.deepEqual(await boxes(), states);
  assert.deepEqual(await page.evaluate(() => ADV.counts()), cells);
  // cocher un parent replie agit sur ses descendants
  await page.click(toggle("0.0"));
  await page.click('#systems input[data-path="0"]');
  assert.deepEqual(await page.$eval('#systems input[data-path="0.0.0"]', (el) => [el.checked, el.checkVisibility()]), [false, false]);
  await page.screenshot({ path: path.join(OUT, "arbre.png") });
  assert.deepEqual(errors, []);
  await page.close();
  console.log("check OK : arbre des systemes");
}

// Outil Distance sur le modele d'essai : barres de (0, 3i, 3) a (4, 3i, 3), ouverture de (8.5, 0, 0.5) a (9.5, 0, 2).
async function checkMeasure(browser, file) {
  const { payload, data } = readPage(file);
  const ui = payload.ui;
  assert.deepEqual(payload.measure.length, { unit: "m", factor: 1, decimals: 2 });
  // le bout (4, 0, 3) de la barre 0 est aussi rattache au surfacique : noeud commun
  const points = unpack(payload.nodes.points);
  const shared = [...Array(points.length / 3).keys()].find((i) => [4, 0, 3].every((v, k) => points[i * 3 + k] === v));
  assert.notEqual(shared, undefined);
  assert.deepEqual(Object.keys(payload.nodes).sort(), ["links", "points"], "cles des noeuds compressees dans data");
  payload.nodes.links = pack(Int32Array.from([...unpack(payload.nodes.links), shared, data.nodeKeys.indexOf("planars:0")]));
  const copy = writeCopy(file, "mesure.html", payload);
  const centers = targets(payload);
  const page = await browser.newPage();
  const errors = [];
  page.on("console", (msg) => msg.type() === "error" && errors.push(msg.text()));
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
  await page.goto(pathToFileURL(copy).href);
  await page.evaluate(() => window.ADV.ready);
  await page.click('[data-view="iso"]');
  const view = await page.$eval("#view", (el) => el.getBoundingClientRect().toJSON());
  const project = (p) => page.evaluate((q) => ADV.project(q), p);
  const snap = (x, y) => page.evaluate((a, b) => ADV.snap(a, b), x, y);
  const clickAt = ([x, y]) => page.mouse.click(view.left + x, view.top + y);
  const clickNode = async (p) => clickAt(await project(p));
  const measurement = () => page.evaluate(() => ADV.measurement());
  const pressed = () => page.$$eval("[data-measure]", (list) => list.map((b) => b.getAttribute("aria-pressed")));
  const rows = () => page.$$eval("#props tr", (list) => list.map((tr) => [...tr.cells].map((c) => c.textContent)));
  const table = (...values) => values.map((v, k) => [ui[["html_page_distance", "html_page_delta_x", "html_page_delta_y", "html_page_delta_z"][k]], v]);
  const drawn = () => page.$eval("#measure", (el) => ({
    lines: el.querySelectorAll("line").length,
    texts: [...el.querySelectorAll("text")].map((t) => t.textContent),
    circles: [...el.querySelectorAll("circle")].map((c) => [Number(c.getAttribute("cx")), Number(c.getAttribute("cy"))]),
    html: el.outerHTML,
  }));
  const near = (a, b, label) => assert.ok(Math.hypot(a[0] - b[0], a[1] - b[1]) <= 1, `${label} : ${a} au lieu de ${b}`);
  const title = () => page.$eval("#props h3", (el) => el.textContent);
  assert.equal(await page.$eval("#measure", (el) => getComputedStyle(el).pointerEvents), "none");

  // boutons a bascule, un seul actif, au clavier aussi
  assert.deepEqual(await pressed(), ["false", "false"]);
  await page.click('[data-measure="distance"]');
  assert.deepEqual(await pressed(), ["true", "false"]);
  await page.click('[data-measure="angle"]');
  assert.deepEqual(await pressed(), ["false", "true"]);
  await page.click('[data-measure="angle"]');
  assert.deepEqual(await pressed(), ["false", "false"]);
  assert.deepEqual(await measurement(), { mode: null, points: [] });
  await page.focus('[data-measure="distance"]');
  await page.keyboard.press("Enter");
  assert.deepEqual(await pressed(), ["true", "false"]);
  await page.keyboard.press("Escape");
  assert.deepEqual(await pressed(), ["false", "false"]);

  // element selectionne avant l'outil
  await clickAt(await project(centers.get("lines:0")));
  await page.waitForFunction(() => ADV.selected() === "lines:0", { timeout: 3000 });

  // accrochage a 12 px
  const p0 = await project([0, 0, 3]);
  assert.deepEqual(await snap(p0[0] - 8, p0[1]), [0, 0, 3]);
  assert.equal(await snap(p0[0] - 30, p0[1]), null);

  // survol puis distance par vrais clics
  await page.click('[data-measure="distance"]');
  assert.equal(await title(), ui.html_page_distance);
  assert.equal(await page.$eval("#props p", (el) => el.textContent), ui.html_page_measure_hint);
  await page.mouse.move(view.left + p0[0] + 5, view.top + p0[1]);
  near((await drawn()).circles[0], p0, "survol");
  await clickNode([0, 0, 3]);
  assert.equal(await page.$eval("#props p", (el) => el.textContent), ui.html_page_measure_hint);
  await clickNode([4, 0, 3]);
  assert.deepEqual(await rows(), table("4.00 m", "4.00 m", "0.00 m", "0.00 m"));
  assert.deepEqual(await measurement(), { mode: "distance", points: [[0, 0, 3], [4, 0, 3]] });
  let svg = await drawn();
  assert.equal(svg.lines, 1);
  assert.deepEqual(svg.texts, ["4.00 m"]);

  // la cotation suit une orbite et le redimensionnement des volets
  const cx = view.left + view.width / 2;
  const cy = view.top + view.height / 2;
  await page.mouse.move(cx, cy);
  await page.mouse.down();
  await page.mouse.move(cx + 80, cy + 30, { steps: 4 });
  await page.mouse.up();
  assert.equal((await measurement()).points.length, 2, "glisser ne pose pas de point");
  near((await drawn()).circles[0], await project([0, 0, 3]), "apres orbite");
  const width = await page.$eval("#view canvas", (el) => el.width);
  await page.$eval("#left", (el) => { el.style.width = "400px"; });
  await page.waitForFunction((w) => document.querySelector("#view canvas").width !== w, { timeout: 3000 }, width);
  near((await drawn()).circles[0], await project([0, 0, 3]), "apres redimensionnement");
  await page.$eval("#left", (el) => { el.style.width = ""; });
  await page.waitForFunction((w) => document.querySelector("#view canvas").width === w, { timeout: 3000 }, width);
  await page.click('[data-view="iso"]');

  // un clic apres une mesure terminee en commence une nouvelle
  await clickNode([0, 0, 3]);
  assert.equal((await measurement()).points.length, 1);
  assert.equal((await drawn()).lines, 0);
  await clickNode([4, 6, 3]);
  assert.deepEqual(await rows(), table("7.21 m", "4.00 m", "6.00 m", "0.00 m"));

  // clic sans noeud a portee : ignore, et pas de selection pendant l'outil
  const before = await measurement();
  await clickAt(await project(centers.get("lines:1")));
  await new Promise((done) => setTimeout(done, 300));
  assert.deepEqual(await measurement(), before);
  assert.equal(await page.evaluate(() => ADV.selected()), "lines:0");

  // Echap efface la mesure et rend le volet d'avant
  await page.keyboard.press("Escape");
  assert.deepEqual(await measurement(), { mode: null, points: [] });
  assert.equal(await page.$eval("#measure", (el) => el.childElementCount), 0);
  assert.deepEqual(await pressed(), ["false", "false"]);
  assert.equal(await title(), data.props["lines:0"].title);

  // largeur de l'ouverture du surfacique
  await page.click('[data-measure="distance"]');
  await clickNode([8.5, 0, 0.5]);
  await clickNode([9.5, 0, 0.5]);
  assert.deepEqual(await rows(), table("1.00 m", "1.00 m", "0.00 m", "0.00 m"));

  // meme noeud deux fois
  await clickNode([4, 0, 3]);
  await clickNode([4, 0, 3]);
  assert.deepEqual(await rows(), table("0.00 m", "0.00 m", "0.00 m", "0.00 m"));
  svg = await drawn();
  assert.deepEqual(svg.texts, ["0.00 m"]);
  assert.ok(!svg.html.includes("NaN") && !(await page.$eval("#props", (el) => el.textContent)).includes("NaN"));

  // types et systemes masques : leurs noeuds ne s'accrochent plus
  const snapAt = async (p) => snap(...(await project(p)));
  await page.evaluate(() => ADV.setTypeVisible("lines", false));
  assert.equal(await snapAt([0, 0, 3]), null);
  assert.deepEqual(await snapAt([4, 0, 3]), [4, 0, 3], "noeud commun au surfacique visible");
  await page.evaluate(() => ADV.setTypeVisible("planars", false));
  assert.equal(await snapAt([4, 0, 3]), null);
  await page.evaluate(() => ADV.setTypeVisible("lines", true));
  await page.evaluate(() => ADV.setTypeVisible("planars", true));
  await page.evaluate(() => ADV.setSystemChecked([0, 0], false));   // Niveau 1 : lines:0, lines:1 (aussi ailleurs)
  assert.equal(await snapAt([0, 0, 3]), null);
  assert.deepEqual(await snapAt([0, 3, 3]), [0, 3, 3]);
  await page.evaluate(() => ADV.setSystemChecked([0, 0], true));
  assert.deepEqual(await snapAt([0, 0, 3]), [0, 0, 3]);
  assert.equal(await title(), ui.html_page_distance, "le volet garde la mesure");

  await page.screenshot({ path: path.join(OUT, "mesure.png") });

  // angle : A, B (noeud commun) et C ; passer de Distance a Angle efface la mesure
  const angleTable = (...values) => values.map((v, k) => [[ui.html_page_angle, ui.html_page_side_1, ui.html_page_side_2][k], v]);
  const A = [0, 0, 3];
  const B = [4, 0, 3];
  const C = [4, 3, 3];
  assert.equal(payload.measure.angle.unit, "°");
  assert.equal(payload.measure.angle.decimals, 2);
  await page.click('[data-measure="angle"]');
  assert.deepEqual(await measurement(), { mode: "angle", points: [] });
  assert.equal(await title(), ui.html_page_angle);
  assert.equal(await page.$eval("#props p", (el) => el.textContent), ui.html_page_measure_hint);
  await clickNode(A);
  await clickNode(B);
  svg = await drawn();   // point intermediaire trace des le deuxieme clic : un trait
  assert.equal(svg.lines, 1);
  assert.deepEqual(svg.texts, []);
  assert.equal(await page.$eval("#props p", (el) => el.textContent), ui.html_page_measure_hint);
  await clickNode(C);
  assert.deepEqual(await rows(), angleTable("90.00 °", "4.00 m", "3.00 m"));
  assert.deepEqual(await measurement(), { mode: "angle", points: [A, B, C] });
  svg = await drawn();
  assert.equal(svg.lines, 2);
  assert.deepEqual(svg.texts, ["90.00 °"]);
  const [pa, pb, pc] = [await project(A), await project(B), await project(C)];
  const [text] = await page.$$eval("#measure text", (list) => list.map((t) => [Number(t.getAttribute("x")), Number(t.getAttribute("y"))]));
  assert.ok(Math.hypot(text[0] - pb[0], text[1] - pb[1]) < 60, "la valeur est pres du sommet");
  const ends = await page.$$eval("#measure line", (list) => list.map((l) => ["x1", "y1", "x2", "y2"].map((n) => Number(l.getAttribute(n)))));
  near(ends[0].slice(0, 2), pb, "trait 1 part de B");
  near(ends[1].slice(0, 2), pb, "trait 2 part de B");
  const far = [ends[0].slice(2), ends[1].slice(2)];
  assert.ok((Math.hypot(far[0][0] - pa[0], far[0][1] - pa[1]) <= 1 && Math.hypot(far[1][0] - pc[0], far[1][1] - pc[1]) <= 1)
    || (Math.hypot(far[1][0] - pa[0], far[1][1] - pa[1]) <= 1 && Math.hypot(far[0][0] - pc[0], far[0][1] - pc[1]) <= 1), "traits vers A et C");
  await page.screenshot({ path: path.join(OUT, "angle.png") });
  // un clic apres une mesure terminee en commence une nouvelle
  await clickNode(A);
  assert.equal((await measurement()).points.length, 1);
  assert.equal((await drawn()).lines, 0);
  // Distance puis Angle : la mesure est effacee
  await page.click('[data-measure="distance"]');
  await clickNode(A);
  await page.click('[data-measure="angle"]');
  assert.deepEqual(await measurement(), { mode: "angle", points: [] });
  assert.equal(await page.$eval("#measure", (el) => el.childElementCount), 0);
  // deux clics sur le meme noeud : cote nul, angle "-", jamais de NaN
  await clickNode(A);
  await clickNode(B);
  await clickNode(B);
  assert.deepEqual(await rows(), angleTable("-", "4.00 m", "0.00 m"));
  svg = await drawn();
  assert.deepEqual(svg.texts, ["-"]);
  assert.ok(!svg.html.includes("NaN") && !(await page.$eval("#props", (el) => el.textContent)).includes("NaN"));
  // Echap quitte
  await page.keyboard.press("Escape");
  assert.deepEqual(await measurement(), { mode: null, points: [] });
  assert.deepEqual(await pressed(), ["false", "false"]);
  assert.equal(await page.$eval("#props p", (el) => el.textContent), ui.html_page_no_selection);   // la selection est tombee au masquage
  assert.deepEqual(errors, []);
  await page.close();

  // angle en radians : unite et decimales de la page
  payload.measure.angle = { unit: "rad", factor: 1, decimals: 3 };
  const rad = await browser.newPage();
  rad.on("pageerror", (error) => errors.push(error.message));
  await rad.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
  await rad.goto(pathToFileURL(writeCopy(file, "mesure_rad.html", payload)).href);
  await rad.evaluate(() => window.ADV.ready);
  await rad.click('[data-view="iso"]');
  await rad.click('[data-measure="angle"]');
  const radBox = await rad.$eval("#view", (el) => el.getBoundingClientRect().toJSON());
  for (const p of [A, B, C]) {
    const [x, y] = await rad.evaluate((q) => ADV.project(q), p);
    await rad.mouse.click(radBox.left + x, radBox.top + y);
  }
  assert.deepEqual(await rad.$$eval("#measure text", (list) => list.map((t) => t.textContent)), ["1.571 rad"]);
  assert.equal(await rad.$eval("#props td:last-child", (el) => el.textContent), "1.571 rad");
  assert.deepEqual(errors, []);
  await rad.close();
  console.log("check OK : mesures de distance et d'angle");
}

// Mesure et camera : vue de face parallele, survol apres la molette, point passe derriere la camera.
async function checkMeasureCamera(browser, file) {
  const { payload } = readPage(file);
  const errors = [];
  const open = async (name, parallel) => {
    payload.camera.parallel = parallel;
    const page = await browser.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
    await page.goto(pathToFileURL(writeCopy(file, name, payload)).href);
    await page.evaluate(() => window.ADV.ready);
    return [page, await page.$eval("#view", (el) => el.getBoundingClientRect().toJSON())];
  };
  const near = (a, b, label) => assert.ok(Math.hypot(a[0] - b[0], a[1] - b[1]) <= 1, `${label} : ${a} au lieu de ${b}`);
  const drawn = (page) => page.$eval("#measure", (el) => {
    const at = (c) => [Number(c.getAttribute("cx")), Number(c.getAttribute("cy"))];
    return {
      lines: el.querySelectorAll("line").length, texts: el.querySelectorAll("text").length,
      points: [...el.querySelectorAll("circle.point")].map(at), hover: [...el.querySelectorAll("circle:not(.point)")].map(at),
      html: el.outerHTML,
    };
  });

  // vue de face, projection parallele : les barres (0, 3i, 3)-(4, 3i, 3) se superposent, le cadre avant (y = 0) s'accroche
  let [page, view] = await open("face.html", true);
  await page.click('[data-view="front"]');
  await page.click('[data-measure="distance"]');
  for (const p of [[0, 0, 3], [4, 0, 3]]) {
    const [x, y] = await page.evaluate((q) => ADV.project(q), p);
    assert.deepEqual(await page.evaluate((a, b) => ADV.snap(a, b), x + 2, y + 2), p, "noeud avant");
    await page.mouse.click(view.left + x + 2, view.top + y + 2);
  }
  assert.deepEqual(await page.evaluate(() => ADV.measurement()), { mode: "distance", points: [[0, 0, 3], [4, 0, 3]] });
  assert.equal(await page.$eval("#props td:last-child", (el) => el.textContent), "4.00 m");
  await page.close();

  // perspective, iso : distance de A a B, survol de H
  [page, view] = await open("derriere.html", false);
  await page.click('[data-view="iso"]');
  await page.click('[data-measure="distance"]');
  const project = (p) => page.evaluate((q) => ADV.project(q), p);
  const A = [4, 0, 3];
  const B = [0, 6, 3];
  const H = [0, 0, 3];
  for (const p of [A, B]) {
    const [x, y] = await project(p);
    await page.mouse.click(view.left + x, view.top + y);
  }
  assert.deepEqual(await page.evaluate(() => ADV.measurement()), { mode: "distance", points: [A, B] });
  const h = await project(H);
  const cursor = [h[0] + 5, h[1]];
  await page.mouse.move(view.left + cursor[0], view.top + cursor[1]);
  near((await drawn(page)).hover[0], h, "survol");

  // molette sous un pointeur immobile : le survol suit le noeud sous le curseur, pas l'ancien
  for (let i = 0; i < 3; i++) await page.mouse.wheel({ deltaY: -100 });
  await new Promise((done) => setTimeout(done, 200));
  const moved = await project(H);
  assert.ok(Math.hypot(moved[0] - h[0], moved[1] - h[1]) > 20, "H doit s'eloigner du curseur pour que le controle porte");
  const target = await page.evaluate((a, b) => ADV.snap(a, b), ...cursor);
  const hover = (await drawn(page)).hover;
  if (target) near(hover[0], await project(target), "survol apres molette");
  else assert.deepEqual(hover, [], "survol perime");

  // zoom jusqu'a passer A derriere la camera : ni trait ni texte de travers, B seul, jamais de NaN
  const depth = (p) => page.evaluate((q) => {
    const c = ADV.camera();
    return q.reduce((s, v, k) => s + (v - c.position[k]) * (c.focalPoint[k] - c.position[k]), 0);
  }, p);
  for (let n = 0; n < 80 && (await depth(A)) > 0; n++) await page.mouse.wheel({ deltaY: -100 });
  await new Promise((done) => setTimeout(done, 200));
  assert.ok((await depth(A)) < 0 && (await depth(B)) > 0, "A derriere la camera, B devant");
  const svg = await drawn(page);
  assert.ok(!svg.html.includes("NaN"), svg.html);
  assert.equal(svg.lines, 0);
  assert.equal(svg.texts, 0);
  assert.equal(svg.points.length, 1);
  near(svg.points[0], await project(B), "B");
  assert.equal(await page.$eval("#props td:last-child", (el) => el.textContent), "7.21 m", "le volet garde la valeur");
  await page.screenshot({ path: path.join(OUT, "derriere.png") });
  await page.close();
  assert.deepEqual(errors, []);
  console.log("check OK : mesure et camera (face parallele, survol, point derriere la camera)");
}

// Accrochage sur 60 000 noeuds : une projection composite par appel, moins de 15 ms en moyenne.
async function checkSnapSpeed(browser, file) {
  const { payload, data } = readPage(file);
  const count = 60000;
  const size = [12, 8, 3];
  payload.nodes = {
    points: pack(Float64Array.from({ length: count * 3 }, (_, i) => Math.random() * size[i % 3])),
    links: pack(Int32Array.from({ length: count * 2 }, (_, i) => (i % 2 ? 0 : i / 2))),
  };
  data.nodeKeys = ["lines:0"];
  payload.data.b64 = zlib.gzipSync(JSON.stringify(data)).toString("base64");
  const copy = writeCopy(file, "accrochage.html", payload);
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1.5 });
  await page.goto(pathToFileURL(copy).href);
  await page.evaluate(() => window.ADV.ready);
  const { ms, found } = await page.evaluate(() => {
    const r = document.getElementById("view").getBoundingClientRect();
    let hits = 0;
    const start = performance.now();
    for (let i = 0; i < 100; i++) if (ADV.snap(Math.random() * r.width, Math.random() * r.height)) hits++;
    return { ms: (performance.now() - start) / 100, found: hits };
  });
  assert.ok(found > 0, "aucun noeud accroche");
  assert.ok(ms < 15, `accrochage : ${ms.toFixed(2)} ms`);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`check OK : accrochage ${ms.toFixed(2)} ms sur ${count} noeuds`);
}

async function main() {
  await checkLogic();
  const files = process.argv[2] ? [process.argv[2]] : MODES.map(makeFixture);
  const browser = await launch();
  try {
    for (const file of files) await checkPage(browser, file);
    await checkCorrupted(browser, files[0]);
    await checkTree(browser, files[0]);
    for (const parallel of [true, false]) await checkCamera(browser, files[0], parallel);
    await checkMeasure(browser, files[0]);
    await checkMeasureCamera(browser, files[0]);
    await checkSnapSpeed(browser, files[0]);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
