/* The answers of a poll: only one is right, and the chosen picture is seen at once. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const box = document.querySelector(".po");
    if (!box) return;
    box.querySelectorAll("input[type=file]").forEach((input) => {
        input.hasChangeListener = true; // app.js of Unfold would write the name of the file in the first answer
        input.addEventListener("change", async () => {
            const [file] = input.files;
            const place = input.closest(".po-picture");
            if (!file) return;
            place.classList.add("is-full");
            // Drawn small: the photo of a phone is thousands of pixels wide, the box is 42.
            const small = await createImageBitmap(file, { resizeWidth: 168 }).catch(() => null);
            if (!small) return; // the server says what is wrong with the file
            const picture = document.createElement("canvas");
            [picture.width, picture.height] = [small.width, small.height];
            picture.getContext("bitmaprenderer").transferFromImageBitmap(small);
            place.querySelector("img, canvas, .material-symbols-outlined")?.replaceWith(picture);
        });
    });
    box.addEventListener("change", ({ target }) => {
        if (target.name?.endsWith("-is_correct") && target.checked) {
            box.querySelectorAll('input[name$="-is_correct"]').forEach((other) => { other.checked = other === target; });
        }
        if (target.name?.endsWith("-DELETE")) target.closest(".po-row").classList.toggle("is-removed", target.checked);
    });
});
