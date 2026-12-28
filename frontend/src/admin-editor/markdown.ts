/**
 * Between the text as it is kept (Markdown) and the text as it is written (the editor).
 *
 * A text is changed only where somebody has changed it: every part of it remembers how it was written,
 * and only the parts that are different are written anew. HTML and everything else that the editor cannot
 * show is kept as it is, in a box of its own.
 */
import MarkdownIt, { type Token } from "markdown-it";
import { defaultMarkdownSerializer, MarkdownParser, MarkdownSerializer, type MarkdownSerializerState } from "prosemirror-markdown";
import type { Node, Schema } from "@tiptap/pm/model";

import { BUTTON_LINK, calloutKind, VIDEO_LINK, videoFrom } from "@/lib/video-links";

const reader = new MarkdownIt("commonmark", { html: true, linkify: true }).enable(["table", "strikethrough", "linkify"]);
reader.linkify.set({ fuzzyLink: false, fuzzyIP: false });

// ---------- Reading ----------

const { Token: PlainToken } = new reader.core.State("", reader, {});
const token = (type: string, nesting: -1 | 0 | 1, meta: unknown = null) => Object.assign(new PlainToken(type, "", nesting), { meta }) as Token;

const HTML_MARKS: Record<string, string> = { b: "strong", strong: "strong", i: "em", em: "em", s: "s", del: "s" };

/** <strong> and <br> are the same as ** and a new line; other tags inside a line stay as they are. */
function inside(children: Token[]): Token[] {
  const found = [...children];
  const open: { name: string; index: number }[] = [];
  found.forEach((part, index) => {
    if (part.type !== "html_inline") return;
    if (/^<br\s*\/?>$/i.test(part.content)) { found[index] = token("hardbreak", 0); return; }
    const [, close, name] = /^<(\/?)([a-z]+)>$/i.exec(part.content.toLowerCase()) ?? [];
    if (!name || !(name in HTML_MARKS)) return;
    if (!close) { open.push({ name, index }); return; }
    if (open[open.length - 1]?.name !== name) return;
    const from = open.pop()!;
    found[from.index] = token(`${HTML_MARKS[name]}_open`, 1);
    found[index] = token(`${HTML_MARKS[name]}_close`, -1);
  });
  return found.filter((part, index) => !(part.type === "softbreak" && found[index - 1]?.type === "hardbreak"));
}

/** A paragraph that is only a picture, a video or a button is a thing of its own. */
function alone(children: Token[]): Token | null {
  const parts = children.filter((part) => !(part.type === "text" && !part.content.trim()));
  if (parts.length === 1 && parts[0].type === "image") return token("picture", 0, { src: parts[0].attrGet("src"), alt: parts[0].content, title: parts[0].attrGet("title") });
  const [first] = parts;
  if (first?.type !== "link_open" || parts.findIndex(({ type }) => type === "link_close") !== parts.length - 1) return null;
  const words = parts.slice(1, -1);
  if (!words.every(({ type }) => type === "text")) return null;
  const text = words.map(({ content }) => content).join("");
  const link = String(first.attrGet("href"));
  if (first.attrGet("title") === VIDEO_LINK && videoFrom(link)) return token("video", 0, { url: link, text });
  return first.attrGet("title") === BUTTON_LINK ? token("button", 0, { link, label: text }) : null;
}

function prepared(tokens: Token[]): Token[] {
  const found: Token[] = [];
  const boxes: boolean[] = [];
  for (let index = 0; index < tokens.length; index += 1) {
    const now = tokens[index];
    if (now.type === "paragraph_open") {
      const single = alone(tokens[index + 1].children ?? []);
      if (single) { found.push(single); index += 2; continue; }
    }
    if (now.type === "blockquote_open") {
      const first = (tokens[index + 2]?.type === "inline" ? tokens[index + 2].children : null) ?? [];
      const kind = tokens[index + 1]?.type === "paragraph_open" && first[0]?.type === "text" ? calloutKind(first[0].content) : null;
      boxes.push(Boolean(kind));
      if (kind) {
        found.push(token("callout_open", 1, kind));
        const rest = first[0].content.replace(/^\s*\[!\w+\]\s*/, "");
        const children = first.slice(rest ? 0 : first[1]?.type === "softbreak" ? 2 : 1);
        if (rest) children[0] = Object.assign(token("text", 0), { content: rest });
        const last = tokens[index + 4]?.type === "blockquote_close";
        if (children.length || last) found.push(tokens[index + 1], Object.assign(token("inline", 0), { children: inside(children) }), tokens[index + 3]);
        index += 3;
        continue;
      }
    }
    if (now.type === "blockquote_close" && boxes.pop()) { found.push(token("callout_close", -1)); continue; }
    found.push(now.type === "inline" ? Object.assign(token("inline", 0), { children: inside(now.children ?? []) }) : now);
  }
  return found;
}

const isTight = (tokens: Token[], index: number) => {
  while (tokens[(index += 1)].type !== "list_item_open");
  return tokens[index + 1]?.type !== "paragraph_open" || tokens[index + 1].hidden;
};
const align = (part: Token) => ({ align: /text-align:\s*(\w+)/.exec(String(part.attrGet("style") ?? ""))?.[1] ?? null });

const parserOf = (schema: Schema) => new MarkdownParser(schema, { parse: (tokens: unknown) => tokens } as unknown as InstanceType<typeof MarkdownIt>, {
  paragraph: { block: "paragraph" },
  heading: { block: "heading", getAttrs: (part) => ({ level: Number(part.tag.slice(1)) }) },
  blockquote: { block: "blockquote" },
  callout: { block: "callout", getAttrs: (part) => ({ kind: part.meta }) },
  bullet_list: { block: "bulletList", getAttrs: (_, tokens, index) => ({ tight: isTight(tokens, index) }) },
  ordered_list: { block: "orderedList", getAttrs: (part, tokens, index) => ({ start: Number(part.attrGet("start") ?? 1), tight: isTight(tokens, index) }) },
  list_item: { block: "listItem" },
  code_block: { block: "codeBlock", noCloseToken: true },
  fence: { block: "codeBlock", getAttrs: (part) => ({ language: part.info.trim() || null }), noCloseToken: true },
  hr: { node: "horizontalRule" },
  html_block: { node: "raw", getAttrs: (part) => ({ source: part.content.trimEnd() }) },
  picture: { node: "picture", getAttrs: (part) => part.meta },
  video: { node: "video", getAttrs: (part) => part.meta },
  button: { node: "button", getAttrs: (part) => part.meta },
  image: { node: "rawInline", getAttrs: (part) => ({ source: `![${part.content}](${part.attrGet("src")}${part.attrGet("title") ? ` "${part.attrGet("title")}"` : ""})` }) },
  html_inline: { node: "rawInline", getAttrs: (part) => ({ source: part.content }) },
  hardbreak: { node: "hardBreak" },
  table: { block: "table" }, thead: { ignore: true }, tbody: { ignore: true }, tr: { block: "tableRow" },
  th: { block: "tableHeader", getAttrs: align }, td: { block: "tableCell", getAttrs: align },
  strong: { mark: "bold" }, em: { mark: "italic" }, s: { mark: "strike" }, code_inline: { mark: "code", noCloseToken: true },
  link: { mark: "link", getAttrs: (part) => ({ href: part.attrGet("href"), title: part.attrGet("title") }) },
});

const wordsOf = (tokens: Token[]): string => tokens.map((part) => (
  part.children ? wordsOf(part.children) : ["text", "code_inline", "fence", "code_block"].includes(part.type) ? part.content : ""
)).join("").replace(/\s+/g, "");
const wordsIn = (node: Node) => {
  const own = ({ isText, text, attrs, type }: Node) => (isText ? text : type.name === "video" ? attrs.text : type.name === "button" ? attrs.label : "");
  let words = own(node);
  node.descendants((inner) => { words += own(inner); });
  return words.replace(/\s+/g, "");
};

const EMPTY_TAGS = /^(area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr)$/i;
/** How many tags stay open after a piece of HTML. */
const openAfter = (html: string) => [...html.matchAll(/<!--[\s\S]*?(?:-->|$)|<(\/?)([a-z][\w-]*)\b[^>]*?(\/?)>/gi)]
  .reduce((count, [, close, name, single]) => (!name || single || EMPTY_TAGS.test(name) ? count : count + (close ? -1 : 1)), 0);

// ---------- Writing ----------

const { marks } = defaultMarkdownSerializer;
const LISTS = ["bulletList", "orderedList"];
const inTitle = (text: string) => text.replace(/[\\"]/g, "\\$&");
const inLink = (address: string) => (/[\s()<>]/.test(address) ? `<${address.replace(/[<>\n]/g, encodeURIComponent)}>` : address);
const inBrackets = (text: string) => text.replace(/[\\[\]]/g, "\\$&").replace(/\s+/g, " ");

function writer(otherList: boolean) {
  const cell = (node: Node) => {
    const inline = writer(false).serialize(node.type.schema.node("doc", null, node.type.schema.node("paragraph", null, node.content)));
    return inline.replace(/ {2}\n/g, "<br>").replace(/\n/g, " ").replace(/\|/g, "\\|").trim();
  };
  const list = (state: MarkdownSerializerState, node: Node, parent: Node, index: number) => {
    // Two lists one after the other are one list, unless they have different signs.
    const other = parent.type.name === "doc" ? otherList : index > 0 && parent.child(index - 1).type === node.type;
    if (node.type.name === "bulletList") { state.renderList(node, "  ", () => (other ? "* " : "- ")); return; }
    const start = node.attrs.start ?? 1;
    const width = String(start + node.childCount - 1).length;
    state.renderList(node, " ".repeat(width + 2), (item) => `${String(start + item).padStart(width)}${other ? ")" : "."} `);
  };
  return new MarkdownSerializer({
    ...Object.fromEntries(Object.entries({ blockquote: "blockquote", listItem: "list_item", paragraph: "paragraph", text: "text" }).map(([name, own]) => [name, defaultMarkdownSerializer.nodes[own]])),
    heading(state, node) {
      state.write(`${"#".repeat(node.attrs.level)} `);
      state.renderInline(node, false);
      state.closeBlock(node);
    },
    bulletList: list,
    orderedList: list,
    codeBlock(state, node) {
      const fence = "`".repeat(Math.max(3, ...[...node.textContent.matchAll(/`{3,}/g)].map(([signs]) => signs.length + 1)));
      state.write(`${fence}${node.attrs.language ?? ""}\n`);
      state.text(node.textContent, false);
      state.ensureNewLine();
      state.write(fence);
      state.closeBlock(node);
    },
    horizontalRule(state, node) { state.write("---"); state.closeBlock(node); },
    hardBreak(state, node, parent, index) {
      for (let next = index + 1; next < parent.childCount; next += 1) if (parent.child(next).type !== node.type) { state.write("  \n"); return; }
    },
    callout(state, node) {
      state.wrapBlock("> ", null, node, () => {
        state.write(`[!${node.attrs.kind.toUpperCase()}]`);
        state.ensureNewLine();
        if (node.firstChild?.type.name !== "paragraph") state.closeBlock(node);
        state.renderContent(node);
      });
    },
    picture(state, node) {
      const { src, alt, title } = node.attrs;
      state.write(`![${inBrackets(alt ?? "")}](${inLink(src)}${title ? ` "${inTitle(title)}"` : ""})`);
      state.closeBlock(node);
    },
    video(state, node) { state.write(`[${inBrackets(node.attrs.text || "Видео")}](${inLink(node.attrs.url)} "${VIDEO_LINK}")`); state.closeBlock(node); },
    button(state, node) { state.write(`[${inBrackets(node.attrs.label)}](${inLink(node.attrs.link)} "${BUTTON_LINK}")`); state.closeBlock(node); },
    raw(state, node) { state.text(node.attrs.source, false); state.closeBlock(node); },
    rawInline(state, node) { state.write(node.attrs.source); },
    table(state, node) {
      const rows = Array.from({ length: node.childCount }, (_, row) => node.child(row));
      const width = Math.max(...rows.map(({ childCount }) => childCount));
      rows.forEach((row, place) => {
        if (place) state.ensureNewLine();
        state.write(`| ${Array.from({ length: width }, (_, column) => (column < row.childCount ? cell(row.child(column)) : "")).join(" | ")} |`);
        if (place) return;
        state.ensureNewLine();
        state.write(`| ${Array.from({ length: width }, (_, column) => ({ center: ":---:", right: "---:", left: ":---" }[row.maybeChild(column)?.attrs.align as string] ?? "---")).join(" | ")} |`);
      });
      state.closeBlock(node);
    },
  }, { bold: marks.strong, italic: marks.em, strike: { open: "~~", close: "~~", mixable: true, expelEnclosingWhitespace: true }, link: marks.link, code: marks.code }, {
    // „<b>“ and „&amp;“ typed by hand are words, not HTML.
    escapeExtraCharacters: /<(?=[a-z/!?])|&(?=#?\w+;)/gi, hardBreakNodeName: "hardBreak", strict: false,
  });
}
const WRITERS = [writer(false), writer(true)];

// ---------- One text ----------

export class MarkdownText {
  private readonly parser: MarkdownParser;
  /** How each part was written when it was read. */
  private sources = new Map<string, string>();
  private written = new WeakMap<Node, [string, string]>();

  constructor(private readonly schema: Schema) { this.parser = parserOf(schema); }

  private static key = (node: Node) => JSON.stringify(node.toJSON());

  private raw = (source: string) => this.schema.nodes.raw.create({ source });

  /** The parts of a text with their lines, in order, and nothing left out. */
  private parts(text: string): { source: string; tokens: Token[] | null }[] {
    const lines = text.split("\n");
    const tokens = reader.parse(text, {});
    const found: { from: number; to: number; tokens: Token[] | null }[] = [];
    for (let index = 0; index < tokens.length; index += 1) {
      const first = index;
      if (tokens[index].nesting === 1) while (!(tokens[index].nesting === -1 && tokens[index].level === 0)) index += 1;
      const [from, to] = tokens[first].map!; // every block knows its lines
      found.push({ from, to, tokens: tokens.slice(first, index + 1) });
    }
    // <div>, an empty line, a frame, an empty line, </div>: that is one thing.
    for (let index = 0; index < found.length; index += 1) {
      const begins = found[index].tokens?.[0];
      if (begins?.type !== "html_block") continue;
      let open = openAfter(begins.content);
      let last = index;
      while (open > 0 && last + 1 < found.length) {
        last += 1;
        const next = found[last].tokens?.[0];
        if (next?.type === "html_block") open += openAfter(next.content);
      }
      if (open <= 0 && last > index) found.splice(index, last - index + 1, { from: found[index].from, to: found[last].to, tokens: null });
    }
    // Lines without anything to show ([1]: https://…) are kept too.
    const whole: { source: string; tokens: Token[] | null }[] = [];
    let line = 0;
    const between = (end: number) => {
      const left = lines.slice(line, end).join("\n").replace(/^(\s*\n)+/, "").trimEnd();
      if (left.trim()) whole.push({ source: left, tokens: null });
    };
    found.forEach((part) => {
      between(part.from);
      whole.push({ source: lines.slice(part.from, part.to).join("\n").trimEnd(), tokens: part.tokens });
      line = part.to;
    });
    between(lines.length);
    return whole;
  }

  /** The nodes of a text. `remember` is for a text that is opened, not for one that is pasted. */
  nodes(text: string, remember = false): Node[] {
    return this.parts(text.replace(/\r\n?/g, "\n")).flatMap(({ source, tokens }) => {
      let nodes: Node[] = [];
      if (tokens) {
        const ready = prepared(tokens);
        try {
          const doc = this.parser.parse(ready as unknown as string);
          doc.check();
          nodes = doc.content.content.slice();
          // The editor may not know something that is inside: then nothing of it is lost.
          if (nodes.map(wordsIn).join("") !== wordsOf(ready) + ready.filter(({ type }) => type === "video" || type === "button").map(({ meta }) => String(meta?.text ?? meta?.label).replace(/\s+/g, "")).join("")) nodes = [];
        } catch {
          nodes = [];
        }
      }
      if (nodes.length !== 1) nodes = [this.raw(source)];
      if (remember) this.sources.set(MarkdownText.key(nodes[0]), source);
      return nodes;
    });
  }

  read(text: string): Node {
    this.sources.clear();
    this.written = new WeakMap();
    const nodes = this.nodes(text, true);
    return this.schema.node("doc", null, nodes.length ? nodes : [this.schema.node("paragraph")]);
  }

  /** One part, written with the signs of a first and of a second list. */
  private write(node: Node, anew = false): [string, string] {
    const known = this.written.get(node);
    if (known && !anew) return known;
    const source = anew ? undefined : this.sources.get(MarkdownText.key(node));
    const doc = this.schema.node("doc", null, [node]);
    const found = (source === undefined ? WRITERS.map((one) => one.serialize(doc).trimEnd()) : [source, source]) as [string, string];
    if (!anew) this.written.set(node, found);
    return found;
  }

  text(doc: Node, anew = false): string {
    const found: string[] = [];
    let before = "";
    doc.forEach((node) => {
      const isList = LISTS.includes(node.type.name);
      const [first, second] = this.write(node, anew);
      const mark = (text: string) => /^\s*(?:([-*+])|\d+([.)]))\s/.exec(text)?.slice(1).find(Boolean) ?? "";
      const text = isList && before === node.type.name && mark(found[found.length - 1]) === mark(first) ? second : first;
      if (!text.trim()) return; // an empty line has no meaning in a text
      found.push(text);
      before = isList ? node.type.name : "";
    });
    return found.join("\n\n");
  }
}
