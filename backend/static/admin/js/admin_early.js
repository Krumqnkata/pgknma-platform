/*
 * Before the first paint, so that going from page to page does not flash. Unfold (django-unfold 0.102) hides the
 * whole page until Alpine starts, because only then it knows the theme; here the theme is known at once.
 */
(() => {
    "use strict";

    const root = document.documentElement;
    let theme = "auto";
    try {
        theme = JSON.parse(localStorage.getItem("adminTheme")) || "auto";
    } catch { /* without storage it follows the device */ }
    const isDark = theme === "dark" || (theme === "auto" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (isDark) root.classList.add("dark");
    root.removeAttribute("x-cloak");
    // Alpine takes the theme over in the same moment; a class that it has not put itself it would never remove.
    document.addEventListener("alpine:init", () => root.classList.remove("dark"));
    document.addEventListener("alpine:initialized", () => root.classList.add("is-alive"));
})();
