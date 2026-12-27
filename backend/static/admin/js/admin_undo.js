/*
 * „Върни“. What was just decided waits a few seconds in the browser before it is sent, so that it can be
 * taken back: an approval gives points and tells the student at once, and nobody can take that back.
 * It is sent earlier when the next thing is decided or the page is left. If the browser stops
 * in between, nothing has happened and the record still waits.
 */
(() => {
    "use strict";

    // ---------- Questions in a small window ----------

    const make = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        if (tag === "button") node.type = "button";
        return node;
    };

    function openDialog(...content) {
        const dialog = make("dialog", "ask");
        dialog.append(...content);
        dialog.addEventListener("close", () => dialog.remove());
        dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
        document.body.append(dialog);
        dialog.showModal();
        return dialog;
    }

    function confirm(title, text, label, go) {
        const box = make("section", "bin-ask is-danger");
        const buttons = make("form");
        buttons.method = "dialog";
        const stay = make("button", "bin-button", "Остани");
        const leave = make("button", "bin-button is-danger", label);
        buttons.append(stay, leave);
        box.append(make("h2", "", title), make("p", "", text), buttons);
        const dialog = openDialog(box);
        stay.addEventListener("click", () => dialog.close());
        leave.addEventListener("click", () => {
            dialog.close();
            go();
        });
    }

    /** The question of the server before a deletion (templates/admin/_delete.html), without leaving the page. */
    async function ask({ url, fields }, go) {
        let page;
        try {
            const body = fields && new URLSearchParams(fields);
            body?.set("csrfmiddlewaretoken", document.querySelector("[name=csrfmiddlewaretoken]")?.value || "");
            const answer = await fetch(url, fields ? { method: "POST", body } : {});
            page = new DOMParser().parseFromString(await answer.text(), "text/html");
        } catch { /* below */ }
        const question = page?.querySelector(".bin-ask");
        if (!question) { // something unusual: the whole page of the server
            if (!fields) location.href = url;
            else window.adminUndo.say("Не стана. Провери интернета и опитай пак.");
            return;
        }
        const dialog = openDialog(question);
        dialog.querySelectorAll("a.bin-button").forEach((link) => link.addEventListener("click", (event) => {
            event.preventDefault();
            dialog.close();
        }));
        dialog.querySelector('form[method="post"]')?.addEventListener("submit", (event) => {
            event.preventDefault();
            dialog.close();
            go([...new FormData(event.target)].filter(([name]) => name !== "csrfmiddlewaretoken"));
        });
    }

    /** „Защо?“ before a refusal: the ready reasons of the settings, own words, or nothing. Gives the reason, or null for „Назад“. */
    function why(button) {
        const bare = button.cloneNode(true);
        bare.querySelectorAll("[aria-hidden]").forEach((icon) => icon.remove());
        const label = bare.textContent.replace(/[✓✕]/g, "").trim();
        return new Promise((resolve) => {
            let answer = null;
            const box = make("form", "bin-ask is-why");
            const list = make("div", "why-list");
            const words = Object.assign(make("textarea"), { rows: 2, maxLength: 300, id: "why-words" });
            const own = make("label", "", "Или с твои думи");
            own.htmlFor = words.id;
            const buttons = make("div", "why-buttons");
            const [back, go] = [make("button", "bin-button", "Назад"), Object.assign(make("button", "bin-button is-danger", `${label} без причина`), { type: "submit" })];
            const reasons = JSON.parse(button.dataset.asks || document.querySelector('meta[name="refusals"]')?.content || "[]");
            const say = (text) => { answer = text; dialog.close(); };
            reasons.forEach((reason) => {
                const chip = make("button", "why-reason", reason);
                chip.addEventListener("click", () => say(reason));
                list.append(chip);
            });
            words.addEventListener("input", () => { go.textContent = words.value.trim() ? label : `${label} без причина`; });
            words.addEventListener("keydown", (event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); say(words.value.trim()); } });
            box.addEventListener("submit", (event) => { event.preventDefault(); say(words.value.trim()); });
            back.addEventListener("click", () => dialog.close());
            buttons.append(back, go);
            box.append(make("h2", "", button.dataset.why), list, own, words, buttons);
            const dialog = openDialog(box);
            dialog.addEventListener("close", () => resolve(answer));
            (list.firstElementChild || words).focus();
        });
    }

    // „⋯“ → „Изтрий“ in a form: the list opens at once and offers „Върни“.
    document.addEventListener("click", (event) => {
        const link = event.target.closest?.("a[data-delete]");
        if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        ask({ url: link.href }, (fields) => {
            const name = document.querySelector(".fr-head h1")?.textContent.trim();
            const task = { id: decodeURIComponent(/([^/]+)\/delete\//.exec(link.pathname)?.[1] || ""), text: `Изтрито: „${name}“`, url: link.href, fields };
            window.adminForm?.forget();
            if (window.adminSide) window.adminSide.remove(task);
            else window.adminUndo.pass(task, document.querySelector(".fr-crumbs a[href]")?.href || "/admin/");
        });
    });

    // In the panel on the side (admin_lists.js) the words are shown by the page behind it, which stays open.
    if (window.name === "side" && window.parent !== window && window.parent.adminUndo) {
        document.documentElement.classList.add("is-side");
        window.adminUndo = { ...window.parent.adminUndo, ask, confirm, why };
        window.adminSide = window.parent.adminSide;
        return;
    }

    const SECONDS = 6;
    const STEP = 200;
    const KEY = "pgknma-admin-undo";
    let now = null; // the decision that can still be taken back: {text, url, fields, json, back, done, failed}
    let sending = Promise.resolve(true);
    let toast = null;
    let heard = null;
    let clock;

    function hide() {
        clearInterval(clock);
        toast?.remove();
        toast = null;
    }

    function show(text, label, press, tone = "") {
        hide();
        toast = make("div", `un ${tone}`);
        toast.append(make("span", "un-text", text));
        if (label) {
            const button = make("button", "un-back", label);
            button.addEventListener("click", press);
            toast.append(button);
        }
        document.body.append(toast);
        // A screen reader hears only what changes in a place that was already there.
        if (!heard) {
            heard = make("div", "sr-only");
            heard.setAttribute("role", tone ? "alert" : "status");
            document.body.append(heard);
        }
        setTimeout(() => { heard.textContent = label === "Върни" ? `${text}. Върни с клавиш Z.` : text; }, 50);
        return toast;
    }

    /** The server has something to say (409), for example that the record was changed while it was read. */
    class Refused extends Error {}

    async function post(task, leaving) {
        const body = new URLSearchParams(task.fields || []);
        body.set("csrfmiddlewaretoken", document.querySelector("[name=csrfmiddlewaretoken]")?.value || "");
        const answer = await fetch(task.url, { method: "POST", body, keepalive: Boolean(leaving), headers: task.json ? { Accept: "application/json" } : {} });
        if (answer.status === 409 && task.json) throw new Refused((await answer.json()).text);
        if (!answer.ok || new URL(answer.url).pathname.includes("/login/")) throw new Error(String(answer.status));
        return task.json ? "" : answer.text();
    }

    function send(leaving) {
        const task = now;
        if (!task) return sending;
        now = null;
        hide();
        sending = post(task, leaving).then((html) => {
            try {
                task.done?.(html);
            } catch (error) { // it is saved, only the page could not show it
                console.error(error);
                location.reload();
            }
            return true;
        }, (error) => {
            if (error instanceof Refused) {
                (task.refused || task.failed)?.();
                say(error.message, 8);
                return false;
            }
            task.failed?.();
            show("Не се записа. Провери интернета и опитай пак.", "Опитай пак", () => {
                now = task;
                send();
            }, "is-problem");
            return false;
        });
        return sending;
    }

    function back() {
        const task = now;
        if (!task) return false;
        now = null;
        hide();
        task.back?.();
        return true;
    }

    /** Says what was decided, and sends it when the time for „Върни“ is over. */
    function later(task) {
        send();
        now = task;
        const box = show(task.text, "Върни", back);
        const line = make("i", "un-time");
        box.append(line);
        let left = SECONDS * 1000;
        let near = false; // somebody reaches for the button; a pointer that was there before does not count
        box.addEventListener("pointermove", () => { near = true; });
        box.addEventListener("pointerleave", () => { near = false; });
        clock = setInterval(() => {
            if (near || box.matches(":focus-within")) return;
            left -= STEP;
            line.style.scale = `${Math.max(0, left / (SECONDS * 1000))} 1`;
            if (left <= 0) send();
        }, STEP);
    }

    /** The page is left at once and the next one shows „Върни“ (after a record is deleted from its own page). */
    function pass(task, address) {
        try {
            sessionStorage.setItem(KEY, JSON.stringify(task));
            location.href = address;
        } catch {
            post(task).finally(() => { location.href = address; });
        }
    }

    function take() {
        try {
            const task = JSON.parse(sessionStorage.getItem(KEY));
            sessionStorage.removeItem(KEY);
            return task;
        } catch {
            return null;
        }
    }

    window.addEventListener("pagehide", () => send(true));
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") send(true); }); // a phone may close the page without another word
    // The next page has to show the decision, so a link waits for it.
    window.addEventListener("click", (event) => {
        const link = event.target.closest?.("a[href]");
        if (!now || !link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || link.target === "_blank" || link.origin !== location.origin || link.getAttribute("href").startsWith("#")) return;
        event.preventDefault();
        const slow = new Promise((resolve) => { setTimeout(resolve, 1500, true); });
        Promise.race([send(true), slow]).then((ok) => { if (ok) location.href = link.href; });
    });
    document.addEventListener("keydown", (event) => {
        if (event.code !== "KeyZ" || event.altKey || event.shiftKey || event.target.closest?.("input, textarea, select, [contenteditable=true]")) return;
        if (back()) event.preventDefault();
    });
    // A list takes it by itself, to mark the row.
    window.addEventListener("load", () => {
        const task = take();
        if (task) later(task);
    });

    function say(text, seconds = 4) {
        const box = show(text);
        setTimeout(() => { if (toast === box) hide(); }, seconds * 1000);
    }

    window.adminUndo = { later, back, pass, take, say, ask, confirm, why, flush: () => send() };
})();
