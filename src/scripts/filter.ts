import { EASE_OUT, prefersReducedMotion } from "./motion";

const LEAVE_MS = 120;
const MOVE_MS = 320;
const ENTER_MS = 280;
const STAGGER_MS = 35;

const work = document.querySelector<HTMLElement>("[data-work]");
const ledger = work?.querySelector<HTMLElement>("[data-ledger]");
if (work && ledger) setUpFilters(work, ledger);

function setUpFilters(work: HTMLElement, ledger: HTMLElement) {
  const themeButtons = [...work.querySelectorAll<HTMLButtonElement>("[data-theme-filter]")];
  const tagButtons = [...work.querySelectorAll<HTMLButtonElement>("[data-tag-filter]")];
  const marker = work.querySelector<HTMLElement>("[data-tab-marker]");
  const count = work.querySelector<HTMLElement>("[data-filter-count]");
  const footer = document.querySelector<HTMLElement>(".site-footer");
  const items = [...ledger.querySelectorAll<HTMLElement>("[data-item]")].map((element) => ({
    element,
    theme: element.dataset.themeId ?? "",
    tags: JSON.parse(element.dataset.tags ?? "[]") as string[],
  }));

  let theme = "";
  let tag = "";
  let latestRun = 0;
  let animations: Animation[] = [];

  const matches = (item: (typeof items)[number], wantedTheme: string, wantedTag: string) =>
    (!wantedTheme || item.theme === wantedTheme) && (!wantedTag || item.tags.includes(wantedTag));

  function moveMarker() {
    const active = themeButtons.find((button) => button.dataset.themeFilter === theme);
    if (!marker || !active) return;
    const x = active.offsetLeft;
    const y = active.offsetTop + active.offsetHeight;
    // The marker is 100px wide, so scaling it by width / 100 matches the tab.
    marker.style.transform = `translate(${x}px, ${y}px) scaleX(${active.offsetWidth / 100})`;
  }

  function updateControls(visibleCount: number) {
    for (const button of themeButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.themeFilter === theme));
    }
    for (const button of tagButtons) {
      const value = button.dataset.tagFilter ?? "";
      button.setAttribute("aria-pressed", String(value === tag));
      button.disabled = !items.some((item) => matches(item, theme, value));
    }
    if (count) {
      const noun = items.length === 1 ? "entry" : "entries";
      count.textContent =
        visibleCount === items.length ? `${items.length} ${noun}` : `${visibleCount} of ${items.length} ${noun}`;
    }
    moveMarker();
  }

  async function updateList(animate: boolean) {
    const run = ++latestRun;
    const next = new Set(items.filter((item) => matches(item, theme, tag)));
    const show = () => items.forEach((item) => (item.element.hidden = !next.has(item)));

    // From here on, showing an item must not replay the page-load animation.
    ledger.dataset.ready = "";

    if (!animate || prefersReducedMotion()) {
      animations.forEach((animation) => animation.cancel());
      show();
      return;
    }

    const wasVisible = items.filter((item) => !item.element.hidden);
    const before = new Map(wasVisible.map((item) => [item, item.element.getBoundingClientRect().top]));
    const footerBefore = footer?.getBoundingClientRect().top ?? 0;
    animations.forEach((animation) => animation.cancel());

    const leaving = wasVisible.filter((item) => !next.has(item));
    animations = leaving.map((item) =>
      item.element.animate({ opacity: [1, 0] }, { duration: LEAVE_MS, easing: "ease-out", fill: "forwards" }),
    );
    await Promise.allSettled(animations.map((animation) => animation.finished));
    if (run !== latestRun) return;

    show();
    animations.forEach((animation) => animation.cancel());

    // Read every position first, then animate, so the browser lays out only once.
    const moves = [...next].map((item) => {
      const top = before.get(item);
      return { item, shift: top === undefined ? null : top - item.element.getBoundingClientRect().top };
    });

    const footerShift = footer ? footerBefore - footer.getBoundingClientRect().top : 0;

    let entered = 0;
    animations = moves.flatMap(({ item, shift }) => {
      if (shift === 0) return [];
      const enters = shift === null;
      return item.element.animate(
        enters
          ? { opacity: [0, 1], transform: ["translateY(10px)", "none"] }
          : { transform: [`translateY(${shift}px)`, "none"] },
        {
          duration: enters ? ENTER_MS : MOVE_MS,
          delay: enters ? Math.min(entered++, 6) * STAGGER_MS : 0,
          easing: EASE_OUT,
          fill: "backwards",
        },
      );
    });
    // The footer moves with the list; otherwise sliding items would cross it.
    if (footer && footerShift !== 0) {
      animations.push(
        footer.animate(
          { transform: [`translateY(${footerShift}px)`, "none"] },
          { duration: MOVE_MS, easing: EASE_OUT },
        ),
      );
    }
  }

  function apply({ animate }: { animate: boolean }) {
    if (tag && !items.some((item) => matches(item, theme, tag))) tag = "";
    updateControls(items.filter((item) => matches(item, theme, tag)).length);
    void updateList(animate);
  }

  function saveToUrl() {
    const url = new URL(window.location.href);
    for (const [key, value] of [["theme", theme], ["tag", tag]] as const) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    window.history.replaceState(null, "", url);
  }

  for (const button of themeButtons) {
    button.addEventListener("click", () => {
      theme = button.dataset.themeFilter ?? "";
      apply({ animate: true });
      saveToUrl();
    });
  }

  for (const button of tagButtons) {
    button.addEventListener("click", () => {
      const value = button.dataset.tagFilter ?? "";
      tag = tag === value ? "" : value;
      apply({ animate: true });
      saveToUrl();
    });
  }

  // Values from the address bar are only used when they match an existing button.
  const params = new URLSearchParams(window.location.search);
  const known = (buttons: HTMLButtonElement[], key: "themeFilter" | "tagFilter", wanted: string | null) =>
    buttons.find((button) => button.dataset[key]?.toLowerCase() === wanted?.toLowerCase())?.dataset[key] ?? "";
  theme = known(themeButtons, "themeFilter", params.get("theme"));
  tag = known(tagButtons, "tagFilter", params.get("tag"));

  if (theme || tag) apply({ animate: false });
  else moveMarker();

  new ResizeObserver(moveMarker).observe(work);
  // The first position is set without a transition; later ones slide.
  requestAnimationFrame(() => marker?.setAttribute("data-ready", ""));
}
