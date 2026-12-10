// Drive the test viewer in headless Chrome: start view, then the skipped write step's Request tab.
// usage: node shot.mjs <npm dir with puppeteer> <page url> <out dir>
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const [npmDir, pageUrl, outDir] = process.argv.slice(2);
const puppeteer = (await import(pathToFileURL(join(npmDir, "node_modules", "puppeteer", "lib/esm/puppeteer/puppeteer.js")).href)).default;
const browser = await puppeteer.launch({ headless: "shell", args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setViewport({ width: 1366, height: 820 });
const errors = [];
page.on("pageerror", e => errors.push(String(e)));
await page.goto(pageUrl);
await page.screenshot({ path: join(outDir, "1-start.png") });

const names = await page.$$eval(".step", els => els.map(e => e.querySelector(".nm").textContent));
const i = names.findIndex(n => n.startsWith("deep-create"));
await (await page.$$(".step"))[i].click();
await page.$$eval(".tab", els => els.find(e => e.dataset.tab === "request").click());
await page.screenshot({ path: join(outDir, "2-skipped-write-request.png") });

console.log(JSON.stringify({ title: await page.title(), steps: names.length, errors }));
await browser.close();
