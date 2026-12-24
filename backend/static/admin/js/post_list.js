/* The posts as cards or as a table; the server draws the next page in the chosen view (cookie). */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const buttons = [...document.querySelectorAll(".pl-view button")];
    buttons.forEach((button) => button.addEventListener("click", () => {
        const cards = button.dataset.view === "cards";
        document.body.classList.toggle("pl-cards", cards);
        document.getElementById("result_list")?.classList.toggle("ux-labelled", !cards); // the table's look on a phone
        buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
        document.cookie = `posts_view=${button.dataset.view}; path=/admin/; max-age=31536000; SameSite=Lax`;
    }));
});
