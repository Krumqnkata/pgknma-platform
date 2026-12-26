/*
 * One field for a day and its hour, instead of Django's two with a calendar and a clock each.
 * Those two stay in the form, out of sight, and get what is chosen here; the server knows of no change.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    if (!document.querySelector(".vDateField")) return;
    const two = (number) => String(number).padStart(2, "0");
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

    /** „12.02.2027“ or „2027-02-12“. */
    const toDay = (text) => {
        const [first, second, third] = text.trim().split(/[.\-/]/).map(Number);
        if (!first || !second || !third) return null;
        const [year, date] = first > 31 ? [first, third] : [third, first];
        const day = new Date(year, second - 1, date);
        return year > 1900 && day.getMonth() === second - 1 ? day : null;
    };
    const toTime = (text) => {
        const [, hour, minute = "0"] = /^\s*(\d{1,2})(?:[:.](\d{1,2}))?/.exec(text) || [];
        return hour !== undefined && Number(hour) < 24 && Number(minute) < 60 ? `${two(hour)}:${two(minute)}` : "";
    };
    const dayText = (day) => `${two(day.getDate())}.${two(day.getMonth() + 1)}.${day.getFullYear()}`;
    const timeText = (moment) => `${two(moment.getHours())}:${two(moment.getMinutes())}`;
    const addDays = (day, count) => new Date(day.getFullYear(), day.getMonth(), day.getDate() + count);
    const sameDay = (left, right) => Boolean(left && right) && left.toDateString() === right.toDateString();
    const weekday = new Intl.DateTimeFormat("bg-BG", { weekday: "long" });
    const dayAndMonth = new Intl.DateTimeFormat("bg-BG", { day: "numeric", month: "long" });
    const inWords = (day) => `${dayAndMonth.format(day)} ${day.getFullYear()}`;
    /** The hour in the school, also from a computer with another clock. */
    const now = () => {
        const here = new Date();
        const offset = Number(document.body.dataset.adminUtcOffset || 0);
        return new Date(here.getTime() + (offset + here.getTimezoneOffset() * 60) * 1000);
    };

    // ---------- The field ----------

    const fields = [];

    function build(date, time) {
        const holder = time ? date.closest(".datetime") : date.parentElement;
        const shown = element("div", "dt");
        const button = element("button", "dt-show");
        const text = element("span", "dt-text");
        const clear = element("button", "dt-clear");
        const key = date.id.replace(/_0$/, ""); // the label of the two fields together is for this one
        const label = document.querySelector(`label[for="${key}"]`);
        const field = {
            date, time, button,
            name: date.name.replace(/_0$/, ""),
            required: Boolean(label?.classList.contains("required")),
            read: () => ({ day: toDay(date.value), time: time ? toTime(time.value) : "" }),
            write(day, hour) {
                date.value = day ? dayText(day) : "";
                if (time) time.value = day ? hour : "";
                [date, time].filter(Boolean).forEach((input) => ["input", "change"].forEach((name) => input.dispatchEvent(new Event(name, { bubbles: true }))));
            },
        };
        const paint = () => {
            const { day, time: hour } = field.read();
            const unread = !day && date.value.trim();
            text.replaceChildren(day ? inWords(day) : unread || (time ? "Избери ден и час" : "Избери ден"));
            if (day) text.append(element("small", "", `${weekday.format(day)}${hour ? ` в ${hour}` : ""}`));
            button.classList.toggle("is-empty", !day);
            clear.hidden = field.required || !day;
        };
        button.append(icon("event"), text);
        button.id = document.getElementById(key) ? `${key}_shown` : key;
        button.setAttribute("aria-haspopup", "dialog");
        button.setAttribute("aria-expanded", "false");
        if (label) {
            label.id ||= `${key}_label`;
            button.setAttribute("aria-labelledby", `${label.id} ${button.id}`);
        }
        clear.append(icon("close"));
        clear.setAttribute("aria-label", "Изчисти датата");
        clear.title = "Изчисти";
        clear.addEventListener("click", () => { field.write(null); button.focus(); });
        button.addEventListener("click", () => open(field));
        shown.append(button, clear);
        holder.before(shown);
        holder.classList.add("dt-source");
        [date, time].filter(Boolean).forEach((input) => {
            input.tabIndex = -1;
            input.addEventListener("focus", () => button.focus()); // its label was pressed
            ["input", "change"].forEach((name) => input.addEventListener(name, paint));
        });
        paint();
        fields.push(field);
    }

    function find(root) {
        root.querySelectorAll(".vDateField").forEach((date) => {
            if (date.disabled || date.readOnly || date.closest(".dt-source, .empty-form") || date.name.includes("__prefix__")) return;
            const time = date.closest(".datetime")?.querySelector(".vTimeField") || null;
            build(date, time);
        });
        // „Край“ is offered from its „Начало“: ends_at from starts_at.
        fields.forEach((field) => {
            const other = field.name.replace(/end(s?)(?=_|$)/, "start$1");
            field.start = other === field.name ? null : fields.find((one) => one.name === other) || null;
        });
    }

    // ---------- The window for choosing ----------

    const box = element("div", "dt-box");
    box.popover = "auto";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Избор на дата");
    const quick = element("div", "dt-quick");
    const typed = element("div", "dt-typed");
    const dayInput = element("input");
    const timeInput = element("input");
    Object.assign(dayInput, { type: "text", inputMode: "numeric", placeholder: "дд.мм.гггг", autocomplete: "off" });
    Object.assign(timeInput, { type: "text", inputMode: "numeric", placeholder: "чч:мм", autocomplete: "off" });
    dayInput.setAttribute("aria-label", "Дата");
    timeInput.setAttribute("aria-label", "Час");
    typed.append(dayInput, timeInput);
    const month = element("div", "dt-month");
    const back = element("button", "dt-turn");
    const forward = element("button", "dt-turn");
    const title = element("strong");
    title.setAttribute("aria-live", "polite");
    back.append(icon("chevron_left"));
    forward.append(icon("chevron_right"));
    back.setAttribute("aria-label", "Предишен месец");
    forward.setAttribute("aria-label", "Следващ месец");
    month.append(back, title, forward);
    const grid = element("div", "dt-grid");
    const calendar = element("div", "dt-calendar");
    calendar.append(month, grid);
    const times = element("div", "dt-times");
    times.setAttribute("aria-label", "Час");
    const middle = element("div", "dt-middle");
    middle.append(calendar, times);
    const done = element("button", "dt-done", "Готово");
    box.append(quick, typed, middle, done);
    document.body.append(box);

    let field = null;
    let first = null; // the month on the screen
    const monthName = new Intl.DateTimeFormat("bg-BG", { month: "long" });

    /** The hour for a day that is chosen before its hour. */
    function usualTime() {
        const start = field.start?.read();
        if (start?.time) {
            const [hour, minute] = start.time.split(":").map(Number);
            return /^ends?_at$|_date$/.test(field.name) ? "23:59" : hour < 23 ? `${two(hour + 1)}:${two(minute)}` : "23:59";
        }
        return "08:00";
    }

    function choose(day, hour) {
        field.write(day, field.time ? hour || field.read().time || usualTime() : "");
        draw();
    }

    function offers() {
        const start = field.start?.read();
        const today = now();
        if (start?.day) {
            const [hour, minute] = (start.time || "00:00").split(":").map(Number);
            const from = new Date(start.day.getFullYear(), start.day.getMonth(), start.day.getDate(), hour, minute);
            const later = (hours) => { const moment = new Date(from.getTime() + hours * 3600000); return [moment, timeText(moment)]; };
            const short = !/^ends?_at$|_date$/.test(field.name); // an event lasts hours; a poll and a mission last days
            return [
                ...(field.time && short ? [["1 час", ...later(1)], ["2 часа", ...later(2)]] : []),
                ["До края на деня", start.day, "23:59"],
                ...(short ? [] : [["Една седмица", addDays(start.day, 6), "23:59"], ["Две седмици", addDays(start.day, 13), "23:59"], ["Един месец", addDays(start.day, 29), "23:59"]]),
            ];
        }
        const monday = addDays(today, ((8 - today.getDay()) % 7) || 7);
        const tomorrow = addDays(today, 1);
        const hour = field.time ? " в 8:00" : "";
        return [
            field.time ? ["Сега", today, timeText(today)] : ["Днес", today],
            [`Утре${hour}`, tomorrow, "08:00"],
            ...(sameDay(monday, tomorrow) ? [] : [[`Понеделник${hour}`, monday, "08:00"]]),
            ["След седмица", addDays(today, 7), "08:00"],
            ...(/^expires/.test(field.name) ? [["След месец", addDays(today, 30), "23:59"]] : []),
        ];
    }

    function draw(focusDay) {
        const { day, time } = field.read();
        const today = now();
        quick.replaceChildren(...offers().map(([name, when, hour]) => {
            const button = element("button", "", name);
            button.addEventListener("click", () => {
                first = new Date(when.getFullYear(), when.getMonth(), 1);
                choose(when, hour);
                close();
            });
            return button;
        }));
        if (document.activeElement !== dayInput) dayInput.value = day ? dayText(day) : "";
        if (document.activeElement !== timeInput) timeInput.value = time;
        title.textContent = `${monthName.format(first)} ${first.getFullYear()}`;
        const from = addDays(first, -((first.getDay() + 6) % 7));
        const names = ["пн", "вт", "ср", "чт", "пт", "сб", "нд"].map((name) => element("span", "", name));
        const reach = focusDay || (day && sameDay(new Date(day.getFullYear(), day.getMonth(), 1), first) ? day : null) || first;
        const start = field.start?.read().day;
        grid.replaceChildren(...names, ...Array.from({ length: 42 }, (_, index) => {
            const date = addDays(from, index);
            const button = element("button", "", String(date.getDate()));
            button.setAttribute("aria-label", `${weekday.format(date)}, ${inWords(date)}`);
            button.setAttribute("aria-pressed", String(sameDay(date, day)));
            button.classList.toggle("is-other", date.getMonth() !== first.getMonth());
            button.classList.toggle("is-today", sameDay(date, today));
            button.classList.toggle("is-between", Boolean(start && day && date >= start && date < day));
            button.tabIndex = sameDay(date, reach) ? 0 : -1;
            button.dataset.day = dayText(date);
            button.addEventListener("click", () => {
                choose(date);
                if (field.time) times.querySelector("[aria-pressed=true]")?.focus({ preventScroll: true });
                else close();
            });
            return button;
        }));
        if (focusDay) grid.querySelector(`[data-day="${dayText(focusDay)}"]`)?.focus();
        times.hidden = timeInput.hidden = !field.time;
        if (!field.time) return;
        times.replaceChildren(...Array.from({ length: 48 }, (_, index) => {
            const hour = `${two(Math.floor(index / 2))}:${index % 2 ? "30" : "00"}`;
            const button = element("button", "", hour);
            button.setAttribute("aria-pressed", String(hour === time));
            button.addEventListener("click", () => { choose(day || today, hour); close(); });
            return button;
        }));
        const wanted = times.querySelector("[aria-pressed=true]") || times.children[Math.min(47, Number((time || "08").slice(0, 2)) * 2)];
        times.scrollTop = wanted.offsetTop - times.clientHeight / 2 + wanted.offsetHeight / 2;
    }

    function place() {
        if (!field || window.innerWidth <= 640) {
            box.style.left = box.style.top = "";
            return;
        }
        const at = field.button.getBoundingClientRect();
        const { offsetWidth: width, offsetHeight: height } = box;
        const below = at.bottom + 6 + height <= window.innerHeight || at.top < height;
        box.style.left = `${Math.max(8, Math.min(at.left, window.innerWidth - width - 8))}px`;
        box.style.top = `${Math.max(8, Math.min(below ? at.bottom + 6 : at.top - height - 6, window.innerHeight - height - 8))}px`;
    }

    function open(next) {
        field = next;
        const { day } = field.read();
        const near = day || field.start?.read().day || now();
        first = new Date(near.getFullYear(), near.getMonth(), 1);
        box.classList.toggle("has-time", Boolean(field.time));
        box.showPopover();
        draw();
        place();
        field.button.setAttribute("aria-expanded", "true");
        (grid.querySelector("[tabindex='0']")).focus({ preventScroll: true });
    }
    const close = () => box.hidePopover();

    box.addEventListener("toggle", (event) => {
        if (event.newState === "open" || !field) return;
        field.button.setAttribute("aria-expanded", "false");
        if (!document.activeElement || document.activeElement === document.body || box.contains(document.activeElement)) field.button.focus({ preventScroll: true });
    });
    const turn = (count, focus) => {
        first = new Date(first.getFullYear(), first.getMonth() + count, 1);
        draw(focus);
        place();
    };
    back.addEventListener("click", () => turn(-1));
    forward.addEventListener("click", () => turn(1));
    done.addEventListener("click", close);
    dayInput.addEventListener("input", () => {
        const day = toDay(dayInput.value);
        if (!day) return;
        first = new Date(day.getFullYear(), day.getMonth(), 1);
        choose(day);
    });
    timeInput.addEventListener("input", () => {
        const time = /^\s*\d{1,2}[:.]\d{2}\s*$/.test(timeInput.value) && toTime(timeInput.value);
        if (time) choose(field.read().day || now(), time);
    });
    [dayInput, timeInput].forEach((input) => input.addEventListener("keydown", (event) => {
        if (event.key !== "Enter") return;
        event.preventDefault(); // it must not save the form
        close();
    }));
    grid.addEventListener("keydown", (event) => {
        const steps = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
        const current = toDay(document.activeElement?.dataset.day || "");
        if (!current) return;
        const next = steps[event.key] ? addDays(current, steps[event.key])
            : event.key === "PageUp" ? new Date(current.getFullYear(), current.getMonth() - 1, current.getDate())
                : event.key === "PageDown" ? new Date(current.getFullYear(), current.getMonth() + 1, current.getDate()) : null;
        if (!next) return;
        event.preventDefault();
        first = new Date(next.getFullYear(), next.getMonth(), 1);
        draw(next);
    });
    window.addEventListener("resize", () => { if (box.matches(":popover-open")) place(); });
    window.addEventListener("scroll", () => { if (box.matches(":popover-open")) place(); }, { passive: true });

    find(document);
    document.addEventListener("formset:added", (event) => find(event.target));
});
