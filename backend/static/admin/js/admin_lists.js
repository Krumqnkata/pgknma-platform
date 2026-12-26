/*
 * The lists of the admin. A decision for a row or for the ticked rows can be taken back for a few seconds
 * (admin_undo.js), a row opens in a panel on the side while the list stays, and what somebody has just sent
 * comes in the list by itself. The server draws everything: the fresh rows are taken from the same page.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const form = document.getElementById("changelist-form");
    const undo = window.adminUndo;
    if (!form || !undo) return;
    const table = () => document.getElementById("result_list");
    const bar = form.querySelector(".bk");
    const listPath = location.pathname;
    const isEdited = Boolean(form.querySelector('[name="form-TOTAL_FORMS"]')); // fields right in the list, numbered by row
    const parse = (html) => new DOMParser().parseFromString(html, "text/html");
    const element = (tag, className, html = "") => {
        const node = document.createElement(tag);
        node.className = className;
        node.innerHTML = html;
        return node;
    };
    const icon = (name) => `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`;

    // ---------- Rows ----------

    const linkOf = (row) => row.querySelector(`a[href^="${listPath}"][href*="/change/"]`);
    const idOf = (row) => row.querySelector("input.action-select")?.value || decodeURIComponent(/([^/]+)\/change\//.exec(linkOf(row)?.pathname || "")?.[1] || "");
    const rowsOf = (list) => (list ? [...list.tBodies] : []);
    const rowWith = (list, id) => rowsOf(list).find((row) => idOf(row) === String(id));
    const checked = () => [...form.querySelectorAll("input.action-select:checked")];

    function count() {
        const place = bar?.querySelector(".bk-count b");
        if (place) place.textContent = checked().length;
    }

    function untick() {
        bar?.querySelector(".clear a")?.click(); // Django's own script counts them
        count();
    }

    const mark = (ids, on) => ids.forEach((id) => rowWith(table(), id)?.classList.toggle("is-decided", on));

    /** The cells come new, the row and its checkbox stay, because Django's script listens to them. */
    function swap(old, fresh) {
        const [target, source] = [old, fresh].map((row) => row.querySelector("tr.data-row") || row.rows[0]);
        const box = target.querySelector("td.action-checkbox");
        const cells = [...source.children].map((cell) => (box && cell.classList.contains("action-checkbox") ? box : document.adoptNode(cell)));
        target.replaceChildren(...cells);
        window.labelListCells?.();
        old.classList.remove("is-decided");
    }

    function leave(row) {
        const gone = () => {
            row.remove();
            if (!rowsOf(table()).length) location.reload(); // the page before it, or „Няма записи“
        };
        if (!row.animate || window.matchMedia("(prefers-reduced-motion: reduce)").matches) gone();
        else row.animate({ opacity: 0 }, { duration: 200 }).finished.finally(gone);
    }

    /** What is around the rows: how many there are and the numbers in the menu. */
    function around(page) {
        [".fr-head h1", "#list-foot"].forEach((selector) => {
            const [old, fresh] = [document.querySelector(selector), page.querySelector(selector)];
            if (old && fresh && old.innerHTML !== fresh.innerHTML) old.replaceChildren(...fresh.childNodes);
        });
        document.querySelectorAll("#nav-sidebar [data-panel]").forEach((panel) => {
            const fresh = page.querySelector(`#nav-sidebar [data-panel="${panel.dataset.panel}"]`);
            panel.querySelectorAll("li > a").forEach((link) => {
                const twin = fresh && [...fresh.querySelectorAll("li > a")].find((other) => other.getAttribute("href") === link.getAttribute("href"));
                const [old, now] = [link, twin].map((place) => place?.querySelector(".sidebar-badge"));
                if (old && !now) old.remove();
                else if (now && !old) link.append(document.adoptNode(now));
                else if (old && now) old.replaceWith(document.adoptNode(now));
            });
        });
    }

    function refresh(html, ids) {
        if (isEdited) {
            location.reload();
            return;
        }
        const page = typeof html === "string" ? parse(html) : html;
        if (!page.getElementById("changelist")) { // the server answered with another page
            location.reload();
            return;
        }
        const fresh = page.getElementById("result_list");
        const problems = [...page.querySelectorAll(".ms-note:is(.is-warning, .is-error)")].map((note) => note.querySelector(".ms-text").textContent.trim());
        if (problems.length) undo.say(problems.join(" "), 10);
        ids.forEach((id) => {
            const row = rowWith(table(), id);
            const now = rowWith(fresh, id);
            if (!row) return;
            if (now) swap(row, now);
            else leave(row);
        });
        around(page);
    }

    // ---------- Decisions ----------

    function decide(ids, task) {
        mark(ids, true);
        untick();
        const back = () => mark(ids, false);
        undo.later({ ...task, back, failed: back, done: (html) => refresh(html, ids) });
    }

    form.addEventListener("click", (event) => {
        const quick = event.target.closest(".ux-quick-btn[formaction]");
        if (!quick) return;
        event.preventDefault();
        const go = (fields) => decide([idOf(quick.closest("tbody"))], { text: quick.dataset.done || quick.textContent.trim(), url: quick.formAction, fields });
        if (quick.dataset.why) undo.why(quick).then((reason) => { if (reason !== null) go([["reason", reason]]); });
        else go();
    });

    if (bar) {
        form.addEventListener("change", count);
        window.addEventListener("pageshow", () => setTimeout(count));
        bar.querySelector(".bk-close").addEventListener("click", untick);
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !event.defaultPrevented && checked().length && !document.querySelector("dialog[open], .sd")) untick();
        });
        bar.addEventListener("click", (event) => {
            const button = event.target.closest("button[name=action]");
            if (!button) return;
            const ids = checked().map((box) => box.value);
            const across = bar.querySelector(".select-across").value;
            const fields = [["action", button.value], ["index", "0"], ["select_across", across], ...ids.map((id) => ["_selected_action", id])];
            const number = across === "1" ? bar.querySelector(".all").textContent.trim().toLowerCase() : String(ids.length);
            const task = { text: `${button.dataset.done}: ${number}`, url: location.href, fields };
            if (button.value === "delete_selected") {
                event.preventDefault();
                undo.ask({ url: location.href, fields }, (answers) => decide(ids, { ...task, fields: answers }));
            } else if (button.dataset.why) {
                event.preventDefault();
                undo.why(button).then((reason) => { if (reason !== null) decide(ids, { ...task, fields: [...fields, ["reason", reason]] }); });
            } else if (button.dataset.done) {
                event.preventDefault();
                decide(ids, task);
            }
        });
    }

    // Deleted from its own page: the list shows „Върни“.
    const passed = undo.take();
    if (passed) decide([passed.id], passed);

    // ---------- The panel on the side ----------

    const roomy = window.matchMedia("(min-width: 1100px)");
    const isWhole = document.body.classList.contains("is-whole");
    let side = null; // {box, frame, id}

    const inside = () => {
        try {
            return side?.frame.contentWindow;
        } catch {
            return null;
        }
    };

    function close(force) {
        if (!side) return true;
        const page = inside();
        if (!force && page?.adminForm?.isDirty()) {
            undo.confirm("Има незапазени промени", "Ако затвориш, ще се загубят.", "Затвори без запазване", () => { page.adminForm.forget(); close(true); });
            return false;
        }
        page?.adminForm?.forget();
        const { box, id } = side;
        side = null;
        rowsOf(table()).forEach((row) => row.classList.remove("is-open"));
        document.body.classList.remove("has-side");
        linkOf(rowWith(table(), id) || document.createElement("tbody"))?.focus({ preventScroll: true });
        const gone = () => box.remove();
        if (!box.animate || window.matchMedia("(prefers-reduced-motion: reduce)").matches) gone();
        else box.animate({ transform: "translateX(100%)" }, { duration: 160, easing: "ease-in" }).finished.finally(gone);
        return true;
    }

    function step(direction) {
        const rows = rowsOf(table()).filter(linkOf);
        const next = rows[rows.findIndex((row) => idOf(row) === side.id) + direction];
        if (next) open(next);
    }

    /** What the page in the panel shows now. Back in the list means that the record was saved. */
    function loaded() {
        const page = inside();
        if (!side || !page?.document) return;
        side.box.classList.remove("is-loading");
        const { id } = side;
        if (page.location.pathname === listPath) {
            const note = page.document.querySelector(".ms-text")?.textContent.trim();
            refresh(page.document, [id]);
            close(true);
            undo.say(note || "Записано", 5);
            return;
        }
        side.box.querySelector(".sd-whole").href = page.location.href;
        page.document.addEventListener("submit", () => { if (side) side.sent = true; });
        page.document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !event.defaultPrevented && !page.document.querySelector("dialog[open]")) close(); });
        if (side.sent) { // „Запази и остани тук“
            side.sent = false;
            fetch(location.href).then((answer) => answer.text()).then((html) => refresh(html, [id]));
        }
    }

    function open(row) {
        const link = linkOf(row);
        const again = side && side.id !== idOf(row);
        if (side && !again) return;
        if (side) {
            const page = inside();
            if (page?.adminForm?.isDirty()) {
                undo.confirm("Има незапазени промени", "Ако отвориш друг запис, ще се загубят.", "Отвори другия", () => { page.adminForm.forget(); open(row); });
                return;
            }
            page?.adminForm?.forget();
            side.frame.remove();
        } else {
            const box = element("aside", "sd", `
                <header>
                    <button type="button" class="fr-round" data-do="close" title="Затвори (Esc)" aria-label="Затвори">${icon("close")}</button>
                    <button type="button" class="fr-round" data-do="previous" title="Предишният" aria-label="Предишният">${icon("keyboard_arrow_up")}</button>
                    <button type="button" class="fr-round" data-do="next" title="Следващият" aria-label="Следващият">${icon("keyboard_arrow_down")}</button>
                    <a class="fr-round sd-whole ml-auto" title="Отвори на цял екран" aria-label="Отвори на цял екран">${icon("open_in_full")}</a>
                </header>`);
            box.setAttribute("aria-label", "Избраният запис");
            box.addEventListener("click", (event) => {
                const { do: what } = event.target.closest("[data-do]")?.dataset || {};
                if (what === "close") close();
                if (what === "previous") step(-1);
                if (what === "next") step(1);
            });
            document.body.append(box);
            document.body.classList.add("has-side");
            side = { box };
        }
        const frame = document.createElement("iframe");
        frame.name = "side"; // admin_undo.js: the menu and the top bar are not shown inside
        frame.title = "Избраният запис";
        frame.src = link.href;
        frame.addEventListener("load", loaded);
        Object.assign(side, { frame, id: idOf(row), sent: false });
        side.box.classList.add("is-loading");
        side.box.append(frame);
        side.box.querySelector(".sd-whole").href = link.href;
        const rows = rowsOf(table()).filter(linkOf);
        side.box.querySelector('[data-do="previous"]').disabled = rows[0] === row;
        side.box.querySelector('[data-do="next"]').disabled = rows.at(-1) === row;
        rows.forEach((other) => other.classList.toggle("is-open", other === row));
        row.scrollIntoView({ block: "nearest" });
    }

    form.addEventListener("click", (event) => {
        const row = event.target.closest("#result_list tbody");
        if (!row || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || !linkOf(row)) return;
        const link = event.target.closest("a, button, input, select, textarea, label, summary, video, audio, .action-checkbox");
        if (link && link !== linkOf(row)) return; // it does something else
        if (!link && String(window.getSelection())) return; // somebody copies a text
        if (isWhole || !roomy.matches) {
            if (!link) linkOf(row).click();
            return;
        }
        event.preventDefault();
        open(row);
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && side && !event.defaultPrevented && !document.querySelector("dialog[open]")) close();
    });
    roomy.addEventListener("change", () => close());

    /** For the page inside the panel. */
    window.adminSide = {
        remove: (task) => { // deleted in the panel
            const { id } = side;
            close(true);
            decide([id], task);
        },
        /** Decided in the panel. Everything is done from here, because the panel may be closed before it is sent. */
        decide: (task, taken) => {
            const { id } = side;
            mark([id], true);
            const back = () => {
                mark([id], false);
                if (side?.id === id) taken();
            };
            undo.later({
                ...task, back, failed: back, done: (html) => {
                    refresh(html, [id]);
                    if (side?.id === id) inside()?.location.reload();
                },
            });
        },
    };

    // ---------- What comes by itself ----------

    const live = document.querySelector('meta[name="admin-live"]');
    if (!live) return;
    let newest = Number(live.dataset.newest);
    const isBusy = () => document.visibilityState !== "visible" || side || checked().length || document.querySelector(".is-decided, dialog[open], .un") || form.contains(document.activeElement);

    setInterval(async () => {
        if (isBusy()) return;
        try {
            const last = (await (await fetch(live.dataset.url, { headers: { Accept: "application/json" } })).json())[live.content]?.newest || 0;
            if (last <= newest) return;
            const page = parse(await (await fetch(location.href)).text());
            const fresh = page.getElementById("result_list");
            if (!fresh || isBusy()) return; // the next time
            newest = last;
            const known = new Set(rowsOf(table()).map(idOf));
            const old = table();
            if (!old) {
                location.reload();
                return;
            }
            old.replaceWith(document.adoptNode(fresh));
            fresh.className = old.className;
            window.labelListCells?.();
            rowsOf(fresh).forEach((row) => { if (!known.has(idOf(row))) row.classList.add("is-new"); });
            const boxes = document.querySelectorAll("tr input.action-select");
            if (boxes.length && window.Actions) window.Actions(boxes);
            around(page);
        } catch { /* no connection for a moment: the next time */ }
    }, 25000);
});
