/*
 * The login page (templates/admin/login.html). One of the 3D printers of the IT club prints the logo of the school,
 * layer by layer, while the name and the password are being written. A refused password leaves it with spaghetti.
 * It is only a picture: the form does not wait for it and works without it.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    // ---------- The form (there is none after „Изход“) ----------

    const form = document.getElementById("login-form");
    const { username: name, password } = form?.elements || {};
    if (form) {
        const caps = form.querySelector(".lg-caps");
        const eye = form.querySelector(".lg-eye");
        const enter = form.querySelector(".lg-enter");
        eye.hidden = false;
        eye.addEventListener("click", () => {
            const shown = password.type === "text";
            password.type = shown ? "password" : "text";
            eye.setAttribute("aria-pressed", String(!shown));
            eye.querySelector("span").textContent = shown ? "visibility" : "visibility_off";
            password.focus();
        });
        ["keydown", "keyup"].forEach((type) => password.addEventListener(type, (event) => {
            caps.textContent = event.getModifierState?.("CapsLock") ? "Caps Lock е включен." : "";
        }));
        password.addEventListener("blur", () => { caps.textContent = ""; });
        form.addEventListener("submit", (event) => {
            if (enter.getAttribute("aria-busy") === "true") event.preventDefault();
            enter.setAttribute("aria-busy", "true");
        });
        window.addEventListener("pageshow", () => enter.removeAttribute("aria-busy"));
    }

    // ---------- The printer ----------

    const printer = document.querySelector(".lp");
    const canvas = printer?.querySelector(".lp-plastic");
    const pen = canvas?.getContext("2d");
    if (!pen) return;

    // The logo cut in layers from the bottom up: [from, to, 1 for the darker side], in thousandths of its width.
    const LOGO = [[[423,443,1]],[[423,479,1]],[[423,515,1]],[[423,548,1]],[[423,571,1],[571,577,0],[577,583,1]],[[423,536,1],[536,577,0],[577,619,1]],[[423,503,1],[503,577,0],[577,652,1]],[[423,467,1],[467,577,0],[577,688,1]],[[423,432,1],[432,577,0],[577,723,1]],[[396,577,0],[577,759,1]],[[363,577,0],[577,789,1]],[[327,577,0],[577,824,1]],[[292,577,0],[577,860,1]],[[259,577,0],[577,893,1]],[[223,577,0],[577,929,1]],[[188,577,0],[577,964,1]],[[155,548,0],[607,988,1]],[[119,512,0],[643,1000,1]],[[83,476,0],[679,1000,1]],[[54,443,0],[658,1000,1]],[[18,408,0],[622,994,1]],[[3,372,0],[586,976,1]],[[0,336,0],[551,940,1]],[[0,330,0],[518,908,1]],[[3,366,0],[482,872,1]],[[15,402,0],[446,836,1]],[[42,426,0],[426,804,1]],[[77,426,0],[426,768,1]],[[113,426,0],[426,732,1]],[[146,426,0],[426,702,1]],[[182,426,0],[426,667,1]],[[217,426,0],[426,631,1]],[[250,426,0],[426,598,1]],[[286,426,0],[426,560,1],[560,577,0]],[[321,426,0],[426,524,1],[524,577,0]],[[357,426,0],[426,488,1],[488,577,0]],[[390,426,0],[426,455,1],[455,577,0]],[[426,577,0]],[[461,577,0]],[[491,577,0]],[[527,577,0]],[[562,577,0]]];
    const SIZE = { width: 600, height: 816 }; // the units of the drawing
    const LAYER = 8.57;
    const BED = 667;
    const LEFT = 151;
    const WIDTH = 298;
    const COLORS = [["#9ddccd", "#4fa392", "#2c7567"], ["#5da193", "#27665b", "#123c35"]]; // light, itself, shade: the two sides of the logo
    const FIRST = 8; // layers that it prints by itself
    const FAILED_AT = 19;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const parts = Object.fromEntries(["bar", "head", "fan", "filament", "shade", "spool", "says", "percent", "done"].map((part) => [part, printer.querySelector(`.lp-${part}`)]));
    const tubes = [...printer.querySelectorAll(".lp-tube")];
    const across = (thousandths) => LEFT + (thousandths * WIDTH) / 1000;
    /** The same „chance“ every time, so that a layer looks the same when it is drawn again. */
    const chance = (seed) => {
        const value = Math.sin(seed * 127.1 + 11.7) * 43758.5453;
        return value - Math.floor(value);
    };

    // Under what hangs in the air a printer builds thin supports, up to the first layer above them.
    const SUPPORTS = [];
    for (let x = 24; x < 1000; x += 68) {
        const top = LOGO.findIndex((layer) => layer.some(([from, to]) => x >= from + 6 && x <= to - 6));
        if (top > 1) SUPPORTS.push({ x: across(x), top });
    }

    let printed = 0;
    let goal = 0;
    let isFailed = false;

    const heightOf = (layer) => BED - layer * LAYER;
    const slipOf = (layer) => (isFailed && layer >= FAILED_AT - 4 ? 13 : 0); // a layer that slipped to the side

    function drawLayer(index) {
        const middle = heightOf(index + 0.5) + (chance(index) - 0.5) * 0.7;
        const half = LAYER * 0.54;
        const slip = slipOf(index);
        SUPPORTS.forEach(({ x, top }, column) => {
            if (index >= top) return;
            const lean = (chance(index * 7 + column) - 0.5) * 1.1;
            pen.fillStyle = "rgb(79 163 146 / 0.5)";
            pen.fillRect(x - 1.1 + lean, middle - half, 2.2, half * 2);
            if (column % 2 === 0 && index % 5 === 4 && SUPPORTS[column + 1]?.top > index) pen.fillRect(x, middle + 1, SUPPORTS[column + 1].x - x, 1.5);
        });
        const layer = LOGO[index];
        layer.forEach(([from, to, side], part) => {
            const isStart = part === 0 || layer[part - 1][1] !== from;
            const isEnd = part === layer.length - 1 || layer[part + 1][0] !== to;
            const a = across(from) + slip + (isStart ? (chance(index * 3 + part) - 0.5) * 2.2 - 1.5 : 0);
            const b = across(to) + slip + (isEnd ? (chance(index * 5 + part) - 0.5) * 2.2 + 1.5 : 0);
            const [light, itself, shade] = COLORS[side];
            const body = pen.createLinearGradient(0, middle - half, 0, middle + half);
            [[0, shade], [0.13, light], [0.36, itself], [0.72, itself], [1, shade]].forEach(([place, color]) => body.addColorStop(place, color));
            pen.fillStyle = body;
            pen.beginPath();
            const round = Math.min(half, (b - a) / 2);
            pen.roundRect(a, middle - half, b - a, half * 2, [isStart ? round : 0, isEnd ? round : 0, isEnd ? round : 0, isStart ? round : 0]);
            pen.fill();
            // The plastic shines here and there, never in one straight line.
            pen.strokeStyle = "rgb(255 255 255 / 0.32)";
            pen.lineWidth = 1.1;
            pen.lineCap = "round";
            for (let x = a + 6 + chance(index + part) * 30; x < b - 8; x += 34 + chance(index + x) * 60) {
                const end = Math.min(b - 6, x + 8 + chance(x + index) * 24);
                pen.beginPath();
                pen.moveTo(x, middle - half * 0.42);
                pen.lineTo(end, middle - half * 0.42);
                pen.stroke();
            }
        });
    }

    function drawBrim() {
        pen.fillStyle = "#2c7567";
        pen.beginPath();
        pen.roundRect(LEFT - 12, BED - 1.6, WIDTH + 24, 3, 1.5);
        pen.fill();
    }

    /** What a printer does when the print comes off: it goes on, in the air. */
    const spaghetti = (() => {
        const points = [];
        const middle = { x: across(500), y: heightOf(FAILED_AT) - 6 };
        let [x, y, turn, bend] = [across(560), middle.y, 0.4, 0.1];
        for (let step = 0; step < 1150; step += 1) {
            bend += (chance(step * 1.7) - 0.5) * 0.09;
            bend = Math.max(-0.3, Math.min(0.34, bend));
            // Far from the heap it turns back, so the loops stay together.
            const far = Math.hypot((x - middle.x) / 128, (y - middle.y) / 44);
            const home = Math.atan2(middle.y - y, middle.x - x);
            const off = Math.atan2(Math.sin(home - turn), Math.cos(home - turn));
            turn += bend + (far > 1 ? off * 0.16 * Math.min(2, far) : 0);
            x += Math.cos(turn) * 4.4;
            y += Math.sin(turn) * 3;
            points.push([x, y]);
        }
        return points;
    })();

    function drawSpaghetti(from, to) {
        const line = spaghetti.slice(Math.max(0, from - 1), to);
        if (line.length < 2) return;
        [["#123c35", 6.4, 1.3], ["#4fa392", 5, 0], ["#a9e3d6", 1.3, -1.3]].forEach(([color, width, down]) => {
            pen.strokeStyle = color;
            pen.lineWidth = width;
            pen.lineCap = "round";
            pen.lineJoin = "round";
            pen.beginPath();
            line.forEach(([x, y], index) => (index ? pen.lineTo(x, y + down) : pen.moveTo(x, y + down)));
            pen.stroke();
        });
    }

    let tangled = 0;

    function redraw() {
        const { width, height } = printer.getBoundingClientRect();
        const sharp = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = Math.round(width * sharp);
        canvas.height = Math.round(height * sharp);
        pen.setTransform(canvas.width / SIZE.width, 0, 0, canvas.height / SIZE.height, 0, 0);
        drawBrim();
        for (let layer = 0; layer < printed; layer += 1) drawLayer(layer);
        drawSpaghetti(0, tangled);
    }

    // ---------- Where the head is ----------

    const head = { x: 190, y: heightOf(0) - 26, turn: 0 };

    function place() {
        const { x, y } = head;
        parts.bar.setAttribute("transform", `translate(0 ${y.toFixed(1)})`);
        parts.head.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
        parts.shade.style.transform = `translate(${((x - 37 + 30) / SIZE.width) * printer.clientWidth}px, ${((y - 100 + 24) / SIZE.height) * printer.clientHeight}px)`;
        parts.spool.setAttribute("transform", `rotate(${head.turn.toFixed(1)} 262 92)`);
        parts.fan.setAttribute("transform", `rotate(${(head.turn * 9).toFixed(1)} 0 -61)`);
        parts.filament.setAttribute("d", `M187 98C176 190 66 ${y - 330} 66 ${y - 92}`);
        const high = Math.min(150, y - 210); // under the top bar
        tubes[0].setAttribute("d", `M58 ${y - 90}C22 ${y - 92 - high} ${x - 50} ${y - 110 - high} ${x - 10} ${y - 98}`);
        [1, 2].forEach((tube) => tubes[tube].setAttribute("d", `M80 ${y - 90}C${100 - tube} ${y - 130 - high} ${x + 78} ${y - 120 - high} ${x + 12 - tube * 0.8} ${y - 98}`));
    }

    function say(text) {
        const percent = Math.round((Math.min(printed, LOGO.length) / LOGO.length) * 100);
        parts.says.textContent = text;
        parts.percent.textContent = isFailed ? "" : `${percent}%`;
        parts.done.setAttribute("width", String(Math.max(3, (118 * percent) / 100)));
        parts.done.classList.toggle("is-failed", isFailed);
    }

    // ---------- Printing ----------

    let way = null; // the layer that is being printed: {from, to, start, time, last}
    let frame = 0;
    let isLeaving = false;

    function endsOf(layer) {
        const row = LOGO[layer];
        const under = SUPPORTS.filter(({ top }) => layer < top).map(({ x }) => x);
        const xs = [across(row[0][0]), across(row.at(-1)[1]), ...under];
        return [Math.min(...xs) - 6, Math.max(...xs) + 6 + slipOf(layer)];
    }

    function step(now) {
        frame = 0;
        if (printed < goal) {
            if (!way) {
                const ends = endsOf(printed);
                if (Math.abs(head.x - ends[0]) > Math.abs(head.x - ends[1])) ends.reverse();
                const waiting = goal - printed;
                way = { from: head.x, start: ends[0], to: ends[1], begun: now, time: waiting > 12 ? 26 : waiting > 4 ? 52 : 115, last: null };
            }
            const done = Math.min(1, (now - way.begun) / way.time);
            const x = done < 0.12 ? way.from + (way.start - way.from) * (done / 0.12) : way.start + (way.to - way.start) * ((done - 0.12) / 0.88);
            head.y += (heightOf(printed + 1) - head.y) * 0.45;
            head.turn += Math.abs(x - head.x) * 0.05;
            head.x = x;
            if (done >= 0.12) {
                const before = way.last ?? way.start;
                pen.save();
                pen.beginPath();
                pen.rect(Math.min(before, x) - (done === 1 ? 14 : 0.5), heightOf(printed + 1) - 8, Math.abs(x - before) + (done === 1 ? 28 : 1), LAYER + 16);
                pen.clip();
                drawLayer(printed);
                pen.restore();
                way.last = x;
            }
            if (done === 1) {
                printed += 1;
                way = null;
                say(isLeaving ? "Отваря се" : "Печата");
            }
        } else if (isFailed && tangled < spaghetti.length) {
            const next = Math.min(spaghetti.length, tangled + 13);
            drawSpaghetti(tangled, next);
            tangled = next;
            const [x, y] = spaghetti[tangled - 1];
            head.x += (x - head.x) * 0.5;
            head.y += (Math.min(y, heightOf(FAILED_AT)) - 16 - head.y) * 0.12;
            head.turn += 1.6;
            say("Спагети!");
        } else {
            say(isFailed ? "Спагети!" : printed >= LOGO.length ? "Готово" : "Готов");
            place();
            return;
        }
        place();
        frame = requestAnimationFrame(step);
    }

    function print(layers) {
        goal = Math.max(goal, Math.min(LOGO.length, layers));
        if (still) {
            printed = goal;
            if (isFailed) tangled = spaghetti.length;
            head.y = heightOf(printed) - (isFailed ? 14 : 0);
            head.x = across(500);
            redraw();
            say(isFailed ? "Спагети!" : "Печата");
            place();
        } else if (!frame) frame = requestAnimationFrame(step);
    }

    /** The failed print goes in the bin, and the bed is clean again. */
    function clean() {
        isFailed = false;
        cancelAnimationFrame(frame);
        frame = 0;
        way = null;
        const empty = () => {
            canvas.getAnimations().forEach((animation) => animation.cancel());
            [printed, goal, tangled] = [0, 0, 0];
            redraw();
            follow();
        };
        if (still || !canvas.animate) empty();
        else canvas.animate({ transform: "translateY(3%) rotate(5deg)", opacity: 0 }, { duration: 240, easing: "ease-in", fill: "forwards" }).finished.then(empty, empty);
    }

    function follow() {
        const letters = name.value.length + password.value.length;
        print(Math.min(LOGO.length - 5, FIRST + Math.round(letters * 1.6)));
    }

    form?.addEventListener("input", () => {
        if (isFailed) clean();
        else follow();
    });
    form?.addEventListener("change", () => { if (!isFailed) follow(); }); // the browser has filled it by itself
    form?.addEventListener("submit", () => {
        isLeaving = true;
        if (!isFailed) print(LOGO.length);
    });
    window.addEventListener("pageshow", (event) => { if (event.persisted) isLeaving = false; });
    // The cable lies on the desk, from the printer to the foot of the computer.
    const cable = document.querySelector(".lg-cable");
    const monitor = document.querySelector(".lg-monitor");
    function lay() {
        const [desk, from, to] = [cable, printer, monitor].map((thing) => thing.getBoundingClientRect());
        const x = from.right - from.width * 0.12 - desk.left;
        const y = from.bottom - desk.top - 14;
        const far = to.left + to.width / 2 - 60 - desk.left - x;
        cable.firstElementChild.setAttribute("d", `M${x} ${y - 6}c${far * 0.16} 2 ${far * 0.1} 34 ${far * 0.38} 33s${far * 0.3} -36 ${far * 0.62} -20`);
    }

    const watch = new ResizeObserver((entries) => {
        if (entries.some(({ target }) => target === printer)) {
            redraw();
            place();
        }
        lay();
    });
    [printer, monitor, document.body].forEach((thing) => watch.observe(thing));

    redraw();
    place();
    say("Загрява");
    printer.classList.add("is-on");
    setTimeout(() => {
        if ("failed" in printer.dataset) {
            isFailed = true;
            printed = still ? 0 : FAILED_AT - 6;
            redraw();
            print(FAILED_AT);
        } else if (form) follow();
        else print(LOGO.length);
    }, still ? 0 : 450);
});
