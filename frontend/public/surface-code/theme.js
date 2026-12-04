(() => {
  const page = document.documentElement;
  const preferred = new URLSearchParams(location.search).get("theme");
  if (preferred === "light" || preferred === "dark") {
    page.dataset.theme = preferred;
    return;
  }
  const device = matchMedia("(prefers-color-scheme: dark)");
  let host;
  try { if (parent !== window) host = parent.document.documentElement; }
  catch { /* A standalone copy uses its browser preference. */ }
  function applyTheme() {
    const hostTheme = host?.dataset.theme;
    const computed = host && getComputedStyle(host).colorScheme;
    page.dataset.theme = hostTheme === "light" || hostTheme === "dark" ? hostTheme
      : computed === "light" || computed === "dark" ? computed : device.matches ? "dark" : "light";
  }
  applyTheme();
  device.addEventListener("change", applyTheme);
  if (host) {
    new MutationObserver(applyTheme).observe(host, { attributes: true, attributeFilter: ["data-theme", "class", "style"] });
  }
})();
