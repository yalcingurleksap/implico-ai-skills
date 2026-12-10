// README.md -> HTML (marked, GitHub-like styles) -> PNG with headless Chrome (puppeteer).
// usage: node screenshot.mjs <tools npm dir> <README.md> <out.png> [--full]
// Images are resolved relative to the README (diagrams/*.svg). Prints page facts for checking.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

const [npmDir, readme, out, full] = process.argv.slice(2);
const load = (name, entry) => import(pathToFileURL(join(npmDir, "node_modules", name, entry)).href);
const { marked } = await load("marked", "lib/marked.esm.js");
const puppeteer = (await load("puppeteer", "lib/esm/puppeteer/puppeteer.js")).default;

const md = readFileSync(readme, "utf8");
const html = `<!doctype html><html><head><meta charset="utf-8"><base href="${pathToFileURL(dirname(readme)).href}/">
<style>
 body{font:15px/1.5 "DejaVu Sans",sans-serif;max-width:1100px;margin:24px auto;padding:0 24px;color:#1f2328}
 table{border-collapse:collapse;margin:12px 0} td,th{border:1px solid #d0d7de;padding:4px 8px;vertical-align:top}
 code{background:#f6f8fa;padding:1px 4px;border-radius:4px} pre{background:#f6f8fa;padding:8px;overflow:auto}
 img{max-width:100%;border:1px solid #eee} h1,h2{border-bottom:1px solid #d8dee4} blockquote{color:#59636e;border-left:4px solid #d0d7de;margin:0;padding:0 12px}
</style></head><body>${marked.parse(md)}</body></html>`;
const htmlFile = out.replace(/\.png$/, ".html");
writeFileSync(htmlFile, html);

const browser = await puppeteer.launch({ headless: "shell", args: ["--no-sandbox", "--disable-setuid-sandbox", "--allow-file-access-from-files"] });
const page = await browser.newPage();
await page.setViewport({ width: 1200, height: 1600 });
await page.goto(pathToFileURL(htmlFile).href, { waitUntil: "networkidle0" });
const facts = await page.evaluate(() => ({
  title: document.querySelector("h1")?.textContent,
  sections: document.querySelectorAll("h2").length,
  images: [...document.images].map(i => ({ src: i.getAttribute("src"), ok: i.complete && i.naturalWidth > 0 })),
}));
// scroll the first diagram into the top part so the screenshot shows real rendered content
if (!full) await page.evaluate(() => document.images[0]?.scrollIntoView({ block: "start" }));
await page.screenshot({ path: out, fullPage: !!full });
await browser.close();
const broken = facts.images.filter(i => !i.ok);
console.log(JSON.stringify({ out, html: htmlFile, title: facts.title, sections: facts.sections,
  images: facts.images.length, broken_images: broken.map(i => i.src) }, null, 1));
process.exit(broken.length ? 1 : 0);
