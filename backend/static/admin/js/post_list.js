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

    // „Бърза промяна“: the form comes from the server, so its checks are in one place.
    const quick = async (address) => {
        const dialog = document.createElement("dialog");
        dialog.className = "pl-quick-dialog";
        dialog.setAttribute("aria-label", "Бърза промяна");
        document.body.append(dialog);
        dialog.addEventListener("close", () => dialog.remove());
        dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
        const load = async (options) => {
            const answer = await fetch(address, options);
            if (answer.status === 204) {
                location.reload();
                return;
            }
            if (answer.status !== 200 && answer.status !== 400) throw new Error();
            dialog.innerHTML = await answer.text();
            dialog.querySelector(".pl-quick-close").addEventListener("click", () => dialog.close());
            dialog.querySelector("form").addEventListener("submit", (event) => {
                event.preventDefault();
                event.submitter.disabled = true;
                load({ method: "POST", body: new FormData(event.target) }).catch(() => {
                    event.submitter.disabled = false;
                    dialog.querySelector(".pl-quick-problem").textContent = "Не се записа. Провери интернета и опитай пак.";
                });
            });
            if (!dialog.open) dialog.showModal();
        };
        await load().catch(() => { dialog.remove(); location.reload(); });
    };
    document.getElementById("result_list")?.addEventListener("click", (event) => {
        const button = event.target.closest("[data-quick]");
        if (button) quick(button.dataset.quick);
    });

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
