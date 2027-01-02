// Career: one job at a time in the block, and a ruler of years to drag. Each tick
// is a month (a quarter on a phone), so a job is as long here as it was. The list
// of years under the block picks a job too.
import { byId, calm, clamp, scrollToElement } from "./util.js";

// `starts` ties a step to its jobs in data/resume.json, which the role, the
// dates and the company come from. The rest is display copy, within what
// resume.json states.
const STEPS = [
  { year: "2026", starts: ["Sep 2026"], role: "Applied AI strategy", number: "2", text: "agentic applications, in production." },
  { year: "2025", starts: ["Jan 2025"], role: "Senior product manager", number: "$2B+", text: "pipeline from one integration." },
  { year: "2023", starts: ["Jan 2023"], role: "Product manager", number: "2,500+", text: "hours saved a year." },
  { year: "2020", starts: ["Dec 2020"], role: "The move into product", number: "$100M+", text: "in new AUM." },
  { year: "2019", starts: ["Jul 2019"], role: "Account onboarding manager", number: "$493M", text: "in assets onboarded." },
  { year: "2018", starts: ["Jul 2018", "Jan 2018"], role: "Associate, Oversight Management, then Account Onboarding" },
  { year: "2016", starts: ["Aug 2016", "Jun 2016"], role: "Summer intern, then Client Associate" },
];

const block = byId("career-now");
const jobs = byId("career-jobs");
const ruler = byId("career-ruler");
const list = byId("career-list");

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

// ===== Time =====
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthOf = (text) => Number(text.slice(4)) * 12 + MONTHS.indexOf(text.slice(0, 3));
const FIRST = monthOf(STEPS.at(-1).starts.at(-1));
const today = new Date();
const LAST = Math.max(monthOf(STEPS[0].starts[0]) + 4, today.getFullYear() * 12 + today.getMonth());
const SPAN = LAST - FIRST;
/** Where a step starts on the ruler, from 0 to 1. */
const placeOf = (index) => (monthOf(STEPS[index].starts.at(-1)) - FIRST) / SPAN;

// ===== The block =====
let chosen = 0;

function draw() {
  jobs.replaceChildren(...STEPS.map((step, index) => {
    const job = make("article", "career-job");
    job.append(make("h2", "", step.role));
    for (const text of [step.company, step.dates]) if (text) job.append(make("p", "label", text));
    if (step.number) {
      const result = make("p", "big-number");
      result.append(make("b", "", step.number), " ", make("span", "", step.text));
      job.append(result);
    }
    return job;
  }));
  list.replaceChildren(...STEPS.map((step, index) => {
    const button = make("button", "career-row");
    button.type = "button";
    button.append(make("b", "career-year", step.year), make("span", "", step.role));
    button.addEventListener("click", () => {
      choose(index);
      if (block.getBoundingClientRect().top < 40) scrollToElement(block);
    });
    const item = make("li");
    item.append(button);
    return item;
  }));
  show();
}

function show() {
  [...jobs.children].forEach((job, index) => {
    job.classList.toggle("is-on", index === chosen);
    job.style.setProperty("--side", Math.sign(chosen - index)); // newer jobs wait on the right
    job.inert = index !== chosen;
  });
  [...list.children].forEach((item, index) => item.firstElementChild.setAttribute("aria-pressed", String(index === chosen)));
  const from = placeOf(chosen) * SPAN;
  const to = chosen ? placeOf(chosen - 1) * SPAN : SPAN + 1;
  ticks.forEach((tick, index) => tick.classList.toggle("is-on", index >= from && index < to));
  years.forEach((year, index) => year.classList.toggle("is-on", index === chosen));
  ruler.setAttribute("aria-valuenow", STEPS[chosen].year);
  ruler.setAttribute("aria-valuetext", `${STEPS[chosen].year}, ${STEPS[chosen].role}`);
}

// ===== The ruler =====
const knob = make("span", "ruler-knob");
const ticks = Array.from({ length: SPAN + 1 }, () => make("i"));
const years = STEPS.map((step, index) => {
  const year = make("b", "", step.year);
  year.style.left = `${placeOf(index) * 100}%`;
  return year;
});
ticks.forEach((tick, index) => {
  tick.style.left = `${(index * 100) / SPAN}%`;
  tick.classList.toggle("is-quarter", index % 3 === 0);
});
const track = make("div", "ruler-track");
track.append(...ticks, ...years, knob);
ruler.append(track);
ruler.setAttribute("aria-valuemin", STEPS.at(-1).year);
ruler.setAttribute("aria-valuemax", STEPS[0].year);

const at = { x: placeOf(0), speed: 0, lift: 0 }; // the knob, and how far the ticks stand up
let target = at.x;
let isHeld = false;
let frame = 0;
let last = 0;

function paint() {
  const width = track.clientWidth;
  knob.style.transform = `translateX(${at.x * width}px)`;
  const reach = 15 + 9 * at.lift;
  ticks.forEach((tick, index) => {
    const away = (index / SPAN - at.x) * width;
    const swell = Math.exp(-((away / reach) ** 2));
    tick.style.transform = `scaleY(${(0.3 + swell * (0.34 + 0.36 * at.lift)).toFixed(3)})`;
  });
}

/** The knob is on a spring: it follows the finger closely, and lands softly. */
function move(time) {
  const seconds = Math.min(0.032, (time - last) / 1000 || 0.016);
  last = time;
  const [pull, drag] = isHeld ? [900, 52] : [260, 21];
  at.speed += ((target - at.x) * pull - at.speed * drag) * seconds;
  at.x += at.speed * seconds;
  at.lift += (Number(isHeld) - at.lift) * Math.min(1, seconds * 12);
  const isStill = !isHeld && Math.abs(target - at.x) < 0.0004 && Math.abs(at.speed) < 0.002 && at.lift < 0.01;
  if (isStill) Object.assign(at, { x: target, speed: 0, lift: 0 });
  paint();
  frame = isStill ? 0 : requestAnimationFrame(move);
}

function wake() {
  if (calm.matches) { Object.assign(at, { x: target, speed: 0, lift: 0 }); paint(); return; }
  if (!frame) { last = performance.now(); frame = requestAnimationFrame(move); }
}

function choose(index, { settle = true } = {}) {
  const isNew = index !== chosen;
  chosen = index;
  if (isNew) show();
  if (settle) target = placeOf(chosen);
  wake();
}

/** The job Dakota had at a place on the ruler. */
const jobAt = (place) => STEPS.findIndex((step, index) => placeOf(index) <= place + 0.012);

function follow(event) {
  const box = track.getBoundingClientRect();
  target = clamp((event.clientX - box.left) / box.width, 0, 1);
  choose(Math.max(0, jobAt(target)), { settle: false });
}

ruler.addEventListener("pointerdown", (event) => {
  if (event.button) return;
  ruler.setPointerCapture(event.pointerId);
  isHeld = true;
  ruler.classList.add("is-held");
  follow(event);
});
ruler.addEventListener("pointermove", (event) => { if (isHeld) follow(event); });
for (const name of ["pointerup", "pointercancel"]) {
  ruler.addEventListener(name, () => {
    if (!isHeld) return;
    isHeld = false;
    ruler.classList.remove("is-held");
    choose(chosen);
  });
}
ruler.addEventListener("keydown", (event) => {
  const step = { ArrowLeft: 1, ArrowDown: 1, ArrowRight: -1, ArrowUp: -1, Home: 99, End: -99 }[event.key];
  if (!step) return;
  event.preventDefault();
  choose(clamp(chosen + step, 0, STEPS.length - 1));
});
new ResizeObserver(paint).observe(track);

/** Pick a year for the tour, and hand over the block it points at. */
export function careerStep(year) {
  choose(STEPS.findIndex((step) => step.year === year));
  return block;
}

/** Something else covers the foot of the screen now: the pages end above it. */
export function setDockSpace(pixels) {
  document.documentElement.style.setProperty("--dock-space", `${pixels}px`);
}

/** Take the role, the dates and the company of each step from the resume. */
function applyResume(resume) {
  STEPS.forEach((step) => {
    const found = step.starts
      .map((start) => resume.experience?.find((job) => job.duration?.startsWith(start)))
      .filter(Boolean);
    if (!found.length) return;
    const [start] = found.at(-1).duration.split(" - ");
    const [, end = ""] = found[0].duration.split(" - ");
    step.dates = `${start} to ${end.replace("Present", "present")}`;
    step.company = found[0].company;
    if (found.length === 1) step.role = found[0].role;
  });
}

export function startCareer() {
  draw();
  window.resumeSite.resume.then((resume) => {
    applyResume(resume);
    draw();
  }).catch(() => {}); // app.js has reported it; the block still holds the copy above
}
