/**
 * The text editor of the admin and of the pencil: what is bold looks bold.
 *
 * It stands over an ordinary <textarea>, which always holds the text as Markdown, so forms are sent and
 * read as if the editor were not there. „Код“ shows the textarea itself.
 */
import { Editor } from "@tiptap/core";
import { Fragment, Slice, type Node } from "@tiptap/pm/model";
import { TextSelection } from "@tiptap/pm/state";

import { BUTTON_LINK, CALLOUTS, VIDEO_LINK, videoFrom, type CalloutKind } from "@/lib/video-links";
import { compare } from "./diff";
import type { IconName } from "./icons";
import { MarkdownText } from "./markdown";
import { askButton, askCode, extensions, goodLink, LINK_PROBLEM, wholeLink } from "./nodes";
import { ask, button, icon, make } from "./parts";
import { cleanPaste, looksWritten } from "./paste";

export interface TextPicture { src: string; alt: string }
export type AssistAction = "fix" | "shorten" | "clear";

export interface EditorOptions {
  label?: string;
  placeholder?: string;
  /** Rows of empty room. */
  rows?: number;
  readOnly?: boolean;
  /** Only bold, italic, lists and links, for a short notice that is shown without anything else. */
  simple?: boolean;
  pickPicture?: () => Promise<TextPicture | null>;
  upload?: (file: File, onProgress: (share: number) => void) => Promise<TextPicture>;
  assist?: (action: AssistAction, text: string) => Promise<string>;
}

export interface TextEditor {
  element: HTMLElement;
  value(text?: string): string;
  focus(): void;
  scrollIntoView(options?: ScrollIntoViewOptions): void;
  destroy(): void;
}

const STYLES = [["paragraph", "Текст", "text"], ["2", "Заглавие", "heading"], ["3", "Подзаглавие", "heading"], ["blockquote", "Цитат", "quote"], ["bulletList", "Списък", "bullets"], ["orderedList", "Списък с номера", "numbers"]] as const;
const ASSIST: [AssistAction, string, string][] = [
  ["fix", "Поправи грешките", "Правопис и препинателни знаци, без да сменя думите"],
  ["shorten", "Скъси", "Същото с по-малко думи"],
  ["clear", "Направи го по-ясно", "По-прости думи и по-къси изречения"],
];
const MOST_FOR_AI = 6000;
const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
const keys = (text: string) => ` (${isMac ? "⌘" : "Ctrl"}+${text})`;

declare global {
  interface HTMLTextAreaElement { textEditor?: TextEditor }
}

export function createEditor(area: HTMLTextAreaElement, options: EditorOptions = {}): TextEditor {
  const { label = "Текст", placeholder = "Пиши тук…", rows = 8, readOnly = false, simple = false } = options;
  const root = make("div", "te");
  const bar = make("div", "te-bar");
  const near = make("div", "te-near"); // what can be done with the place where the cursor is
  const page = make("div", "te-page");
  const note = make("p", "te-note");
  note.setAttribute("role", "status");
  bar.setAttribute("role", "toolbar");
  bar.setAttribute("aria-label", "Форматиране");
  near.hidden = true;
  area.before(root);
  root.append(bar, near, page, area, note);
  area.classList.add("te-code");
  area.hidden = true;
  area.spellcheck = false;
  page.style.setProperty("--te-rows", String(rows));

  // ---------- The text ----------

  // Comes with the first text. What stands before it asks for it earlier.
  // eslint-disable-next-line prefer-const
  let markdown!: MarkdownText;
  let original = area.value;
  let first = "";
  let own = false; // the change of the textarea comes from here
  let isCode = false;
  const waiting = new Set<{ at: number }>(); // where pictures go that are still on the way

  const editor = new Editor({
    element: page,
    extensions: extensions(placeholder),
    editable: !readOnly,
    editorProps: {
      attributes: { class: "te-text", role: "textbox", "aria-multiline": "true", "aria-label": label, lang: "bg", spellcheck: "true" },
      transformPastedHTML: cleanPaste,
      handlePaste: (view, event) => {
        const pasted = event.clipboardData;
        if (!pasted) return false;
        const files = pictures(pasted);
        if (files.length && !pasted.getData("text/html").includes("<p")) { void upload(files); return true; }
        const text = pasted.getData("text/plain").trim();
        const { $from, empty } = view.state.selection;
        if (/^https:\/\/\S+$/.test(text) && videoFrom(text) && empty && $from.parent.type.name === "paragraph" && !$from.parent.childCount) {
          put(view.state.schema.nodes.video.create({ url: text }));
          return true;
        }
        if (!pasted.getData("text/html") && looksWritten(text) && $from.parent.type.name !== "codeBlock") {
          view.dispatch(view.state.tr.replaceSelection(new Slice(Fragment.from(markdown.nodes(text)), 0, 0)).scrollIntoView());
          return true;
        }
        return false;
      },
      handleDrop: (view, event, _, moved) => {
        const files = moved ? [] : pictures(event.dataTransfer);
        if (!files.length) return false;
        event.preventDefault();
        void upload(files, view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos);
        return true;
      },
    },
    onUpdate: () => {
      const now = written();
      const next = now === first ? original : now;
      if (next === area.value) return;
      own = true;
      area.value = next;
      area.dispatchEvent(new Event("input", { bubbles: true }));
      own = false;
    },
    onTransaction: ({ transaction }) => { waiting.forEach((place) => { place.at = transaction.mapping.map(place.at); }); paint(); },
    onFocus: () => root.classList.add("is-focused"),
    onBlur: () => root.classList.remove("is-focused"),
  });

  /** A notice is escaped by the server, so its signs need no second mark. */
  const written = () => { const text = markdown.text(editor.state.doc); return simple ? text.replace(/\\([<&])/g, "$1") : text; };

  function open(text: string) {
    original = text;
    const doc = markdown.read(text);
    const { state } = editor;
    editor.view.dispatch(state.tr.replaceWith(0, state.doc.content.size, doc.content).setMeta("addToHistory", false).setMeta("preventUpdate", true));
    first = written();
  }
  const reread = () => { if (!own && !isCode) open(area.value); }; // something else wrote in the field

  // ---------- Putting things in ----------

  const chain = () => { editor.view.focus(); return editor.chain(); }; // at once: the next key must come here

  /** A thing after the paragraph with the cursor, or in its place when it is empty. */
  function put(node: Node, at?: number) {
    const { state } = editor;
    const $place = state.doc.resolve(Math.min(at ?? state.selection.from, state.doc.content.size));
    const depth = $place.depth ? 1 : 0;
    const isEmpty = depth && $place.node(1).type.name === "paragraph" && !$place.node(1).childCount;
    const from = depth ? (isEmpty ? $place.before(1) : $place.after(1)) : $place.pos;
    let { tr } = state;
    tr = tr.replaceWith(from, isEmpty ? $place.after(1) : from, node);
    const after = from + node.nodeSize;
    if (after >= tr.doc.content.size) tr = tr.insert(after, state.schema.nodes.paragraph.create());
    tr = tr.setSelection(TextSelection.near(tr.doc.resolve(after)));
    editor.view.dispatch(tr.scrollIntoView());
    editor.view.focus();
  }

  const pictures = (data: DataTransfer | null) => (options.upload && !readOnly ? [...(data?.files ?? [])].filter(({ type }) => type.startsWith("image/")) : []);
  let noteTimer = 0;
  const say = (text: string, isWrong = false) => {
    clearTimeout(noteTimer);
    note.textContent = text;
    note.classList.toggle("is-wrong", isWrong);
    if (text && isWrong) noteTimer = window.setTimeout(() => say(""), 9000);
  };

  async function upload(files: File[], at = editor.state.selection.from) {
    const place = { at };
    waiting.add(place);
    try {
      for (const [index, file] of files.entries()) {
        const many = files.length > 1 ? ` ${index + 1} от ${files.length}` : "";
        say(`Качвам снимката${many}…`);
        const picture = await options.upload!(file, (share) => say(`Качвам снимката${many}… ${Math.round(share * 100)}%`));
        put(editor.schema.nodes.picture.create(picture), place.at);
        place.at = editor.state.selection.from;
      }
      say("");
    } catch (error) {
      say(error instanceof Error ? error.message : "Снимката не се качи. Опитай пак.", true);
    } finally {
      waiting.delete(place);
    }
  }

  async function addPicture() {
    const picture = await options.pickPicture?.();
    if (picture) put(editor.schema.nodes.picture.create(picture));
  }
  async function addVideo() {
    const found = await ask("Видео от линк", [
      { name: "url", label: "Адрес на видеото", required: true, help: "От YouTube, Instagram, Facebook или TikTok. Отвори видеото и копирай адреса му.", check: (text) => (videoFrom(text) ? "" : /^https?:\/\/([\w-]+\.)*tiktok\.com\//.test(text) ? "Отвори видеото в TikTok през браузъра и копирай дългия адрес, който има /video/ в него." : "Не познавам видео на този адрес. Подходящи са YouTube, Instagram, Facebook и TikTok.") },
      { name: "text", label: "Надпис под видеото, по избор", max: 120 },
    ], "Добави");
    if (found) put(editor.schema.nodes.video.create(found));
  }
  async function addButton() {
    const found = await askButton();
    if (found) put(editor.schema.nodes.button.create(found));
  }
  async function addCode() {
    const found = await askCode();
    if (found) put(editor.schema.nodes.raw.create({ source: found.source.replace(/\n\s*\n/g, "\n") }));
  }
  const addBox = (kind: CalloutKind) => { if (editor.isActive("callout")) chain().updateAttributes("callout", { kind }).run(); else chain().wrapIn("callout", { kind }).run(); };

  async function changeLink() {
    const { from, to, empty } = editor.state.selection;
    const now = editor.getAttributes("link").href as string | undefined;
    const needsWords = empty && !now;
    const found = await ask(now ? "Промени връзката" : "Връзка", [
      ...(needsWords ? [{ name: "text", label: "Думи, които се натискат", required: true, max: 200 }] : []),
      { name: "href", label: "Води към", value: now ?? "", required: true, links: true, help: "Започни да пишеш име на страница или постави цял адрес.", fix: wholeLink, check: (text: string) => (goodLink(text) ? "" : LINK_PROBLEM) },
    ]);
    if (!found) return;
    const mark = { type: "link", attrs: { href: found.href, title: null } };
    if (needsWords) chain().insertContentAt({ from, to }, { type: "text", text: found.text, marks: [mark] }).unsetMark("link").run();
    else chain().extendMarkRange("link").setMark("link", mark.attrs).run();
  }

  // ---------- The helper with AI ----------

  /** The chosen words, or the whole parts in which the choice begins and ends. */
  function chosen() {
    const { state } = editor;
    const { $from, $to, empty } = state.selection;
    if (!empty && $from.sameParent($to) && $from.parent.isTextblock) {
      const node = state.schema.nodes.paragraph.create(null, $from.parent.content.cut($from.parentOffset, $to.parentOffset));
      return { from: $from.pos, to: $to.pos, nodes: [node], isInline: true };
    }
    const from = $from.depth ? $from.before(1) : $from.pos;
    const to = $to.depth ? $to.after(1) : $to.pos;
    const nodes: Node[] = [];
    state.doc.nodesBetween(from, to, (node, _, parent) => { if (parent === state.doc) nodes.push(node); return false; });
    return { from, to, nodes, isInline: false };
  }
  const plain = (nodes: Node[]) => nodes.map((node) => node.textBetween(0, node.content.size, "\n", "\n")).join("\n").trim();

  async function assist(action: AssistAction, title: string) {
    const { from, to, nodes, isInline } = chosen();
    // Pictures, videos and HTML do not go out: a number stands in their place.
    const things = nodes.map((node) => node.isAtom || node.type.name === "table" || node.type.name === "codeBlock");
    const doc = editor.schema.node("doc", null, nodes.map((node, index) => (things[index] ? editor.schema.nodes.paragraph.create(null, editor.schema.text(`@@${index}@@`)) : node)));
    const sent = markdown.text(doc, true);
    if (!plain(nodes.filter((_, index) => !things[index]))) { say("Първо напиши нещо или маркирай думите, които да погледна.", true); return; }
    if (sent.length > MOST_FOR_AI) { say(`Текстът е дълъг за едно питане. Маркирай по-малка част, до ${MOST_FOR_AI} знака.`, true); return; }

    const dialog = make("dialog", "te te-dialog is-wide");
    dialog.setAttribute("aria-label", title);
    const body = make("div", "te-answer", make("p", "te-wait", icon("spark"), "ИИ чете текста…"));
    body.setAttribute("aria-live", "polite");
    const actions = make("div", "te-actions", button("te-second", "", "Откажи", () => dialog.close()));
    dialog.append(make("h2", "", title), body, actions);
    dialog.addEventListener("close", () => { dialog.remove(); editor.view.focus(); });
    dialog.addEventListener("keydown", (event) => event.stopPropagation());
    document.body.append(dialog);
    dialog.showModal();
    try {
      const answer = await options.assist!(action, sent);
      if (!dialog.isConnected) return;
      const back = markdown.nodes(answer).map((node) => {
        const place = /^@@(\d+)@@$/.exec(node.textContent.trim())?.[1];
        return place === undefined ? node : nodes[Number(place)];
      });
      if (nodes.some((node, index) => things[index] && !back.includes(node)) || /@@\d+@@/.test(plain(back)) || !back.length) throw new Error("ИИ размести снимките или видеата в текста. Маркирай само думите и опитай пак.");
      if (isInline && (back.length > 1 || !back[0].isTextblock)) throw new Error("ИИ върна нещо друго вместо поправен текст. Опитай пак.");
      const before = plain(nodes);
      const after = plain(back);
      if (before === after) { body.replaceChildren(make("p", "te-wait", icon("check"), "Няма какво да се променя.")); actions.lastElementChild!.lastElementChild!.textContent = "Затвори"; return; }
      const text = make("p", "te-diff", ...compare(before, after).map(({ text: part, kind }) => (kind === "same" ? part : make(kind === "gone" ? "del" : "ins", "", part))));
      body.replaceChildren(make("p", "te-help", "Зачертаното отпада, оцветеното е ново. Прочети го: ИИ може да сбърка име или дата."), text);
      actions.prepend(button("te-main", "check", "Приеми", () => {
        dialog.close();
        const { tr } = editor.state;
        editor.view.dispatch(tr.replaceWith(from, to, isInline ? back[0].content : back).scrollIntoView());
      }));
      (actions.firstElementChild as HTMLElement).focus();
    } catch (error) {
      body.replaceChildren(make("p", "te-problem", error instanceof Error ? error.message : "ИИ не отговори. Опитай пак след малко."));
    }
  }

  // ---------- The bar ----------

  type Choice = { icon: IconName; text: string; about?: string; run: () => void; isOn?: () => boolean } | null;
  const menus: (() => void)[] = [];

  function menu(className: string, iconName: IconName | "", text: string, label: string, choices: Choice[]) {
    const list = make("div", "te-menu");
    list.setAttribute("role", "menu");
    list.hidden = true;
    const opener = button(`te-tool ${className}`, iconName, text, () => { if (list.hidden) show(); else hide(); }, label);
    opener.setAttribute("aria-haspopup", "menu");
    opener.setAttribute("aria-expanded", "false");
    opener.append(icon("down"));
    const items = choices.map((choice) => {
      if (!choice) return make("hr");
      const item = button("", choice.icon, "", () => { hide(); choice.run(); });
      item.append(make("span", "", make("b", "", choice.text), choice.about && make("small", "", choice.about)));
      item.setAttribute("role", "menuitem");
      item.tabIndex = -1;
      return item;
    });
    list.append(...items);
    const buttons = items.filter((item): item is HTMLButtonElement => item instanceof HTMLButtonElement);
    function show() {
      menus.forEach((close) => close());
      list.hidden = false;
      opener.setAttribute("aria-expanded", "true");
      list.classList.remove("is-right");
      list.classList.toggle("is-right", list.getBoundingClientRect().right > root.getBoundingClientRect().right);
      buttons[0]?.focus({ preventScroll: true });
    }
    function hide() { list.hidden = true; opener.setAttribute("aria-expanded", "false"); }
    menus.push(hide);
    list.addEventListener("keydown", (event) => {
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      if (step) { event.preventDefault(); buttons[(buttons.indexOf(document.activeElement as HTMLButtonElement) + step + buttons.length) % buttons.length].focus(); }
      if (event.key === "Escape") { event.stopPropagation(); hide(); opener.focus(); }
    });
    return { node: make("div", "te-holder", opener, list), opener };
  }

  const tools: { node: HTMLButtonElement; isOn: () => boolean }[] = [];
  const tool = (iconName: IconName, text: string, run: () => void, isOn: () => boolean, className = "") => {
    const node = button(`te-tool ${className}`, iconName, "", run, text);
    node.setAttribute("aria-pressed", "false");
    tools.push({ node, isOn });
    return node;
  };

  const setStyle = (name: string) => {
    if (name === "blockquote") { chain().toggleBlockquote().run(); return; }
    if (name === "bulletList") { chain().toggleBulletList().run(); return; }
    if (name === "orderedList") { chain().toggleOrderedList().run(); return; }
    if (editor.isActive("blockquote")) chain().toggleBlockquote().run();
    if (name === "paragraph") chain().setParagraph().run(); else chain().setHeading({ level: Number(name) as 2 | 3 }).run();
  };
  const style = menu("te-style", "", "Текст", "Вид на абзаца", STYLES.map(([name, text, sign]) => ({ icon: sign, text, run: () => setStyle(name) })));
  const add = menu("te-add", "plus", "Добави", "Добави в текста", [
    options.pickPicture ? { icon: "image", text: "Снимка", about: "От библиотеката или от компютъра", run: addPicture } : null,
    { icon: "play", text: "Видео от линк", about: "YouTube, Instagram, Facebook, TikTok", run: addVideo },
    { icon: "button", text: "Бутон", about: "Води към страница или друг сайт", run: addButton },
    { icon: "table", text: "Таблица", run: () => chain().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run() },
    null,
    ...(Object.keys(CALLOUTS) as CalloutKind[]).map((kind) => ({ icon: kind, text: `Каре „${CALLOUTS[kind]}“`, run: () => addBox(kind) })),
    null,
    { icon: "line" as const, text: "Линия", run: () => chain().setHorizontalRule().run() },
    { icon: "code" as const, text: "Собствен код", about: "За вграждане от друг сайт", run: addCode },
  ].filter((choice, index) => index > 0 || choice) as Choice[]);
  const helper = options.assist && menu("te-ai", "spark", "ИИ", "Помощ от ИИ за маркирания текст", ASSIST.map(([action, text, about]) => ({ icon: "spark", text, about, run: () => void assist(action, text) })));
  const undo = button("te-tool te-undo", "undo", "", () => chain().undo().run(), `Върни назад${keys("Z")}`);
  const redo = button("te-tool te-undo", "redo", "", () => chain().redo().run(), `Върни напред${keys(isMac ? "Shift+Z" : "Y")}`);
  const code = button("te-tool te-to-code", "code", "Код", () => showCode(!isCode), "Текстът със знаците му (Markdown)");
  code.setAttribute("aria-pressed", "false");
  const writing = make("div", "te-writing", !simple && style.node,
    tool("bold", `Удебелен${keys("B")}`, () => chain().toggleBold().run(), () => editor.isActive("bold")),
    tool("italic", `Наклонен${keys("I")}`, () => chain().toggleItalic().run(), () => editor.isActive("italic")),
    tool("bullets", "Списък", () => chain().toggleBulletList().run(), () => editor.isActive("bulletList"), "te-bullets"),
    tool("numbers", "Списък с номера", () => chain().toggleOrderedList().run(), () => editor.isActive("orderedList"), "te-numbers"),
    tool("link", `Връзка${keys("K")}`, () => void changeLink(), () => editor.isActive("link")),
    !simple && add.node, !simple && helper && helper.node, undo, redo);
  bar.append(writing, simple ? "" : code);
  bar.hidden = readOnly;
  // The words stay chosen while a tool is pressed.
  root.addEventListener("mousedown", (event) => { if ((event.target as HTMLElement).closest(".te-bar button, .te-near button")) event.preventDefault(); });
  const outside = (event: Event) => menus.forEach((close) => { if (!(event.target as HTMLElement).closest?.(".te-holder")) close(); });
  document.addEventListener("click", outside);
  root.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.code === "KeyK" && !isCode && !readOnly) { event.preventDefault(); void changeLink(); }
  });

  /** For a table, a link and a box: their own small tools under the bar. */
  let nearNow = "";
  function paintNear() {
    const href = editor.isActive("link") ? String(editor.getAttributes("link").href) : "";
    const kind = editor.isActive("callout") ? String(editor.getAttributes("callout").kind) : "";
    const what = readOnly || isCode ? "" : [href && `link ${href}`, editor.isActive("table") && "table", kind && `callout ${kind}`].filter(Boolean).join("|");
    if (what === nearNow) return;
    nearNow = what;
    const small = (sign: IconName | "", text: string, run: () => void, title = "") => button("te-small", sign, text, run, title);
    const parts: HTMLElement[] = [];
    if (href) {
      const link = make("a", "", href.replace(/^https?:\/\//, ""), icon("open"));
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener";
      parts.push(make("div", "te-group", link, small("pencil", "Промени", () => void changeLink()), small("close", "Махни", () => chain().extendMarkRange("link").unsetMark("link").run(), "Махни връзката, думите остават")));
    }
    if (editor.isActive("table")) {
      parts.push(make("div", "te-group", small("row", "Ред", () => chain().addRowAfter().run(), "Нов ред отдолу"), small("column", "Колона", () => chain().addColumnAfter().run(), "Нова колона отдясно"),
        small("trash", "Ред", () => chain().deleteRow().run(), "Махни този ред"), small("trash", "Колона", () => chain().deleteColumn().run(), "Махни тази колона"), small("trash", "Таблицата", () => chain().deleteTable().run(), "Махни цялата таблица")));
    }
    if (kind) {
      parts.push(make("div", "te-group", ...(Object.keys(CALLOUTS) as CalloutKind[]).map((one) => {
        const node = small(one, CALLOUTS[one], () => addBox(one));
        node.setAttribute("aria-pressed", String(one === kind));
        return node;
      }), small("close", "Махни карето", () => chain().lift("callout").run(), "Текстът остава")));
    }
    near.replaceChildren(...parts);
    near.hidden = !parts.length;
  }

  function paint() {
    if (!markdown) return;
    tools.forEach(({ node, isOn }) => node.setAttribute("aria-pressed", String(!isCode && isOn())));
    const level = editor.getAttributes("heading").level as number | undefined;
    style.opener.querySelector("span:not(.te-icon)")!.textContent = editor.isActive("heading") ? (({ 2: "Заглавие", 3: "Подзаглавие" } as Record<number, string>)[level ?? 0] ?? `Заглавие ${level}`) : editor.isActive("blockquote") ? "Цитат" : "Текст";
    undo.disabled = !editor.can().undo();
    redo.disabled = !editor.can().redo();
    paintNear();
  }

  // ---------- „Код“ ----------

  const grow = () => { area.style.height = "auto"; area.style.height = `${area.scrollHeight + 2}px`; };
  function showCode(next: boolean) {
    isCode = next;
    if (!next) open(area.value);
    area.hidden = !next;
    page.hidden = next;
    code.setAttribute("aria-pressed", String(next));
    root.classList.toggle("is-code", next);
    writing.inert = next;
    paint();
    if (next) { grow(); area.focus(); } else editor.view.focus();
  }

  markdown = new MarkdownText(editor.schema);
  open(area.value);
  editor.commands.setTextSelection(0);
  area.addEventListener("input", () => { if (isCode) grow(); else reread(); });
  area.readOnly = readOnly;
  paint();

  const api: TextEditor = {
    element: root,
    value(text) {
      if (text !== undefined && text !== area.value) { area.value = text; if (isCode) grow(); else open(text); }
      return area.value;
    },
    focus: () => { if (isCode) area.focus(); else editor.commands.focus(); },
    scrollIntoView: (how) => root.scrollIntoView(how),
    destroy: () => { document.removeEventListener("click", outside); editor.destroy(); root.replaceWith(area); area.hidden = false; area.classList.remove("te-code"); delete area.textEditor; },
  };
  area.textEditor = api;
  return api;
}

export { BUTTON_LINK, VIDEO_LINK };
