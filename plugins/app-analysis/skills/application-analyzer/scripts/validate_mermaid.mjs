// Syntax check for Mermaid files with mermaid.parse (same parser as the renderer), no browser needed.
// Needs the npm packages mermaid + jsdom (e.g. a folder with @mermaid-js/mermaid-cli@11.4.2 and jsdom@25.0.1).
// Run from that folder: node <skill dir>/scripts/validate_mermaid.mjs <file.mmd>...
import { readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
// resolve packages from the current folder (where npm installed them), not from this script's folder
const req = createRequire(join(process.cwd(), "noop.js"));
const fromCwd = (name, esmPath) => {
  const p = join(process.cwd(), "node_modules", name, esmPath);
  return pathToFileURL(existsSync(p) ? p : req.resolve(name)).href;
};
const { JSDOM } = await import(fromCwd("jsdom", "lib/api.js"));
const dom = new JSDOM("<!doctype html><html><body></body></html>");
globalThis.window = dom.window; globalThis.document = dom.window.document;
globalThis.DOMParser = dom.window.DOMParser; globalThis.Element = dom.window.Element;
const { default: mermaid } = await import(fromCwd("mermaid", "dist/mermaid.core.mjs"));
mermaid.initialize({ startOnLoad: false });
let bad = 0;
for (const f of process.argv.slice(2)) {
  try { const r = await mermaid.parse(readFileSync(f, "utf8")); console.log("OK   ", r.diagramType.padEnd(10), f); }
  catch (e) { bad++; console.log("FAIL ", f, "\n      ", String(e.message || e).split("\n").slice(0, 4).join("\n       ")); }
}
process.exit(bad ? 1 : 0);
