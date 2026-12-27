/*
 * The letters of the site next to the form with their words. It talks with the form as the pages of the
 * site do (site_preview.js, frontend/src/lib/preview-frame.ts), but the server puts the letters together.
 */
(() => {
    "use strict";

    const NAME = "site-preview";
    const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
    const frames = [...document.querySelectorAll("iframe")];

    /** A letter is as long as it is: nothing scrolls inside. */
    const fit = (frame) => { frame.style.height = `${frame.contentDocument.documentElement.scrollHeight}px`; };
    frames.forEach((frame) => {
        frame.addEventListener("load", () => fit(frame));
        if (frame.contentDocument?.readyState === "complete") fit(frame);
    });
    window.addEventListener("resize", () => frames.forEach(fit));

    let asked = 0;
    async function show(words) {
        const mine = asked += 1;
        const answer = await fetch(document.body.dataset.url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(words) });
        if (!answer.ok || mine !== asked) return; // something newer is on its way
        (await answer.json()).letters.forEach(({ key, subject, html }) => {
            const letter = document.getElementById(`letter-${key}`);
            const frame = letter.querySelector("iframe");
            letter.querySelector("[data-subject]").textContent = subject;
            if (frame.srcdoc !== html) frame.srcdoc = html;
        });
    }

    function look(place) {
        const [, key] = /^mail\/(.+)_(?:subject|title|text|button)$/.exec(place) || [];
        const letter = key && document.getElementById(`letter-${key}`);
        document.querySelectorAll(".is-here").forEach((other) => other.classList.toggle("is-here", other === letter));
        if (!letter) return;
        letter.classList.add("is-here");
        letter.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    window.addEventListener("message", ({ origin, source, data }) => {
        if (origin !== window.location.origin || source !== window.parent || data?.to !== NAME) return;
        if (data.kind === "content" && data.documents?.mail) show(data.documents.mail).catch(() => {});
        if (data.kind === "look") look(data.place);
    });
    if (window.parent !== window) window.parent.postMessage({ from: NAME, kind: "content" }, window.location.origin);
})();
