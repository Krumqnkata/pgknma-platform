/* What is in the form of an event, a poll, a notice, a mission, a badge or a reward, for the site next to it (site_preview.js). */
window.addEventListener("load", () => {
    "use strict";

    const panel = document.getElementById("record-preview");
    const form = document.getElementById(panel?.dataset.form);
    if (!panel || !form) return;
    const kind = panel.dataset.kind;
    const extra = JSON.parse(document.getElementById("preview-data").textContent);
    const text = (name) => (form.elements[name]?.value ?? "").trim();
    const number = (name) => Number(text(name)) || 0;
    const now = new Date().toISOString();

    const pictures = new Map();
    /** The chosen file, the saved one, or nothing after „Изчисти“. */
    const picture = (name, saved) => {
        const [file] = form.querySelector(`input[type=file][name="${name}"]`)?.files || [];
        if (file) {
            if (!pictures.has(file)) pictures.set(file, URL.createObjectURL(file));
            return pictures.get(file);
        }
        return form.querySelector(`input[name="${name}-clear"]`)?.checked ? null : saved || null;
    };
    const moment = (name) => {
        const [day, month, year] = text(`${name}_0`).split(/[.\-/]/).map(Number);
        const [hour = 0, minute = 0] = text(`${name}_1`).split(":").map(Number);
        const found = new Date(year, month - 1, day, hour, minute);
        return Number.isNaN(found.getTime()) ? null : found.toISOString();
    };

    const read = {
        event: () => ({
            id: 0, title: text("title") || "Име на събитието", start_datetime: moment("start_datetime") || now, end_datetime: moment("end_datetime"),
            location: text("location") || "Къде", category: text("category"), description: text("description"), attendees_text: text("attendees_text"),
            published: true, created_at: now, cancelled: Boolean(form.elements.cancelled?.checked), post: null,
        }),
        poll: () => {
            const options = [];
            for (let index = 0; form.elements[`options-${index}-text`]; index += 1) {
                const answer = text(`options-${index}-text`);
                if (!answer || form.elements[`options-${index}-DELETE`]?.checked) continue;
                options.push({ id: index + 1, key: "abcd"[options.length], text: answer, image_url: picture(`options-${index}-image`, extra.options?.[text(`options-${index}-id`)]) });
            }
            return {
                id: 0, title: text("title") || "Въпросът", subtitle: text("subtitle"), task_description: form.elements.task_description?.value || "", image_url: picture("image", extra.image),
                options: options.length ? options : ["Първи отговор", "Втори отговор"].map((answer, index) => ({ id: index + 1, key: "ab"[index], text: answer, image_url: null })),
            };
        },
        notification: () => {
            const words = form.elements.text?.value || "";
            return {
                id: 0, category: "general", text: words, html_text: (words.trim() || "Тук ще се появи текстът.").split(/\r?\n/).join("  \n"), action_url: text("action_url"),
                enabled: true, created_at: extra.created_at || now, is_gamification: false,
            };
        },
        mission: () => {
            let goals = [];
            try { goals = JSON.parse(text("requirements") || "[]"); } catch { /* it is being written by hand */ }
            return {
                slug: "", title: text("title") || "Име на мисията", description: text("description"), start_date: moment("start_date") || now, end_date: moment("end_date") || now,
                reward_points: number("reward_points"), progress_percent: 0,
                requirements: goals.map((goal, index) => ({ key: goal.key || String(index), label: goal.label || "Какво трябва да се направи", current: 0, target: goal.target || 1, complete: false })),
            };
        },
        badge: () => {
            const target = Math.max(1, number("condition_target"));
            const action = extra.actions?.[text("condition_action")];
            // The words are the same as in blog/gamification/catalog.py.
            const conditions = {
                action_count: action ? `${action}: ${target} ${target === 1 ? "действие" : "действия"} с начислени точки.` : "Избери кое действие се брои.",
                active_days: `Активност с начислени точки в ${target} ${target === 1 ? "ден" : "различни дни"}.`,
                total_points: `Достигни общо ${target} точки.`,
            };
            return {
                slug: "", title: text("title") || "Име на значката", description: text("description"), icon: text("icon"), rarity: text("rarity") || "common",
                points_reward: number("points_reward"), ends_at: moment("ends_at"), condition: conditions[text("condition_type")] || "Присъжда се от екипа според описанието на значката.",
            };
        },
        reward: () => ({
            key: "", title: text("title") || "Име на наградата", kind: text("kind") || "avatar_frame", badges: extra.badges || [],
            config: { color: text("visual_color"), secondary_color: text("secondary_color"), style: text("effect_style"), text: text("display_text"), icon: text("display_icon") },
        }),
    }[kind];

    const preview = window.sitePreview(panel, {
        path: "/preview/draft", views: { phone: 375, computer: 900 }, read: (asked) => (asked === "record" ? { type: kind, record: read() } : null),
    });

    // Fields that have a meaning only for some choices.
    const rules = Object.entries(JSON.parse(document.getElementById("show-when").textContent));
    const arrange = () => rules.forEach(([name, [other, values]]) => {
        const row = form.querySelector(`.form-row:has([name="${name}"]) .field-line:has([name="${name}"])`) || form.querySelector(`[name="${name}"]`)?.closest(".field-line");
        if (row) row.hidden = !values.includes(text(other));
    });
    const changed = () => { arrange(); preview.update(); };
    ["input", "change", "click"].forEach((name) => form.addEventListener(name, changed));
    arrange();
});
