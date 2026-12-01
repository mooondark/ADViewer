// Controles de la visionneuse sur la page d'essai : node check.js [page.html]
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
const TYPES = { Float32Array, Uint32Array, Int32Array, Uint8Array };
const OUT = path.join(os.tmpdir(), "adv-check");

function gunzip(block) {
  return zlib.gunzipSync(Buffer.from(block.b64, "base64"));
}

function unpack(block) {
  return new TYPES[block.type](new Uint8Array(gunzip(block)).buffer);   // copie alignee
}

function readPage(file) {
  const page = fs.readFileSync(file, "utf8");
  const start = page.indexOf(">", page.indexOf('<script type="application/json" id="data">')) + 1;
  const payload = JSON.parse(page.slice(start, page.indexOf("</script>", start)));
  return { payload, data: JSON.parse(gunzip(payload.data).toString("utf8")) };
}

// Point a viser par element : centre de sa cellule la plus proche de son centre.
function targets(payload) {
  const cells = new Map();
  for (const actor of payload.actors.filter((a) => a.pickable)) {
    const points = unpack(actor.points);
    const index = unpack(actor.element_index);
    let c = 0;
    for (const kind of ["verts", "lines", "polys"]) {
      const flat = unpack(actor[kind]);
      for (let i = 0; i < flat.length; i += flat[i] + 1, c++) {
        const p = [0, 1, 2].map((k) => {
          let sum = 0;
          for (let j = 1; j <= flat[i]; j++) sum += points[flat[i + j] * 3 + k];
          return sum / flat[i];
        });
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

async function main() {
  let file = process.argv[2];
  if (!file) {
    fs.mkdirSync(OUT, { recursive: true });
    file = path.join(OUT, "page.html");
    const env = { ...process.env };
    delete env.QT_QPA_PLATFORM;   // le viewer reel a besoin de la plateforme windows
    const run = spawnSync("python", [path.join(__dirname, "make_fixture.py"), file], { env, stdio: "inherit" });
    assert.equal(run.status, 0, "make_fixture.py");
  }
  const { payload, data } = readPage(file);
  const centers = targets(payload);
  const roles = new Map(payload.actors.map((a) => [a.name, a.role]));
  const executablePath = BROWSERS.find((p) => fs.existsSync(p));
  assert.ok(executablePath, "Edge ou Chrome introuvable");

  const browser = await puppeteer.launch({
    executablePath, headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"],
  });
  try {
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
    await page.screenshot({ path: path.join(OUT, "screen.png") });

    const view = await page.$eval("#view", (el) => {
      const r = el.getBoundingClientRect();
      return { x: r.left, y: r.top };
    });
    const project = (key) => page.evaluate((p) => ADV.project(p), centers.get(key));
    const pick = async (key) => page.evaluate(([x, y]) => ADV.pick(x, y), await project(key));
    const selected = () => page.evaluate(() => ADV.selected());
    const counts = () => page.evaluate(() => ADV.counts());
    const click = async (x, y, expected) => {
      await page.mouse.click(view.x + x, view.y + y);
      await page.waitForFunction((k) => ADV.selected() === k, { timeout: 3000 }, expected).catch(() => {});
      assert.equal(await selected(), expected);
    };
    const props = () => page.$eval("#props", (el) => el.textContent);
    const box = (p) => page.$eval(`#systems input[data-path="${p}"]`, (el) => [el.checked, el.indeterminate]);

    // clic
    const keys = [...centers.keys()].sort();
    assert.deepEqual(keys, ["lines:0", "lines:1", "lines:2", "planars:0", "support_punctual:0"]);
    for (const key of keys) {
      const [x, y] = await project(key);
      await click(x, y, key);
      assert.equal(await page.$eval("#props h3", (el) => el.textContent), data.props[key].title);
    }
    await click(3, 3, null);
    assert.equal(await props(), payload.ui.html_page_no_selection);

    // type masque
    await click(...(await project("lines:0")), "lines:0");
    await page.evaluate(() => ADV.setTypeVisible("lines", false));
    for (const c of await counts()) if (roles.get(c.name) === "lines") assert.equal(c.cells, 0, c.name);
    for (const key of ["lines:0", "lines:1", "lines:2"]) assert.ok(!String(await pick(key)).startsWith("lines:"), key);
    assert.equal(await selected(), null);
    assert.equal(await props(), payload.ui.html_page_no_selection);
    await page.evaluate(() => ADV.setTypeVisible("lines", true));
    assert.equal(await pick("lines:0"), "lines:0");

    // systemes : Structure [0] > Niveau 1 [0,0] (lines:0, lines:1), nom hostile [0,1] (lines:1, planars:0)
    await click(...(await project("lines:0")), "lines:0");
    await page.evaluate(() => ADV.setSystemChecked([0, 0], false));
    assert.equal(await selected(), null);
    assert.notEqual(await pick("lines:0"), "lines:0");
    assert.equal(await pick("lines:1"), "lines:1");
    assert.deepEqual(await box("0.0"), [false, false]);
    assert.deepEqual(await box("0"), [false, true]);
    await page.evaluate(() => ADV.setSystemChecked([0], false));
    assert.deepEqual(await box("0"), [false, false]);
    assert.deepEqual(await box("0.0"), [false, false]);
    assert.deepEqual(await box("0.1"), [false, false]);
    for (const key of ["lines:1", "planars:0"]) assert.notEqual(await pick(key), key);
    for (const key of ["lines:2", "support_punctual:0"]) assert.equal(await pick(key), key);

    // alignement, avec une selection surlignee
    await click(...(await project("lines:2")), "lines:2");
    const masked = await counts();
    assert.ok(masked.some((c) => c.colors !== null) && masked.some((c) => c.normals !== null));
    assert.ok(masked.some((c) => c.cells > 0));
    for (const c of masked) {
      assert.equal(c.ids, c.cells, c.name);
      for (const key of ["colors", "normals"]) assert.ok(c[key] === null || c[key] === c.cells, `${c.name} ${key}`);
    }
    await page.evaluate(() => ADV.setSystemChecked([0], true));
    assert.deepEqual(await box("0"), [true, false]);
    for (const key of keys) assert.equal(await pick(key), key);

    // nom hostile
    assert.ok((await page.$eval("#systems", (el) => el.textContent)).includes(HOSTILE));
    assert.equal(await page.evaluate(() => typeof window.hacked), "undefined");
    assert.equal(await page.evaluate(() => document.querySelectorAll("img").length), 0);

    // reseau, erreurs sur toute la session
    assert.deepEqual(requests.filter((url) => /^(https?|wss?):/i.test(url)), []);
    assert.deepEqual(errors, []);
    console.log("check OK :", file);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
