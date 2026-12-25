/* „Sitemap“: the two lists that grow, and the pages of a group that is switched off. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const form = document.getElementById("sitemap-form");
    const list = (name) => form.querySelector(`[data-list="${name}"]`);
    const status = form.querySelector(".se-bar p");
    let dirty = false;
    const changed = () => { dirty = true; if (status) status.textContent = "Има незапазени промени."; };

    const removeButton = (label) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "se-icon";
        button.dataset.remove = "";
        button.title = "Махни";
        button.setAttribute("aria-label", label);
        button.innerHTML = '<span class="material-symbols-outlined" aria-hidden="true">close</span>';
        return button;
    };
    const field = (type, name, value) => Object.assign(document.createElement("input"), { type, name, value });

    const choose = form.querySelector("#sm-post");
    const options = [...form.querySelectorAll("#sm-posts option")];
    const add = () => {
        const found = options.find((option) => option.value === choose.value.trim());
        if (!found) return;
        choose.value = "";
        if (list("hidden_post").querySelector(`input[value="${found.dataset.id}"]`)) return;
        const row = document.createElement("li");
        const name = Object.assign(document.createElement("span"), { textContent: found.value });
        row.append(field("hidden", "hidden_post", found.dataset.id), name, removeButton(`Махни „${found.value}“ от списъка`));
        list("hidden_post").prepend(row);
        changed();
    };
    choose?.addEventListener("input", add);
    choose?.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); add(); } });

    form.querySelector("[data-add-address]")?.addEventListener("click", () => {
        const input = field("text", "extra", "");
        input.maxLength = 200;
        input.placeholder = "/files/pravilnik.pdf";
        input.setAttribute("aria-label", "Адрес");
        const row = document.createElement("li");
        row.append(input, removeButton("Махни адреса"));
        list("extra").append(row);
        input.focus();
    });
    form.addEventListener("click", (event) => {
        const button = event.target.closest("[data-remove]");
        if (!button) return;
        button.closest("li").remove();
        changed();
    });

    // With „Страници на екипа“ off, the switch of one such page changes nothing.
    const group = form.querySelector("[name=own]");
    const paint = () => form.querySelectorAll('[data-group="own"]').forEach((row) => { row.classList.toggle("is-off", !group.checked); });
    group.addEventListener("change", paint);
    paint();

    form.addEventListener("input", (event) => { if (event.target !== choose) changed(); });
    form.addEventListener("submit", () => { dirty = false; });
    window.addEventListener("beforeunload", (event) => { if (dirty) event.preventDefault(); });
});
