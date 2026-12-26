/* The answers of a poll: only one is right, and the chosen picture is seen at once. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const box = document.querySelector(".po");
    if (!box) return;
    box.querySelectorAll("input[type=file]").forEach((input) => {
        input.hasChangeListener = true; // app.js of Unfold would write the name of the file in the first answer
        input.addEventListener("change", () => {
            const [file] = input.files;
            const place = input.closest(".po-picture");
            if (!file) return;
            const image = document.createElement("img");
            image.src = URL.createObjectURL(file);
            image.alt = "";
            place.querySelector("img, .material-symbols-outlined")?.replaceWith(image);
            place.classList.add("is-full");
        });
    });
    box.addEventListener("change", ({ target }) => {
        if (target.name?.endsWith("-is_correct") && target.checked) {
            box.querySelectorAll('input[name$="-is_correct"]').forEach((other) => { other.checked = other === target; });
        }
        if (target.name?.endsWith("-DELETE")) target.closest(".po-row").classList.toggle("is-removed", target.checked);
    });
});
