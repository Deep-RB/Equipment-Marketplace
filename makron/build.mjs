// Builds the MAKRON frontend prototype. Everything runs in the browser; there is no server.
//
//   node build.mjs           web/dist/ (static site), MAKRON.html (one file, opens with a double-click)
//                            and, in this repository, the same file as ../site/index.html
//   node build.mjs --serve   rebuilds web/dist on every change and serves it at http://127.0.0.1:8000
//
// Set HERO_LITE to a smaller encode of the hero video to keep MAKRON.html light.
import * as esbuild from "esbuild";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const web = join(root, "web");
const dist = join(web, "dist");
const serve = process.argv.includes("--serve");

// Bangla interface text: bn.txt holds "English|Bangla" lines; the English text is the key.
function writeI18n() {
  const lines = readFileSync(join(web, "src", "bn.txt"), "utf8").split("\n").filter(l => l.includes("|"));
  const map = {};
  for (const l of lines) { const i = l.indexOf("|"); map[l.slice(0, i)] = l.slice(i + 1); }
  const out = "export const BN: Record<string, string> = " + JSON.stringify(map) + ";\n", file = join(web, "src", "i18n.ts");
  let old = ""; try { old = readFileSync(file, "utf8"); } catch { }
  if (old !== out) writeFileSync(file, out);
}

const common = { bundle: true, jsx: "automatic", charset: "utf8", loader: { ".csv": "text" }, define: { "process.env.NODE_ENV": '"production"' }, logLevel: "warning" };

async function buildDist() {
  rmSync(dist, { recursive: true, force: true });
  mkdirSync(dist, { recursive: true });
  cpSync(join(web, "public"), dist, { recursive: true });
  cpSync(join(web, "src", "styles.css"), join(dist, "app.css"));
  writeFileSync(join(dist, "index.html"), readFileSync(join(dist, "index.html"), "utf8").replace("<!--head-->", headTags("favicon-32.png")));
  await esbuild.build({ ...common, entryPoints: [join(web, "src", "main.tsx")], outfile: join(dist, "app.js"), minify: true });
}

const MIME = { png: "image/png", webp: "image/webp", jpg: "image/jpeg", jpeg: "image/jpeg", mp4: "video/mp4" };

// Title, favicon and link-preview tags (Open Graph for WhatsApp, Facebook, LinkedIn, Messenger; Twitter card for X).
// Crawlers need absolute URLs, so the share image lives at SITE_URL. They read only the start of a page,
// so these tags go first in <head>, before the inlined styles and scripts.
const SITE_URL = (process.env.SITE_URL || "https://machineries.rental.thingbd.com").replace(/\/+$/, "");
const TITLE = "MAKRON — Shared Power. Greater Possibilities.";
const DESCRIPTION = "Rent industrial machines and production capacity from factories across Bangladesh. Frontend prototype with demo data.";
const SHARE_FILES = ["og-image.jpg", "favicon.ico", "apple-touch-icon.png"]; // served next to index.html
function headTags(icon) {
  const esc = v => v.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  const m = (k, v, attr = "property") => `<meta ${attr}="${k}" content="${esc(v)}">`;
  const image = `${SITE_URL}/og-image.jpg`, alt = `${TITLE} ${DESCRIPTION.split(".")[0]}.`;
  return [`<title>${TITLE}</title>`, m("description", DESCRIPTION, "name"), `<link rel="canonical" href="${SITE_URL}/">`,
    m("og:type", "website"), m("og:site_name", "MAKRON"), m("og:title", TITLE), m("og:description", DESCRIPTION), m("og:url", `${SITE_URL}/`),
    m("og:image", image), ...(image.startsWith("https:") ? [m("og:image:secure_url", image)] : []), m("og:image:type", "image/jpeg"),
    m("og:image:width", "1200"), m("og:image:height", "630"), m("og:image:alt", alt), m("og:locale", "en_US"), m("og:locale:alternate", "bn_BD"),
    m("twitter:card", "summary_large_image", "name"), m("twitter:title", TITLE, "name"), m("twitter:description", DESCRIPTION, "name"),
    m("twitter:image", image, "name"), m("twitter:image:alt", alt, "name"),
    `<link rel="icon" type="image/png" sizes="32x32" href="${icon}">`, `<link rel="icon" href="favicon.ico" sizes="any">`,
    `<link rel="apple-touch-icon" href="apple-touch-icon.png">`].join("\n");
}
const dataUri = (name, path = join(web, "public", name)) => `data:${MIME[name.split(".").pop().toLowerCase()]};base64,${readFileSync(path).toString("base64")}`;

async function buildSingle() {
  const { outputFiles } = await esbuild.build({ ...common, entryPoints: [join(web, "src", "main.tsx")], write: false, minify: true });
  const js = outputFiles[0].text;
  const equipment = readdirSync(join(web, "public", "images", "equipment")).filter(n => /\.(jpe?g|png|webp)$/i.test(n)).map(n => "images/equipment/" + n);
  const names = ["logo-nav-light.png", "logo-nav-dark.png", "logo-full-light.png", "logo-full-dark.png", "media/logo-hero.png", ...["dog", "dual", "cnc", "rover", "gantry", "fleet"].map(x => `media/${x}.webp`), ...equipment];
  const assets = Object.fromEntries(names.map(n => [n, dataUri(n)]));
  assets["media/hero.mp4"] = dataUri("media/hero.mp4", process.env.HERO_LITE || undefined);
  const css = readFileSync(join(web, "src", "styles.css"), "utf8");
  const fonts = readFileSync(join(web, "public", "index.html"), "utf8").match(/<link rel="stylesheet" href="https:[^>]+>/g).join("");
  const html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
${headTags(dataUri("favicon-32.png"))}
<meta name="theme-color" content="#F8F3E8">${fonts}<style>${css}</style></head><body><div id="root"></div>
<script>window.MAKRON_ASSETS=${JSON.stringify(assets)}</script><script>${js.replace(/<\/script/g, "<\\/script")}</script></body></html>`;
  writeFileSync(join(root, "MAKRON.html"), html);
  // The repository also keeps a copy at site/index.html, outside this folder, so the whole app can be opened or hosted as one page.
  const site = join(root, "..", "site");
  if (existsSync(site)) {
    writeFileSync(join(site, "index.html"), html);
    for (const f of SHARE_FILES) cpSync(join(web, "public", f), join(site, f));
  }
  return html.length;
}

writeI18n();
if (serve) {
  await buildDist();
  const ctx = await esbuild.context({ ...common, entryPoints: [join(web, "src", "main.tsx")], outfile: join(dist, "app.js"), sourcemap: true,
    plugins: [{ name: "css", setup(b) { b.onEnd(() => { writeI18n(); cpSync(join(web, "src", "styles.css"), join(dist, "app.css")); }); } }] });
  await ctx.watch();
  const { hosts, port } = await ctx.serve({ servedir: dist, host: "127.0.0.1", port: 8000 });
  console.log(`MAKRON prototype at http://${hosts[0]}:${port}`);
} else {
  await buildDist();
  const size = await buildSingle();
  console.log(`web/dist built; MAKRON.html ${Math.round(size / 1024)} KB`);
}
