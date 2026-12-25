/* The films in „Ръководство“: one plays at a time, and who manages the site can change them. */
(function () {
    "use strict";

    const films = [...document.querySelectorAll(".gv video")];
    films.forEach((film) => film.addEventListener("play", () => films.forEach((other) => other !== film && other.pause())));

    const root = document.getElementById("guide-films");
    if (!root) return;
    const csrf = root.querySelector("[name=csrfmiddlewaretoken]").value;

    async function choose(place, video) {
        const status = place.querySelector("[role=status]");
        const buttons = place.querySelectorAll("button");
        buttons.forEach((button) => { button.disabled = true; });
        status.textContent = "Записвам…";
        try {
            const answer = await fetch(root.dataset.url.replace("tema", place.dataset.guideVideo), {
                method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify({ video }),
            });
            const data = await answer.json().catch(() => ({}));
            if (!answer.ok) throw new Error(data.error || "Не се записа. Опитай пак.");
            if (data.ready === false) {
                status.textContent = "Записано. Видеото още се обработва и ще се появи тук, щом е готово.";
                buttons.forEach((button) => { button.disabled = false; });
                return;
            }
            location.hash = place.closest("details")?.id || "";
            location.reload();
        } catch (error) {
            status.textContent = error instanceof TypeError ? "Няма връзка. Опитай пак." : error.message;
            buttons.forEach((button) => { button.disabled = false; });
        }
    }

    document.addEventListener("click", async (event) => {
        const place = event.target.closest("[data-guide-video]");
        if (!place) return;
        if (event.target.closest("[data-guide-choose]")) {
            const [video] = await window.pickFromLibrary({ kind: "video", many: false, source: root, csrf });
            if (video) choose(place, Number(video.key.slice(1)));
        } else if (event.target.closest("[data-guide-remove]") && window.confirm("Да махна ли видеото от тази тема? То остава в „Медийна библиотека“.")) {
            choose(place, null);
        }
    });
})();
