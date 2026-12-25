/*
 * The live preview of a post. The text is drawn only inside the sandboxed frame, where
 * scripts cannot run: a post can be written by somebody else than the person reading it here.
 */
window.addEventListener("load", () => {
    "use strict";

    const panel = document.getElementById("post-preview");
    const form = document.getElementById("posts_form");
    if (!panel || !form) {
        return;
    }
    const stage = panel.querySelector(".pp-stage");
    const frame = document.getElementById("pp-frame");
    const openButton = document.getElementById("pp-open");
    const WIDTHS = { phone: 375, computer: 1100, card: 420 };
    const VIEW_KEY = "pgknma-post-preview-view";
    const field = (name) => form.elements[name];
    const escape = (text) => String(text).replace(/[&<>"']/g, (sign) => `&#${sign.charCodeAt(0)};`);
    let view = "phone";

    // ---------- What is written in the form ----------
    const editor = () => form.querySelector("textarea[name=content]")?.easymde;
    const objectUrls = new Map();
    const fileUrl = (file) => {
        if (!objectUrls.has(file)) {
            objectUrls.set(file, URL.createObjectURL(file));
        }
        return objectUrls.get(file);
    };
    const files = (name) => [...(form.querySelector(`input[type=file][name="${name}"]`)?.files || [])];

    function read() {
        const removed = form.querySelector("input[name='banner-clear']")?.checked;
        const [newBanner] = files("banner");
        const day = field("published_at_0")?.value;
        return {
            title: field("title")?.value.trim(),
            hook: field("hook")?.value.trim(),
            text: editor()?.value() ?? form.querySelector("textarea[name=content]")?.value ?? "",
            banner: newBanner ? fileUrl(newBanner) : removed ? "" : panel.dataset.banner,
            categories: [...form.querySelectorAll("input[name=categories]:checked")]
                .map((box) => (box.closest("label") || form.querySelector(`label[for="${box.id}"]`))?.textContent.trim())
                .filter(Boolean),
            date: day || new Date().toLocaleDateString("bg-BG", { day: "2-digit", month: "2-digit", year: "numeric" }),
            images: (window.postGallery?.urls() || [
                ...[...panel.querySelectorAll(".pp-image")].map((image) => image.dataset.url),
                ...files("gallery_images").map(fileUrl),
            ]).slice(0, 9),
        };
    }

    // ---------- How the site shows it ----------
    const orHint = (text, hint) => (text ? escape(text) : `<span class="empty">${hint}</span>`);
    const picture = (url, label = "") => `<div class="picture" style="--image:url(&quot;${escape(url)}&quot;)"><img src="${escape(url)}" alt="">${label}</div>`;

    function articleHtml(post) {
        const minutes = Math.max(1, Math.ceil(post.text.split(/\s+/).filter(Boolean).length / 200));
        return `<article class="paper">
            ${post.categories.length ? `<div class="tags">${post.categories.map((name) => `<span>${escape(name)}</span>`).join("")}</div>` : ""}
            <h1 class="title">${orHint(post.title, "Заглавие")}</h1>
            <p class="hook">${orHint(post.hook, "Кратко въведение")}</p>
            <div class="meta"><span>${escape(panel.dataset.author)}</span><span>${escape(post.date)}</span><span>${minutes} мин. четене</span></div>
            ${post.banner ? picture(post.banner) : ""}
            <div class="text">${post.text.trim() ? markdown(post.text) : '<p class="empty">Тук ще се появи текстът.</p>'}</div>
            ${post.images.length ? `<h2 class="gallery-title">Галерия</h2><div class="gallery">${post.images.map((url) => `<img src="${escape(url)}" alt="">`).join("")}</div>` : ""}
        </article>`;
    }

    function cardHtml(post) {
        const label = `<span class="label">${escape(post.categories.slice(0, 2).join(" · ") || "Общи")}</span>`;
        return `<div class="card">
            ${picture(post.banner || panel.dataset.logo, label)}
            <div class="words">
                <h2>${orHint(post.title, "Заглавие")}</h2>
                <p class="hook">${orHint(post.hook, "Кратко въведение")}</p>
                <div class="meta"><span>${escape(post.date)}</span><span>${escape(panel.dataset.author)}</span></div>
                <p class="more">Прочети публикацията ↗</p>
            </div>
        </div>`;
    }

    function markdown(text) {
        const tool = editor();
        if (!tool) {
            return `<p>${escape(text)}</p>`;
        }
        // The site starts a new line only after an empty one.
        tool.options.renderingConfig = { ...tool.options.renderingConfig, singleLineBreaks: false };
        return tool.markdown(text);
    }

    function draw() {
        const page = frame.contentDocument;
        if (!page?.body) {
            return;
        }
        if (!page.head.childElementCount) {
            const style = page.createElement("link");
            style.rel = "stylesheet";
            style.href = panel.dataset.frameCss;
            page.head.append(style);
        }
        const scroller = page.scrollingElement;
        const top = scroller?.scrollTop || 0;
        const post = read();
        page.body.innerHTML = view === "card" ? cardHtml(post) : articleHtml(post);
        if (scroller) {
            scroller.scrollTop = top;
        }
    }

    function fit() {
        const width = WIDTHS[view];
        const scale = Math.min(1, stage.clientWidth / width);
        frame.style.width = `${Math.max(width, stage.clientWidth)}px`;
        frame.style.height = `${stage.clientHeight / scale}px`;
        frame.style.transform = scale < 1 ? `scale(${scale})` : "";
    }

    let timer;
    const soon = () => {
        clearTimeout(timer);
        timer = setTimeout(draw, 150);
    };

    function choose(next) {
        view = next in WIDTHS ? next : "phone";
        stage.dataset.view = view;
        panel.querySelectorAll("[data-view][aria-pressed]").forEach((button) => {
            button.setAttribute("aria-pressed", String(button.dataset.view === view));
        });
        fit();
        draw();
    }

    // ---------- Events ----------
    panel.querySelector(".pp-views").addEventListener("click", (event) => {
        const button = event.target.closest("button");
        if (button) {
            choose(button.dataset.view);
            try { localStorage.setItem(VIEW_KEY, view); } catch { /* the choice is not remembered */ }
        }
    });

    function toggle(open) {
        panel.classList.toggle("is-open", open);
        openButton.setAttribute("aria-expanded", String(open));
        if (open) {
            fit();
            draw();
            panel.querySelector(".pp-close").focus();
        } else {
            openButton.focus();
        }
    }
    openButton.addEventListener("click", () => toggle(true));
    const saving = document.getElementById("submit-row");
    if (saving) new IntersectionObserver(([entry]) => openButton.classList.toggle("is-away", entry.isIntersecting)).observe(saving);
    panel.querySelector(".pp-close").addEventListener("click", () => toggle(false));
    panel.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && panel.classList.contains("is-open")) {
            toggle(false);
        }
    });

    form.addEventListener("input", soon);
    form.addEventListener("change", soon);
    editor()?.codemirror.on("change", soon);
    new ResizeObserver(fit).observe(stage);

    let remembered = null;
    try { remembered = localStorage.getItem(VIEW_KEY); } catch { /* the default view */ }
    choose(remembered || "phone");
});
