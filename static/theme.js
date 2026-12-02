"use strict";

(() => {
  const key = "obra-theme";
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let preference;
  let button;
  try { preference = localStorage.getItem(key); } catch { /* Storage may be disabled. */ }

  function apply() {
    const dark = preference === "dark" || (preference !== "light" && system.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    button?.setAttribute("aria-checked", String(dark));
  }

  apply();
  system.addEventListener("change", apply);
  window.addEventListener("storage", event => {
    if (event.key !== key && event.key !== null) return;
    preference = event.newValue;
    apply();
  });
  document.addEventListener("DOMContentLoaded", () => {
    button = document.querySelector("[data-theme-toggle]");
    apply();
    button.hidden = false;
    button.addEventListener("click", () => {
      preference = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem(key, preference); } catch { /* Keep the current tab usable. */ }
      apply();
    });
  });
})();
