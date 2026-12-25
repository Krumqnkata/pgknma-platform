/*
 * The real site next to a form of the admin: what is being written is shown by the site itself
 * (frontend/src/lib/preview-frame.ts), so it always looks as it will look there.
 *
 * window.sitePreview(panel, { path, read }) – `read(kind)` gives what the site asks for: „content“,
 * „post“ or „page“, or null when this form has no such thing.
 */
window.sitePreview = (panel, { path, read, views = { phone: 375, computer: 1180 } }) => {
    const NAME = "site-preview";
    const VIEW_KEY = "pgknma-preview-view";
    const stage = panel.querySelector(".pp-stage");
    const openButton = document.getElementById("pp-open");
    const wide = window.matchMedia("(min-width: 1280px)");
    const asked = new Set();
    let frame = null;
    let address = path;
    let view = "phone";
    let slow;

    const problem = document.createElement("div");
    problem.className = "pp-problem";
    problem.hidden = true;
    problem.setAttribute("role", "status");
    problem.innerHTML = '<p>Прегледът не се зареди.</p><button type="button">Опитай пак</button>';
    problem.querySelector("button").addEventListener("click", () => load());
    stage.append(problem);

    function send() {
        asked.forEach((kind) => {
            const message = read(kind);
            if (message) frame.contentWindow.postMessage({ to: NAME, kind, ...message }, window.location.origin);
        });
    }

    function load() {
        asked.clear();
        problem.hidden = true;
        frame?.remove();
        frame = document.createElement("iframe");
        frame.name = NAME; // the site knows by it that it is a preview
        frame.title = "Как ще изглежда на сайта";
        frame.src = address;
        stage.prepend(frame);
        clearTimeout(slow);
        slow = setTimeout(() => { problem.hidden = asked.size > 0; }, 15000);
        fit();
    }

    window.addEventListener("message", ({ origin, source, data }) => {
        if (origin !== window.location.origin || source !== frame?.contentWindow || data?.from !== NAME) return;
        clearTimeout(slow);
        problem.hidden = true;
        asked.add(data.kind);
        send();
    });

    function fit() {
        if (!frame || !stage.clientWidth) return;
        const width = views[view];
        const scale = Math.min(1, stage.clientWidth / width);
        frame.style.width = `${Math.max(width, stage.clientWidth)}px`;
        frame.style.height = `${stage.clientHeight / scale}px`;
        frame.style.transform = scale < 1 ? `scale(${scale})` : "";
    }

    // On a narrow screen the site is loaded only when somebody opens the preview.
    const start = () => { if (!frame) load(); };

    function choose(next) {
        view = next in views ? next : "phone";
        stage.dataset.view = view;
        panel.querySelectorAll("button[data-view]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.view === view)));
        fit();
        if (frame) send();
    }

    panel.querySelector(".pp-views").addEventListener("click", (event) => {
        const button = event.target.closest("button[data-view]");
        if (!button) return;
        choose(button.dataset.view);
        try { localStorage.setItem(VIEW_KEY, view); } catch { /* the choice is not remembered */ }
    });

    function toggle(open) {
        panel.classList.toggle("is-open", open);
        openButton?.setAttribute("aria-expanded", String(open));
        if (open) {
            start();
            fit();
            panel.querySelector(".pp-close").focus();
        } else {
            openButton?.focus();
        }
    }
    openButton?.addEventListener("click", () => toggle(true));
    panel.querySelector(".pp-close").addEventListener("click", () => toggle(false));
    panel.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && panel.classList.contains("is-open")) toggle(false);
    });
    // At the end of the page the buttons for saving are there.
    const saving = document.getElementById("submit-row");
    if (saving && openButton) new IntersectionObserver(([entry]) => openButton.classList.toggle("is-away", entry.isIntersecting)).observe(saving);
    new ResizeObserver(fit).observe(stage);

    let remembered = null;
    try { remembered = localStorage.getItem(VIEW_KEY); } catch { /* the default view */ }
    choose(remembered || "phone");
    if (wide.matches) start();
    wide.addEventListener("change", () => { if (wide.matches) start(); });

    let timer;
    return {
        view: () => view,
        /** Something in the form has changed. */
        update() {
            clearTimeout(timer);
            timer = setTimeout(() => { if (frame) send(); }, 150);
        },
        /** Shows the place of a text: „home/hero_title“, „faq/questions/3“. */
        look(place) {
            frame?.contentWindow.postMessage({ to: NAME, kind: "look", place }, window.location.origin);
        },
        /** Another page of the site. */
        go(next) {
            if (next === address) return;
            address = next;
            if (frame) load();
        },
    };
};

/* „Таен линк“: an address on which somebody without an account sees the draft. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const button = document.querySelector("[data-preview-link]");
    const dialog = document.getElementById("preview-link");
    if (!button || !dialog) return;
    const field = dialog.querySelector("input");
    const note = dialog.querySelector("[role=status]");
    const send = async (values) => {
        const token = document.querySelector("[name=csrfmiddlewaretoken]").value;
        const answer = await fetch(button.dataset.previewLink, { method: "POST", headers: { "X-CSRFToken": token }, body: new URLSearchParams(values) });
        if (!answer.ok) throw new Error();
        return answer.json();
    };

    button.addEventListener("click", async () => {
        button.disabled = true;
        try {
            const { url, until } = await send({});
            field.value = url;
            note.textContent = `Работи до ${until}. Вижда се това, което е запазено.`;
            dialog.showModal();
            field.select();
        } catch {
            window.alert("Линкът не се направи. Провери интернета и опитай пак.");
        } finally {
            button.disabled = false;
        }
    });
    dialog.querySelector("[data-copy]").addEventListener("click", async () => {
        field.select();
        try { await navigator.clipboard.writeText(field.value); note.textContent = "Копиран. Прати го на когото трябва."; } catch { note.textContent = "Копирай го с Ctrl + C."; }
    });
    dialog.querySelector("[data-stop]").addEventListener("click", async () => {
        try {
            await send({ stop: "1" });
            dialog.close();
        } catch { note.textContent = "Не стана. Опитай пак."; }
    });
    dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
});
