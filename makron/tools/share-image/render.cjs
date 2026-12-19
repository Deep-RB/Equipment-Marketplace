// Renders og-image.html to web/public/og-image.jpg (1200×630, the size link previews expect).
//   node tools/share-image/render.cjs        (needs Playwright with Chromium, and Python with Pillow for the JPEG step)
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const { join } = require("node:path");
(async () => {
  const here = __dirname, png = join(here, "og-image.tmp.png"), out = join(here, "..", "..", "web", "public", "og-image.jpg");
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  await p.goto("file://" + join(here, "og-image.html"));
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(400);
  await p.screenshot({ path: png });
  await b.close();
  // JPEG keeps it near 120 KB; WhatsApp skips preview images much over 300 KB.
  execFileSync("python3", ["-c", `from PIL import Image; import os; Image.open(${JSON.stringify(png)}).convert("RGB").save(${JSON.stringify(out)}, quality=88, optimize=True, progressive=True); os.remove(${JSON.stringify(png)})`]);
  console.log("wrote", out);
})();
