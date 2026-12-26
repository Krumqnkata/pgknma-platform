/*
 * „Преглед един по един“ (templates/admin/review.html): one card, a decision, the next card. The same
 * card alone is the page of a comment, song, meme or letter (review_form.html).
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const page = document.querySelector(".rv");
    if (!page) return;

    // The song is loaded only when somebody wants to hear it. YouTube refuses to play without the name of the site.
    page.addEventListener("click", ({ target }) => {
        const cover = target.closest(".rv-video");
        if (!cover) return;
        const player = document.createElement("iframe");
        Object.assign(player, { src: cover.dataset.embed, title: cover.dataset.title, allow: "autoplay; encrypted-media; fullscreen", referrerPolicy: "strict-origin-when-cross-origin" });
        player.className = "rv-player";
        cover.replaceWith(player);
    });
    const stopSound = (card) => card.querySelectorAll("iframe").forEach((frame) => { frame.src = frame.src; });
    const fields = (button) => (button.name ? [[button.name, button.value]] : []);
    /** What goes with a refusal; nothing for the other buttons, and null when the person has changed their mind. */
    async function because(button) {
        if (!button.dataset.why) return [];
        const reason = await window.adminUndo.why(button);
        return reason === null ? null : [["reason", reason]];
    }

    // ---------- One record ----------

    if (page.classList.contains("is-single")) {
        page.addEventListener("click", async (event) => {
            const button = event.target.closest("button[formaction]");
            if (!button) return;
            event.preventDefault();
            const reason = await because(button);
            if (!reason) return;
            const card = page.querySelector(".rv-card");
            const task = { text: button.dataset.done, url: button.formAction, fields: [...fields(button), ...reason] };
            if (button.name === "post") { // deleted: there is nothing more to see here
                if (window.adminSide) window.adminSide.remove(task);
                else window.adminUndo.pass(task, page.dataset.list);
                return;
            }
            card.classList.add("is-decided");
            const back = () => card.classList.remove("is-decided");
            if (window.adminSide) {
                window.adminSide.decide(task, back);
                return;
            }
            window.adminUndo.later({
                ...task, back, failed: back, done: (html) => {
                    const fresh = new DOMParser().parseFromString(html, "text/html").querySelector(".rv-card");
                    if (fresh) card.replaceWith(fresh);
                },
            });
        });
        return;
    }

    // ---------- The queue ----------

    const box = page.querySelector(".rv-queue");
    const end = page.querySelector(".rv-done");
    const keys = page.querySelector(".rv-keys");
    const queue = [...box.querySelectorAll(".rv-card")];
    const seen = new Set(queue.map((card) => card.dataset.id));
    const chosen = new URLSearchParams(location.search).get("kind");
    let left = Number(page.dataset.left);

    const count = (kind, step) => {
        left += step;
        [kind, "all"].forEach((name) => {
            const place = page.querySelector(`[data-count="${name}"]`);
            if (place) place.textContent = Math.max(0, Number(place.textContent) + step);
        });
    };

    function show(focus = true) {
        const [card] = queue;
        box.querySelectorAll(".rv-card").forEach((other) => {
            if (!other.hidden && other !== card) stopSound(other);
            other.hidden = other !== card;
        });
        end.hidden = Boolean(card) || left > 0;
        if (keys) keys.hidden = !card;
        if (!card && left > 0) { // more of them wait than fit on the page
            window.adminUndo.flush().then(() => location.reload());
            return;
        }
        card?.querySelector(".is-skip")?.toggleAttribute("hidden", queue.length < 2);
        if (focus) {
            (card || end).focus({ preventScroll: true });
            window.scrollTo({ top: 0 });
        }
    }

    function leave(card, side) {
        const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const go = () => {
            queue.splice(queue.indexOf(card), 1);
            show();
        };
        if (still || !card.animate) return go();
        box.inert = true;
        card.animate({ transform: `translateX(${side * 3}rem) rotate(${side * 1.5}deg)`, opacity: 0 }, { duration: 170, easing: "ease-in" }).finished.finally(() => {
            box.inert = false;
            go();
        });
    }

    page.addEventListener("click", (event) => {
        const button = event.target.closest(".rv-btn");
        if (!button) return;
        const card = button.closest(".rv-card");
        if (button.classList.contains("is-skip")) {
            queue.push(queue.shift());
            show();
            return;
        }
        if (button.classList.contains("is-answer")) {
            card.classList.add("is-answered"); // the letter program opens; what is left is „Готово“
            return;
        }
        event.preventDefault();
        const again = () => {
            count(card.dataset.kind, 1);
            queue.unshift(card);
            show();
        };
        because(button).then((reason) => {
            if (!reason) return;
            count(card.dataset.kind, -1);
            window.adminUndo.later({
                text: button.dataset.done, url: button.formAction, fields: [...fields(button), ...reason], json: true, back: again, failed: again,
                refused: () => setTimeout(() => location.reload(), 4000), // it was changed meanwhile, so the card has to be read again
            });
            leave(card, button.classList.contains("is-no") ? -1 : 1);
        });
    });

    document.addEventListener("keydown", (event) => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.repeat || document.querySelector("dialog[open]") || event.target.closest?.("input, textarea, select, [contenteditable=true]")) return;
        const letter = event.code === "ArrowRight" ? "s" : event.code.replace("Key", "").toLowerCase(); // the key, not the letter: Cyrillic, too
        const button = queue[0]?.querySelector(`.rv-btn[data-key="${letter}"]:not([hidden])`);
        if (!button || box.inert) return;
        event.preventDefault();
        button.click();
    });

    // What somebody sends now comes at the end of the queue by itself.
    let newest = null;
    setInterval(async () => {
        if (document.visibilityState !== "visible") return;
        try {
            const answer = await fetch(page.dataset.waitingUrl, { headers: { Accept: "application/json" } });
            const state = JSON.stringify(Object.entries(await answer.json()).map(([kind, { newest: last }]) => [kind, last]));
            const isNew = newest !== null && newest !== state;
            newest = state;
            if (!isNew) return;
            const html = await (await fetch(location.href)).text();
            new DOMParser().parseFromString(html, "text/html").querySelectorAll(".rv-card").forEach((card) => {
                if (seen.has(card.dataset.id) || (chosen && card.dataset.kind !== chosen)) return;
                seen.add(card.dataset.id);
                card.hidden = true;
                box.append(card);
                queue.push(card);
                count(card.dataset.kind, 1);
            });
            show(false);
        } catch { /* no connection for a moment: the next time */ }
    }, 20000);

    page.querySelector('.rv-tabs [aria-current="page"]').scrollIntoView({ block: "nearest", inline: "center" });
    show(false);
});
