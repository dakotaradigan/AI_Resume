// The blocks on the landing page, one for each page. They sweep in, their drawings
// draw themselves and then keep moving, slowly. The one under the finger grows and
// its drawing follows the finger. A press opens the page: the block becomes the
// block of colour there, and its name becomes the title. The way back is the same.
import { currentPage, onPageChange } from "./pages.js";
import { byId, calm, clamp, everyFrame, isCovered } from "./util.js";

const root = document.documentElement;
const nav = byId("blocks");
const mix = (a, b, t) => a + (b - a) * t;
const part = (t, from, to) => clamp((t - from) / (to - from), 0, 1);
const soft = (t) => t * t * (3 - 2 * t);
const late = (t) => 1 - (1 - t) ** 3;
const n = (value) => Number(value.toFixed(1));
const dot = (x, y, r, look = "") => ({ class: look, cx: n(x), cy: n(y), r: n(Math.max(0, r)) });
/** `drawn` says how much of the line is there, from its start: 0 to 1. */
const line = (d, look = "", drawn = 1) => ({ class: look, d: drawn > 0.002 ? d : "", pathLength: 1, "stroke-dasharray": drawn < 0.999 ? `${drawn.toFixed(4)} 2` : "none" });
const bezier = (a, b, c, d, t) => [0, 1].map((k) => a[k] * (1 - t) ** 3 + 3 * b[k] * t * (1 - t) ** 2 + 3 * c[k] * t * t * (1 - t) + d[k] * t ** 3);

// Each drawing gets its size (w, h), its own clock (t, in seconds), how much of it
// is drawn (intro), where the finger is in it (x, y) and how much that counts (lift).
const MOTIFS = {
  // The ruler of years: the gold mark walks slowly along it.
  ticks({ w, h, x, t, intro, lift }) {
    const at = mix(14 + (w - 28) * (0.5 + 0.5 * Math.cos(t * 0.36)), clamp(x, 14, w - 14), lift);
    const count = Math.round((w - 28) / 8);
    let d = "";
    for (let i = 0; i <= count; i++) {
      const tick = 14 + (i * (w - 28)) / count;
      const up = late(part(intro, (i / count) * 0.6, (i / count) * 0.6 + 0.4));
      if (up > 0.01) d += `M${n(tick)} ${h - 2}v${n(-(h - 26) * up * (0.3 + 0.5 * Math.exp(-(((tick - at) / (17 + 8 * lift)) ** 2))))}`;
    }
    const mark = late(part(intro, 0.6, 1));
    return [line(d), line(`M${n(at)} ${h - 2}V${n(mix(h - 2, 24, mark))}`, "thick", mark ? 1 : 0), dot(at, mix(h - 2, 14, mark), 10 * mark, "gold")];
  },
  // A requirement on the left, what answers it on the right: one after the other.
  weave(tile) {
    const { w, h, y, t, intro, lift } = tile;
    const left = [0.16, 0.5, 0.84].map((top) => top * h);
    const right = [0.08, 0.36, 0.64, 0.92].map((top, i) => top * h + Math.sin(t * 0.7 + i * 1.7) * h * 0.022);
    const ties = [[0, 0], [0, 1], [1, 1], [1, 3], [2, 2], [2, 3]];
    const size = Math.min(1, h / 72);
    const at = lift > 0.3 ? left.reduce((best, top, i) => (Math.abs(top - y) < Math.abs(left[best] - y) ? i : best), 0) : Math.floor(t / 3.6) % 3;
    if (tile.at !== at) Object.assign(tile, { was: tile.at, at, since: t });
    const reach = soft(part(t - tile.since, 0, 0.95)) * part(intro, 0.55, 1);
    const gone = soft(part(t - tile.since, 0, 0.6));
    const tie = ([a, b]) => `M10 ${n(left[a])}C${n(w * 0.5)} ${n(left[a])} ${n(w * 0.5)} ${n(right[b])} ${w - 10} ${n(right[b])}`;
    const glow = (a) => (a === at ? reach : a === tile.was ? 1 - gone : 0);
    const met = right.map((_, b) => Math.max(...ties.filter((pair) => pair[1] === b).map(([a]) => part(glow(a), 0.82, 1))));
    return [
      ...ties.map((pair, i) => line(tie(pair), "faint", soft(part(intro, i * 0.07, 0.6 + i * 0.07)))),
      ...ties.map((pair) => line(tie(pair), "gold-line", glow(pair[0]))),
      ...left.map((top, a) => dot(10, top, size * late(part(intro, a * 0.1, 0.4 + a * 0.1)) * (5 + 2 * part(glow(a), 0, 0.3)), glow(a) > 0.1 ? "gold" : "full")),
      ...right.map((top, b) => dot(w - 10, top, size * late(part(intro, 0.5 + b * 0.08, 0.75 + b * 0.08)) * (5 + 2 * met[b]), met[b] > 0.3 ? "gold" : "full")),
    ];
  },
  // A cube of lines that turns, once in about 40 seconds.
  cube({ w, h, x, y, t, intro, lift }) {
    const yaw = 0.62 + t * 0.16 + lift * (x / w - 0.5) * 2.6;
    const pitch = 0.5 + Math.sin(t * 0.3) * 0.1 - lift * (y / h - 0.5) * 1.1;
    const size = Math.min(w * 0.3, h * 0.3) * (1 + 0.1 * lift) * mix(0.86, 1, late(intro));
    const points = Array.from({ length: 8 }, (_, i) => {
      const [a, b, c] = [i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1];
      const [u, v] = [a * Math.cos(yaw) + c * Math.sin(yaw), c * Math.cos(yaw) - a * Math.sin(yaw)];
      return [w / 2 + u * size, h / 2 + (b * Math.cos(pitch) - v * Math.sin(pitch)) * size, v * Math.cos(pitch) + b * Math.sin(pitch)];
    });
    const back = points.reduce((low, p, i) => (p[2] > points[low][2] ? i : low), 0);
    const edges = [];
    for (let i = 0; i < 8; i++) for (const bit of [1, 2, 4]) if (!(i & bit)) {
      edges.push(line(`M${n(points[i][0])} ${n(points[i][1])}L${n(points[i | bit][0])} ${n(points[i | bit][1])}`, i === back || (i | bit) === back ? "dotted" : "", soft(part(intro, edges.length * 0.04, 0.5 + edges.length * 0.04))));
    }
    return edges;
  },
  // The steps of an agent: the gold one walks from step to step.
  steps({ w, h, x, t, intro, lift }) {
    const end = 5;
    const spot = (i) => [12 + (i * (w - 24)) / end, h * 0.5 + Math.sin(i * 1.5 + 0.6 - t * 0.45) * h * (0.17 + 0.13 * lift)];
    const turn = t % 11.5; // five steps with a stop at each, then a glide back
    const walk = turn < 8.5 ? Math.min(end, Math.floor(turn / 1.7) + soft(part(turn % 1.7, 0.7, 1.7))) : end * (1 - soft(part(turn, 9, 11.5)));
    const at = mix(walk, clamp((x - 12) / (w - 24), 0, 1) * end, lift);
    const bend = (i) => { const [a, b] = [spot(i), spot(i + 1)]; const half = (a[0] + b[0]) / 2; return [a, [half, a[1]], [half, b[1]], b]; };
    let d = `M${spot(0).map(n)}`;
    for (let i = 0; i < end; i++) d += `C${bend(i).slice(1).map((p) => p.map(n)).join(" ")}`;
    const from = Math.min(end - 1, Math.floor(at));
    return [
      line(d, "", soft(part(intro, 0, 0.85))),
      ...Array.from({ length: end + 1 }, (_, i) => dot(...spot(i), 6 * late(part(intro, i * 0.13, 0.3 + i * 0.13)), "full")),
      dot(...bezier(...bend(from), at - from), 10 * late(part(intro, 0.1, 0.5)), "gold"),
    ];
  },
  // Two ends and the cord between them: a question goes over, an answer comes back.
  cord({ w, h, x, y, t, intro, lift }) {
    const from = [12, h * 0.2], to = [w - 12, h * 0.78];
    const pullX = lift * (clamp(x, 0, w) - w / 2) * 1.3 + (1 - lift) * Math.sin(t * 0.5) * w * 0.05;
    const pullY = lift * (clamp(y, 0, h) - h / 2) * 1.5;
    const sway = Math.sin(t * 0.8) * h * 0.13;
    const a = [w * 0.52 + pullX, h * 0.2 + pullY + sway], b = [w * 0.48 + pullX, h * 0.78 + pullY - sway];
    const turn = t % 5.6;
    const over = soft(part(turn, 0.8, 2.4)) - soft(part(turn, 3.4, 5));
    const ring = (arrived) => 9 + 2.2 * Math.sin(Math.PI * part(turn - arrived, 0, 0.7));
    return [
      line(`M${from.map(n)}C${a.map(n)} ${b.map(n)} ${to.map(n)}`, "thick", soft(part(intro, 0.1, 0.95))),
      dot(...bezier(from, a, b, to, over), 6.5 * Math.min(1, 7 * over * (1 - over)) * part(intro, 0.95, 1), "full"),
      dot(...from, ring(5) * late(part(intro, 0, 0.3)), "ring"),
      dot(...to, ring(2.3) * late(part(intro, 0.7, 1)), "ring"),
    ];
  },
  // A fine ring goes round the photo. The photo itself stays still.
  face({ w, t, intro, lift }) {
    const c = w / 2, r = c - 5;
    const length = Math.PI * 2 * mix(0.7 + 0.12 * Math.sin(t * 0.5), 0.985, lift) * soft(intro);
    const head = t * 0.5 - Math.PI * 0.4 + length;
    const at = (angle) => [n(c + Math.cos(angle) * r), n(c + Math.sin(angle) * r)];
    return [line(`M${at(head - length)}A${n(r)} ${n(r)} 0 ${Number(length > Math.PI)} 1 ${at(head)}`, "", intro ? 1 : 0), dot(...at(head), Math.min(4.5, c * 0.14) * late(intro), "spark")];
  },
};

const tiles = [...nav.querySelectorAll(".tile")].map((element) => ({
  element,
  drawing: element.querySelector("svg"),
  draw: MOTIFS[element.dataset.motif],
  delay: Number(getComputedStyle(element).getPropertyValue("--turn")) * 0.11 + 0.75, // after the block has swept in
  w: 0, h: 0,
  t: 0, intro: 0,
  x: 0, y: 0, lift: 0, // where the finger counts now
  wantX: 0, wantY: 0, speedX: 0, speedY: 0,
}));
let on = null;
let resizing = 0; // until then the blocks change size
let age = 0; // seconds since the landing page came up
let stop = null;
let last = 0;

function measure() {
  for (const tile of tiles) {
    tile.w = tile.drawing.clientWidth;
    tile.h = tile.drawing.clientHeight;
  }
}
/** Put the shapes in the drawing, and change only what is different. */
function paint(tile) {
  if (tile.w < 30 || tile.h < 24) return;
  const { drawing } = tile;
  const shapes = tile.draw(tile);
  shapes.forEach((shape, i) => {
    const tag = shape.d === undefined ? "circle" : "path";
    let node = drawing.children[i];
    if (node?.tagName !== tag) {
      const fresh = document.createElementNS("http://www.w3.org/2000/svg", tag);
      fresh.now = {};
      if (node) node.replaceWith(fresh); else drawing.append(fresh);
      node = fresh;
    }
    for (const name in shape) if (node.now[name] !== shape[name]) node.setAttribute(name, node.now[name] = shape[name]);
  });
  while (drawing.children.length > shapes.length) drawing.lastChild.remove();
}

function move(time) {
  const seconds = clamp((time - last) / 1000, 0, 0.034);
  last = time;
  if (isCovered()) return;
  age += seconds;
  if (performance.now() < resizing) measure();
  for (const tile of tiles) {
    if (age < tile.delay) continue;
    tile.intro = Math.min(1, tile.intro + seconds / 1.5);
    tile.t += seconds;
    const want = Number(tile === on);
    tile.lift += (want - tile.lift) * Math.min(1, seconds * (want ? 9 : 4));
    if (!want && tile.lift < 0.002) tile.lift = 0;
    tile.speedX += ((tile.wantX - tile.x) * 190 - tile.speedX * 22) * seconds;
    tile.speedY += ((tile.wantY - tile.y) * 190 - tile.speedY * 22) * seconds;
    tile.x += tile.speedX * seconds;
    tile.y += tile.speedY * seconds;
    paint(tile);
  }
}

/** Start or stop the drawings: they move only while the landing page shows. */
function sync() {
  stop?.();
  stop = null;
  if (currentPage() !== "home") return;
  measure();
  if (calm.matches) {
    for (const tile of tiles) { Object.assign(tile, { intro: 1, lift: 0, t: 0.5, at: 0, since: -9 }); paint(tile); }
    return;
  }
  last = performance.now();
  stop = everyFrame(move);
}

function point(tile, event) {
  if (tile !== on) {
    resizing = performance.now() + 900;
    on?.element.classList.remove("is-on");
    on?.element.parentElement.classList.remove("is-on");
    on = tile;
    tile?.element.classList.add("is-on");
    tile?.element.parentElement.classList.add("is-on");
  }
  if (!tile) return;
  const box = tile.drawing.getBoundingClientRect();
  tile.wantX = event.clientX - box.left;
  tile.wantY = event.clientY - box.top;
  if (tile.lift < 0.05) Object.assign(tile, { x: tile.wantX, y: tile.wantY, speedX: 0, speedY: 0 });
}
const under = (event) => {
  const element = document.elementFromPoint(event.clientX, event.clientY)?.closest(".tile");
  return tiles.find((tile) => tile.element === element) || null;
};

// ===== From a block into its page, and back =====
// The block and the page's own block of colour get one name while the pages change,
// so the browser turns the one into the other. The title does the same.
const named = [];
function name(element, as) {
  if (!element) return;
  element.style.viewTransitionName = as;
  named.push(element);
  root.setAttribute("data-leading", "");
}
function unname() {
  for (const element of named.splice(0)) element.style.viewTransitionName = "";
  root.removeAttribute("data-leading");
}
const tileOf = (page) => tiles.find((tile) => tile.element.hash === `#${page}`)?.element;
const isInView = (element) => { const box = element.getBoundingClientRect(); return box.bottom > 60 && box.top < innerHeight; };
function partsOf(page, tile) {
  const view = document.querySelector(`.view[data-view="${page}"]`);
  const colour = getComputedStyle(tile).backgroundColor;
  const panels = [...view.querySelectorAll(".panel")].filter(isInView);
  return [panels.find((panel) => getComputedStyle(panel).backgroundColor === colour) || panels[0] || view, view.querySelector("h1")];
}
/** The block takes the colour of the page while it grows (see home.css). */
function tint(from, to) {
  const colour = (element) => {
    for (let node = element; node; node = node.parentElement) {
      const { backgroundColor } = getComputedStyle(node);
      if (!/^(transparent|rgba\(0, 0, 0, 0\))$/.test(backgroundColor)) return backgroundColor;
    }
    return "#ffffff";
  };
  root.style.setProperty("--lead-from", colour(from));
  root.style.setProperty("--lead-to", colour(to));
}
let going = null; // the block that is turning into its page, or coming back from it
let clearing = 0;

/** The address has changed, and the browser has not yet taken its picture of the
 * old page: name what leaves. */
function leadOut() {
  if (calm.matches || !document.startViewTransition) return;
  unname();
  const from = currentPage();
  const to = location.hash.slice(1) || "home";
  going = from === "home" ? tileOf(to) : to === "home" ? tileOf(from) : null;
  if (!going) return;
  if (from === "home") { name(going, "lead"); name(going.querySelector("b"), "lead-title"); return; }
  const [panel, title] = partsOf(from, going);
  name(panel, "lead");
  if (isInView(title)) name(title, "lead-title");
  tint(panel, going);
}
/** The new page is in place: name what the block turns into. */
function arrive(page, previous) {
  // For a visitor who starts here the whole page comes in, once (see home.css).
  // Later only the drawings draw again.
  if (!previous) setTimeout(() => root.classList.add("is-met"), page === "home" ? 2600 : 0);
  else if (page === "home") {
    for (const tile of tiles) Object.assign(tile, { intro: 0, lift: 0, t: 0, at: undefined, was: undefined, delay: 0.12 });
    point(null);
  }
  sync();
  const tile = going;
  going = null;
  unname();
  if (!tile || (page !== "home" && previous !== "home")) return;
  if (page === "home") { name(tile, "lead"); name(tile.querySelector("b"), "lead-title"); }
  else {
    const [panel, title] = partsOf(page, tile);
    name(panel, "lead");
    name(title, "lead-title");
    tint(tile, panel);
  }
  clearTimeout(clearing);
  clearing = setTimeout(unname, 800);
}

export function startBlocks() {
  nav.addEventListener("pointerdown", (event) => { if (!calm.matches) point(under(event), event); });
  nav.addEventListener("pointermove", (event) => {
    if (calm.matches) return;
    if (event.pointerType === "mouse" || event.buttons) point(under(event) || on, event);
  });
  nav.addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") point(null); });
  for (const name of ["pointerup", "pointercancel"]) {
    window.addEventListener(name, (event) => { if (event.pointerType !== "mouse") point(null); });
  }
  nav.addEventListener("dragstart", (event) => event.preventDefault());
  nav.addEventListener("contextmenu", (event) => { if (event.pointerType === "touch") event.preventDefault(); });

  new ResizeObserver(() => {
    // With nothing to scroll, a finger can go from block to block in every direction.
    if (nav.clientWidth) root.classList.toggle("is-one-screen", root.scrollHeight <= innerHeight + 2);
    measure();
    if (calm.matches) tiles.forEach(paint);
  }).observe(nav);

  window.addEventListener("hashchange", leadOut);
  onPageChange(arrive);
  calm.addEventListener("change", sync);
}
