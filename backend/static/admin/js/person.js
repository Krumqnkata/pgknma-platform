/* The page of a person (templates/admin/_person.html): „Общо“ or „Данни и роли“, and the small windows. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const tabs = [...document.querySelectorAll(".pe-tabs [data-tab]")];
    if (!tabs.length) return;
    const open = (name) => {
        document.body.classList.toggle("is-overview", name === "overview");
        tabs.forEach((tab) => {
            const on = tab.dataset.tab === name;
            tab.setAttribute("aria-selected", String(on));
            tab.tabIndex = on ? 0 : -1;
        });
    };
    tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => open(tab.dataset.tab));
        tab.addEventListener("keydown", (event) => {
            if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
            const next = tabs[(index + 1) % tabs.length];
            next.click();
            next.focus();
        });
    });
    // „Запази и остани тук“ comes back to the same part.
    const KEY = "pgknma-person-data";
    document.getElementById("user_form")?.addEventListener("submit", () => sessionStorage.setItem(KEY, location.pathname));
    const isSaved = sessionStorage.getItem(KEY) === location.pathname;
    sessionStorage.removeItem(KEY);
    open(isSaved || !document.body.classList.contains("is-overview") ? "data" : "overview");

    document.querySelectorAll("[data-open]").forEach((button) => button.addEventListener("click", () => {
        const dialog = document.getElementById(button.dataset.open);
        dialog.showModal();
        dialog.querySelector("input:not([type=hidden]), select")?.focus();
    }));
    document.querySelectorAll(".pe-dialog").forEach((dialog) => dialog.addEventListener("click", (event) => {
        if (event.target === dialog || event.target.closest("[data-close]")) dialog.close();
    }));
});
