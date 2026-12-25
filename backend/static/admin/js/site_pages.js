/* „Страници“: the search and the three buttons over the list. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const input = document.querySelector(".sp-search input");
    const buttons = [...document.querySelectorAll(".sp-filters button")];
    const rows = [...document.querySelectorAll(".sp-list > li")].map((row) => ({ row, text: row.querySelector(".sp-name").textContent.toLocaleLowerCase("bg-BG") }));
    const none = document.querySelector(".sp-none");
    let shown = "";

    const filter = () => {
        const words = input.value.toLocaleLowerCase("bg-BG").trim();
        rows.forEach(({ row, text }) => { row.hidden = !text.includes(words) || (shown !== "" && !row.dataset[shown]); });
        none.hidden = rows.some(({ row }) => !row.hidden);
    };
    input.addEventListener("input", filter);
    buttons.forEach((button) => button.addEventListener("click", () => {
        shown = button.dataset.show;
        buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
        filter();
    }));
});
