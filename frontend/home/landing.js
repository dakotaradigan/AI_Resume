// The landing page: the headline, the 3D sheet of engraved lines under it, the
// portrait that looks around, and the example questions in the ask box.
import { currentPage, onPageChange } from "./pages.js";
import { byId, calm, everyFrame, isCovered } from "./util.js";

const root = document.documentElement;
const headline = byId("headline");
const askBar = byId("ask-bar");
const askInput = byId("ask-input");
const canvas = byId("wall");
const hero = byId("hero");

/** Put each letter in a box of its own, so the scene can lift them one by one. */
function splitHeadline() {
  let index = 0;
  const words = headline.textContent.trim().split(/\s+/).map((word) => {
    const box = document.createElement("span");
    box.className = "headline-word";
    for (const character of word) {
      const letter = document.createElement("b");
      letter.textContent = character;
      letter.style.setProperty("--i", index++);
      box.append(letter);
    }
    return box;
  });
  headline.replaceChildren(...words);
  return [...headline.querySelectorAll("b")];
}

// ===== The 3D sheet =====
let wall = null; // the running scene, or null: then the flat headline shows
let stopFrames = null;

/** Whether this visitor should get the scene: three.js is a big file, so it is
 * never fetched for a browser that cannot draw it or a visitor who saves data. */
function wantsWall() {
  if (calm.matches || navigator.connection?.saveData) return false;
  const context = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
  context?.getExtension("WEBGL_lose_context")?.loseContext();
  return Boolean(context);
}

function layoutWall() {
  canvas.style.height = `${byId("site-header").offsetHeight + hero.offsetHeight}px`;
  wall.layout();
}

/** Run the scene only while the visitor can see it. */
function syncWall() {
  if (!wall) return;
  const isOn = currentPage() === "home" && !calm.matches;
  root.toggleAttribute("data-3d", isOn);
  stopFrames?.();
  stopFrames = null;
  wall.setActive(isOn);
  if (!isOn) return;
  layoutWall();
  stopFrames = everyFrame((time) => {
    if (!root.hasAttribute("data-past-hero") && !isCovered()) wall.frame(time);
  });
}

function dropWall() {
  stopFrames?.();
  stopFrames = null;
  wall = null;
  root.removeAttribute("data-3d");
}

async function loadWall(letters) {
  // The letters lie on the lines of real text, so the typeface must be in.
  const [THREE, { createWall }] = await Promise.all([
    import("../vendor/three/three.module.min.js"),
    import("./wall.js"),
    document.fonts.load('100px "Instrument Serif"'),
  ]);
  const colours = getComputedStyle(root);
  wall = createWall(THREE, {
    canvas,
    headline,
    letters,
    paper: colours.getPropertyValue("--bg").trim(),
    ink: colours.getPropertyValue("--ink").trim(),
    accent: colours.getPropertyValue("--accent").trim(),
  });
  canvas.addEventListener("webglcontextlost", dropWall, { once: true });
  syncWall();
  wall.greet();
}

/** A ring on the sheet at a place on the screen (the tour's press uses it). */
export function rippleAt(x, y, strength = -30, size = 40) {
  if (!wall || !root.hasAttribute("data-3d") || root.hasAttribute("data-past-hero")) return;
  const box = canvas.getBoundingClientRect();
  wall.drop(x - box.left - box.width / 2, box.height / 2 - (y - box.top), strength, size);
}

// ===== The portrait =====
// Nine poses in one picture, three by three: up, level, down by left, centre,
// right. Now and then it looks up or to the side, as a person who thinks does.
const portrait = byId("portrait");
const GLANCES = [["right", "level"], ["centre", "up"], ["right", "up"], ["left", "level"]];
const COLUMN = { left: "0%", centre: "50%", right: "100%" };
const ROW = { up: "0%", level: "50%", down: "100%" };
let glanceTimer = 0;

function glance([column, row], milliseconds) {
  if (calm.matches) return;
  portrait.style.backgroundPosition = `${COLUMN[column]} ${ROW[row]}`;
  clearTimeout(glanceTimer);
  glanceTimer = setTimeout(() => { portrait.style.backgroundPosition = ""; }, milliseconds);
}

// ===== The ask box =====
// The box offers one question after another. A press on Ask with nothing typed
// sends the one on show (data-example; see the ask boxes in ../app.js). These,
// and the one each other page offers (data-ask-example in ../index.html), are in
// STARTER_QUESTIONS in backend/app/chat_service.py, so a saved answer comes at once.
const EXAMPLES = [
  "What's Dakota's background?",
  "Tell me about Dakota's AI projects",
  "What can Dakota do for my company?",
  "How was this site built?",
];

function rotateExamples() {
  const firstHint = askInput.placeholder;
  const hints = [firstHint, ...EXAMPLES];
  let shown = 0;
  setInterval(() => {
    if (calm.matches || currentPage() !== "home" || isCovered()) return;
    if (document.activeElement === askInput || askInput.value) return;
    shown = (shown + 1) % hints.length;
    askInput.placeholder = hints[shown];
    askInput.dataset.example = shown ? hints[shown] : "";
  }, 3400);
}

/** The ask box on the other pages offers a question that fits the page. */
function syncAskDock(page) {
  const { askHint, askExample } = document.querySelector(`.view[data-view="${page}"]`).dataset;
  const input = byId("ask-dock-input");
  input.placeholder = askHint || "Ask my AI anything";
  input.dataset.example = askExample || "";
}

export function startLanding() {
  const letters = splitHeadline();

  let turn = 0;
  setInterval(() => {
    if (currentPage() !== "home" || isCovered() || root.hasAttribute("data-past-hero")) return;
    glance(GLANCES[turn++ % GLANCES.length], 1200);
  }, 6400);
  document.querySelector(".brand").addEventListener("pointerenter", (event) => {
    if (event.pointerType === "mouse") glance(["right", "up"], 900);
  });

  rotateExamples();
  // Each key sends a small ring out from where the text grows.
  askInput.addEventListener("input", () => {
    const box = askBar.getBoundingClientRect();
    rippleAt(box.left + Math.min(box.width - 70, 34 + askInput.value.length * 9), box.top + box.height / 2, 4, 22);
  });

  // Once the hero is out of view, the ask box at the foot of the page takes over.
  new IntersectionObserver(([entry]) => {
    root.toggleAttribute("data-past-hero", !entry.isIntersecting && entry.boundingClientRect.top < 0);
  }).observe(askBar);

  onPageChange((page) => {
    syncAskDock(page);
    syncWall();
  });
  calm.addEventListener("change", syncWall);
  let resizeFrame = 0;
  window.addEventListener("resize", () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => {
      if (wall && currentPage() === "home") layoutWall();
    });
  });

  // The page comes first: the scene loads when everything else is in, and only
  // for a visitor who sees the landing page.
  let asked = false;
  const begin = () => {
    if (asked || currentPage() !== "home" || document.readyState !== "complete") return;
    asked = true;
    if (wantsWall()) loadWall(letters).catch((error) => { console.warn("No 3D here", error); dropWall(); });
  };
  onPageChange(begin);
  window.addEventListener("load", begin);
}
