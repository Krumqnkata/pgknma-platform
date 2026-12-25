/* What is in the post form, for the site next to it (site_preview.js). */
window.addEventListener("load", () => {
    "use strict";

    const panel = document.getElementById("post-preview");
    const form = document.getElementById("posts_form");
    if (!panel || !form) {
        return;
    }
    const saved = JSON.parse(document.getElementById("saved-post").textContent);
    const field = (name) => form.elements[name];
    const objectUrls = new Map();
    const fileUrl = (file) => {
        if (!objectUrls.has(file)) {
            objectUrls.set(file, URL.createObjectURL(file));
        }
        return objectUrls.get(file);
    };
    const files = (name) => [...(form.querySelector(`input[type=file][name="${name}"]`)?.files || [])];

    /* „25.12.2026“ or „2026-12-25“, as the field of the admin gives it. */
    function date() {
        const [first, second, third] = (field("published_at_0")?.value || "").split(/[.\-/]/).map(Number);
        if (!first || !second || !third) return saved.published_at || new Date().toISOString();
        return new Date(first > 31 ? first : third, second - 1, first > 31 ? third : first, 12).toISOString();
    }

    function read(view) {
        const removed = form.querySelector("input[name='banner-clear']")?.checked;
        const [newBanner] = files("banner");
        const content = form.querySelector("textarea[name=content]")?.value ?? "";
        const hook = field("hook")?.value.trim() || "";
        const urls = window.postGallery?.urls() || [...saved.gallery.map(({ thumbnail_url: thumbnail, image_url: image }) => thumbnail || image), ...files("gallery_images").map(fileUrl)];
        const post = {
            ...saved,
            title: field("title")?.value.trim() || "Заглавие",
            hook: hook || "Кратко въведение",
            content: content.trim() || "*Тук ще се появи текстът.*",
            banner: newBanner ? fileUrl(newBanner) : removed ? null : panel.dataset.banner || null,
            categories: [...form.querySelectorAll("input[name=categories]:checked")].map((box) => ({
                id: Number(box.value), full_name: (box.closest("label") || form.querySelector(`label[for="${box.id}"]`))?.textContent.trim() || "", short_name: "",
            })),
            published_at: date(),
            gallery: urls.map((url, index) => ({
                id: index, image_url: url, display_url: url, thumbnail_url: url, title: "", alt_text: "", position: index, is_featured: false, focus_x: 50, focus_y: 50,
            })),
            photo_count: urls.length,
            read_time: Math.max(1, Math.ceil(`${content} ${hook}`.split(/\s+/).filter(Boolean).length / 200)),
        };
        return { post, view: view === "card" ? "card" : "article" };
    }

    const preview = window.sitePreview(panel, {
        path: "/preview/draft", views: { phone: 375, computer: 1100, card: 420 }, read: (kind) => (kind === "post" ? read(preview?.view()) : null),
    });
    form.addEventListener("input", preview.update);
    form.addEventListener("change", preview.update);
});
