// Fit: a sample role on the left, my experience on the right, and a line
// for every strong match between them. The matches are Jev's saved answers in
// sample-fitmap.json (scripts/build_sample_fitmap.py), never typed in here.
import { currentPage, onPageChange } from "./pages.js";
import { byId } from "./util.js";

const STRONG = 3; // the top one of Jev's four levels
const LINE_GAP = 7; // pixels between two lines that meet at the same box
const SVG = "http://www.w3.org/2000/svg";

// The requirements to show, by a phrase in the saved sample, with a name
// short enough for a phone.
const NEEDS = [
  ["own the roadmap", "Own the AI platform roadmap"],
  ["retrieval-augmented generation", "RAG, vector databases, evals"],
  ["model risk", "Model risk and AI governance"],
  ["Model Context Protocol", "MCP or agent frameworks"],
];
const SHORT_WORK = { "Resume Assistant": "This resume" };

const lines = byId("weave-lines");
let needs = []; // { button, workIndexes }
let works = []; // the boxes on the right
let picked = -1;
let drawing = 0;

/** The needs above that the sample still has, each with its strong matches. */
function strongMatches(graph) {
  return NEEDS.flatMap(([phrase, label]) => {
    const need = graph.needs.find(({ text }) => text.toLowerCase().includes(phrase.toLowerCase()));
    const work = Object.entries(need?.links || {}).filter(([, level]) => level === STRONG).map(([name]) => name);
    return work.length ? [{ label, work }] : [];
  });
}

function item(child) {
  const node = document.createElement("li");
  node.append(child);
  return node;
}

function build(matches) {
  const names = [...new Set(matches.flatMap(({ work }) => work))];
  works = names.map((name) => {
    const box = document.createElement("span");
    box.textContent = SHORT_WORK[name] || name;
    return box;
  });
  needs = matches.map(({ label, work }, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", () => {
      pickNeed(picked === index ? -1 : index);
      // The lines of a requirement the visitor picks draw themselves.
      lines.classList.add("is-drawing");
      clearTimeout(drawing);
      drawing = setTimeout(() => lines.classList.remove("is-drawing"), 800);
    });
    return { button, workIndexes: work.map((name) => names.indexOf(name)) };
  });
  byId("weave-needs").replaceChildren(...needs.map(({ button }) => item(button)));
  byId("weave-work").replaceChildren(...works.map(item));
}

function drawLines() {
  const box = lines.getBoundingClientRect();
  if (!box.width) return;
  const middle = (node) => {
    const { top, height } = node.getBoundingClientRect();
    return top + height / 2 - box.top;
  };
  const links = needs.flatMap(({ workIndexes }, need) => workIndexes.map((work) => ({ need, work })));
  // Lines that meet at one box fan out a little, so each can be followed.
  const fan = (link, side) => {
    const together = links.filter((other) => other[side] === link[side]);
    return (together.indexOf(link) - (together.length - 1) / 2) * LINE_GAP;
  };
  lines.replaceChildren(...links.map((link) => {
    const from = (middle(needs[link.need].button) + fan(link, "need")).toFixed(1);
    const to = (middle(works[link.work]) + fan(link, "work")).toFixed(1);
    const half = box.width / 2;
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("pathLength", "1"); // so that it can be drawn on
    path.setAttribute("d", `M0 ${from}C${half} ${from} ${half} ${to} ${box.width} ${to}`);
    if (picked >= 0) path.setAttribute("class", link.need === picked ? "is-picked" : "is-faint");
    return path;
  }));
}

/** Follow the lines of one requirement; -1 shows them all alike. */
export function pickNeed(index) {
  picked = index;
  const kept = needs[index]?.workIndexes;
  needs.forEach(({ button }, i) => {
    button.setAttribute("aria-pressed", String(i === index));
    button.classList.toggle("is-faint", Boolean(kept) && i !== index);
  });
  works.forEach((box, i) => box.classList.toggle("is-faint", Boolean(kept) && !kept.includes(i)));
  drawLines();
}

export const needButton = (index) => needs[index]?.button;

export function startFit() {
  const redraw = () => { if (currentPage() === "fit") drawLines(); };
  onPageChange(redraw);
  window.addEventListener("resize", redraw);
  document.fonts.ready.then(redraw);
  window.resumeSite.sample.then(({ graph }) => {
    build(strongMatches(graph));
    pickNeed(0);
  }).catch(() => {
    byId("weave").hidden = true;
    byId("weave-note").hidden = true;
  });
}
