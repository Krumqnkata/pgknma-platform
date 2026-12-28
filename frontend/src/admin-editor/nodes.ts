/** What a text can have besides words: pictures, videos, buttons, coloured boxes, tables and kept HTML. */
import { Extension, Node, wrappingInputRule, type NodeViewRenderer } from "@tiptap/core";
import type { Node as ProseNode } from "@tiptap/pm/model";
import { BulletList, OrderedList } from "@tiptap/extension-list";
import { Table, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import { Placeholder } from "@tiptap/extensions";
import StarterKit from "@tiptap/starter-kit";

import { CALLOUTS, videoFrom } from "@/lib/video-links";
import { ask, button, icon, make } from "./parts";

/** „Адрес“ of a link: a page of the site, a mail or https. */
export const goodLink = (address: string) => /^(\/(?!\/)|#|https?:\/\/|mailto:|tel:)[^\s]*$/i.test(address);
export const wholeLink = (address: string) => {
  const text = address.trim();
  if (!text || goodLink(text)) return text;
  if (/^[^\s@/]+@[^\s@/]+\.[^\s@/]+$/.test(text)) return `mailto:${text}`;
  return /^[\w-]+(\.[\w-]+)+(\/|$|\?)/.test(text) ? `https://${text}` : text;
};
export const LINK_PROBLEM = "Напиши страница от сайта (/news) или цял адрес, който започва с https://.";

/** A box in the text with its own fields; it is moved and removed as one thing. */
const card = (draw: (node: ProseNode, tools: { change: (attrs: Record<string, unknown>) => void; remove: () => void; editable: boolean; dom: HTMLElement }) => void): NodeViewRenderer => ({ node, getPos, editor }) => {
  const dom = make("div", `te-thing is-${node.type.name}`);
  dom.contentEditable = "false";
  let shown = node;
  const place = () => getPos() as number;
  const tools = {
    dom,
    editable: editor.isEditable,
    change: (attrs: Record<string, unknown>) => editor.view.dispatch(editor.state.tr.setNodeMarkup(place(), undefined, { ...shown.attrs, ...attrs })),
    remove: () => { editor.view.dispatch(editor.state.tr.delete(place(), place() + shown.nodeSize)); editor.view.focus(); },
  };
  draw(node, tools);
  return {
    dom,
    update(next) {
      if (next.type !== shown.type) return false;
      const isTyped = dom.contains(document.activeElement) && document.activeElement?.matches("input, textarea");
      shown = next;
      if (!isTyped) { dom.replaceChildren(); draw(next, tools); }
      return true;
    },
    stopEvent: (event) => (event.target as HTMLElement).closest?.("input, textarea, button, label, a") !== null && !/^drag|^drop/.test(event.type),
    ignoreMutation: () => true,
    selectNode: () => dom.classList.add("is-chosen"),
    deselectNode: () => dom.classList.remove("is-chosen"),
  };
};

const field = (value: string, label: string, onChange: (value: string) => void) => {
  const input = make("input", "te-field");
  input.value = value;
  input.placeholder = label;
  input.maxLength = 200;
  input.setAttribute("aria-label", label);
  input.addEventListener("input", () => onChange(input.value));
  input.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); }); // it would send the form around
  return input;
};
const removeButton = (what: string, remove: () => void) => button("te-remove", "trash", "", remove, `Махни (${what})`);

const Picture = Node.create({
  name: "picture", group: "block", atom: true, draggable: true, selectable: true,
  addAttributes: () => ({ src: { default: "" }, alt: { default: "" }, title: { default: null } }),
  // A picture copied from Word is a file on another computer: it cannot be shown.
  parseHTML: () => [{ tag: "img[src]", getAttrs: (image) => (/^(https?:\/\/|\/(?!\/))/.test(image.getAttribute("src") ?? "") ? { src: image.getAttribute("src"), alt: image.getAttribute("alt") ?? "", title: null } : false) }],
  renderHTML: ({ HTMLAttributes }) => ["img", HTMLAttributes],
  addNodeView: () => card(({ attrs }, { dom, change, remove, editable }) => {
    const image = make("img");
    image.src = attrs.src;
    image.alt = attrs.alt ?? "";
    image.addEventListener("error", () => image.replaceWith(make("p", "te-broken", "Снимката не се отваря.")));
    dom.append(image);
    if (!editable) return;
    const words = field(attrs.alt ?? "", "Какво се вижда на снимката", (alt) => change({ alt, title: under.checked ? alt : null }));
    const under = make("input");
    under.type = "checkbox";
    under.checked = Boolean(attrs.title);
    under.addEventListener("change", () => change({ title: under.checked ? words.value : null }));
    dom.append(make("div", "te-row", words, make("label", "te-check", under, "и под снимката"), removeButton("снимката", remove)));
  }),
});

const Video = Node.create({
  name: "video", group: "block", atom: true, draggable: true, selectable: true,
  addAttributes: () => ({ url: { default: "" }, text: { default: "" } }),
  parseHTML: () => [
    { tag: "div[data-video]", getAttrs: (box) => ({ url: box.dataset.video, text: box.dataset.text ?? "" }) },
    { tag: "iframe[src]", getAttrs: (frame) => { const video = videoFrom(frame.getAttribute("src") ?? ""); return video?.service === "youtube" ? { url: frame.getAttribute("src"), text: "" } : false; } },
  ],
  renderHTML: ({ node }) => ["div", { "data-video": node.attrs.url, "data-text": node.attrs.text }],
  addNodeView: () => card(({ attrs }, { dom, change, remove, editable }) => {
    const video = videoFrom(attrs.url);
    const cover = make("div", "te-cover", icon("play"));
    if (video?.cover) {
      const image = make("img");
      image.src = video.cover;
      image.alt = "";
      image.addEventListener("error", () => image.remove());
      cover.prepend(image);
    }
    const link = make("a", "", `Видео от ${video?.name ?? "друг сайт"}`, icon("open"));
    link.href = attrs.url;
    link.target = "_blank";
    link.rel = "noopener";
    dom.append(cover, make("div", "te-about", link, editable && make("div", "te-row", field(attrs.text === "Видео" ? "" : attrs.text, "Надпис под видеото, по избор", (text) => change({ text })), removeButton("видеото", remove))));
  }),
});

export const askButton = (value: { label: string; link: string } = { label: "", link: "" }) => ask("Бутон", [
  { name: "label", label: "Надпис", value: value.label, max: 60, required: true },
  { name: "link", label: "Води към", value: value.link, required: true, help: "Страница от сайта (/news) или цял адрес (https://…).", links: true, fix: wholeLink, check: (text) => (goodLink(text) ? "" : LINK_PROBLEM) },
]);

const Button = Node.create({
  name: "button", group: "block", atom: true, draggable: true, selectable: true,
  addAttributes: () => ({ label: { default: "" }, link: { default: "/" } }),
  parseHTML: () => [{ tag: "div[data-button]", getAttrs: (box) => ({ label: box.textContent, link: box.dataset.button }) }],
  renderHTML: ({ node }) => ["div", { "data-button": node.attrs.link }, node.attrs.label],
  addNodeView: () => card(({ attrs }, { dom, change, remove, editable }) => {
    dom.append(make("span", "te-button", attrs.label), make("small", "te-where", attrs.link));
    if (!editable) return;
    dom.append(make("div", "te-row", button("te-small", "pencil", "Промени", async () => {
      const next = await askButton(attrs as { label: string; link: string });
      if (next) change(next);
    }), removeButton("бутона", remove)));
  }),
});

/** What a piece of HTML is, for a person who does not read HTML. */
function named(source: string): [string, string] {
  const frame = /<iframe\b[^>]*\bsrc=["']([^"']+)/i.exec(source)?.[1];
  if (frame) {
    const host = /^(?:https?:)?\/\/(?:www\.)?([^/]+)/.exec(frame)?.[1] ?? "друг сайт";
    const site = { "youtube.com": "YouTube", "youtube-nocookie.com": "YouTube", "instagram.com": "Instagram", "facebook.com": "Facebook", "tiktok.com": "TikTok", "open.spotify.com": "Spotify" }[host];
    return [site ? `Вградено от ${site}` : `Вградено от ${host}`, videoFrom(frame.startsWith("//") ? `https:${frame}` : frame)?.cover ?? ""];
  }
  if (/^!\[/.test(source)) return ["Снимка", ""];
  return [/<(video|audio)\b/i.test(source) ? "Видео или звук" : /</.test(source) ? "Собствен код" : "Особена част от текста", ""];
}

export const askCode = (source = "") => ask("Собствен код (HTML)", [{ name: "source", label: "Код", value: source, long: true, required: true, help: "Например рамка за вграждане от друг сайт. Програми (script) не се изпълняват." }]);

const Raw = Node.create({
  name: "raw", group: "block", atom: true, draggable: true, selectable: true,
  addAttributes: () => ({ source: { default: "" } }),
  parseHTML: () => [{ tag: "pre[data-raw]", priority: 100, getAttrs: (box) => ({ source: box.textContent }) }],
  renderHTML: ({ node }) => ["pre", { "data-raw": "" }, node.attrs.source],
  addNodeView: () => card(({ attrs }, { dom, change, remove, editable }) => {
    const [name, cover] = named(attrs.source);
    const picture = make("div", "te-cover", icon(cover ? "play" : "code"));
    if (cover) {
      const image = make("img");
      image.src = cover;
      image.alt = "";
      image.addEventListener("error", () => image.remove());
      picture.prepend(image);
    }
    const about = make("div", "te-about", make("strong", "", name), make("code", "", attrs.source.replace(/\s+/g, " ").slice(0, 90)));
    if (editable) {
      about.append(make("div", "te-row", button("te-small", "code", "Промени кода", async () => {
        const next = await askCode(attrs.source);
        if (next) change({ source: next.source.replace(/\n\s*\n/g, "\n") });
      }), removeButton("това", remove)));
    }
    dom.append(picture, about);
  }),
});

const RawInline = Node.create({
  name: "rawInline", group: "inline", inline: true, atom: true, selectable: true,
  addAttributes: () => ({ source: { default: "" } }),
  parseHTML: () => [{ tag: "span[data-raw]", getAttrs: (box) => ({ source: box.textContent }) }],
  renderHTML: ({ node }) => ["span", { "data-raw": "", class: "te-raw", title: "Собствен код. Сменя се от „Код“." }, node.attrs.source],
});

const Callout = Node.create({
  name: "callout", group: "block", content: "block+", defining: true,
  addAttributes: () => ({ kind: { default: "tip" } }),
  parseHTML: () => [{ tag: "aside[data-callout]", getAttrs: (box) => ({ kind: box.dataset.callout }) }],
  renderHTML: ({ node }) => ["aside", { "data-callout": node.attrs.kind, "data-name": CALLOUTS[node.attrs.kind as keyof typeof CALLOUTS], class: `te-callout is-${node.attrs.kind}` }, 0],
});

/** What a part of the editor gives when another one is built on it. */
interface Extends { parent?: () => object }

const cell = {
  content: "inline*",
  addAttributes(this: Extends) {
    return { ...this.parent?.(), align: { default: null, parseHTML: () => null, renderHTML: ({ align }: { align: string | null }) => (align ? { style: `text-align:${align}` } : {}) } };
  },
};

/** In a cell a new line stays in the cell. */
const CellKeys = Extension.create({
  name: "cellKeys", priority: 1000,
  addKeyboardShortcuts: () => ({ Enter: ({ editor }) => (/^table(Cell|Header)$/.test(editor.state.selection.$from.parent.type.name) ? editor.commands.setHardBreak() : false) }),
});

const list = { addAttributes(this: Extends) { return { ...this.parent?.(), tight: { default: true, rendered: false } }; } };

/** Only „1. “ begins a list while typing: „8. клас“ and „24. май“ are ordinary beginnings of a sentence here. */
const NumberedList = OrderedList.extend({ ...list, addInputRules() { return [wrappingInputRule({ find: /^1\.\s$/, type: this.type })]; } });

export const extensions = (placeholder: string) => {
  const kit = StarterKit.configure({
    underline: false, bulletList: false, orderedList: false,
    heading: { levels: [1, 2, 3, 4, 5, 6] },
    link: {
      openOnClick: false, defaultProtocol: "https", shouldAutoLink: (address) => /^(https?:\/\/|www\.)/i.test(address), HTMLAttributes: { rel: null, target: null },
      isAllowedUri: (address) => goodLink(wholeLink(address ?? "")),
    },
  });
  return [
    kit, BulletList.extend(list), NumberedList, Table.configure({ resizable: false }), TableRow, TableCell.extend(cell), TableHeader.extend(cell),
    CellKeys, Picture, Video, Button, Raw, RawInline, Callout, Placeholder.configure({ placeholder }),
  ];
};
