/*
 * Every form of the admin says when something is not saved yet, asks before it is lost and saves
 * with Ctrl + S. Its buttons are in templates/admin/submit_line.html.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const save = document.querySelector('.fr-save [name="_save"]');
    const form = save?.form;
    if (!form) return;
    const state = document.querySelector(".fr-save .fr-state");
    const buttons = [...document.querySelectorAll(".fr-save button[type=submit]")];
    const refused = Boolean(form.querySelector(".errornote, .errorlist"));
    const TECHNICAL = new Set(["csrfmiddlewaretoken", "draft_token", "post_version"]);
    let before = null;
    let dirty = refused;
    let leaving = false;
    let timer;

    const read = () => new URLSearchParams([...new FormData(form)].filter(([name]) => !TECHNICAL.has(name)).map(
        ([name, value]) => [name, value instanceof File ? `${value.name} ${value.size}` : value.replace(/\r\n/g, "\n")],
    )).toString();
    // The scripts of some fields fill them while the page opens, so it is read at the first touch.
    const remember = () => { before ??= read(); };
    const paint = () => { state.textContent = dirty ? "Има незапазени промени" : ""; };
    const check = () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
            remember();
            dirty = refused || read() !== before;
            paint();
        }, 120);
    };

    form.addEventListener("pointerdown", remember, true);
    form.addEventListener("focusin", remember);
    window.addEventListener("load", () => setTimeout(remember, 400));
    ["input", "change", "click", "drop"].forEach((name) => form.addEventListener(name, check)); // „click“: rows that are added and removed
    paint();

    window.addEventListener("submit", (event) => { // the last to hear it, so whoever wanted to stop it already has
        if (event.target !== form || event.defaultPrevented) return;
        if (leaving) {
            event.preventDefault(); // a second press while the first is on its way
            return;
        }
        leaving = true;
        (event.submitter || save).setAttribute("aria-busy", "true");
    });
    window.addEventListener("pageshow", (event) => {
        if (!event.persisted) return;
        leaving = false;
        buttons.forEach((button) => button.removeAttribute("aria-busy"));
    });
    window.addEventListener("beforeunload", (event) => {
        if (dirty && !leaving) event.preventDefault();
    });
    document.addEventListener("keydown", (event) => {
        if (!(event.ctrlKey || event.metaKey) || event.altKey || event.code !== "KeyS") return; // the key, not the letter: Cyrillic, too
        event.preventDefault();
        (buttons.find((button) => button.name === "_continue") || save).click();
    });

    // A new record is ready for writing. On a phone the keyboard would cover it.
    if (!refused && location.pathname.endsWith("/add/") && window.matchMedia("(pointer: fine)").matches && document.activeElement === document.body) {
        [...form.querySelectorAll("input, select, textarea, [contenteditable=true]")].find((field) => field.offsetParent && !field.disabled && !field.closest(".dt-source"))?.focus({ preventScroll: true });
    }

    // After a refused save the first problem is on the screen.
    if (refused) {
        [...form.querySelectorAll(".errorlist")].find((list) => list.offsetParent)?.closest(".field-line, td, fieldset")?.scrollIntoView({ block: "center" });
    }

    /** For the panel on the side (admin_lists.js). */
    window.adminForm = { isDirty: () => dirty && !leaving, forget: () => { leaving = true; } };
});
