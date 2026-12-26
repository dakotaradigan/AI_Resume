// Small things the page scripts share.

export const byId = (id) => document.getElementById(id);
export const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

/** The visitor asked their device for less motion. */
export const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

/** How tall the header is that stays on top of every page but the landing. */
export const headerHeight = () => byId("site-header").offsetHeight;

export function scrollPage(top, { smooth = true } = {}) {
  window.scrollTo({ top: Math.max(0, top), behavior: smooth && !calm.matches ? "smooth" : "instant" });
}

/** Scroll so that `element` starts just under the header. */
export function scrollToElement(element, { gap = 14, smooth = true } = {}) {
  scrollPage(element.getBoundingClientRect().top + window.scrollY - headerHeight() - gap, { smooth });
}

/** True while the chat, the resume or any other layer covers the page. */
export function isCovered() {
  return document.hidden || document.body.classList.contains("resume-drawer-open") ||
    Boolean(document.querySelector("dialog[open]"));
}

/** Call `step(time)` on every frame until the returned function is called. */
export function everyFrame(step) {
  let frame = requestAnimationFrame(function tick(time) {
    frame = requestAnimationFrame(tick);
    step(time);
  });
  return () => cancelAnimationFrame(frame);
}
