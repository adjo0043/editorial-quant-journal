import { enableCopy } from "./copy";

const prose = document.querySelector<HTMLElement>("[data-article-prose]");
if (prose) {
  addCodeTools(prose);
  trackReading(prose);
}

function addCodeTools(prose: HTMLElement) {
  for (const pre of prose.querySelectorAll<HTMLPreElement>("pre.astro-code")) {
    const wrapper = document.createElement("div");
    wrapper.className = "code-block";
    pre.replaceWith(wrapper);
    wrapper.append(pre);

    const language = pre.dataset.language;
    if (language && language !== "plaintext" && language !== "text") {
      const label = document.createElement("span");
      label.className = "code-language";
      label.textContent = language;
      wrapper.append(label);
    }

    if (!navigator.clipboard) continue;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "code-copy";
    button.textContent = "Copy";
    enableCopy(button, () => pre.textContent ?? "");
    wrapper.append(button);
  }
}

/** Drives the progress bar and the active section from one scroll handler. */
function trackReading(prose: HTMLElement) {
  /** Distance from the top of the window at which a section becomes the current one. */
  const READING_LINE = 110;

  const bar = document.querySelector<HTMLElement>("[data-reading-progress]");
  const desktopToc = document.querySelector<HTMLElement>("[data-toc-desktop]");
  const mobileToc = document.querySelector<HTMLDetailsElement>("[data-toc-mobile]");
  const marker = document.querySelector<HTMLElement>("[data-toc-marker]");
  const currentLabel = document.querySelector<HTMLElement>("[data-toc-current]");
  const links = [...document.querySelectorAll<HTMLAnchorElement>("[data-toc-link]")];

  const sections = [...new Set(links.map((link) => decodeURIComponent(link.hash.slice(1))))]
    .map((id) => ({
      heading: document.getElementById(id),
      links: links.filter((link) => decodeURIComponent(link.hash.slice(1)) === id),
      top: 0,
    }))
    .filter((section) => section.heading !== null);

  let proseEnd = 0;
  let pageEnd = 0;
  let active: (typeof sections)[number] | null = null;
  /** Section chosen in the contents list, kept until the reader scrolls again. */
  let pinned: (typeof sections)[number] | null = null;
  let frame = 0;

  function measure() {
    const offset = window.scrollY;
    proseEnd = prose.getBoundingClientRect().bottom + offset - window.innerHeight;
    pageEnd = document.documentElement.scrollHeight - window.innerHeight;
    for (const section of sections) section.top = section.heading!.getBoundingClientRect().top + offset;
    schedule();
  }

  function findActive(scroll: number) {
    if (pinned) return pinned;
    // Near the end of the page the line slides down to the bottom of the window,
    // so that short last sections can still become active.
    const remaining = Math.max(0, pageEnd - scroll);
    const slide = Math.max(0, 1 - remaining / (window.innerHeight / 2));
    const line = scroll + READING_LINE + slide * (window.innerHeight - READING_LINE);
    return sections.findLast((section) => section.top <= line) ?? null;
  }

  function setActive(next: typeof active) {
    if (next === active) return;
    active?.links.forEach((link) => link.removeAttribute("aria-current"));
    next?.links.forEach((link) => link.setAttribute("aria-current", "location"));
    active = next;
    if (currentLabel) currentLabel.textContent = next?.heading?.textContent ?? "";

    const link = next?.links.find((candidate) => desktopToc?.contains(candidate));
    if (!marker) return;
    marker.toggleAttribute("data-visible", Boolean(link));
    if (!link || !desktopToc || link.offsetParent === null) return;
    // The marker is 100px tall, so scaling it by height / 100 matches the link.
    marker.style.transform = `translateY(${link.offsetTop}px) scaleY(${link.offsetHeight / 100})`;
    const tocBox = desktopToc.getBoundingClientRect();
    const linkBox = link.getBoundingClientRect();
    if (linkBox.top < tocBox.top || linkBox.bottom > tocBox.bottom) {
      desktopToc.scrollTop += linkBox.top - tocBox.top - tocBox.height / 2;
    }
  }

  function update() {
    frame = 0;
    const scroll = window.scrollY;
    const progress = proseEnd > 0 ? Math.min(1, Math.max(0, scroll / proseEnd)) : 1;
    if (bar) bar.style.transform = `scaleX(${progress})`;
    setActive(findActive(scroll));
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(update);
  }

  for (const section of sections) {
    for (const link of section.links) {
      link.addEventListener("click", () => {
        pinned = section;
        mobileToc?.removeAttribute("open");
        schedule();
      });
    }
  }
  for (const type of ["wheel", "touchmove", "keydown", "pointerdown"]) {
    window.addEventListener(type, () => (pinned = null), { passive: true });
  }

  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", measure, { passive: true });
  // Positions are cached and only read again when the text itself changes height.
  new ResizeObserver(measure).observe(prose);
}
