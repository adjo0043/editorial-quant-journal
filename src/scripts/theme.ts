import { prefersReducedMotion } from "./motion";

const root = document.documentElement;
const button = document.querySelector<HTMLButtonElement>("[data-theme-toggle]");

function setTheme(theme: "dark" | "light") {
  root.dataset.theme = theme;
  button?.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} theme`);
}

setTheme(root.dataset.theme === "dark" ? "dark" : "light");

button?.addEventListener("click", () => {
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  try {
    localStorage.setItem("theme", next);
  } catch {
    // The choice still applies to this page when storage is blocked.
  }

  // A view transition cross-fades two snapshots on the compositor. Transitioning
  // every element's colours instead would repaint the whole page on each frame.
  if (typeof document.startViewTransition === "function" && !prefersReducedMotion()) {
    document.startViewTransition(() => setTheme(next));
  } else {
    setTheme(next);
  }
});
