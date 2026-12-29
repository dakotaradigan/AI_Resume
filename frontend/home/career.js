// Career: a Rolodex with one card for each step. On a screen with the room for
// it, the page holds still while the scroll turns the wheel; otherwise the
// years and the arrows turn it.
import { currentPage, onPageChange } from "./pages.js";
import { byId, calm, clamp, everyFrame, headerHeight, scrollPage } from "./util.js";

// `starts` ties a card to its jobs in data/resume.json, which the role, the
// dates and the company come from. The rest is display copy, within what
// resume.json states; backend/tests/test_home_pages.py checks that every job
// has a card.
const STEPS = [
  {
    year: "2026", starts: ["Sep 2026"], label: "Applied AI strategy",
    number: "2 agentic applications", text: "in production: one for benchmark research, one for RFPs.",
    more: "Owns the Product AI roadmap.",
  },
  {
    year: "2025", starts: ["Jan 2025"], label: "Senior product manager",
    number: "$2B+", text: "pipeline from one integration, with $56M in initial AUM, since grown to $110M.",
    more: "Took a new solution from 0 to about $100M AUM in 12 months.",
  },
  {
    year: "2023", starts: ["Jan 2023"], label: "Product manager",
    number: "2,500+", text: "operational hours saved a year. Won the firm-wide Commitment to Excellence award.",
    more: "Technical expert on $200M+ in enterprise deals.",
  },
  {
    year: "2020", starts: ["Dec 2020"], label: "The move into product",
    number: "$100M+", text: "in new AUM, from 18 benchmark strategies launched in 9 months.",
    more: "The turning point. Built a first product end to end during the MBA.",
  },
  {
    year: "2019", starts: ["Jul 2019"], label: "Account onboarding manager",
    number: "$493M", text: "in assets onboarded across 1,200 accounts, leading a team of 11.",
    more: "Helped design and test two internal workflow tools.",
  },
  {
    year: "2018", starts: ["Jul 2018", "Jan 2018"], label: "First role at Parametric",
    role: "Associate, Oversight Management, then Account Onboarding",
    text: "The first role at Parametric: oversight management, then account onboarding.",
  },
  {
    year: "2016", starts: ["Aug 2016", "Jun 2016"], label: "Merrill Lynch",
    role: "Summer intern, then Client Associate",
    text: "Client service at Merrill Lynch, while finishing a finance degree at Seattle University.",
  },
];
const LAST = STEPS.length - 1;
const CARD_ANGLE = 38; // degrees from one card on the wheel to the next

const section = byId("page-career");
const pin = byId("career-pin");
const drum = byId("drum");
const wheel = byId("drum-cards");
const card = byId("career-card");
const isStacked = window.matchMedia("(max-width: 900px)"); // the card is under the wheel

let selected = 0;
let yearMark = null;
let turned = 0; // where the wheel stands now, on its way to `selected`
let drawnAt = NaN;
let isPinned = false;
let scrollPerStep = 300;
let radius = 200;
let dockSpace = 86; // what the ask box or the tour covers at the foot of the screen
let numberFrame = 0;

// ===== The card =====
/** Count a number up from zero, keeping the signs around it. */
function countUp(node, text) {
  cancelAnimationFrame(numberFrame);
  const digits = /[\d,]+/.exec(text)?.[0];
  if (!digits || calm.matches) return;
  const target = Number(digits.replace(/,/g, ""));
  const start = performance.now();
  (function step(now) {
    const progress = clamp((now - start) / 520, 0, 1);
    const value = Math.round(target * (1 - (1 - progress) ** 3));
    node.textContent = text.replace(digits, digits.includes(",") ? value.toLocaleString("en-US") : String(value));
    if (progress < 1) numberFrame = requestAnimationFrame(step);
  })(start);
}

function fillCard(index) {
  const step = STEPS[index];
  const parts = {
    "career-dates": step.dates, "career-role": step.role || step.label, "career-company": step.company,
    "career-number": step.number, "career-text": step.text, "career-more": step.more,
  };
  Object.entries(parts).forEach(([id, text]) => {
    byId(id).textContent = text || "";
    byId(id).hidden = !text;
  });
}

function select(index) {
  selected = index;
  const step = STEPS[index];
  fillCard(index);
  countUp(byId("career-number"), step.number || "");
  byId("career-announcer").textContent = `${step.year}: ${step.role || step.label}`;
  byId("years").querySelectorAll("button").forEach((button, i) => {
    button.setAttribute("aria-current", String(i === index));
  });
  yearMark.move();
  byId("career-newer").disabled = index === 0;
  byId("career-older").disabled = index === LAST;
}

/** Turn to a card: by scrolling when the scroll drives the wheel. */
export function goToStep(index, { smooth = true } = {}) {
  const target = clamp(index, 0, LAST);
  if (isPinned) {
    scrollPage(window.scrollY + section.getBoundingClientRect().top - headerHeight() + target * scrollPerStep + 1, { smooth });
  } else {
    select(target);
  }
}

export const stepIndex = (year) => STEPS.findIndex((step) => step.year === year);
export const isCareerPinned = () => isPinned;

// ===== The wheel =====
function buildWheel() {
  byId("years").replaceChildren(...STEPS.map((step, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = step.year;
    button.addEventListener("click", () => goToStep(index));
    return button;
  }));
  yearMark = window.siteMotion.glideMark(byId("years"), '[aria-current="true"]', "line");
  // Two blank cards at each end, so the wheel never shows a gap.
  for (let index = -2; index <= LAST + 2; index++) {
    const step = STEPS[index];
    const face = document.createElement("div");
    face.className = step ? "drum-card" : "drum-card drum-card--blank";
    face.dataset.index = index;
    if (step) {
      const year = document.createElement("b");
      year.textContent = step.year;
      const label = document.createElement("span");
      label.textContent = step.label;
      face.append(year, label);
      face.addEventListener("click", () => goToStep(index));
    }
    wheel.append(face);
  }
}

/** Size the wheel and decide if the scroll can drive it: only when the wheel,
 * the longest card and the ask box all fit on the screen at once. */
function layout() {
  section.classList.add("is-pinned");
  section.style.height = drum.style.height = card.style.minHeight = "";
  // Every card gets the height of the longest, so nothing jumps between them.
  let tallest = 0;
  STEPS.forEach((_, index) => {
    fillCard(index);
    tallest = Math.max(tallest, card.offsetHeight);
  });
  card.style.minHeight = `${tallest}px`;
  fillCard(selected);

  const pinHeight = pin.offsetHeight;
  const room = pin.getBoundingClientRect().bottom - (dockSpace - 4) - card.getBoundingClientRect().bottom;
  isPinned = !calm.matches && pinHeight >= 430;
  if (isPinned && room < 0) {
    const shorter = drum.offsetHeight + room;
    if (isStacked.matches && shorter >= 120) drum.style.height = `${shorter}px`;
    else isPinned = false;
  }
  section.classList.toggle("is-pinned", isPinned);
  scrollPerStep = clamp(pinHeight * 0.42, 220, 360);
  section.style.height = isPinned ? `${pinHeight + LAST * scrollPerStep}px` : "";

  radius = Math.min(drum.clientHeight / 2.12, drum.clientWidth * 0.62);
  const cardHeight = 2 * radius * Math.tan((CARD_ANGLE / 2) * (Math.PI / 180));
  drum.style.setProperty("--card-height", `${cardHeight.toFixed(1)}px`);
  for (const face of wheel.children) {
    face.style.transform = `rotateX(${-face.dataset.index * CARD_ANGLE}deg) translateZ(${radius.toFixed(1)}px)`;
  }
  drawnAt = NaN;
}

function turnWheel() {
  let target = selected;
  if (isPinned) {
    target = clamp((headerHeight() - section.getBoundingClientRect().top) / scrollPerStep, 0, LAST);
    if (Math.round(target) !== selected) select(Math.round(target));
  }
  const isThere = Math.abs(target - turned) < 0.002 || calm.matches;
  turned = isThere ? target : turned + (target - turned) * (isPinned ? 0.3 : 0.14);
  if (turned === drawnAt) return;
  drawnAt = turned;
  wheel.style.transform = `translateZ(${(-radius).toFixed(1)}px) rotateX(${(turned * CARD_ANGLE).toFixed(2)}deg)`;
  for (const face of wheel.children) {
    const angle = (turned - face.dataset.index) * CARD_ANGLE * (Math.PI / 180);
    face.style.setProperty("--shade", Math.min(0.72, (1 - Math.cos(angle)) * 1.2).toFixed(3));
    face.style.visibility = Math.abs(angle) > 1.66 ? "hidden" : "";
  }
}

/** Something else covers the foot of the screen now: fit the page above it. */
export function setDockSpace(pixels) {
  if (Math.abs(pixels - dockSpace) < 4) return;
  dockSpace = pixels;
  document.documentElement.style.setProperty("--dock-space", `${pixels}px`);
  if (currentPage() !== "career") return;
  const kept = selected;
  layout();
  goToStep(kept, { smooth: false });
}

/** Take the role, the dates and the company of each card from the resume. */
function applyResume(resume) {
  STEPS.forEach((step) => {
    const jobs = step.starts
      .map((start) => resume.experience?.find((job) => job.duration?.startsWith(start)))
      .filter(Boolean);
    if (!jobs.length) return;
    const [start] = jobs.at(-1).duration.split(" - ");
    const [, end = ""] = jobs[0].duration.split(" - ");
    step.dates = `${start} to ${end.replace("Present", "present")}`;
    step.company = jobs[0].company;
    if (jobs.length === 1) step.role = jobs[0].role;
  });
}

export function startCareer() {
  buildWheel();
  byId("career-newer").addEventListener("click", () => goToStep(selected - 1));
  byId("career-older").addEventListener("click", () => goToStep(selected + 1));

  let stopFrames = null;
  onPageChange((page) => {
    stopFrames?.();
    stopFrames = null;
    if (page !== "career") return;
    turned = 0;
    select(0);
    layout();
    stopFrames = everyFrame(turnWheel);
  });

  const relayout = () => { if (currentPage() === "career") layout(); };
  window.addEventListener("resize", relayout);
  document.fonts.ready.then(relayout);
  window.resumeSite.resume.then((resume) => {
    applyResume(resume);
    if (currentPage() !== "career") return;
    select(selected);
    layout();
  }).catch(() => {}); // app.js has reported it; the cards still hold the copy above
}
