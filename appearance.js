/* Honor the portal's explicit appearance on focused pages without touching link payloads. */
(() => {
  try {
    const value = localStorage.getItem("ibajuraj-appearance");
    if (value === "light" || value === "dark") document.documentElement.dataset.theme = value;
  } catch (_) {}
})();
