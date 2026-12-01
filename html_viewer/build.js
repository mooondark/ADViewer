// Assemble viewer.js et vtk.js en un script classique (IIFE), licences en tete.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const esbuild = require("esbuild");

async function main() {
  const result = await esbuild.build({
    absWorkingDir: __dirname,
    entryPoints: ["viewer.js"],
    bundle: true,
    minify: true,
    format: "iife",
    metafile: true,
    write: false,
  });
  const packages = new Map();
  for (const input of Object.keys(result.metafile.inputs)) {
    const match = input.match(/^(.*node_modules\/(?:@[^/]+\/)?[^/]+)\//);
    if (match) packages.set(match[1], path.join(__dirname, match[1]));
  }
  const header = ["Construit par : cd html_viewer && npm install --ignore-scripts && npm run build (esbuild bundle, minify, iife)"];
  for (const dir of [...packages.values()].sort()) {
    const info = JSON.parse(fs.readFileSync(path.join(dir, "package.json"), "utf8"));
    const files = fs.readdirSync(dir);
    const file = files.find((name) => /^(licen[cs]e|copying)/i.test(name));
    header.push("", `${info.name} ${info.version} (${info.license})`);
    if (file) {
      header.push(fs.readFileSync(path.join(dir, file), "utf8").trim());
    } else {
      // sans fichier de licence (seedrandom) : section licence du README
      const readme = fs.readFileSync(path.join(dir, files.find((name) => /^readme/i.test(name))), "utf8");
      const start = readme.search(/^#*\s*licen[cs]e\b/im);
      assert.ok(start >= 0, `licence introuvable : ${info.name}`);
      header.push(readme.slice(start).trim());
    }
  }
  const comment = "/*\n" + header.join("\n").replaceAll("*/", "* /") + "\n*/\n";
  fs.writeFileSync(path.join(__dirname, "viewer.bundle.js"), comment + result.outputFiles[0].text);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
