/*
 * „Медийна библиотека“: the grid of all pictures, videos and files.
 *
 * On its own page files are dragged in and looked at. In the post form the same grid opens in a
 * window; a chosen picture goes into the ordinary file field, as if it came from the computer, so
 * every check of the form and of the server stays the same.
 */
(() => {
    "use strict";

    const itemsUrl = document.currentScript.dataset.libraryItems;

    const make = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        if (className?.includes("material-symbols-outlined")) node.setAttribute("aria-hidden", "true");
        return node;
    };
    const icon = (name) => make("span", "material-symbols-outlined", name);
    const button = (className, text, iconName) => {
        const node = make("button", className);
        node.type = "button";
        if (iconName) node.append(icon(iconName));
        if (text) node.append(make("span", "", text));
        return node;
    };
    const labelOf = (item) => item.title || item.text || item.name;

    /** Tabs, a search field and a grid that loads more when it is scrolled to the end. */
    function library(root, { kind = "", tabs = [], onOpen, chosen, mayChoose, empty }) {
        let next = 0;
        let turn = 0;
        const items = new Map();

        const bar = make("div", "ml-bar");
        tabs.forEach((tab) => {
            tab.addEventListener("click", () => { kind = tab.dataset.kind; load(true); });
            bar.append(tab);
        });
        bar.hidden = !tabs.length;
        bar.setAttribute("role", "group");
        bar.setAttribute("aria-label", "Вид");
        const search = make("input", "ml-search");
        search.type = "search";
        search.placeholder = "Търси по име, описание или публикация";
        search.setAttribute("aria-label", search.placeholder);
        let typing;
        search.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(true), 300); });
        search.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
        const grid = make("ul", "ml-grid");
        const status = make("p", "ml-status");
        status.setAttribute("role", "status");
        const more = button("ml-more", "Покажи още");
        more.addEventListener("click", () => load(false));
        const head = make("div", "ml-head");
        head.append(bar, search);
        root.append(head, status, grid, more);

        const tileOf = (item) => {
            const tile = make("li", `ml-tile is-${item.kind}`);
            tile.dataset.key = item.key;
            const open = button("ml-open");
            open.setAttribute("aria-label", `${{ image: "Снимка", video: "Видео", file: "Файл" }[item.kind]}: ${labelOf(item)}`);
            const picture = make("span", "ml-picture");
            if (item.thumb) {
                const image = make("img");
                image.src = item.thumb;
                image.alt = "";
                image.loading = "lazy";
                image.decoding = "async";
                image.addEventListener("error", () => image.replaceWith(icon("broken_image")), { once: true });
                picture.append(image);
            } else {
                picture.append(icon(item.kind === "video" ? "movie" : "description"));
            }
            if (item.kind === "video") picture.append(make("span", "material-symbols-outlined ml-play", "play_circle"));
            if (item.state) picture.append(make("span", "ml-state", item.state));
            open.append(picture, make("strong", "", labelOf(item)), make("small", "", item.place || item.post?.title || "Още неизползвано"));
            open.addEventListener("click", () => onOpen(item, tile));
            tile.append(open);
            if (mayChoose(item)) {
                const check = button("ml-check", "", "check");
                check.setAttribute("aria-label", `Избери ${labelOf(item)}`);
                check.setAttribute("aria-pressed", String(chosen.has(item.key)));
                check.addEventListener("click", () => toggle(item));
                tile.append(check);
            }
            tile.classList.toggle("is-chosen", chosen.has(item.key));
            return tile;
        };

        function toggle(item) {
            if (chosen.has(item.key)) chosen.delete(item.key);
            else chosen.set(item.key, item);
            const tile = grid.querySelector(`[data-key="${item.key}"]`);
            tile?.classList.toggle("is-chosen", chosen.has(item.key));
            tile?.querySelector(".ml-check")?.setAttribute("aria-pressed", String(chosen.has(item.key)));
            root.dispatchEvent(new Event("library:chosen"));
        }

        async function load(again) {
            const mine = ++turn;
            if (again) next = 0;
            tabs.forEach((tab) => tab.setAttribute("aria-pressed", String(tab.dataset.kind === kind)));
            root.classList.add("is-loading");
            try {
                const answer = await fetch(`${itemsUrl}?${new URLSearchParams({ kind, q: search.value.trim(), start: next || 0 })}`);
                if (!answer.ok) throw new Error();
                const data = await answer.json();
                if (mine !== turn) return; // something newer was asked for meanwhile
                if (again) { grid.replaceChildren(); items.clear(); }
                data.items.forEach((item) => { items.set(item.key, item); grid.append(tileOf(item)); });
                next = data.next;
                more.hidden = !next;
                status.textContent = items.size ? "" : search.value.trim() ? "Няма нищо с тези думи." : empty(kind);
            } catch {
                if (mine === turn) status.textContent = "Библиотеката не се зареди. Провери интернета и опитай пак.";
            } finally {
                if (mine === turn) root.classList.remove("is-loading");
            }
        }

        new IntersectionObserver(([entry]) => {
            if (entry.isIntersecting && next && !root.classList.contains("is-loading")) load(false);
        }, { rootMargin: "400px" }).observe(more);
        load(true);
        return {
            toggle, reload: () => load(true), items,
            replace(item) {
                const old = grid.querySelector(`[data-key="${item.key}"]`);
                items.set(item.key, item);
                if (old) old.replaceWith(tileOf(item));
                else grid.prepend(tileOf(item));
                status.textContent = "";
            },
            remove(key) { items.delete(key); chosen.delete(key); grid.querySelector(`[data-key="${key}"]`)?.remove(); },
        };
    }

    const makeDialog = (className, name) => {
        const dialog = make("dialog", `ml-dialog ${className}`);
        dialog.setAttribute("aria-label", name);
        dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
        document.body.append(dialog);
        return dialog;
    };
    const closeButton = (dialog) => {
        const close = button("ml-close", "", "close");
        close.setAttribute("aria-label", "Затвори");
        close.addEventListener("click", () => dialog.close());
        return close;
    };

    // ---------- Uploading ----------

    /** `upload(file, onProgress)` gives the new thing of the library; a video goes in parts. */
    function uploader({ uploadUrl, videoUrl, videoExtensions = "" }, csrf) {
        const send = (url, fields, onProgress) => new Promise((resolve, reject) => {
            const body = new FormData();
            Object.entries(fields).forEach(([name, value]) => body.append(name, value));
            const request = new XMLHttpRequest(); // fetch does not say how much has gone out
            request.open("POST", url);
            request.setRequestHeader("X-CSRFToken", csrf);
            request.responseType = "json";
            if (onProgress) request.upload.addEventListener("progress", (event) => onProgress(event.loaded));
            request.onload = () => {
                if (request.status < 300 && request.response) resolve(request.response);
                else reject(Object.assign(new Error(request.response?.error || (request.status === 403 ? "Нямаш право за това или сесията е изтекла." : `Сървърът не прие файла (грешка ${request.status}).`)), { data: request.response || {} }));
            };
            request.onerror = () => reject(Object.assign(new Error("Връзката прекъсна. Опитай пак."), { offline: true }));
            request.send(body);
        });

        async function sendVideo(file, onProgress) {
            const start = await send(videoUrl, { name: file.name, size: file.size, library: "1" });
            try {
                let offset = 0;
                for (let failures = 0; offset < file.size;) {
                    try {
                        const from = offset;
                        const answer = await send(start.part_url, { offset, part: file.slice(offset, offset + start.part_size) }, (sent) => onProgress(from + sent));
                        offset = answer.received;
                        failures = 0;
                    } catch (error) {
                        failures += 1;
                        if (failures > 5 || !(error.offline || typeof error.data?.received === "number")) throw error;
                        if (typeof error.data?.received === "number") offset = error.data.received;
                        else await new Promise((resolve) => setTimeout(resolve, 1000 * 2 ** failures));
                    }
                }
                await send(start.finish_url, {});
            } catch (error) {
                send(start.cancel_url, {}).catch(() => {});
                throw error;
            }
            const { items } = await (await fetch(`${itemsUrl}?keys=v${start.id}`)).json();
            return items[0];
        }

        const isVideo = (file) => videoExtensions.split(",").includes(file.name.split(".").pop().toLowerCase());
        const upload = async (file, onProgress) => {
            if (isVideo(file)) {
                if (!videoUrl) throw new Error("Нямаш право да качваш видеа.");
                return sendVideo(file, onProgress);
            }
            if (file.size > 95 * 1024 * 1024) throw new Error("Файлът е над 95 MB.");
            return (await send(uploadUrl, { file }, onProgress)).item;
        };
        return { send, upload };
    }

    // ---------- The page ----------

    function startPage(page) {
        const csrf = page.querySelector('[name="csrfmiddlewaretoken"]').value;
        const { uploadUrl, postUrl } = page.dataset;
        const chosen = new Map();
        const tabs = [...page.querySelector("[data-kinds]").content.children].map((tab) => tab.cloneNode(true));

        const queue = make("ul", "ml-queue");
        const drop = make("div", "ml-drop");
        if (uploadUrl) {
            const picker = make("input");
            picker.type = "file";
            picker.multiple = true;
            picker.hidden = true;
            picker.hasChangeListener = true; // Unfold must not write the file name in a field next to it
            const choose = button("ml-choose", "Качи файлове", "upload");
            choose.addEventListener("click", () => picker.click());
            picker.addEventListener("change", () => { [...picker.files].forEach(add); picker.value = ""; });
            drop.append(icon("cloud_upload"), make("p", "", "Пусни тук снимки, видеа и файлове от компютъра"), choose, picker);
            page.append(drop);
        }
        page.append(queue);

        const { send, upload } = uploader(page.dataset, csrf);

        let running = Promise.resolve();
        let waiting = 0;
        function add(file) {
            const row = make("li");
            const text = make("small", "", "Чака ред");
            const progress = make("progress");
            progress.max = file.size || 1;
            progress.value = 0;
            row.append(make("strong", "", file.name), text, progress);
            queue.append(row);
            const onProgress = (sent) => {
                progress.value = sent;
                text.textContent = sent >= file.size ? "Подготвям я…" : `${Math.round((100 * sent) / file.size)}%`;
            };
            waiting += 1;
            running = running.then(async () => {
                try {
                    const item = await upload(file, onProgress);
                    if (item) grid.replace(item);
                    row.remove();
                } catch (error) {
                    progress.remove();
                    row.classList.add("is-error");
                    text.textContent = error.message;
                    const hide = button("ml-close", "", "close");
                    hide.setAttribute("aria-label", "Скрий съобщението");
                    hide.addEventListener("click", () => row.remove());
                    row.append(hide);
                } finally {
                    waiting -= 1;
                }
            });
        }
        window.addEventListener("beforeunload", (event) => { if (waiting) event.preventDefault(); });

        if (uploadUrl) {
            let inside = 0;
            const carriesFiles = (event) => event.dataTransfer?.types?.includes("Files");
            const mark = () => page.classList.toggle("is-over", inside > 0);
            document.addEventListener("dragenter", (event) => { if (carriesFiles(event)) { inside += 1; mark(); } });
            document.addEventListener("dragleave", (event) => { if (carriesFiles(event)) { inside = Math.max(0, inside - 1); mark(); } });
            document.addEventListener("dragover", (event) => { if (carriesFiles(event)) event.preventDefault(); });
            document.addEventListener("drop", (event) => {
                if (!carriesFiles(event)) return;
                event.preventDefault();
                inside = 0;
                mark();
                [...event.dataTransfer.files].forEach(add);
            });
        }

        // ---------- One thing ----------

        const dialog = makeDialog("ml-details", "Подробности");
        const showDetails = (item) => {
            const view = make("div", "ml-view");
            if (item.kind === "image") {
                const image = make("img");
                image.src = item.url;
                image.alt = item.text || "";
                view.append(image);
            } else if (item.kind === "video" && item.url) {
                const video = make("video");
                video.src = item.url;
                video.poster = item.thumb;
                video.controls = true;
                view.append(video);
            } else {
                view.append(icon(item.kind === "video" ? "movie" : "description"));
            }
            const side = make("div", "ml-side");
            side.append(make("h2", "", labelOf(item)), make("p", "ml-facts", [item.name, item.size, item.date, item.state].filter(Boolean).join(" · ")));
            if (item.post) {
                const where = make("p", "ml-where", "Използва се в ");
                const link = make("a", "", item.post.title);
                link.href = item.post.url;
                where.append(link);
                side.append(where);
            }
            if (item.can_change) {
                const form = make("form", "ml-name");
                const label = make("label", "", "Име за търсене");
                const input = make("input");
                input.id = "ml-name";
                input.maxLength = 150;
                input.value = item.title;
                input.placeholder = "Например: Откриване на учебната година";
                label.htmlFor = input.id;
                const save = button("", "Запази");
                save.type = "submit";
                form.append(label, input, save);
                form.addEventListener("submit", async (event) => {
                    event.preventDefault();
                    try {
                        item.title = (await send(itemsUrl.replace(/items\/$/, `${item.key}/rename/`), { title: input.value })).title;
                        grid.replace(item);
                        dialog.close();
                    } catch (error) { note.textContent = error.message; }
                });
                side.append(form);
            }
            const buttons = make("div", "ml-buttons");
            if (postUrl && !(item.kind === "video" && item.post)) {
                const use = make("a", "ml-primary");
                use.href = `${postUrl}?library=${item.key}`;
                use.append(icon("post_add"), make("span", "", "Нова публикация с това"));
                buttons.append(use);
            }
            if (item.url) {
                const copy = button("", "Копирай адреса", "link");
                copy.addEventListener("click", async () => {
                    await navigator.clipboard.writeText(new URL(item.url, location.href).href);
                    copy.lastChild.textContent = "Копиран";
                });
                const open = make("a");
                open.href = item.url;
                open.target = "_blank";
                open.rel = "noopener";
                open.append(icon("open_in_new"), make("span", "", "Отвори"));
                buttons.append(copy, open);
            }
            if (item.can_change) {
                const remove = button("ml-danger", "Изтрий", "delete");
                remove.addEventListener("click", async () => {
                    if (!remove.dataset.sure) { // the second click does it
                        remove.dataset.sure = "1";
                        remove.lastChild.textContent = "Сигурно ли е? Изтрива се завинаги";
                        return;
                    }
                    try {
                        await send(itemsUrl.replace(/items\/$/, `${item.key}/remove/`), {});
                        grid.remove(item.key);
                        showChosen();
                        dialog.close();
                    } catch (error) { note.textContent = error.message; }
                });
                buttons.append(remove);
            }
            const note = make("p", "ml-note");
            note.setAttribute("role", "alert");
            side.append(buttons, note);
            dialog.replaceChildren(closeButton(dialog), view, side);
            dialog.showModal();
        };
        dialog.addEventListener("close", () => dialog.replaceChildren()); // a video stops

        const grid = library(page, {
            tabs, chosen, onOpen: showDetails, mayChoose: (item) => Boolean(postUrl) && !(item.kind === "video" && item.post),
            empty: (kind) => (kind === "free" ? "Тук чакат файловете, които още не са в публикация. Качи нещо отгоре." : "Още няма нищо."),
        });

        const basket = make("div", "ml-basket");
        basket.hidden = true;
        const count = make("strong");
        const write = make("a", "ml-primary");
        write.append(icon("post_add"), make("span", "", "Нова публикация с тях"));
        const clear = button("", "Откажи");
        clear.addEventListener("click", () => [...chosen.values()].forEach(grid.toggle));
        basket.append(count, write, clear);
        document.body.append(basket);
        const showChosen = () => {
            basket.hidden = !chosen.size;
            count.textContent = chosen.size === 1 ? "Избран 1" : `Избрани ${chosen.size}`;
            write.href = `${postUrl}?library=${[...chosen.keys()].join(",")}`;
        };
        page.addEventListener("library:chosen", showChosen);
    }

    // ---------- The post form ----------

    function startForm(form) {
        const banner = form.querySelector('input[type="file"][name="banner"]');
        const files = form.querySelector('input[type="file"][name="gallery_documents"]');
        const videos = form.querySelector("[data-ux-videos]");

        /** The chosen thing as a file from the computer. */
        const download = async (item) => {
            const answer = await fetch(item.url);
            if (!answer.ok) throw new Error();
            const blob = await answer.blob();
            return new File([blob], item.name, { type: blob.type, lastModified: 0 });
        };
        const put = (input, chosen) => {
            const list = new DataTransfer();
            chosen.forEach((file) => list.items.add(file));
            input.files = list.files;
            input.dispatchEvent(new Event("change", { bubbles: true }));
        };
        /** Pictures go to the gallery, files to the documents, videos to the videos. */
        const use = async (items, target, say) => {
            const failed = [];
            const loaded = { image: [], file: [] };
            let done = 0;
            for (const item of items.filter(({ kind }) => kind !== "video")) {
                say(`Взимам ${done += 1} от ${items.length}…`);
                try { loaded[item.kind].push(await download(item)); } catch { failed.push(item.name); }
            }
            if (target === "banner") {
                if (loaded.image.length) put(banner, loaded.image.slice(0, 1));
            } else if (loaded.image.length) {
                window.postGallery?.addFiles(loaded.image);
            }
            if (loaded.file.length && files) put(files, [...files.files, ...loaded.file]);
            const films = items.filter(({ kind }) => kind === "video");
            if (films.length) videos?.dispatchEvent(new CustomEvent("library:videos", { detail: films }));
            return failed.length ? `Не успях да взема: ${failed.join(", ")}.` : "";
        };

        const pick = (kind, target) => {
            const dialog = makeDialog("ml-pick", "Медийна библиотека");
            const chosen = new Map();
            const head = make("div", "ml-pick-head");
            head.append(make("h2", "", target === "banner" ? "Избери корица" : { image: "Избери снимки", video: "Избери видеа", file: "Избери файлове" }[kind]), closeButton(dialog));
            const body = make("div", "ml ml-pick-body");
            const foot = make("div", "ml-pick-foot");
            const note = make("p", "ml-note", kind === "video" ? "Тук са видеата, които още не са в публикация." : "");
            note.setAttribute("role", "status");
            const add = button("ml-primary", "Добави", "add");
            foot.append(note, add);
            dialog.append(head, body, foot);
            const grid = library(body, {
                // A video is in one post at most; pictures and files are copied.
                kind: kind === "video" ? "free-video" : kind, chosen, mayChoose: () => true,
                onOpen: (item) => {
                    if (target === "banner") [...chosen.values()].filter(({ key }) => key !== item.key).forEach(grid.toggle);
                    grid.toggle(item);
                },
                empty: () => "Още няма нищо. Качи файлове от „Медийна библиотека“ в менюто.",
            });
            const refresh = () => {
                add.disabled = !chosen.size;
                add.lastChild.textContent = chosen.size > 1 ? `Добави избраните ${chosen.size}` : "Добави";
            };
            body.addEventListener("library:chosen", refresh);
            refresh();
            add.addEventListener("click", async () => {
                add.disabled = true;
                const problem = await use([...chosen.values()], target, (text) => { note.textContent = text; });
                if (problem) { note.textContent = problem; refresh(); } else dialog.close();
            });
            dialog.addEventListener("close", () => dialog.remove());
            dialog.showModal();
        };

        const offer = (after, kind, target) => {
            if (!after) return;
            const open = button("ml-from", "Вземи от библиотеката", "perm_media");
            open.addEventListener("click", () => pick(kind, target));
            after.append(open);
        };
        const cell = (input) => input?.closest(".field-line, .form-row, .group") || input?.parentElement;
        offer(cell(banner), "image", "banner");
        offer(form.querySelector(".gg"), "image", "gallery");
        offer(videos, "video");
        offer(cell(files), "file");

        // „Нова публикация с тях“ from the library.
        const wanted = new URLSearchParams(location.search).get("library");
        if (wanted) {
            fetch(`${itemsUrl}?${new URLSearchParams({ keys: wanted })}`).then((answer) => answer.json()).then(({ items }) => use(items, "gallery", () => {})).catch(() => {});
            history.replaceState(null, "", location.pathname); // a refresh must not add them twice
        }
    }

    // ---------- The forms of the site (site_editor.js) ----------

    /**
     * Opens the library and gives the chosen things: [{ key, kind, url, thumb, name, title }].
     * `source` is the element with the addresses for uploading, as on the page of the library.
     */
    window.pickFromLibrary = ({ kind, many = true, source, csrf }) => new Promise((resolve) => {
        const { send, upload } = uploader(source.dataset, csrf);
        const names = { image: ["Избери снимки", "Избери снимка", "image/*"], video: ["Избери видеа", "Избери видео", "video/*"], file: ["Избери файлове", "Избери файл", ""] }[kind];
        const dialog = makeDialog("ml-pick", "Медийна библиотека");
        const chosen = new Map();
        const head = make("div", "ml-pick-head");
        head.append(make("h2", "", names[many ? 0 : 1]), closeButton(dialog));
        const body = make("div", "ml ml-pick-body");
        const foot = make("div", "ml-pick-foot");
        const note = make("p", "ml-note");
        note.setAttribute("role", "status");
        const add = button("ml-primary", "Избери", "check");
        let answer = [];

        const grid = library(body, {
            kind, chosen, mayChoose: () => true,
            onOpen: (item) => {
                if (!many) [...chosen.values()].filter(({ key }) => key !== item.key).forEach(grid.toggle);
                grid.toggle(item);
            },
            empty: () => "Още няма нищо. Качи от компютъра.",
        });
        const refresh = () => {
            add.disabled = !chosen.size;
            add.lastChild.textContent = chosen.size > 1 ? `Избери ${chosen.size}` : "Избери";
        };
        body.addEventListener("library:chosen", refresh);
        refresh();

        foot.append(note);
        if (source.dataset.uploadUrl && (kind !== "video" || source.dataset.videoUrl)) {
            const input = make("input");
            input.type = "file";
            input.multiple = many;
            input.accept = names[2];
            input.hidden = true;
            input.hasChangeListener = true; // Unfold must not write the file name in a field next to it
            const open = button("ml-upload", "Качи от компютъра", "upload");
            open.addEventListener("click", () => input.click());
            input.addEventListener("change", async () => {
                open.disabled = true;
                const problems = [];
                for (const file of input.files) {
                    try {
                        const item = await upload(file, (sent) => { note.textContent = `${file.name}: ${sent >= file.size ? "подготвям…" : `${Math.round((100 * sent) / file.size)}%`}`; });
                        if (item.kind !== kind) throw new Error({ image: "Това не е снимка.", video: "Това не е видео.", file: "Това не е документ." }[kind]);
                        grid.replace(item);
                        if (!many) [...chosen.values()].forEach(grid.toggle);
                        if (!chosen.has(item.key)) grid.toggle(item);
                    } catch (error) { problems.push(`${file.name}: ${error.message}`); }
                }
                note.textContent = problems.join(" ");
                input.value = "";
                open.disabled = false;
            });
            foot.append(open, input);
        }
        foot.append(add);
        add.addEventListener("click", async () => {
            add.disabled = true;
            try {
                // What belongs to a post is copied, so that the page does not depend on the post.
                for (const item of chosen.values()) {
                    const own = /^[mv]/.test(item.key) ? item : (await send(itemsUrl.replace(/items\/$/, `${item.key}/keep/`), {})).item;
                    answer.push(own);
                }
                dialog.close();
            } catch (error) {
                answer = [];
                note.textContent = error.message;
                add.disabled = false;
            }
        });
        dialog.addEventListener("close", () => { dialog.remove(); resolve(answer); });
        dialog.append(head, body, foot);
        dialog.showModal();
    });

    document.addEventListener("DOMContentLoaded", () => {
        const page = document.querySelector("[data-library-page]");
        if (page) startPage(page);
        const form = document.querySelector('input[type="file"][data-gallery-upload="true"]')?.form;
        if (form) startForm(form);
    });
})();
