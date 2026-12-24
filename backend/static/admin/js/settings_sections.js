/* The site settings: one section at a time, and a search through all of them. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const box = document.getElementById("settings-sections");
    const form = box?.closest("form");
    const sections = [...(form?.querySelectorAll("fieldset.module") || [])]
        .map((element) => ({
            element,
            name: element.querySelector("h2")?.textContent.replace(/\s+/g, " ").trim() || "Други",
            rows: [...element.querySelectorAll(".form-row")],
        }))
        .filter((section) => section.rows.length);
    if (sections.length < 2) {
        return;
    }
    const KEY = "pgknma-settings-section";
    const tabs = box.querySelector(".ss-tabs");
    const input = box.querySelector("input");
    const empty = box.querySelector(".ss-empty");
    const plain = (text) => text.toLocaleLowerCase("bg-BG").replace(/\s+/g, " ");

    sections.forEach((section) => {
        section.texts = section.rows.map((row) => plain(row.textContent));
        section.hasErrors = Boolean(section.element.querySelector(".errorlist li, .errors"));
        section.tab = document.createElement("button");
        section.tab.type = "button";
        section.tab.textContent = section.name;
        section.tab.classList.toggle("has-errors", section.hasErrors);
        section.tab.addEventListener("click", () => {
            input.value = "";
            open(section);
        });
        tabs.append(section.tab);
    });

    let current = sections[0];
    function open(section) {
        current = section;
        sections.forEach((other) => {
            other.element.hidden = other !== section;
            other.rows.forEach((row) => { row.hidden = false; });
            other.tab.setAttribute("aria-pressed", String(other === section));
        });
        empty.hidden = true;
        section.tab.scrollIntoView({ block: "nearest", inline: "nearest" });
        try { sessionStorage.setItem(KEY, section.name); } catch { /* the first one opens next time */ }
    }

    input.addEventListener("input", () => {
        const words = plain(input.value).split(" ").filter(Boolean);
        if (!words.length) {
            open(current);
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
            section.tab.setAttribute("aria-pressed", "false");
            found += here;
        });
        empty.hidden = found > 0;
        empty.textContent = found ? "" : `Няма настройка с „${input.value.trim()}“.`;
    });
    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") event.preventDefault(); // it would save the settings
    });

    box.hidden = false;
    let remembered = null;
    try { remembered = sessionStorage.getItem(KEY); } catch { /* not remembered */ }
    open(sections.find((section) => section.hasErrors) || sections.find((section) => section.name === remembered) || sections[0]);
});
