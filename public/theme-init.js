// Loaded before first paint, so the page never flashes in the wrong theme.
// It is a separate file because the security policy blocks inline scripts.
(function () {
  var root = document.documentElement;
  var theme = null;
  try {
    theme = localStorage.getItem("theme");
  } catch (_) {
    // Storage can be blocked by the browser; the system preference still applies.
  }
  if (theme !== "dark" && theme !== "light") {
    theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  root.dataset.theme = theme;
  root.classList.add("js");
})();
