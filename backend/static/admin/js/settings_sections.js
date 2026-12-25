/*
 * The site settings as on a phone: a menu of sections and one open section, and a search
 * through all of them. On a phone the menu is the first screen and a section opens over it.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const box = document.getElementById("settings-sections");
    const form = box?.closest("form");
    const buttons = [...(box?.querySelectorAll("[data-section]") || [])];
    const all = [...(form?.querySelectorAll("fieldset.module") || [])];
    const sections = all
        .map((element) => ({
            element,
            name: element.querySelector("h2")?.textContent.replace(/\s+/g, " ").trim() || "",
            rows: [...element.querySelectorAll(".form-row")],
        }))
        .map((section) => ({ ...section, button: buttons.find((button) => button.dataset.section === section.name) }))
        .filter((section) => section.button);
    if (sections.length < 2) {
        return;
    }
    // The settings of the AI and the others are one form with two menus. What is not in this one is still
    // sent with it, and is seen only when something in it is wrong.
    all.filter((element) => !sections.some((section) => section.element === element) && element.querySelector("h2")).forEach((element) => {
        element.hidden = !element.querySelector(".errorlist li, .errors");
    });
    const KEY = "pgknma-settings-section";
    const input = box.querySelector("input");
    const empty = box.querySelector(".ss-empty");
    const back = box.querySelector(".ss-back");
    const phone = window.matchMedia("(max-width: 1023px)");
    const plain = (text) => text.toLocaleLowerCase("bg-BG").replace(/\s+/g, " ");
    const remember = (name) => {
        try { sessionStorage.setItem(KEY, name); } catch { /* the first one opens next time */ }
    };

    sections.forEach((section) => {
        section.texts = section.rows.map((row) => plain(row.textContent));
        section.hasErrors = Boolean(section.element.querySelector(".errorlist li, .errors"));
        section.button.classList.toggle("has-errors", section.hasErrors);
        section.button.addEventListener("click", () => {
            input.value = "";
            open(section, true);
            if (phone.matches) window.scrollTo({ top: 0 });
        });
    });

    let current = sections[0];
    /* „menu“: only the list of sections, „section“: one section, „search“: what was found. */
    function show(state) {
        form.dataset.settings = state;
        back.hidden = state !== "section";
    }
    function open(section, chosen) {
        current = section;
        sections.forEach((other) => {
            other.element.hidden = other !== section;
            other.rows.forEach((row) => { row.hidden = false; });
            if (other === section) other.button.setAttribute("aria-current", "true");
            else other.button.removeAttribute("aria-current");
        });
        empty.hidden = true;
        show(chosen ? "section" : "menu");
        remember(chosen ? section.name : "");
    }

    back.addEventListener("click", () => {
        open(current, false);
        current.button.focus();
    });

    input.addEventListener("input", () => {
        const words = plain(input.value).split(" ").filter(Boolean);
        if (!words.length) {
            open(current, false);
            return;
        }
        let found = 0;
        sections.forEach((section) => {
            // The name of the section counts too: „чат“ finds everything about the chat.
            const name = plain(section.name);
            let here = 0;
            section.rows.forEach((row, index) => {
                const fits = words.every((word) => section.texts[index].includes(word) || name.includes(word));
                row.hidden = !fits;
                here += fits;
            });
            section.element.hidden = !here;
            section.button.removeAttribute("aria-current");
            found += here;
        });
        show("search");
        empty.hidden = found > 0;
        empty.textContent = found ? "" : `Няма настройка с „${input.value.trim()}“.`;
    });
    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") event.preventDefault(); // it would save the settings
    });

    box.hidden = false;
    let remembered = null;
    try { remembered = sessionStorage.getItem(KEY); } catch { /* not remembered */ }
    const wrong = sections.find((section) => section.hasErrors);
    const last = sections.find((section) => section.name === remembered);
    // From the search of the admin: /…/change/#id_video_max_mb
    const asked = window.location.hash && document.getElementById(window.location.hash.slice(1))?.closest(".form-row");
    const its = asked && sections.find((section) => section.rows.includes(asked));
    open(wrong || its || last || sections[0], Boolean(wrong || its || last));
    if (its && !wrong) {
        asked.scrollIntoView({ block: "center" });
        asked.classList.add("is-found");
    }
});
