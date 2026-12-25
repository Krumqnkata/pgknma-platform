/*
 * The gallery in the post form: every picture, saved or just chosen, in one grid.
 *
 * It only drives the real fields: the rows of the inline form for the saved pictures,
 * the file field for the new ones and „gallery_details“ (JSON) for their place and
 * descriptions. Without this script those fields are shown as before.
 */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const input = document.querySelector('input[type="file"][data-gallery-upload="true"]');
    const form = input?.form;
    if (!form?.querySelector('input[name="gallery_details"]')) {
        return;
    }
    const maxFiles = Number(input.dataset.maxFiles || 20);
    const maxFileSize = Number(input.dataset.maxFileSize || 0);
    const maxPixels = Number(input.dataset.maxPixels || Infinity);
    const maxTotal = 95 * 1024 * 1024; // Cloudflare refuses forms over 100 MB
    const megabytes = (bytes) => `${Math.ceil(bytes / 1024 / 1024)} MB`;

    const make = (tag, className, text) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined) element.textContent = text;
        if (className?.includes("material-symbols-outlined")) element.setAttribute("aria-hidden", "true");
        return element;
    };
    const makeButton = (className, label, icon) => {
        const button = make("button", className);
        button.type = "button";
        button.title = label;
        button.setAttribute("aria-label", label);
        button.append(make("span", "material-symbols-outlined", icon));
        return button;
    };

    // ---------- The pictures ----------

    const inline = document.getElementById("images-group");

    /* A picture that is already in the post: its values live in its row of the inline form. */
    function savedPicture(row) {
        const field = (name) => row.querySelector(`[name^="images-"][name$="-${name}"]`);
        const text = (name) => field(name)?.value.trim() || "";
        return {
            saved: true,
            locked: !field("position"),
            canRemove: Boolean(field("DELETE")),
            url: row.querySelector("img")?.src || "",
            name: decodeURIComponent((row.querySelector("img")?.src || "").split("/").pop()),
            get: (name) => text(name),
            set(name, value) {
                const target = field(name);
                if (target) target.value = value;
            },
            get removed() { return Boolean(field("DELETE")?.checked); },
            set removed(value) { field("DELETE").checked = value; },
            get featured() { return Boolean(field("is_featured")?.checked); },
            set featured(value) { if (field("is_featured")) field("is_featured").checked = value; },
        };
    }

    function newPicture(file) {
        const values = { title: "", alt_text: "", focus_x: "50", focus_y: "50", position: "0" };
        return {
            file,
            canRemove: true,
            url: URL.createObjectURL(file),
            name: file.name,
            featured: false,
            removed: false,
            get: (name) => values[name],
            set: (name, value) => { values[name] = String(value); },
        };
    }

    const rows = [...(inline?.querySelectorAll("#images-data .form-group") || [])]
        .filter((row) => row.querySelector('input[name^="images-"][name$="-id"]')?.value);
    // Someone who may only look at the gallery gets no fields for it: the list stays as it is.
    const readOnly = rows.length !== Number(inline?.querySelector('[name="images-INITIAL_FORMS"]')?.value || 0);
    let pictures = rows.map(savedPicture)
        .sort((left, right) => (right.featured - left.featured) || (left.get("position") - right.get("position")));

    const alive = () => pictures.filter((picture) => !picture.removed);
    const added = () => alive().filter((picture) => picture.file);

    // ---------- The grid ----------

    const details = form.querySelector('input[name="gallery_details"]');
    const box = make("section", "gg");
    const grid = make("ul", "gg-grid");
    grid.setAttribute("aria-label", "Снимки в галерията");
    // Alpine's sort plugin (in every Unfold page) does the dragging, with a finger too.
    grid.setAttribute("x-data", "");
    grid.setAttribute("x-sort", "");
    grid.setAttribute("x-sort:config", "{ draggable: '.gg-tile', filter: '.gg-remove', preventOnFilter: false, delay: 220, delayOnTouchOnly: true }");
    const add = make("button", "gg-add");
    add.type = "button";
    add.append(make("span", "material-symbols-outlined", "add_photo_alternate"), make("span", "", "Добави снимки"));
    const addItem = make("li", "gg-add-item");
    addItem.append(add);
    const hint = make("p", "gg-hint", `Избери или пусни тук много снимки наведнъж (до ${maxFiles}, общо до ${megabytes(maxTotal)}). Влачи ги, за да ги подредиш: първата е водещата. Натисни снимка, за да я опишеш.`);
    const status = make("p", "gg-status");
    status.setAttribute("role", "status");
    box.append(hint, grid, status);
    grid.append(addItem);
    input.closest(".grow, .field-gallery_images, div").append(box);
    input.classList.add("gg-input");
    input.tabIndex = -1;
    input.parentElement.classList.add("gg-ready");
    if (inline && !readOnly && !inline.querySelector(".errorlist li, .errors")) {
        inline.classList.add("gg-off"); // its fields are still sent
    }

    const tiles = new Map();

    function tileFor(picture) {
        if (tiles.has(picture)) {
            return tiles.get(picture);
        }
        const tile = make("li", "gg-tile");
        tile.setAttribute("x-sort:item", "");
        const open = make("button", "gg-open");
        open.type = "button";
        const image = make("img");
        if (picture.file) {
            image.addEventListener("load", () => {
                if (image.naturalWidth * image.naturalHeight <= maxPixels) return;
                tile.querySelector(".gg-remove").click();
                say(`„${picture.name}“ е ${image.naturalWidth}×${image.naturalHeight} точки, а сайтът приема до ${maxPixels / 1e6} мегапиксела. Намали я и я добави пак.`, true);
            }, { once: true });
        }
        image.src = picture.url;
        image.alt = "";
        image.draggable = false;
        open.append(image, make("span", "gg-label"));
        open.addEventListener("click", () => (picture.removed ? restore(picture) : edit(picture)));
        open.addEventListener("keydown", (event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (step && !picture.removed && !picture.locked) {
                event.preventDefault();
                move(picture, alive().indexOf(picture) + step);
                open.focus();
            }
        });
        tile.append(open);
        if (picture.canRemove) {
            const remove = makeButton("gg-remove", "Махни снимката", "close");
            remove.addEventListener("click", () => {
                if (picture.saved) {
                    picture.removed = true;
                } else {
                    URL.revokeObjectURL(picture.url);
                    tiles.delete(picture);
                    pictures = pictures.filter((other) => other !== picture);
                    tile.remove();
                }
                commit();
            });
            tile.append(remove);
        }
        tiles.set(picture, tile);
        return tile;
    }

    function paint() {
        const visible = alive();
        const wanted = pictures.map(tileFor);
        // Move elements only when the order really differs: dragging has already moved them.
        const now = [...grid.children].filter((child) => child !== addItem);
        if (wanted.length !== now.length || wanted.some((tile, index) => tile !== now[index])) {
            grid.replaceChildren(...wanted, addItem);
        } else {
            grid.append(addItem);
        }
        pictures.forEach((picture) => {
            const tile = tiles.get(picture);
            const place = visible.indexOf(picture);
            const described = Boolean(picture.get("alt_text"));
            tile.classList.toggle("is-removed", picture.removed);
            tile.classList.toggle("is-first", place === 0);
            tile.classList.toggle("is-new", Boolean(picture.file));
            tile.querySelector(".gg-label").textContent = picture.removed
                ? "Върни я"
                : [place === 0 && "Водеща", !described && "Без описание"].filter(Boolean).join(" · ");
            const image = tile.querySelector("img");
            image.style.objectPosition = `${picture.get("focus_x") || 50}% ${picture.get("focus_y") || 50}%`;
            tile.querySelector(".gg-open").setAttribute("aria-label", picture.removed
                ? `${picture.name}: ще се махне при запис. Върни я`
                : `Снимка ${place + 1} от ${visible.length}${place === 0 ? ", водеща" : ""}: ${picture.get("alt_text") || `${picture.name}, без описание`}`);
            const remove = tile.querySelector(".gg-remove");
            if (remove) remove.hidden = picture.removed;
        });
    }

    /* Everything that changes a picture ends here: the real fields get the same values. */
    function commit() {
        alive().forEach((picture, index) => {
            picture.set("position", index);
            picture.featured = index === 0;
        });
        pictures.filter((picture) => picture.removed).forEach((picture) => { picture.featured = false; });
        const files = new DataTransfer();
        added().forEach((picture) => files.items.add(picture.file));
        input.files = files.files;
        details.value = JSON.stringify(added().map((picture) => ({
            position: readOnly ? null : Number(picture.get("position")), // null: after the others
            is_featured: picture.featured && !readOnly,
            title: picture.get("title"),
            alt_text: picture.get("alt_text"),
            focus_x: Number(picture.get("focus_x")),
            focus_y: Number(picture.get("focus_y")),
        })));
        paint();
        details.dispatchEvent(new Event("change", { bubbles: true })); // the preview and the check
    }

    function move(picture, place) {
        const others = alive().filter((other) => other !== picture);
        others.splice(Math.max(0, Math.min(place, others.length)), 0, picture);
        pictures = [...others, ...pictures.filter((other) => other.removed)];
        commit();
    }

    function restore(picture) {
        picture.removed = false;
        commit();
        tiles.get(picture).querySelector(".gg-open").focus();
    }

    grid.addEventListener("end", () => {
        const order = [...grid.children];
        pictures.sort((left, right) => order.indexOf(tiles.get(left)) - order.indexOf(tiles.get(right)));
        commit();
    });

    // ---------- New pictures ----------

    function say(text = "", isError = false) {
        status.textContent = text;
        status.classList.toggle("is-error", isError);
    }

    function addFiles(files) {
        const problems = [];
        let total = added().reduce((sum, picture) => sum + picture.file.size, 0);
        let count = 0;
        for (const file of files) {
            const same = added().some(({ file: other }) => (
                other.name === file.name && other.size === file.size && other.lastModified === file.lastModified
            ));
            if (same) {
                problems.push(`„${file.name}“ вече е избрана.`);
            } else if (!file.type.startsWith("image/")) {
                problems.push(`„${file.name}“ не е снимка.`);
            } else if (maxFileSize && file.size > maxFileSize) {
                problems.push(`„${file.name}“ е по-голяма от ${megabytes(maxFileSize)}.`);
            } else if (added().length >= maxFiles || total + file.size > maxTotal) {
                problems.push(added().length >= maxFiles
                    ? `Наведнъж се качват до ${maxFiles} снимки. Запиши публикацията и добави останалите.`
                    : `Наведнъж се качват общо до ${megabytes(maxTotal)}. Запиши публикацията и добави останалите.`);
                break;
            } else {
                pictures.push(newPicture(file));
                total += file.size;
                count += 1;
            }
        }
        commit();
        const done = count ? `${count === 1 ? "Добавена е 1 снимка" : `Добавени са ${count} снимки`}. Ще се качат, когато запишеш.` : "";
        say([done, ...problems].filter(Boolean).join(" "), problems.length > 0);
    }

    add.addEventListener("click", () => input.click());
    input.addEventListener("change", () => {
        const chosen = [...input.files];
        const known = new Set(added().map((picture) => picture.file));
        addFiles(chosen.filter((file) => !known.has(file)));
    });
    const carriesFiles = (event) => event.dataTransfer?.types?.includes("Files");
    ["dragenter", "dragover"].forEach((name) => box.addEventListener(name, (event) => {
        if (carriesFiles(event)) {
            event.preventDefault();
            box.classList.add("is-over");
        }
    }));
    ["dragleave", "drop"].forEach((name) => box.addEventListener(name, (event) => {
        if (name === "drop" || !box.contains(event.relatedTarget)) box.classList.remove("is-over");
    }));
    box.addEventListener("drop", (event) => {
        if (carriesFiles(event)) {
            event.preventDefault();
            addFiles([...event.dataTransfer.files]);
        }
    });

    // ---------- One picture: description, text below it, the important part ----------

    const dialog = make("dialog", "gg-dialog");
    dialog.setAttribute("aria-label", "Снимка от галерията");
    dialog.innerHTML = `
        <div class="gg-top">
            <strong class="gg-count"></strong>
            <button type="button" class="gg-close" aria-label="Затвори"><span class="material-symbols-outlined" aria-hidden="true">close</span></button>
        </div>
        <div class="gg-focus"><img alt=""><span class="gg-dot" aria-hidden="true"></span></div>
        <p class="gg-help">Натисни най-важното място, например лицата. То винаги ще се вижда, когато снимката се изрязва.</p>
        <label for="gg-alt">Какво се вижда на снимката?</label>
        <textarea id="gg-alt" rows="2" maxlength="255" placeholder="Например: Отборът с купата пред училището"></textarea>
        <p class="gg-help">Чете се на незрящи хора и помага на Google.</p>
        <label for="gg-title">Текст под снимката (по избор)</label>
        <input id="gg-title" type="text" maxlength="150">
        <label for="gg-place">Място в галерията</label>
        <select id="gg-place"></select>
        <div class="gg-buttons">
            <button type="button" class="gg-prev">Предишна</button>
            <button type="button" class="gg-next">Следваща</button>
            <button type="button" class="gg-done">Готово</button>
        </div>`;
    document.body.append(dialog);
    const part = (name) => dialog.querySelector(name);
    let current = null;

    function edit(picture) {
        current = picture;
        const visible = alive();
        const place = visible.indexOf(picture);
        part(".gg-count").textContent = `Снимка ${place + 1} от ${visible.length}`;
        part(".gg-focus img").src = picture.url;
        part("#gg-alt").value = picture.get("alt_text");
        part("#gg-title").value = picture.get("title");
        const select = part("#gg-place");
        select.replaceChildren(...visible.map((_, index) => new Option(index ? String(index + 1) : "1 — водеща", String(index))));
        select.value = String(place);
        select.disabled = Boolean(picture.locked);
        part(".gg-prev").disabled = place === 0;
        part(".gg-next").disabled = place === visible.length - 1;
        placeDot();
        if (!dialog.open) dialog.showModal();
        part("#gg-alt").focus();
    }

    function placeDot() {
        part(".gg-dot").style.left = `${current.get("focus_x") || 50}%`;
        part(".gg-dot").style.top = `${current.get("focus_y") || 50}%`;
    }

    function keep() {
        if (!current) return;
        const changed = current.get("alt_text") !== part("#gg-alt").value.trim()
            || current.get("title") !== part("#gg-title").value.trim();
        if (changed) {
            current.set("alt_text", part("#gg-alt").value.trim());
            current.set("title", part("#gg-title").value.trim());
            commit();
        }
    }

    part(".gg-focus").addEventListener("click", (event) => {
        const area = part(".gg-focus img").getBoundingClientRect();
        const percent = (value, start, size) => Math.round(Math.max(0, Math.min(1, (value - start) / size)) * 100);
        current.set("focus_x", percent(event.clientX, area.left, area.width));
        current.set("focus_y", percent(event.clientY, area.top, area.height));
        placeDot();
        commit();
    });
    part("#gg-place").addEventListener("change", (event) => {
        keep();
        move(current, Number(event.target.value));
        edit(current);
    });
    const go = (step) => {
        keep();
        const next = alive()[alive().indexOf(current) + step];
        if (next) edit(next);
        else dialog.close();
    };
    part(".gg-prev").addEventListener("click", () => go(-1));
    part(".gg-next").addEventListener("click", () => go(1));
    part(".gg-done").addEventListener("click", () => dialog.close());
    part(".gg-close").addEventListener("click", () => dialog.close());
    part("#gg-alt").addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.isComposing) {
            event.preventDefault(); // Enter goes to the next picture, so many are described quickly
            go(1);
        }
    });
    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("close", () => {
        keep();
        const tile = tiles.get(current);
        current = null;
        tile?.querySelector(".gg-open").focus();
    });

    // ---------- Leaving and saving ----------

    let sending = false;
    // On the document: after every check of the form had its chance to stop the saving.
    document.addEventListener("submit", (event) => {
        if (event.target !== form || event.defaultPrevented) return;
        sending = true;
        if (added().length) say(`Качвам ${added().length === 1 ? "снимката" : `${added().length} снимки`}… Не затваряй страницата.`);
    });
    window.addEventListener("beforeunload", (event) => {
        // The text is kept (post_drafts.js), chosen files cannot be.
        if (added().length && !sending) event.preventDefault();
    });

    window.postGallery = {
        addFiles,
        urls: () => alive().map((picture) => picture.url),
        added: () => added().length,
        missing: () => alive().filter((picture) => !picture.get("alt_text")).length,
        count: () => alive().length,
        editFirstMissing() {
            const picture = alive().find((other) => !other.get("alt_text"));
            if (picture) edit(picture);
        },
    };
    paint();
});
