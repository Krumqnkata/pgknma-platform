/* A list as cards or as a table; the server draws the next page in the chosen view (cookie). */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const view = document.querySelector(".pl-view");
    const buttons = [...(view?.querySelectorAll("button") || [])];
    buttons.forEach((button) => button.addEventListener("click", () => {
        const cards = button.dataset.view === "cards";
        document.body.classList.toggle("pl-cards", cards);
        document.getElementById("result_list")?.classList.toggle("ux-labelled", !cards); // the table's look on a phone
        buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
        document.cookie = `${view.dataset.cookie}=${button.dataset.view}; path=/admin/; max-age=31536000; SameSite=Lax`;
    }));

    // Descriptions written right in the list of pictures: Enter goes to the next one.
    const texts = [...document.querySelectorAll("#result_list .field-alt_text textarea")];
    if (!texts.length) return;
    let changed = false;
    texts.forEach((text, index) => {
        text.addEventListener("input", () => { changed = true; });
        text.addEventListener("keydown", (event) => {
            if (event.key !== "Enter" || event.isComposing) return;
            event.preventDefault();
            texts[index + 1]?.focus();
        });
    });
    document.getElementById("changelist-form")?.addEventListener("submit", () => { changed = false; });
    window.addEventListener("beforeunload", (event) => {
        if (changed) event.preventDefault();
    });
});
