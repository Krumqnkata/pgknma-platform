/* The rail and the panel of the menu (templates/admin/nav_sidebar.html). */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const frame = document.getElementById("nav-sidebar");
    if (!frame) return;

    // One sign-in with the site (blog/one_login.py): it asks for its own when it sees this. „Изход“ closes both.
    try {
        localStorage.setItem("pgknma-admin-open", "1");
        document.querySelectorAll('form[action$="/logout/"]').forEach((form) => form.addEventListener("submit", () => {
            ["pgknma-admin-open", "accessToken", "refreshToken", "user"].forEach((key) => localStorage.removeItem(key));
        }));
    } catch { /* without storage the site asks for a password of its own */ }
    const areas = [...frame.querySelectorAll(".fr-area")];
    const panels = [...frame.querySelectorAll("[data-panel]")];
    const phone = window.matchMedia("(max-width: 767px)");
    const current = areas.find((area) => area.classList.contains("is-active"))?.dataset.area || "home";
    if (current === "chat") frame.classList.add("is-bare");

    let shown = current;
    const show = (key) => {
        shown = key;
        panels.forEach((panel) => { panel.hidden = panel.dataset.panel !== key; });
        areas.forEach((area) => {
            area.classList.toggle("is-shown", area.dataset.area === key && key !== current);
            if (area.tagName === "BUTTON") area.setAttribute("aria-expanded", String(area.dataset.area === key));
        });
    };
    const panelIsThere = () => getComputedStyle(frame.querySelector(".fr-panel")).display !== "none";
    const leave = () => {
        frame.classList.remove("is-peek");
        show(current);
    };

    areas.filter((area) => area.tagName === "BUTTON").forEach((area) => area.addEventListener("click", () => {
        const key = area.dataset.area;
        const again = shown === key && panelIsThere();
        show(key);
        if (phone.matches || (frame.classList.contains("is-open") && !frame.classList.contains("is-bare"))) return;
        // Without its own place on the page the panel comes over it, and goes away again.
        frame.classList.toggle("is-peek", !again);
    }));
    document.addEventListener("click", (event) => {
        if (frame.classList.contains("is-peek") && !frame.contains(event.target)) leave();
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && frame.classList.contains("is-peek")) leave();
    });

    // What waits inside an area, on its icon: the sum of the numbers in its panel.
    panels.forEach((panel) => {
        const dot = frame.querySelector(`.fr-area[data-area="${panel.dataset.panel}"] .fr-dot`);
        if (!dot) return;
        const count = () => {
            const total = [...panel.querySelectorAll(".sidebar-badge, [data-team-chat-unread-badge]")]
                .reduce((sum, badge) => sum + (parseInt(badge.textContent, 10) || 0), 0);
            dot.hidden = !total;
            dot.textContent = total > 99 ? "99+" : total;
            dot.classList.toggle("is-urgent", panel.dataset.panel === "chat");
        };
        count();
        new MutationObserver(count).observe(panel, { childList: true, subtree: true, characterData: true });
    });

    window.saveShortcutOrder = (list) => {
        const ids = [...list.querySelectorAll("[data-id]")].map((item) => item.dataset.id).join(",");
        const token = document.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
        fetch(frame.dataset.orderUrl, { method: "POST", headers: { "X-CSRFToken": token }, body: new URLSearchParams({ ids }) });
    };
});
