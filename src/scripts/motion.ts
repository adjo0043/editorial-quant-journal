const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

/** Read at each use, so a change of system setting applies without a reload. */
export const prefersReducedMotion = () => reducedMotion.matches;

export const EASE_OUT = "cubic-bezier(0.2, 0.7, 0.2, 1)";
