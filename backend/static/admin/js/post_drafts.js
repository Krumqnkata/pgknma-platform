/*
 * Keeps what is being written in the post form in this browser, so a closed page, a lost
 * connection or an ended session does not lose the text. The kept text is forgotten when
 * the server says it has saved it (cookie „saved_draft“, see admin_ux.js).
 */
window.addEventListener("load", () => {
    "use strict";

    const panel = document.getElementById("post-preview");
    const form = document.getElementById("posts_form");
    if (!panel || !form) {
        return;
    }
    const PREFIX = `pgknma-draft:${panel.dataset.user}:`;
    const KEEP_DAYS = 30;
    const KEEP_COUNT = 10;
    const FIELDS = ["title", "hook", "content", "categories", "published", "published_at_0", "published_at_1", "ai_summary"];
    const post = panel.dataset.post || "new";
    const note = document.getElementById("pp-kept");
    const editor = () => form.querySelector("textarea[name=content]")?.easymde;
    const inputs = (name) => [...form.querySelectorAll(`[name="${name}"]`)];

    // ---------- The form ----------

    function read() {
        const values = {};
        FIELDS.forEach((name) => {
            const [first] = inputs(name);
            if (!first) return;
            if (name === "content") values[name] = editor()?.value() ?? first.value;
            else if (first.type === "checkbox") values[name] = inputs(name).filter((box) => box.checked).map((box) => box.value);
            else values[name] = first.value;
        });
        return values;
    }

    function write(values) {
        Object.entries(values).forEach(([name, value]) => {
            const fields = inputs(name);
            if (!fields.length) return;
            if (Array.isArray(value)) fields.forEach((box) => { box.checked = value.includes(box.value); });
            else fields[0].value = value;
            if (name === "content") editor()?.value(value);
            fields[0].dispatchEvent(new Event("input", { bubbles: true }));
        });
    }

    // Lines end differently in a field and in the editor; that is not a change.
    const same = (left, right) => JSON.stringify(left).replaceAll("\\r\\n", "\\n") === JSON.stringify(right).replaceAll("\\r\\n", "\\n");

    // ---------- The kept texts ----------

    function all() {
        const list = [];
        for (let index = 0; index < localStorage.length; index += 1) {
            const key = localStorage.key(index);
            if (key.startsWith(PREFIX)) {
                try {
                    list.push({ key, ...JSON.parse(localStorage.getItem(key)) });
                } catch {
                    localStorage.removeItem(key);
                }
            }
        }
        return list.sort((left, right) => right.at - left.at);
    }

    let list;
    try {
        list = all();
    } catch {
        return; // the browser does not allow it: the form works as before
    }
    list.forEach((draft, index) => {
        if (index >= KEEP_COUNT || Date.now() - draft.at > KEEP_DAYS * 86400000) localStorage.removeItem(draft.key);
    });

    // After a refused save the form shows the text, but nobody has saved it: it stays kept.
    const shown = read();
    const refused = Boolean(panel.dataset.refused);
    const sent = refused ? list.find((draft) => draft.post === post && same(draft.values, shown)) : null;
    const opened = refused ? sent?.base || {} : shown;
    const token = document.createElement("input");
    token.type = "hidden";
    token.name = "draft_token";
    token.value = sent ? sent.key.slice(PREFIX.length) : Array.from(crypto.getRandomValues(new Uint32Array(3)), (part) => part.toString(36)).join("");
    form.append(token);

    let timer;
    function keep() {
        clearTimeout(timer);
        const values = read();
        const key = PREFIX + token.value;
        try {
            if (same(values, opened)) {
                localStorage.removeItem(key);
                note.textContent = "";
                return;
            }
            localStorage.setItem(key, JSON.stringify({
                post, at: Date.now(), base: opened, values, pictures: window.postGallery?.added() || 0,
            }));
            note.textContent = `Текстът е запазен в този браузър в ${new Date().toLocaleTimeString("bg-BG", { hour: "2-digit", minute: "2-digit" })}.`;
        } catch {
            note.textContent = "Браузърът няма място и не пази текста. Записвай по-често.";
        }
    }
    const soon = () => {
        clearTimeout(timer);
        timer = setTimeout(keep, 700);
    };
    form.addEventListener("input", soon);
    form.addEventListener("change", soon);
    editor()?.codemirror.on("change", soon);
    if (refused) keep();
    // Closing the page right after the last letter.
    window.addEventListener("pagehide", () => { if (timer) keep(); });
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") keep(); });

    // ---------- „Намерих незаписан текст“ ----------

    const waiting = list.filter((draft) => (
        draft.post === post && draft !== sent && localStorage.getItem(draft.key)
    )).filter((draft) => {
        if (!same(draft.values, opened)) return true;
        localStorage.removeItem(draft.key); // it is in the post already
        return false;
    }).slice(0, 3);
    if (!waiting.length) {
        return;
    }
    const box = document.createElement("section");
    box.className = "pd";
    box.setAttribute("aria-label", "Незаписан текст");
    const when = (moment) => new Date(moment).toLocaleString("bg-BG", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
    waiting.forEach((draft) => {
        const row = document.createElement("div");
        row.className = "pd-row";
        const words = (draft.values.content || "").split(/\s+/).filter(Boolean).length;
        const text = document.createElement("p");
        const title = document.createElement("strong");
        title.textContent = `Незаписан текст от ${when(draft.at)}`;
        const about = document.createElement("span");
        about.textContent = [
            `„${draft.values.title || "без заглавие"}“, ${words === 1 ? "1 дума" : `${words} думи`}.`,
            draft.pictures && "Избраните снимки не се пазят, добави ги отново.",
            post !== "new" && !same(draft.base, opened) && "Внимание: след това публикацията е записана с друг текст. Ако върнеш този, ще замениш новия.",
        ].filter(Boolean).join(" ");
        text.append(title, about);
        const back = document.createElement("button");
        back.type = "button";
        back.className = "pd-back";
        back.textContent = "Върни го";
        back.addEventListener("click", () => {
            write(draft.values);
            localStorage.removeItem(draft.key);
            keep();
            box.remove();
            inputs("title")[0]?.focus();
        });
        const drop = document.createElement("button");
        drop.type = "button";
        drop.className = "pd-drop";
        drop.textContent = "Изтрий го";
        drop.addEventListener("click", () => {
            localStorage.removeItem(draft.key);
            row.remove();
            if (!box.childElementCount) box.remove();
        });
        row.append(text, back, drop);
        box.append(row);
    });
    form.before(box);
});
