// The pages of the site. It is one document, and one page shows at a time:
// the address (#career, #work …) says which one, so Back, Forward and shared
// links all work.
import { calm, scrollPage, scrollToElement } from "./util.js";

const views = new Map(
  [...document.querySelectorAll(".view")].map((view) => [view.dataset.view, view])
);
const tabs = document.querySelectorAll(".tabs a");
const tabMark = window.siteMotion.glideMark(document.querySelector(".tabs"), '[aria-current="page"]', "line");
const homeTitle = document.title;

// Addresses that are not a page of their own: a place on a page, and the
// sections of the earlier one-page site, so old links still land well.
const PLACES = {
  explore: ["home"],
  projects: ["work", "projects"],
  "work-ai": ["work"],
  mcp: ["agents"],
  what: ["fit", "strengths"],
  focus: ["fit", "strengths"],
};

let current = "";
const listeners = [];
const scrollTops = new Map(); // where the visitor left each page, for Back

export const currentPage = () => current;

/** Run `listener(page, previousPage)` each time another page shows. */
export function onPageChange(listener) {
  listeners.push(listener);
}

function render(name, { place = "", top = 0, focus = true }) {
  const previous = current;
  if (previous) scrollTops.set(previous, window.scrollY);
  current = name;
  document.documentElement.dataset.view = name;
  views.forEach((view, key) => { view.hidden = key !== name; });
  tabs.forEach((tab) => {
    if (tab.hash === `#${name}`) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
  tabMark.move();
  const heading = views.get(name).querySelector("h1");
  document.title = name === "home" ? homeTitle : `${heading.textContent} | Dakota Radigan`;
  scrollPage(top, { smooth: false });
  listeners.forEach((listener) => listener(name, previous));
  if (place) scrollToElement(document.getElementById(place), { smooth: false });
  // A keyboard or a screen reader carries on from the new page's heading.
  if (focus) heading.focus({ preventScroll: true });
}

/** Show a page. The promise resolves when the page is in place. */
export function showPage(name, options = {}) {
  if (name === current) {
    if (options.place) scrollToElement(document.getElementById(options.place));
    else if ("top" in options) scrollPage(0); // the address went from a place on this page to the page
    return Promise.resolve();
  }
  if (!current || calm.matches || !document.startViewTransition) {
    render(name, options);
    return Promise.resolve();
  }
  const fade = document.startViewTransition(() => render(name, options));
  fade.ready.catch(() => {}); // a second press before the fade starts skips it
  return fade.updateCallbackDone.catch(() => {});
}

/** Show a page and put it in the address, as a press on its link does. */
export function goToPage(name) {
  if (name !== current) history.pushState(null, "", `#${name}`);
  return showPage(name, { focus: false });
}

/** The page and place an address means, or null for one that is not ours
 * (#chat and #resume open a layer over the page; see app.js). */
function parseAddress() {
  const name = window.location.hash.slice(1);
  if (!name) return ["home"];
  return PLACES[name] || (views.has(name) ? [name] : null);
}

/** Show the page in the address now, and follow the address from here on. */
export function startPages() {
  // The browser would restore the scroll before the page is there.
  history.scrollRestoration = "manual";
  let followedLink = false;
  document.addEventListener("click", (event) => {
    if (event.target.closest('a[href^="#"]')) followedLink = true;
  });
  window.addEventListener("hashchange", () => {
    const target = parseAddress();
    const top = followedLink ? 0 : scrollTops.get(target?.[0]);
    followedLink = false;
    if (target) showPage(target[0], { place: target[1], top });
  });
  const [name, place] = parseAddress() || ["home"];
  showPage(name, { place, focus: false });
}
