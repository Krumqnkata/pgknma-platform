/* The content calendar: the dialog of an item and moving it to another day. */
(function () {
    "use strict";

    const root = document.getElementById("content-calendar");
    if (!root) {
        return;
    }
    const dialog = document.getElementById("cc-dialog");
    const form = dialog.querySelector(".cc-move");
    const errorText = dialog.querySelector(".cc-error");
    const toast = document.getElementById("cc-toast");
    const token = root.querySelector("[name=csrfmiddlewaretoken]").value;
    const DONE_KEY = "pgknma-content-calendar-done";
    let current = null;

    function showToast(text) {
        toast.textContent = text;
        toast.hidden = false;
        clearTimeout(showToast.timer);
        showToast.timer = setTimeout(() => { toast.hidden = true; }, 5000);
    }

    function showError(text) {
        errorText.textContent = text;
        errorText.hidden = !text;
    }

    async function move(item, day, time, publish) {
        let response;
        try {
            response = await fetch(root.dataset.moveUrl, {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": token },
                body: JSON.stringify({ kind: item.kind, id: item.id, day, time, publish }),
            });
        } catch {
            throw new Error("Няма връзка със сайта. Проверете интернета и опитайте пак.");
        }
        const answer = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(answer.error || "Датата не се запази. Презаредете страницата и опитайте пак.");
        }
        return answer;
    }

    /** The page shows the new state; the message waits for it. */
    function reload(item, answer) {
        const [year, month, day] = answer.day.split("-");
        const state = item.kind === "post" ? ` (${answer.status_label.toLowerCase()})` : "";
        try {
            sessionStorage.setItem(DONE_KEY, `Преместено за ${day}.${month}.${year} в ${answer.time}${state}.`);
        } catch { /* only the message is lost */ }
        const url = new URL(window.location.href);
        if (!url.searchParams.has("view")) {
            url.searchParams.set("month", `${year}-${month}`);
        }
        if (url.href === window.location.href) {
            window.location.reload();
        } else {
            window.location.assign(url);
        }
    }

    function open(button, day) {
        const item = button.dataset;
        current = item;
        const cover = dialog.querySelector(".cc-dialog-cover");
        cover.hidden = !item.cover;
        if (item.cover) {
            cover.src = item.cover;
        } else {
            cover.removeAttribute("src");
        }
        dialog.querySelector(".cc-dialog-status").textContent = item.statusLabel;
        dialog.querySelector("h2").textContent = item.title;
        dialog.querySelector(".cc-dialog-when").textContent = item.when;
        dialog.querySelector(".cc-edit").href = item.edit;
        const site = dialog.querySelector(".cc-site");
        site.hidden = !item.site;
        site.href = item.site || "#";

        form.hidden = !("movable" in item);
        form.day.min = root.dataset.today;
        const hasDate = item.when !== "Без дата";
        form.day.value = day || (hasDate && item.day >= root.dataset.today ? item.day : "");
        form.time.value = hasDate ? item.time : "10:00";
        const isDraft = item.kind === "post" && item.status === "draft";
        form.querySelector(".cc-publish").hidden = !isDraft;
        form.publish.checked = isDraft;
        showError("");
        dialog.showModal();
    }

    // A cover that does not load gives its place to the title.
    const withoutCover = (image) => {
        image.closest(".cc-item")?.classList.add("no-cover");
        image.remove();
    };
    root.querySelectorAll(".cc-item img").forEach((image) => {
        if (image.complete && image.src && !image.naturalWidth && image.loading !== "lazy") {
            withoutCover(image);
        }
        image.addEventListener("error", () => withoutCover(image));
    });

    root.addEventListener("click", (event) => {
        const button = event.target.closest(".cc-item");
        if (button) {
            open(button);
        }
    });

    dialog.querySelector(".cc-dialog-cover").addEventListener("error", (event) => { event.target.hidden = true; });

    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const submit = form.querySelector("button[type=submit]");
        submit.disabled = true;
        showError("");
        try {
            reload(current, await move(current, form.day.value, form.time.value, form.publish.checked));
        } catch (error) {
            showError(error.message);
            submit.disabled = false;
        }
    });

    // ---------- Dragging ----------
    let dragged = null;

    const dayUnder = (event) => {
        const day = event.target.closest?.(".cc-day");
        return dragged && day && day.dataset.day >= root.dataset.today ? day : null;
    };
    const clearTarget = () => root.querySelectorAll(".is-target").forEach((day) => day.classList.remove("is-target"));

    root.addEventListener("dragstart", (event) => {
        dragged = event.target.closest("[data-movable]");
        if (!dragged) {
            return;
        }
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", dragged.dataset.title);
        dragged.classList.add("is-moving");
        root.classList.add("is-dragging");
    });

    root.addEventListener("dragover", (event) => {
        const day = dayUnder(event);
        clearTarget();
        if (day) {
            event.preventDefault();
            day.classList.add("is-target");
        }
    });

    root.addEventListener("dragend", () => {
        clearTarget();
        root.classList.remove("is-dragging");
        dragged?.classList.remove("is-moving");
        dragged = null;
    });

    root.addEventListener("drop", async (event) => {
        const day = dayUnder(event);
        if (!day) {
            return;
        }
        event.preventDefault();
        const button = dragged;
        const item = button.dataset;
        if (item.day === day.dataset.day && item.status !== "draft") {
            return;
        }
        // A draft needs one more answer: to come out by itself or to stay a draft.
        if (item.kind === "post" && item.status === "draft") {
            open(button, day.dataset.day);
            return;
        }
        try {
            reload(item, await move(item, day.dataset.day, item.time, false));
        } catch (error) {
            showToast(error.message);
        }
    });

    try {
        const done = sessionStorage.getItem(DONE_KEY);
        if (done) {
            sessionStorage.removeItem(DONE_KEY);
            showToast(done);
        }
    } catch { /* no storage, no message */ }
})();
