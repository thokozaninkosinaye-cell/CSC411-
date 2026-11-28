"use strict";
/* Light / dark mode. Loaded in <head> so the theme is applied before the page paints (no flash).
   First visit follows the system preference; after that the visitor's choice is remembered. */
(function () {
  const KEY = "lsc-theme";
  const root = document.documentElement;

  function stored() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }      // storage can be blocked
  }
  function preferred() {
    const s = stored();
    if (s === "dark" || s === "light") return s;
    const dark = typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: dark)").matches;
    return dark ? "dark" : "light";
  }
  function apply(theme) {
    root.setAttribute("data-theme", theme);
    const btn = document.getElementById("theme-toggle");
    if (btn) {
      btn.textContent = theme === "dark" ? "\u2600 Light mode" : "\u263E Dark mode";   // sun / moon
      btn.setAttribute("aria-pressed", String(theme === "dark"));
      btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
    }
  }
  function toggle() {
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch (e) { /* remembering is optional */ }
    apply(next);
  }

  apply(preferred());
  document.addEventListener("DOMContentLoaded", function () {
    apply(root.getAttribute("data-theme"));                                    // now the button exists
    const btn = document.getElementById("theme-toggle");
    if (btn) btn.addEventListener("click", toggle);
  });
})();
