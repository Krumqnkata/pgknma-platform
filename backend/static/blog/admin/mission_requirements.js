/*
 * What has to be done in a mission: an action, how many times, and the words for the people. The
 * field holds JSON. Its key is made here from the action, because nobody should have to think of one.
 */
(() => {
    "use strict";

    const ACTIONS = {
        post_read: ["Прочетена публикация", (count) => (count === 1 ? "Прочети една публикация" : `Прочети ${count} различни публикации`)],
        poll_vote: ["Гласуване в анкета", (count) => (count === 1 ? "Гласувай в анкетата" : `Гласувай в ${count} анкети`)],
        calendar_visit: ["Посещение на училищния календар", (count) => (count === 1 ? "Посети училищния календар" : `Посети училищния календар в ${count} различни дни`)],
        comment: ["Публикуван коментар", (count) => (count === 1 ? "Остави коментар" : `Остави ${count} коментара`)],
    };

    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        if (tag === "button") node.type = "button";
        return node;
    };
    const icon = (name) => {
        const node = element("span", "material-symbols-outlined", name);
        node.setAttribute("aria-hidden", "true");
        return node;
    };

    function setup(textarea) {
        if (textarea.dataset.missionRequirementsReady) return;
        let rows;
        try {
            rows = JSON.parse(textarea.value || "[]") || [];
        } catch {
            return; // somebody has written it by hand: it stays as text
        }
        if (!Array.isArray(rows)) return;
        textarea.dataset.missionRequirementsReady = "true";
        textarea.hidden = true;

        const list = element("div", "mq-list");
        const add = element("button", "mq-add");
        add.append(icon("add"), "Добави условие");
        const box = element("div", "mq");
        box.append(list, add);
        textarea.after(box);

        const sync = () => {
            textarea.value = JSON.stringify(rows);
            textarea.dispatchEvent(new Event("input", { bubbles: true }));
        };
        const newKey = (action) => {
            const taken = new Set(rows.map(({ key }) => key));
            let key = action;
            for (let number = 2; taken.has(key); number += 1) key = `${action}_${number}`;
            return key;
        };
        const words = (row) => ACTIONS[row.action]?.[1](row.target) || "";

        function draw(row, index) {
            const card = element("div", "mq-row");
            const action = element("select");
            action.setAttribute("aria-label", `Условие ${index + 1}: какво се прави`);
            if (!ACTIONS[row.action]) action.append(new Option(row.action || "Избери действие", row.action || "", true, true));
            Object.entries(ACTIONS).forEach(([value, [name]]) => action.append(new Option(name, value, false, row.action === value)));
            const count = element("input");
            Object.assign(count, { type: "number", min: "1", max: "10000", value: String(row.target || 1) });
            count.setAttribute("aria-label", `Условие ${index + 1}: колко пъти`);
            const label = element("input");
            Object.assign(label, { type: "text", value: row.label || "", placeholder: "Какво пише за хората" });
            label.setAttribute("aria-label", `Условие ${index + 1}: какво пише за хората`);
            const remove = element("button", "mq-remove");
            remove.append(icon("close"));
            remove.setAttribute("aria-label", `Махни условие ${index + 1}`);
            remove.title = "Махни";

            // The words follow the choice until somebody writes their own.
            let own = Boolean(row.label) && row.label !== words(row);
            const change = () => {
                row.action = action.value;
                row.target = Math.max(1, Number(count.value) || 1);
                if (!row.key && row.action) row.key = newKey(row.action);
                if (!own) label.value = row.label = words(row);
                sync();
            };
            action.addEventListener("change", change);
            count.addEventListener("input", change);
            label.addEventListener("input", () => {
                own = Boolean(label.value.trim());
                row.label = label.value;
                sync();
            });
            remove.addEventListener("click", () => {
                rows.splice(index, 1);
                sync();
                render();
                add.focus();
            });
            const times = element("span", "mq-times", "пъти");
            card.append(action, count, times, remove, label);
            return card;
        }

        function render() {
            list.replaceChildren(...rows.map(draw));
            if (!rows.length) list.append(element("p", "mq-empty", "Още няма условия. Мисията иска поне едно."));
        }

        add.addEventListener("click", () => {
            rows.push({ key: "", label: "", action: "", target: 1 });
            render();
            list.lastElementChild.querySelector("select").focus();
        });
        render();
    }

    const setupAll = () => document.querySelectorAll('[data-mission-requirements-input="true"]').forEach(setup);
    document.addEventListener("DOMContentLoaded", setupAll);
    setupAll();
})();
