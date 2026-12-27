/* „Готова ли е?“: what is missing before a post goes out. It advises and never forbids. */
window.addEventListener("load", () => {
    "use strict";

    const panel = document.getElementById("post-preview");
    const form = document.getElementById("posts_form");
    const check = document.getElementById("post-check");
    if (!panel || !form || !check) {
        return;
    }
    const list = check.querySelector("ul");
    const summary = check.querySelector(".pc-summary");
    const outcome = document.getElementById("pc-outcome");
    const dialog = document.getElementById("post-check-dialog");
    const MIN_WORDS = 30;
    const field = (name) => form.querySelector(`[name="${name}"]`);
    const value = (name) => field(name)?.value.trim() || "";
    const editor = () => field("content")?.textEditor;
    const words = (text) => text.split(/\s+/).filter(Boolean).length;

    function openTab(name) {
        [...document.querySelectorAll("nav > a")].find((link) => link.textContent.trim() === name)?.click();
    }
    /* Opens the tab, then puts the cursor in the field. */
    const goTo = (tab, target) => () => {
        if (panel.classList.contains("is-open")) panel.querySelector(".pp-close").click();
        openTab(tab);
        setTimeout(() => {
            const element = typeof target === "function" ? target() : target;
            element?.scrollIntoView?.({ block: "center" });
            element?.focus?.();
        }, 60);
    };

    function items() {
        const text = value("content");
        const count = words(text);
        const hasBanner = field("banner")?.files?.length || (panel.dataset.banner && !field("banner-clear")?.checked);
        const topic = [...form.querySelectorAll("input[name=categories]:checked")]
            .some((box) => box.value !== panel.dataset.generalCategory);
        const gallery = window.postGallery;
        const undescribed = gallery?.missing() || 0;
        const byHand = value("ai_summary");
        return [
            { ok: value("title"), done: "Заглавие", missing: "Няма заглавие", go: goTo("Основно", field("title")) },
            { ok: value("hook"), done: "Кратко въведение", missing: "Няма кратко въведение", go: goTo("Основно", field("hook")) },
            {
                ok: count >= MIN_WORDS,
                done: `Текст: ${count} думи`,
                missing: count ? `Текстът е много кратък: ${count === 1 ? "1 дума" : `${count} думи`}` : "Няма текст",
                go: goTo("Основно", () => editor() || field("content")),
            },
            { ok: topic, done: "Категория", missing: "Няма категория, освен „Общи“", go: goTo("Основно", field("categories")) },
            {
                ok: hasBanner,
                done: "Корица",
                missing: "Няма корица: в новините ще излезе логото",
                go: goTo("Снимки и файлове", () => field("banner")?.closest(".form-row, .field-row")?.querySelector("button, input:not([type=file])") || field("banner")),
            },
            gallery?.count() && {
                ok: !undescribed,
                done: "Описания на снимките",
                missing: `Снимки без описание: ${undescribed} от ${gallery.count()}`,
                go() {
                    goTo("Снимки и файлове", document.querySelector(".gg"))();
                    setTimeout(() => gallery.editFirstMissing(), 120);
                },
            },
            field("ai_summary") && {
                ok: byHand || panel.dataset.aiSummary,
                done: byHand ? "Резюме, написано от теб" : "Резюме: ИИ ще го напише след публикуването",
                missing: "Няма резюме, а ИИ резюметата са изключени",
                go: goTo("ИИ резюме", field("ai_summary")),
            },
        ].filter(Boolean);
    }

    /* What pressing „Запази“ will do now. */
    function result() {
        if (!field("published")?.checked) return "Ще се запише като чернова. За да излезе, отбележи „Публикувана“.";
        if (panel.dataset.waits) return "Ще чака одобрение. Дотогава на сайта остава досегашната версия.";
        const allowed = field("allowed") ? field("allowed").checked : Boolean(panel.dataset.allowed);
        if (!allowed) return "Ще чака одобрение, преди да излезе на сайта.";
        const [day, month, year] = value("published_at_0").split(".").map(Number);
        const [hour = 0, minute = 0] = value("published_at_1").split(":").map(Number);
        const moment = year ? new Date(year, month - 1, day, hour, minute) : null;
        return moment && moment > new Date()
            ? `Ще излезе на ${moment.toLocaleString("bg-BG", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}.`
            : "Вижда се на сайта веднага след записа.";
    }

    const icon = (name) => {
        const element = document.createElement("span");
        element.className = "material-symbols-outlined";
        element.setAttribute("aria-hidden", "true");
        element.textContent = name;
        return element;
    };

    function row(item) {
        const element = document.createElement("li");
        element.className = item.ok ? "is-ok" : "is-missing";
        const button = document.createElement("button");
        button.type = "button";
        button.append(icon(item.ok ? "check_circle" : "error"), document.createTextNode(item.ok ? item.done : item.missing));
        button.addEventListener("click", () => {
            if (dialog.open) dialog.close();
            check.open = false;
            item.go();
        });
        element.append(button);
        return element;
    }

    let missing = [];
    function draw() {
        const all = items();
        missing = all.filter((item) => !item.ok);
        summary.replaceChildren(
            icon(missing.length ? "error" : "check_circle"),
            document.createTextNode(missing.length ? `Готови ${all.length - missing.length} от ${all.length}` : "Готова е за публикуване"),
        );
        check.classList.toggle("is-ready", !missing.length);
        list.replaceChildren(...all.map(row));
        outcome.textContent = result();
    }

    let timer;
    const soon = () => {
        clearTimeout(timer);
        timer = setTimeout(draw, 200);
    };
    form.addEventListener("input", soon);
    form.addEventListener("change", soon);
    draw();

    // Before it goes out for the first time: one question if something is missing.
    let sure = false;
    let pressed = null;
    form.addEventListener("submit", (event) => {
        draw();
        if (sure || !missing.length || panel.dataset.published || !field("published")?.checked) {
            return;
        }
        event.preventDefault();
        pressed = event.submitter;
        dialog.querySelector("ul").replaceChildren(...missing.map(row));
        dialog.showModal();
        dialog.querySelector(".pc-fix").focus();
    });
    dialog.querySelector(".pc-fix").addEventListener("click", () => {
        dialog.close();
        missing[0]?.go();
    });
    dialog.querySelector(".pc-send").addEventListener("click", () => {
        dialog.close();
        sure = true;
        form.requestSubmit(pressed || undefined);
    });
});
