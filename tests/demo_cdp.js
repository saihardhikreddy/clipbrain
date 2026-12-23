// Drives the open search window over the DevTools protocol and saves frames.
// Started by tests/demo_gif.py; needs Node with Playwright.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [port, outDir] = process.argv.slice(2);
const QUERIES = ["where is my package", "meeting location", "that sql thing", "plane ticket"];

(async () => {
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`);
  const page = browser.contexts()[0].pages()[0];
  const frames = [];
  const snap = async (ms) => {
    const file = path.join(outDir, `f${String(frames.length).padStart(3, "0")}.png`);
    await page.screenshot({ path: file });
    frames.push({ file, ms });
  };
  await page.waitForTimeout(800);
  await snap(1600);
  for (const q of QUERIES) {
    for (const ch of q) {
      await page.keyboard.type(ch);
      await page.waitForTimeout(35);
      await snap(60);
    }
    for (let i = 0; i < 8; i++) { await page.waitForTimeout(120); await snap(120); }
    await snap(1500);
    await page.keyboard.press("Escape");  // empties the field
    for (let i = 0; i < 4; i++) { await page.waitForTimeout(120); await snap(120); }
  }
  fs.writeFileSync(path.join(outDir, "frames.json"), JSON.stringify(frames));
  await browser.close();
})();
