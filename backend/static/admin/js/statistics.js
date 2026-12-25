/* „Статистика“: the crosshair over the line, the tips over the hours, and „в сайта сега“. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const add = (box, tag, text) => {
        const element = document.createElement(tag);
        element.textContent = text; // titles of posts are written by people
        box.append(element);
        return element;
    };
    const spaced = (value) => String(value).replace(/\B(?=(\d{3})+$)/g, "\u00a0");

    document.querySelectorAll("[data-chart]").forEach((chart) => {
        const plot = chart.querySelector(".st-plot");
        const tip = chart.querySelector(".st-tip");
        const cross = chart.querySelector(".st-cross");
        const points = JSON.parse(chart.querySelector("script").textContent);
        let shown = -1;
        const show = (index) => {
            const point = points[index];
            if (!point) return;
            tip.hidden = cross.hidden = false;
            cross.style.left = `${point.x}%`;
            if (index !== shown) {
                shown = index;
                tip.textContent = "";
                add(tip, "b", spaced(point.value));
                add(tip, "span", point.label);
                if (point.before !== null) add(tip, "span", `Преди: ${spaced(point.before)}`);
                point.posts.forEach((title) => add(tip, "span", `„${title}“`));
            }
            const width = plot.clientWidth, at = (point.x / 100) * width;
            const right = at + 12 + tip.offsetWidth <= width;
            tip.style.left = `${right ? at + 12 : Math.max(0, at - 12 - tip.offsetWidth)}px`;
        };
        const hide = () => { tip.hidden = cross.hidden = true; };
        plot.tabIndex = 0;
        plot.setAttribute("role", "group");
        plot.setAttribute("aria-label", "Графика. Със стрелките се минава по дните.");
        const nearest = (event) => {
            const box = plot.getBoundingClientRect();
            return Math.round(Math.min(Math.max((event.clientX - box.left) / box.width, 0), 1) * (points.length - 1));
        };
        plot.addEventListener("pointermove", (event) => show(nearest(event)));
        plot.addEventListener("pointerdown", (event) => show(nearest(event)));
        plot.addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") hide(); });
        plot.addEventListener("blur", hide);
        plot.addEventListener("keydown", (event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (!step) return;
            event.preventDefault();
            const from = shown < 0 ? (step > 0 ? -1 : points.length) : shown;
            show(Math.min(Math.max(from + step, 0), points.length - 1));
        });
    });

    const heat = document.querySelector(".st-heat");
    if (heat) {
        const tip = document.createElement("div");
        tip.className = "st-tip is-cell";
        tip.hidden = true;
        heat.closest(".st").append(tip);
        const show = (event) => {
            const cell = event.target.closest("td");
            tip.hidden = !cell;
            if (!cell) return;
            tip.textContent = cell.dataset.tip;
            const box = cell.getBoundingClientRect();
            tip.style.left = `${Math.min(Math.max(8, box.left + box.width / 2 - tip.offsetWidth / 2), innerWidth - tip.offsetWidth - 8)}px`;
            tip.style.top = `${box.top - tip.offsetHeight - 6}px`;
        };
        heat.addEventListener("pointerover", show);
        heat.addEventListener("pointerdown", show);
        heat.addEventListener("pointerleave", () => { tip.hidden = true; });
        window.addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });
    }

    document.querySelector("[data-print]")?.addEventListener("click", () => window.print());
    const question = document.querySelector(".st-question");
    question?.addEventListener("submit", () => {
        question.querySelector("button").disabled = true;
        question.querySelector(".st-wait").hidden = false;
    });
    document.querySelectorAll("[data-ask]").forEach((button) => button.addEventListener("click", () => {
        question.elements.question.value = button.dataset.ask;
        question.requestSubmit();
    }));

    const now = document.querySelector("[data-now-url]");
    const live = document.querySelector("[data-live]");
    const drawLive = (state) => {
        live.querySelector("[data-live-now]").textContent = state.now;
        const pages = live.querySelector("[data-live-pages]");
        pages.textContent = "";
        if (!state.pages.length) add(pages, "li", "Никой не чете в момента.").className = "is-empty";
        state.pages.forEach((page) => {
            const row = document.createElement("li");
            add(row, "span", page.name);
            add(row, "b", page.value);
            pages.append(row);
        });
        const box = live.querySelector("[data-live-minutes]");
        const top = Math.max(1, ...state.minutes);
        while (box.children.length < state.minutes.length) box.append(document.createElement("i"));
        state.minutes.forEach((value, index) => {
            box.children[index].style.height = `${(100 * value) / top}%`;
            box.children[index].classList.toggle("is-empty", !value);
            box.children[index].title = `${value}, преди ${state.minutes.length - 1 - index} мин`;
        });
        live.querySelectorAll("[data-city]").forEach((dot) => dot.classList.toggle("is-now", state.cities.includes(dot.dataset.city)));
    };
    if (live) drawLive(JSON.parse(document.getElementById("st-live").textContent));
    const url = now?.dataset.nowUrl || live?.dataset.live;
    if (url) {
        setInterval(async () => {
            if (document.hidden) return;
            try {
                const answer = await fetch(url, { headers: { Accept: "application/json" } });
                if (!answer.ok) return;
                const state = await answer.json();
                if (live) drawLive(state);
                else now.querySelector("b").textContent = state.now;
            } catch { /* the numbers stay until the next try */ }
        }, live ? 10000 : 30000);
    }
});
