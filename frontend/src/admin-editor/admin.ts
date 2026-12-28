/**
 * The editor in the admin: every <textarea data-text-editor> gets it, and other scripts make it with
 * `window.textEditor.create(area, {…})`.
 *
 * It is built with `npm run build:editor` into backend/static/admin/ (js/text_editor.js, css/text_editor.css).
 */
import "./editor.css";
import { createEditor, type EditorOptions, type TextPicture } from "./editor";
import { setLinks } from "./parts";

interface LibraryItem { key: string; url: string; display?: string; title?: string; text?: string }
declare global {
  interface Window {
    textEditor: { create: (area: HTMLTextAreaElement, options?: EditorOptions) => ReturnType<typeof createEditor> };
    pickFromLibrary?: (options: { kind: string; many: boolean; source: HTMLElement; csrf: string }) => Promise<LibraryItem[]>;
  }
}

/** Addresses and rights from templates/admin/_text_editor.html. */
const config = JSON.parse(document.getElementById("text-editor-config")?.textContent ?? "{}") as { upload?: string; library?: string; libraryScript?: string; libraryStyle?: string; assist?: string; links?: string };
const csrf = () => document.querySelector<HTMLInputElement>("[name=csrfmiddlewaretoken]")?.value ?? "";
const pictureOf = (item: LibraryItem): TextPicture => ({ src: item.display || item.url, alt: item.text || item.title || "" });

const upload = (file: File, onProgress: (share: number) => void) => new Promise<TextPicture>((resolve, reject) => {
  const body = new FormData();
  body.append("file", file, /\.\w+$/.test(file.name) ? file.name : `snimka.${file.type.split("/")[1]}`);
  const request = new XMLHttpRequest();
  request.open("POST", config.upload!); // offered only when there is such an address
  request.setRequestHeader("X-CSRFToken", csrf());
  request.responseType = "json";
  request.upload.addEventListener("progress", ({ loaded, total }) => onProgress(loaded / total));
  request.onload = () => {
    if (request.status < 300 && request.response?.item) resolve(pictureOf(request.response.item));
    else reject(new Error(request.response?.error ?? (request.status === 403 ? "Нямаш право да качваш снимки или си излязъл от профила си." : "Снимката не се качи. Опитай пак.")));
  };
  request.onerror = () => reject(new Error("Връзката прекъсна. Опитай пак."));
  request.send(body);
});

/** The library comes only when somebody wants a picture. */
function loadLibrary(): Promise<void> {
  if (window.pickFromLibrary) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = config.libraryStyle!;
    const script = document.createElement("script");
    script.src = config.libraryScript!;
    script.dataset.libraryItems = config.library;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Библиотеката не се отвори. Презареди страницата."));
    document.head.append(style, script);
  });
}
async function pickPicture() {
  await loadLibrary();
  const source = document.createElement("div");
  if (config.upload) source.dataset.uploadUrl = config.upload;
  const [item] = await window.pickFromLibrary!({ kind: "image", many: false, source, csrf: csrf() });
  return item ? pictureOf(item) : null;
}

async function assist(action: string, text: string) {
  let answer: Response;
  try {
    answer = await fetch(config.assist!, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ action, text }) });
  } catch {
    throw new Error("Няма връзка със сайта. Провери интернета и опитай пак.");
  }
  const found = await answer.json().catch(() => null) as { text?: string; error?: string } | null;
  if (!answer.ok || !found?.text) throw new Error(found?.error ?? "ИИ не отговори. Опитай пак след малко.");
  return found.text;
}

const { links } = config;
if (links) setLinks(async () => ((await (await fetch(links)).json()) as { links: [string, string][] }).links);

const create = (area: HTMLTextAreaElement, options: EditorOptions = {}) => createEditor(area, {
  upload: config.upload ? upload : undefined, pickPicture: config.library ? pickPicture : undefined, assist: config.assist ? assist : undefined, ...options,
});
window.textEditor = { create };

function start(root: ParentNode = document) {
  root.querySelectorAll<HTMLTextAreaElement>("textarea[data-text-editor]").forEach((area) => {
    if (area.textEditor || area.name.includes("__prefix__")) return;
    const label = (area.labels?.[0] ?? area.closest(".field-row, .form-row")?.querySelector("label"))?.textContent.replace(/\*/g, "").trim();
    create(area, { label: label || "Текст", rows: area.rows, readOnly: area.disabled || area.readOnly, simple: area.dataset.textEditor === "simple" });
  });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => start()); else start();
document.addEventListener("formset:added", (event) => start(event.target as HTMLElement));
