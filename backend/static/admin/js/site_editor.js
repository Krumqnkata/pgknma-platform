/*
 * The forms of „Сайт“: texts, menus, the order of the home page and pages from blocks.
 *
 * The server describes the fields (blog/site_content.py, blog/site_pages.py); here they are drawn,
 * read back and sent. Every field is { node, read(), mark(errors, path) }.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const root = document.getElementById("site-editor");
    if (!root) return;
    const config = JSON.parse(document.getElementById("site-editor-config").textContent);
    const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
    const isPage = config.kind === "page";
    const builtIn = config.built_in; // the address of a page that the site has anyway
    const media = new Map(Object.entries(config.media || {}));
    const locked = !config.can_change;
    let changed = () => {};
    let number = 0;

    // ---------- Small helpers ----------

    const make = (tag, className, ...children) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        node.append(...children.filter((child) => child !== null && child !== undefined && child !== ""));
        return node;
    };
    const icon = (name) => {
        const node = make("span", "material-symbols-outlined", name);
        node.setAttribute("aria-hidden", "true");
        return node;
    };
    const button = (className, iconName, text, onClick, label) => {
        const node = make("button", className, iconName && icon(iconName), text && make("span", "", text));
        node.type = "button";
        if (label) { node.title = label; node.setAttribute("aria-label", label); }
        node.addEventListener("click", onClick);
        node.disabled = locked;
        return node;
    };
    /** A name that a person does not see: answers find their question by it. */
    const hex = (length) => Array.from(crypto.getRandomValues(new Uint8Array(length)), (part) => (part % 16).toString(16)).join("");
    const same = (one, other) => JSON.stringify(one) === JSON.stringify(other);
    const drawing = (name) => {
        const image = make("img");
        image.src = `${root.dataset.art}${name}.svg`;
        image.alt = "";
        return image;
    };
    const animate = (node) => { if (!matchMedia("(prefers-reduced-motion: reduce)").matches) node.animate([{ opacity: 0, transform: "translateY(-6px)" }, { opacity: 1, transform: "none" }], 160); };

    /** The name, the help and the mistake around a control. */
    function wrap(schema, control, { tag = "div", first, reset } = {}) {
        const id = `se-${(number += 1)}`;
        const problem = make("p", "se-problem");
        problem.setAttribute("role", "alert");
        const node = make(tag, `se-field is-${schema.type}`);
        const head = make("div", "se-head");
        if (schema.label) {
            const label = make(control.matches?.("input, textarea, select") ? "label" : "span", "se-label", schema.label);
            if (label.tagName === "LABEL") { control.id = id; label.htmlFor = id; } else { label.id = id; control.setAttribute("aria-labelledby", id); }
            if (schema.optional) label.append(make("small", "", "по избор"));
            head.append(label);
        }
        let back = null;
        if (reset && first !== undefined && !locked) {
            back = button("se-reset", "undo", "Първоначалното", () => { reset(first); changed(); }, "Върни първоначалния текст на сайта");
            head.append(back);
        }
        if (head.childElementCount) node.append(head);
        node.append(control);
        if (schema.help) node.append(make("p", "se-help", schema.help));
        node.append(problem);
        return {
            node,
            say(message) {
                problem.textContent = message || "";
                node.classList.toggle("is-wrong", Boolean(message));
            },
            /** The way back is offered only when there is something to go back from. */
            compare(value) { if (back) back.hidden = same(value, first); },
        };
    }

    // ---------- Kinds of fields ----------

    function line(schema, value, options) {
        const long = schema.type === "long" || schema.type === "code" || (schema.type === "text" && schema.max >= 100 && (schema.label || schema.wraps));
        const control = make(long ? "textarea" : "input");
        if (long && schema.type === "text") { // a title can be long, but it is one line
            control.rows = 1;
            control.className = "is-line";
            control.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
        }
        if (!long) control.type = { email: "email", phone: "tel" }[schema.type] || "text";
        if (schema.type === "code") { control.className = "is-code"; control.spellcheck = false; control.wrap = "off"; }
        control.value = value ?? "";
        control.disabled = locked;
        if (schema.type === "link") control.setAttribute("list", "se-links");
        if (schema.placeholder) control.placeholder = schema.placeholder;
        const count = make("small", "se-count");
        const grow = () => { if (long) { control.style.height = "auto"; control.style.height = `${control.scrollHeight + 2}px`; } };
        const box = wrap(schema, control, { ...options, reset: (first) => { control.value = first; refresh(); } });
        box.node.append(count);
        const read = () => control.value;
        function refresh() {
            const left = schema.max - control.value.trim().length;
            count.textContent = left < Math.max(12, schema.max * 0.15) ? (left < 0 ? `${-left} знака повече` : `остават ${left}`) : "";
            count.classList.toggle("is-over", left < 0);
            box.compare(read());
            grow();
        }
        control.addEventListener("input", () => { box.say(""); refresh(); });
        if (long) new ResizeObserver(([{ contentRect }]) => { if (contentRect.width) grow(); }).observe(box.node);
        refresh();
        return { node: box.node, control, read, mark: (errors, path) => box.say(errors[path]) };
    }

    /** A day, with an hour or without. The hour is kept with the zone of the school and typed without it. */
    function moment(schema, value, options) {
        const control = make("input");
        control.type = schema.type === "day" ? "date" : "datetime-local";
        control.value = (value || "").slice(0, schema.type === "day" ? 10 : 16);
        control.disabled = locked;
        const clear = button("se-icon", "close", "", () => { control.value = ""; changed(); }, "Изчисти");
        const box = wrap(schema, schema.optional ? make("div", "se-moment", control, clear) : control, options);
        control.setAttribute("aria-label", schema.label);
        control.addEventListener("input", () => box.say(""));
        return { node: box.node, control, read: () => control.value, mark: (errors, path) => box.say(errors[path]) };
    }

    /** The lessons of a day: when each of them starts and ends, how long it is and how long the break after it is. */
    function times(schema, value, options) {
        const list = make("ol", "se-times");
        const lessons = new Map(); // row -> its two fields
        const minutes = (text) => (text ? Number(text.slice(0, 2)) * 60 + Number(text.slice(3, 5)) : NaN);
        const clock = (total) => `${String(Math.floor(total / 60) % 24).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
        const read = () => [...list.children].map((row) => { const { from, to } = lessons.get(row); return { start: from.value, end: to.value }; });
        const fill = (found) => { list.replaceChildren(); lessons.clear(); found.forEach(insert); refresh(); };
        const add = button("se-button", "add", "Добави час", () => {
            const rows = read();
            const [last, before] = [rows.at(-1), rows.at(-2)];
            // The next one is as long as the last one, after the same break.
            const start = last?.end ? minutes(last.end) + (before?.end && last.start ? Math.max(0, minutes(last.start) - minutes(before.end)) : 10) : 480;
            const length = last?.start && last.end ? minutes(last.end) - minutes(last.start) : 45;
            insert({ start: clock(start), end: clock(start + length) }).querySelector("input").focus();
            refresh();
            changed();
        });
        const box = wrap(schema, make("div", "", list, make("div", "se-buttons", add)), { ...options, reset: fill });

        function refresh() {
            [...list.children].forEach((row, index) => {
                const { from, to, name, about } = lessons.get(row);
                const next = list.children[index + 1] && lessons.get(list.children[index + 1]).from.value;
                const [length, pause] = [minutes(to.value) - minutes(from.value), minutes(next) - minutes(to.value)];
                name.textContent = `${index + 1}. час`;
                from.setAttribute("aria-label", `${index + 1}. час почва`);
                to.setAttribute("aria-label", `${index + 1}. час свършва`);
                about.textContent = [length > 0 && `${length} мин`, pause > 0 && `после ${pause} мин междучасие`].filter(Boolean).join(", ");
            });
            add.hidden = locked || list.childElementCount >= schema.count;
            box.compare(read());
        }
        function insert({ start, end }) {
            const [from, to] = [start, end].map((time) => {
                const control = make("input");
                control.type = "time";
                control.value = time || "";
                control.disabled = locked;
                control.addEventListener("input", () => { box.say(""); refresh(); });
                return control;
            });
            const [name, about] = [make("b"), make("small")];
            const row = make("li", "", name, make("span", "se-times-pair", from, "–", to), about, button("se-icon", "close", "", () => { row.remove(); refresh(); changed(); }, "Махни часа"));
            lessons.set(row, { from, to, name, about });
            list.append(row);
            return row;
        }

        // The shortened lessons are different every time, so they are counted from the ordinary ones.
        if (schema.like && !locked) {
            const number = (label, amount, most) => {
                const control = make("input");
                Object.assign(control, { type: "number", min: 0, max: most, value: amount });
                control.dataset.quick = "";
                return [make("label", "", label, control), () => Math.min(most, Math.max(0, Number(control.value) || 0))];
            };
            const [[lesson, lessonLength], [short, shortLength], [long, longLength]] = [number("Час", 30, 90), number("Междучасие", 5, 60), number("Голямото междучасие", 10, 90)];
            const quick = make("div", "se-times-quick", make("p", "", "Напиши по колко минути са и часовете ще се попълнят сами:"), lesson, short, long, button("se-button", "calculate", "Попълни", () => {
                const usual = (fields.get(`docs.lessons.${schema.like}`) || fields.get(schema.like)).read();
                const pauses = usual.slice(1).map(({ start }, index) => minutes(start) - minutes(usual[index].end));
                const longest = pauses.indexOf(Math.max(...pauses));
                let now = minutes(usual[0]?.start) || 480;
                fill(usual.map((_, index) => {
                    const start = now;
                    now += lessonLength() + (index === longest ? longLength() : shortLength());
                    return { start: clock(start), end: clock(start + lessonLength()) };
                }));
                box.say("");
                changed();
            }));
            quick.addEventListener("input", (event) => event.stopPropagation()); // these three are not kept
            box.node.querySelector(".se-times").before(quick);
        }
        (value || []).forEach(insert);
        refresh();
        return { node: box.node, read, mark: (errors, path) => box.say(errors[path]) };
    }

    function count(schema, value, options) {
        const control = make("input");
        control.type = "number";
        control.min = schema.least || 1;
        control.max = schema.max;
        control.value = value ?? "";
        control.disabled = locked;
        const box = wrap(schema, control, options);
        control.addEventListener("input", () => box.say(""));
        return { node: box.node, control, read: () => control.value, mark: (errors, path) => box.say(errors[path]) };
    }

    /** An address and its point on the map. */
    function place(schema, value) {
        let point = value?.lat ? value : schema.default;
        const control = make("input");
        control.value = point.address;
        control.maxLength = 160;
        control.disabled = locked;
        const find = button("se-button", "search", "Намери", async () => {
            find.disabled = true;
            box.say("");
            try {
                const answer = await fetch(config.place_url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify({ address: control.value }) });
                const found = await answer.json().catch(() => null);
                if (!answer.ok || !found?.lat) throw new Error(found?.error || "Картата не отговори. Опитай пак след малко.");
                point = { address: control.value, ...found };
                changed();
            } catch (error) {
                box.say(error instanceof TypeError ? "Няма връзка със сайта. Провери интернета и опитай пак." : error.message);
            } finally {
                find.disabled = false;
            }
        });
        const box = wrap({ ...schema, help: "Напиши улица и град и натисни „Намери“. Точката се вижда на картата в прегледа. Може и координати, например 42.4264, 25.6457." }, make("div", "se-place", control, find));
        control.setAttribute("aria-label", schema.label);
        control.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); find.click(); } });
        return { node: box.node, control, read: () => ({ ...point, address: control.value }), mark: (errors, path) => box.say(errors[path]) };
    }

    function choice(schema, value, options) {
        const isArt = schema.label === "Рисунка";
        if (!isArt) {
            const control = make("select", "", ...Object.entries(schema.options).map(([key, name]) => new Option(name, key, false, key === value)));
            control.disabled = locked;
            const box = wrap(schema, control, options);
            return { node: box.node, read: () => control.value, mark: (errors, path) => box.say(errors[path]) };
        }
        let chosen = value in schema.options ? value : Object.keys(schema.options)[0];
        const list = make("div", "se-art-list");
        const summary = make("summary");
        const control = make("details", "se-art", summary, list);
        const show = () => {
            summary.replaceChildren(drawing(chosen), make("span", "", schema.options[chosen]), icon("expand_more"));
            list.querySelectorAll("button").forEach((item) => item.setAttribute("aria-pressed", String(item.dataset.key === chosen)));
        };
        control.addEventListener("toggle", () => {
            if (!control.open || list.childElementCount) return; // thirty pictures only when they are needed
            Object.entries(schema.options).forEach(([key, name]) => {
                const item = button("", "", "", () => { chosen = key; control.open = false; show(); changed(); }, name);
                item.dataset.key = key;
                item.append(drawing(key));
                list.append(item);
            });
            show();
        });
        document.addEventListener("click", (event) => { if (control.open && !control.contains(event.target)) control.open = false; });
        control.addEventListener("keydown", (event) => { if (event.key === "Escape" && control.open) { control.open = false; summary.focus(); } });
        show();
        const box = wrap(schema, control, options);
        return { node: box.node, read: () => chosen, mark: (errors, path) => box.say(errors[path]) };
    }

    function toggle(schema, value) {
        const control = make("input");
        control.type = "checkbox";
        control.checked = Boolean(value);
        control.disabled = locked;
        const node = make("label", "se-switch", control, make("span", "", schema.label));
        return { node, control, read: () => control.checked, mark: () => {} };
    }

    /** Things that change places: with the mouse or a finger, and with the arrows for the keyboard. */
    function sortable(list) {
        list.setAttribute("x-data", "{}");
        list.setAttribute("x-sort", "$el.dispatchEvent(new CustomEvent('se:moved', { bubbles: true }))");
        list.setAttribute("x-sort:config", "{ handle: '.se-handle', animation: 160 }");
        list.addEventListener("se:moved", (event) => { event.stopPropagation(); changed(); });
    }
    function handles(row) {
        const move = (step) => () => {
            const other = step < 0 ? row.previousElementSibling : row.nextElementSibling;
            if (!other) return;
            if (step < 0) other.before(row); else other.after(row);
            animate(row);
            row.querySelector(step < 0 ? ".se-up" : ".se-down").focus();
            changed();
        };
        row.setAttribute("x-sort:item", "");
        const handle = make("span", "se-handle", icon("drag_indicator"));
        handle.title = "Хвани и премести";
        return [handle, button("se-icon se-up", "keyboard_arrow_up", "", move(-1), "Нагоре"), button("se-icon se-down", "keyboard_arrow_down", "", move(1), "Надолу")];
    }

    function order(schema, value) {
        const list = make("ul", "se-order");
        const rows = new Map();
        value.forEach(({ key, visible }) => {
            const row = make("li");
            const shown = toggle({ label: "Вижда се" }, visible);
            const paint = () => row.classList.toggle("is-off", !shown.read());
            shown.control.addEventListener("change", paint);
            const [handle, up, down] = handles(row);
            row.append(handle, make("strong", "", schema.options[key]), shown.node, up, down);
            rows.set(row, () => ({ key, visible: shown.read() }));
            paint();
            list.append(row);
        });
        sortable(list);
        const box = wrap({ ...schema, label: "" }, list);
        return { node: box.node, read: () => [...list.children].map((row) => rows.get(row)?.()).filter(Boolean), mark: (errors, path) => box.say(errors[path]) };
    }

    function words(schema, value, options) {
        const list = make("ul", "se-words");
        const fields = new Map();
        const add = button("se-add", "add", "Още едно", () => { insert("").control.focus(); });
        const box = wrap(schema, make("div", "", list, add), { ...options, reset: (first) => { list.replaceChildren(); fields.clear(); first.forEach(insert); } });
        const read = () => [...list.children].map((row) => fields.get(row)?.read()).filter((text) => text?.trim());
        function refresh() {
            add.hidden = locked || list.childElementCount >= schema.count;
            box.compare(read());
        }
        function insert(text) {
            const field = line({ type: "text", label: "", max: schema.max, wraps: true }, text);
            field.control.setAttribute("aria-label", schema.label);
            const row = make("li", "", field.node, button("se-icon", "close", "", () => { row.remove(); refresh(); changed(); }, "Махни"));
            fields.set(row, field);
            list.append(row);
            refresh();
            return field;
        }
        value.forEach(insert);
        box.node.addEventListener("input", refresh);
        return {
            node: box.node, read,
            mark(errors, path) {
                box.say(errors[path] || Object.entries(errors).find(([key]) => key.startsWith(`${path}.`))?.[1]);
            },
        };
    }

    function picture(schema, value, options) {
        const field = line({ ...schema, type: "text", label: "", help: "" }, value, {});
        field.control.placeholder = "Адрес на картинка или избери от библиотеката";
        field.control.setAttribute("aria-label", schema.label);
        const image = make("img");
        image.alt = "";
        const show = () => { image.hidden = !field.control.value.trim(); if (!image.hidden) image.src = field.control.value.trim(); };
        image.addEventListener("error", () => { image.hidden = true; });
        const set = (address) => { field.control.value = address; show(); changed(); };
        const buttons = make("div", "se-buttons");
        if (root.dataset.canPick && !locked) {
            buttons.append(button("se-button", "perm_media", "От библиотеката", async () => {
                const [item] = await window.pickFromLibrary({ kind: "image", many: false, source: root, csrf });
                // The light copy, unless Facebook and Viber have to read it: they want the picture as it was.
                if (item) set((!schema.shared && item.display) || item.url);
            }));
        }
        buttons.append(button("se-button", "close", "Махни", () => set("")));
        field.control.addEventListener("input", show);
        show();
        const box = wrap(schema, make("div", "se-picture", image, make("div", "", field.node, buttons)), options);
        return { node: box.node, read: field.read, mark: (errors, path) => box.say(errors[path]) };
    }

    /** Chosen things of the library with a name under each. */
    function things(schema, value) {
        const list = make("ul", `se-media is-${schema.kind}`);
        const rows = new Map();
        const letter = schema.kind === "video" ? "v" : "m";
        const box = wrap(schema, make("div", "", list));
        function insert({ id, text }) {
            const item = media.get(`${letter}${id}`);
            const field = line({ type: "text", label: "", max: 200, optional: true }, text);
            field.control.placeholder = schema.words;
            field.control.setAttribute("aria-label", schema.words);
            const look = make("span", "se-thumb");
            if (item?.thumb) { const image = make("img"); image.src = item.thumb; image.alt = ""; look.append(image); } else look.append(icon({ image: "image", video: "movie", file: "description" }[schema.kind]));
            const row = make("li");
            const [handle, up, down] = handles(row);
            const side = make("div", "", make("small", "", item ? [item.name, item.size, item.state].filter(Boolean).join(" · ") : "Вече го няма в библиотеката"), field.node);
            row.append(handle, look, side, up, down, button("se-icon", "close", "", () => { row.remove(); changed(); }, "Махни"));
            rows.set(row, () => ({ id, text: field.read() }));
            list.append(row);
            return row;
        }
        value.forEach(insert);
        sortable(list);
        if (root.dataset.canPick && !locked) {
            box.node.append(button("se-button", { image: "add_photo_alternate", video: "video_library", file: "note_add" }[schema.kind], { image: "Добави снимки", video: "Добави видео", file: "Добави файлове" }[schema.kind], async () => {
                const found = await window.pickFromLibrary({ kind: schema.kind, source: root, csrf });
                found.forEach((item) => {
                    media.set(item.key, item);
                    insert({ id: Number(item.key.slice(1)), text: item.title || "" });
                });
                if (found.length) { box.say(""); changed(); }
            }));
        }
        return { node: box.node, read: () => [...list.children].map((row) => rows.get(row)?.()).filter(Boolean), mark: (errors, path) => box.say(errors[path]) };
    }

    function markdown(schema, value, options) {
        const area = make("textarea");
        area.value = value || "";
        const box = wrap(schema, make("div", "se-markdown", area), options);
        // The editor stands over the field, which always holds the text as it is kept.
        const editor = window.textEditor?.create(area, { label: schema.label || "Текст", rows: schema.rows || 6, readOnly: locked });
        area.addEventListener("input", () => box.say(""));
        return { node: box.node, read: () => area.value, mark: (errors, path) => box.say(errors[path]), focus: () => (editor || area).focus() };
    }

    /** A list of the same kind of things. Long ones are folded and carry their first text as a name. */
    function rows(schema, value, options) {
        const entries = Object.entries(schema.fields);
        const folded = entries.some(([, field]) => ["long", "words", "picture", "markdown"].includes(field.type)) || entries.length > 4;
        const list = make("ul", `se-rows${folded ? " is-folded" : ""}`);
        const found = new Map();
        const add = button("se-button", "add", `Добави ${schema.one}`, () => {
            const empty = Object.fromEntries(entries.map(([key, field]) => [key, field.default ?? { words: [], switch: false, choice: Object.keys(field.options || {}).at(key === "place" ? -1 : 0) }[field.type] ?? ""]));
            const row = insert(empty, true);
            row.querySelector("input:not([type=checkbox]), textarea")?.focus();
            row.scrollIntoView({ block: "center" });
            refresh();
            changed();
        });
        const box = wrap(schema, make("div", "", list, make("div", "se-buttons", add)), { ...options, reset: (first) => { list.replaceChildren(); found.clear(); first.forEach((row) => insert(row)); refresh(); } });
        const read = () => [...list.children].map((row) => found.get(row)?.read()).filter(Boolean);
        function refresh() {
            add.hidden = locked || list.childElementCount >= schema.count;
            box.compare(read());
        }
        function insert(data, open = false) {
            const fields = new Map(entries.map(([key, field]) => [key, draw(folded ? field : { ...field, help: "" }, data[key], {})]));
            const kept = Object.fromEntries((schema.keep || []).filter((key) => data[key]).map((key) => [key, data[key]]));
            if (schema.keep?.includes("key")) kept.key ||= hex(6);
            const row = make("li");
            const [handle, up, down] = handles(row);
            const remove = button("se-icon se-remove", "delete", "", () => {
                const next = row.nextElementSibling || row.previousElementSibling;
                row.remove();
                undo(`${schema.one[0].toUpperCase()}${schema.one.slice(1)}: махнато.`, () => { if (next?.isConnected && next !== list.lastElementChild) next.before(row); else list.append(row); refresh(); changed(); });
                refresh();
                changed();
            }, `Махни (${schema.one})`);
            const body = make("div", "se-row-body", ...[...fields.values()].map(({ node }) => node));
            if (folded) {
                const name = make("span", "se-row-name");
                const [first] = fields.values();
                const tags = make("span", "se-tags"); // what is chosen inside, without opening it
                const show = () => {
                    name.textContent = first.read().trim() || `Нов${{ а: "а", о: "о", е: "о" }[schema.one.at(-1)] || ""} ${schema.one}`;
                    const gone = config.hidden?.includes(fields.get("link")?.read()); // the site leaves it out of the menu
                    tags.replaceChildren(...(gone ? [make("small", "is-gone", "не се вижда: страницата я няма или е скрита")] : []), ...entries.flatMap(([key, field]) => {
                        const now = fields.get(key).read();
                        if (field.type === "choice" && field.label !== "Рисунка") return [make("small", now === Object.keys(field.options)[0] ? "is-first" : "", field.options[now])];
                        return field.type === "switch" && now ? [make("small", "is-first", field.label)] : [];
                    }));
                };
                body.addEventListener("input", show);
                show();
                const art = entries.find(([, field]) => field.label === "Рисунка")?.[0];
                const face = art ? make("span", "se-face", drawing(fields.get(art).read())) : null;
                if (face) body.addEventListener("click", () => { face.replaceChildren(drawing(fields.get(art).read())); });
                const details = make("details", "", make("summary", "", face, name, tags, icon("expand_more")), body);
                details.open = open;
                row.append(handle, details, up, down, remove);
            } else {
                row.append(handle, body, up, down, remove);
            }
            found.set(row, {
                read: () => ({ ...kept, ...Object.fromEntries([...fields].map(([key, field]) => [key, field.read()])) }),
                mark(errors, path) {
                    fields.forEach((field, key) => field.mark(errors, `${path}.${key}`));
                    const wrong = Object.keys(errors).some((key) => key.startsWith(`${path}.`));
                    if (wrong) row.querySelector("details")?.setAttribute("open", "");
                },
            });
            list.append(row);
            return row;
        }
        value.forEach((row) => insert(row));
        sortable(list);
        list.addEventListener("input", refresh);
        list.addEventListener("se:moved", refresh);
        refresh();
        return {
            node: box.node, read,
            mark(errors, path) {
                box.say(errors[path]);
                [...list.children].forEach((row, index) => found.get(row)?.mark(errors, `${path}.${index}`));
            },
        };
    }

    const KINDS = { choice, switch: toggle, order, words, picture, media: things, markdown, rows, moment, day: moment, times, number: count, place };
    const draw = (schema, value, options) => (KINDS[schema.type] || line)(schema, value ?? schema.default ?? { words: [], rows: [], media: [], order: [], times: [] }[schema.type] ?? "", options || {});

    // ---------- „Върни“ after something was removed ----------

    const toast = make("div", "se-undo");
    toast.hidden = true;
    toast.setAttribute("role", "status");
    document.body.append(toast);
    let hiding;
    function undo(text, back) {
        clearTimeout(hiding);
        toast.replaceChildren(make("span", "", text), button("", "undo", "Върни", () => { back(); toast.hidden = true; }));
        toast.hidden = false;
        hiding = setTimeout(() => { toast.hidden = true; }, 9000);
    }

    // ---------- Texts and menus ----------

    const form = root.querySelector(".se-form");
    const fields = new Map(); // path -> field
    let blocks = null;
    let preview = null;

    function card(title, about, ...children) {
        return make("section", "se-card", make("h2", "", title), about && make("p", "se-about", about), ...children);
    }

    function drawContent() {
        config.groups.forEach((group) => {
            const values = group.path ? config.data[group.path] : config.data;
            const firsts = group.path ? config.defaults[group.path] : config.defaults;
            const alone = Object.keys(group.fields).length === 1; // the title of the card is its name
            const nodes = Object.entries(group.fields).map(([key, schema]) => {
                const field = draw(alone ? { ...schema, label: "" } : schema, values[key], { first: firsts[key] });
                fields.set(group.path ? `${group.path}.${key}` : key, field);
                return field.node;
            });
            if (!group.closed) { form.append(card(group.title, group.about, ...nodes)); return; }
            const details = make("details", "se-card se-closed", make("summary", "", make("strong", "", group.title), make("small", "", group.about), icon("expand_more")), make("div", "se-inside", ...nodes));
            details.addEventListener("toggle", () => { if (details.open) preview?.go(group.page); });
            form.append(details);
        });
    }

    function readContent() {
        if (!config.groups[0]?.path) return Object.fromEntries([...fields].map(([key, field]) => [key, field.read()]));
        const data = {};
        config.groups.forEach(({ path, fields: schemas }) => {
            data[path] = Object.fromEntries(Object.keys(schemas).map((key) => [key, fields.get(`${path}.${key}`).read()]));
        });
        return data;
    }

    // ---------- A page from blocks ----------

    // The official way of writing Bulgarian names with Latin letters.
    const LATIN = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts", ч: "ch", ш: "sh", щ: "sht", ъ: "a", ь: "y", ю: "yu", я: "ya" };
    const toSlug = (text) => [...text.toLowerCase()].map((sign) => LATIN[sign] ?? sign).join("").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60).replace(/-+$/, "");

    /** What is only on this page: the questions of „Често задавани въпроси“, the parts of the home page. */
    function drawDocument({ name, groups, data, defaults }) {
        groups.forEach((group) => {
            const alone = Object.keys(group.fields).length === 1;
            form.append(card(group.title, group.about, ...Object.entries(group.fields).map(([key, schema]) => {
                const field = draw(alone ? { ...schema, label: "" } : schema, data[key], { first: defaults[key] });
                fields.set(`docs.${name}.${key}`, field);
                return field.node;
            })));
        });
    }
    const documentsOf = () => Object.fromEntries((config.documents || []).map(({ name, groups }) => [
        name, Object.fromEntries(groups.flatMap((group) => Object.keys(group.fields)).map((key) => [key, fields.get(`docs.${name}.${key}`).read()])),
    ]));

    function drawBuiltIn() {
        const { data } = config;
        const simple = (key) => { const field = draw(config.fields[key], data[key], { first: config.defaults[key] }); fields.set(key, field); return field.node; };
        const shown = ["label", "title", "text"].filter((key) => key in config.fields);
        if (shown.length) form.append(card("Най-горе в страницата", "Това се чете в самата страница.", ...shown.map(simple)));
        config.documents.forEach(drawDocument);
        if (config.with_blocks) drawBlocks("Твои блокове", "Добави снимки, текст, форма или друго. Премести го над или под „Самата страница“.");
        form.append(card("В браузъра, в Google и при споделяне", "", ...["name", "description", "picture"].map(simple)));
        const elsewhere = document.getElementById("se-elsewhere");
        if (elsewhere) form.append(card("Още на тази страница", "Това има свое място в админа.", elsewhere.content));
    }

    function drawPage() {
        const { data } = config;
        const simple = (key, extra) => { const field = draw({ ...config.fields[key], ...extra }, data[key]); fields.set(key, field); return field; };
        const title = simple("title", { placeholder: "Например: Прием 2027" });
        const slug = line({ type: "text", label: "Адрес", max: 60, help: config.was_published ? "Ако го смениш, старият адрес ще води към новия." : "Прави се сам от заглавието." }, data.slug);
        fields.set("slug", slug);
        const address = make("div", "se-slug", make("span", "", `${location.host}/`));
        slug.control.replaceWith(address);
        address.append(slug.control);
        let own = Boolean(data.slug);
        slug.control.addEventListener("input", () => { own = Boolean(slug.control.value); });
        title.control.addEventListener("input", () => { if (!own) { slug.control.value = toSlug(title.control.value); slug.mark({}, "slug"); } });

        const folded = (sign, name, isOpen, ...nodes) => {
            const details = make("details", "se-more", make("summary", "", icon(sign), name, icon("expand_more")), make("div", "se-inside", ...nodes));
            details.open = isOpen;
            return details;
        };
        form.append(card("Страницата", "", title.node, slug.node, simple("text").node,
            folded("tune", "Рисунка, малък ред и картинка при споделяне", false, simple("art").node, simple("label").node, simple("picture").node),
            folded("schedule", "Кога да се вижда", config.dates.some((key) => data[key]), ...config.dates.map((key) => simple(key).node))));
        drawBlocks("Съдържание");
    }

    function drawBlocks(heading, about) {
        const { data } = config;
        const list = make("ul", "se-blocks");
        const found = new Map();
        const empty = make("p", "se-empty", "Добави първия блок отдолу.");
        const refresh = () => {
            empty.hidden = list.childElementCount > 0;
            adding.hidden = locked || list.childElementCount >= config.most_blocks;
        };
        const insert = (block) => {
            const kind = config.blocks[block.type];
            const name = block.type === "form" ? { key: block.key || hex(8) } : {};
            const inner = new Map(Object.entries(kind.fields).map(([key, schema]) => [key, draw(schema, block[key])]));
            const row = make("li", `se-block is-${block.type}`);
            const [handle, up, down] = handles(row);
            const remove = button("se-icon se-remove", "delete", "", () => {
                const next = row.nextElementSibling;
                row.remove();
                refresh();
                changed();
                undo(`Блокът „${kind.title}“ е махнат.`, () => { if (next?.isConnected) next.before(row); else list.append(row); refresh(); changed(); });
            }, `Махни блока „${kind.title}“`);
            row.append(make("div", "se-block-head", handle, icon(kind.icon), make("strong", "", kind.title), kind.about && make("small", "", kind.about), up, down, kind.fixed ? null : remove));
            if (!kind.fixed) row.append(make("div", "se-inside", ...[...inner.values()].map(({ node }) => node)));
            found.set(row, {
                read: () => ({ type: block.type, ...name, ...Object.fromEntries([...inner].map(([key, field]) => [key, field.read()])) }),
                mark: (errors, path) => inner.forEach((field, key) => field.mark(errors, `${path}.${key}`)),
                focus: () => ((block.type === "text" && inner.get("text")?.focus) || (() => row.querySelector(".se-inside :is(input:not([type=checkbox]), textarea:not([hidden]), button.se-button)")?.focus()))(),
            });
            list.append(row);
            refresh();
            return row;
        };
        const adding = make("div", "se-adding", make("strong", "", "Добави блок"), make("div", "", ...Object.entries(config.blocks).filter(([, kind]) => !kind.fixed).map(([type, kind]) => button("", kind.icon, kind.title, () => {
            const row = insert({ type });
            animate(row);
            row.scrollIntoView({ block: "center" });
            found.get(row).focus();
            changed();
        }))));
        data.blocks.forEach(insert);
        sortable(list);
        refresh();
        const problem = make("p", "se-problem");
        form.append(make("section", "se-content", make("h2", "", heading), about && make("p", "se-about", about), list, empty, problem, adding));
        blocks = {
            read: () => [...list.children].map((row) => found.get(row)?.read()).filter(Boolean),
            mark(errors) {
                problem.textContent = errors.blocks || "";
                [...list.children].forEach((row, index) => found.get(row)?.mark(errors, `blocks.${index}`));
            },
        };
    }

    const published = root.querySelector("[name=published]");
    const readPage = () => ({
        ...Object.fromEntries([...fields].filter(([key]) => !key.startsWith("docs.")).map(([key, field]) => [key, field.read()])),
        ...(blocks && { blocks: blocks.read() }), ...(published && { published: published.checked }), ...(builtIn && { docs: documentsOf() }),
    });

    /** The page as the site gets it from the server. */
    function shownPage() {
        const data = readPage();
        const shown = (data.blocks || []).map((block) => {
            if (block.type === "form") return { ...block, state: "open", keep: config.blocks.form.fields.keep.options[block.keep] };
            if (!("items" in block)) return block.type === "button" ? { ...block, label: block.label || "Бутон", link: block.link || "/" } : block;
            const items = block.items.map(({ id, text }) => {
                const item = media.get(`${block.type === "video" ? "v" : "m"}${id}`);
                if (!item || (block.type === "video" && !item.url)) return null;
                if (block.type === "video") return { id, title: text, video_url: item.url, poster_url: item.thumb || null, duration: 0, width: 0, height: 0 };
                return { id, url: item.url, thumbnail: item.thumb || item.url, text, name: text || item.name, size: 0 };
            }).filter(Boolean);
            return { type: block.type, items };
        }).filter((block) => !("items" in block) || block.items.length);
        if (builtIn) return { id: 0, title: data.name, path: builtIn, blocks: shown };
        return { ...data, id: 0, title: data.title || "Заглавие", path: `/${data.slug}`, blocks: shown };
    }

    // ---------- Saving ----------

    const bar = root.querySelector(".se-bar");
    const save = bar.querySelector("[data-save]");
    const state = bar.querySelector("[role=status]");
    const read = () => (isPage ? readPage() : readContent());
    if (builtIn) drawBuiltIn(); else if (isPage) drawPage(); else drawContent();
    let version = config.version;
    const opened = JSON.stringify(read());
    let saved = config.unsaved ? "" : opened; // an old text waits for „Запази“
    let busy = false;
    const isDirty = () => JSON.stringify(read()) !== saved;

    const paint = () => {
        const dirty = isDirty();
        save.disabled = locked || busy || !(dirty || (isPage && !version));
        if (state.classList.contains("is-wrong")) { /* what has to be put right stays until something is changed */ }
        else if (dirty) state.textContent = "Има незапазени промени.";
        else if (!state.textContent || state.textContent.startsWith("Има незапазени")) state.textContent = isPage ? config.status : "Всичко е запазено.";
        root.classList.toggle("is-dirty", dirty);
        if (isPage && !builtIn) save.querySelector("span:last-child").textContent = published.checked ? (config.was_published ? "Запази" : new Date(fields.get("visible_from").read() || 0) > new Date() ? "Насрочи" : "Пусни на сайта") : config.was_published ? "Скрий от сайта" : "Запази чернова";
    };
    changed = () => { state.classList.remove("is-wrong"); paint(); preview?.update(); };
    root.addEventListener("input", changed);
    root.addEventListener("change", changed);

    function mark(errors) {
        fields.forEach((field, path) => field.mark(errors, path));
        blocks?.mark(errors);
        const count = Object.keys(errors).filter(Boolean).length;
        state.textContent = errors[""] || (count === 1 ? "Има едно поле за поправяне." : `Има ${count} полета за поправяне.`);
        state.classList.toggle("is-wrong", true);
        const [first] = [...form.querySelectorAll(".se-problem")].filter((node) => node.textContent);
        first?.closest("details:not([open])")?.setAttribute("open", "");
        first?.closest(".se-field, .se-content")?.scrollIntoView({ block: "center" });
    }

    async function send() {
        busy = true;
        paint();
        state.classList.remove("is-wrong");
        state.textContent = "Запазвам…";
        const sent = read();
        try {
            const answer = await fetch(location.pathname, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify({ data: sent, version }) });
            const found = await answer.json().catch(() => null);
            if (answer.status === 400 && found?.errors) {
                if (found.version) version = found.version; // pressing again is now a choice
                mark(found.errors);
                return;
            }
            if (!answer.ok || !found) throw new Error(answer.status === 403 ? "Нямаш право да променяш това или си излязъл от профила си." : "Не се запази. Опитай пак след малко.");
            mark({});
            state.classList.remove("is-wrong");
            version = found.version;
            saved = JSON.stringify(sent);
            state.textContent = found.message;
            document.getElementById("old-texts")?.replaceWith(document.createRange().createContextualFragment(found.old || ""));
            if (config.unsaved) {
                document.querySelector(".ot-opened")?.remove();
                history.replaceState(null, "", location.pathname);
            }
            if (found.url) { window.location.replace(found.url); return; }
            if (isPage && !builtIn) {
                config.was_published = found.published;
                document.querySelector("[data-open-page]")?.toggleAttribute("hidden", !found.live);
                document.querySelector("[data-open-page]")?.setAttribute("href", found.path);
                document.querySelector("[data-not-in-menu]")?.toggleAttribute("hidden", !found.live || config.in_menu);
            }
        } catch (error) {
            state.classList.add("is-wrong");
            state.textContent = error instanceof TypeError ? "Няма връзка със сайта. Провери интернета и опитай пак." : error.message;
        } finally {
            busy = false;
            paint();
        }
    }
    save.addEventListener("click", send);
    document.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); if (!save.disabled) send(); }
    });
    window.addEventListener("beforeunload", (event) => { if (!busy && isDirty() && JSON.stringify(read()) !== opened) event.preventDefault(); });
    paint();

    // ---------- The site next to the form ----------

    preview = window.sitePreview(document.getElementById("site-preview"), {
        path: config.page,
        read: (kind) => {
            if (builtIn) {
                if (kind === "around") return { page: shownPage() };
                const { blocks: _, docs, published: __, ...texts } = readPage();
                return kind === "content" ? { documents: { pages: { ...config.pages, [builtIn]: texts }, ...docs } } : null;
            }
            if (isPage) return kind === "page" ? { page: shownPage() } : null;
            return kind === "content" ? { documents: { [config.name]: readContent() } } : null;
        },
    });
    // The server gives robots.txt from here only after it has been set up for it once.
    if (config.name === "robots") {
        fetch("/robots.txt", { cache: "no-store" }).then((answer) => answer.text()).then((text) => {
            if (text.trim() === config.data.text.trim()) return;
            form.before(make("p", "se-note", icon("warning"), make("span", "", "На сайта още стои старият файл. Сървърът се настройва веднъж с една команда, виж „robots.txt“ в ръководството.")));
        }).catch(() => {});
    }
    // From the search of the admin: /…/faq/#docs.faq.questions, and from its menu: /…/program/?part=docs.lessons.times
    const asked = fields.get(decodeURIComponent(location.hash.slice(1)) || new URLSearchParams(location.search).get("part"));
    if (asked) {
        asked.node.closest("details:not([open])")?.setAttribute("open", "");
        const box = asked.node.closest(".se-card") || asked.node;
        box.classList.add("is-found");
        requestAnimationFrame(() => box.scrollIntoView({ block: "start" }));
    }
    // The site scrolls to the text that is being changed.
    form.addEventListener("focusin", ({ target }) => {
        const [found] = [...fields].find(([, field]) => field.node.contains(target)) || [];
        if (!found || (isPage && !builtIn)) return;
        const list = target.closest(".se-rows, .se-words");
        const row = list ? [...list.children].findIndex((item) => item.contains(target)) : -1;
        const [, own, inner] = /^docs\.(\w+)\.(\w+)$/.exec(found) || [];
        const place = own ? [own, inner] : builtIn ? ["pages", builtIn.slice(1), found] : [config.name, found];
        preview.look([...place, ...(row >= 0 ? [row] : [])].join("/"));
    });
});
