/* The name of the chosen timetable is seen before it is sent. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const drop = document.querySelector(".si-drop");
    if (!drop) return;
    const input = drop.querySelector("input");
    const name = drop.querySelector(".si-name");
    input.addEventListener("change", () => {
        const [file] = input.files;
        drop.classList.toggle("is-ready", Boolean(file));
        name.textContent = file ? file.name : "До 2 MB";
    });
    ["dragenter", "dragover"].forEach((type) => drop.addEventListener(type, (event) => {
        event.preventDefault();
        drop.classList.add("is-over");
    }));
    ["dragleave", "drop"].forEach((type) => drop.addEventListener(type, () => drop.classList.remove("is-over")));
    drop.addEventListener("drop", (event) => {
        event.preventDefault();
        if (!event.dataTransfer.files.length) return;
        input.files = event.dataTransfer.files;
        input.dispatchEvent(new Event("change"));
    });
});
