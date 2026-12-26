/**
 * Gives the admin a picture for badges, levels and rewards:  node scripts/game-icon.mjs rocket "Ракета"
 * It writes the drawing in backend/blog/game_icons.json. Add the same name in src/lib/game-icons.ts, so the site draws it, too.
 */
import { readFileSync, writeFileSync } from "node:fs";

const FILE = new URL("../../backend/blog/game_icons.json", import.meta.url);
const wanted = process.argv.slice(2);
let icons = {};
try { icons = JSON.parse(readFileSync(FILE, "utf8")); } catch { /* the first run */ }

for (let index = 0; index < wanted.length; index += 2) {
  const [name, label] = [wanted[index], wanted[index + 1]];
  const source = readFileSync(new URL(`../node_modules/lucide-react/dist/esm/icons/${name}.js`, import.meta.url), "utf8");
  const parts = new Function(`return ${/createLucideIcon\("\w+", ([\s\S]*?)\);\n/.exec(source)[1]}`)();
  const svg = parts.map(([tag, { key, ...attributes }]) => `<${tag} ${Object.entries(attributes).map(([attribute, value]) => `${attribute}="${value}"`).join(" ")}/>`).join("");
  icons[name] = { label, svg };
}
writeFileSync(FILE, `${JSON.stringify(icons, null, 1)}\n`);
console.log(`${Object.keys(icons).length} pictures`);
