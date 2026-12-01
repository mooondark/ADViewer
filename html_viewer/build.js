// Assemble viewer.js et vtk.js en un script classique (IIFE), licences en tete.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const esbuild = require("esbuild");

const MIT = `Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.`;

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
    if (info.name === "spark-md5") {
      // option MIT de "(WTFPL OR MIT)" : le texte WTFPL ne part pas chez les clients
      const holder = fs.readFileSync(path.join(dir, file), "utf8").match(/^\s*(Copyright .+)$/m);
      assert.ok(holder, "titulaire introuvable : spark-md5");
      header.push("", `${info.name} ${info.version} (MIT, chosen from ${info.license})`, holder[1], "", MIT);
      continue;
    }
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
