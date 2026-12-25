/*
 * The drawings of the site as files for the admin („Рисунка“ in the menus and pages).
 * Run after a new drawing in src/components/art/SiteArt.tsx:  node scripts/export-art.mjs
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const folder = new URL("../../backend/static/admin/site_art/", import.meta.url);
mkdirSync(folder, { recursive: true });
const server = await createServer({ server: { middlewareMode: true, hmr: false }, appType: "custom", logLevel: "error" });
try {
  const { SiteArt } = await server.ssrLoadModule("/src/components/art/SiteArt.tsx");
  const wanted = readFileSync(new URL("../../backend/blog/site_content.py", import.meta.url), "utf8").match(/^ART = \{([\s\S]*?)^\}/m)[1];
  for (const [, name] of wanted.matchAll(/'([a-z]+)': '/g)) {
    const drawing = renderToStaticMarkup(createElement(SiteArt, { name }));
    if (!drawing.includes("</")) throw new Error(`Няма рисунка „${name}“.`);
    writeFileSync(new URL(`${name}.svg`, folder), `${drawing.replace(/ (class|aria-hidden|focusable)="[^"]*"/g, "").replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"')}\n`);
  }
} finally {
  await server.close();
}
