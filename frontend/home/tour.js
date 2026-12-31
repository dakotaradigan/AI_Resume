// The 60-second tour: six stops, picked for the role the visitor hires for. It
// opens the pages, frames one thing at each stop, and says one line about it.
// Every line is written here, from the facts in data/resume.json; no model
// answers, so a tour costs nothing and always says the same.
import { goToStep, isCareerPinned, setDockSpace, stepIndex } from "./career.js";
import { needButton, pickNeed } from "./fit.js";
import { rippleAt } from "./landing.js";
import { currentPage, goToPage, onPageChange } from "./pages.js";
import { byId, calm, everyFrame, headerHeight, isCovered, scrollPage, scrollToElement } from "./util.js";
import { goToProject, showAgentStep } from "./work.js";

const STOP_MS = 8500;
const AGENT_STEP_MS = 1250;

const bar = byId("tour");
const frame = byId("tour-frame");
const tap = byId("tour-tap");
const pauseButton = byId("tour-pause");
const nextButton = byId("tour-next");
const askDock = byId("ask-dock");

// ===== Where the tour can stop =====
// `show` brings the thing into view and returns what to frame; `then` runs once
// the page stands still.
const careerStop = (year) => ({
  page: "career",
  name: `Career · ${year}`,
  show() {
    const index = stepIndex(year);
    press(byId("years").children[index]);
    goToStep(index);
    if (!isCareerPinned()) scrollIntoRoom(byId("career-card"));
    return [byId("career-card")];
  },
});

const agentStop = {
  page: "work",
  name: "Work · Benchmark research",
  show() {
    const card = byId("benchmark-agent");
    scrollToElement(card, { gap: 10 });
    return [card.querySelector("h2"), card.querySelector(".big-number")];
  },
};

const agentStepsStop = {
  page: "work",
  name: "Work · How it works",
  show() {
    scrollToElement(byId("agent-steps"), { gap: 120 });
    return [byId("agent-steps"), byId("agent-step-text")];
  },
  then: walkAgentSteps,
};

const projectStop = (name, index) => ({
  page: "projects",
  name: `Side projects · ${name}`,
  show() {
    scrollIntoRoom(byId("project-cards"));
    return [goToProject(index)];
  },
});

const fitStop = (index) => ({
  page: "fit",
  name: "Fit · A sample role",
  show() {
    pickNeed(-1);
    scrollToElement(byId("weave"), { gap: 40 });
    return [byId("weave")];
  },
  then() {
    press(needButton(index));
    pickNeed(index);
  },
});

const emailStop = {
  page: "contact",
  name: "Contact",
  show() {
    scrollToElement(byId("contact-email"), { gap: 150 });
    return [byId("contact-email")];
  },
};

const FIRST = "Start with today.";
const END = "That is the minute. Email is the fastest way to reach me.";
const ROUTES = {
  ai: [
    [careerStop("2026"), FIRST],
    [agentStop, "The first agentic application in production."],
    [agentStepsStop, "Watch it work, step by step.", 10500],
    [projectStop("This resume", 1), "The same skills after hours: this site."],
    [fitStop(1), "A sample AI role. The RAG line leads to three pieces of work."],
    [emailStop, END],
  ],
  finance: [
    [careerStop("2025"), "For a finance role, start with the largest number."],
    [careerStop("2020"), "Go back to where product started."],
    [careerStop("2019"), "Before product: leading an onboarding team."],
    [agentStop, "Now AI, in production."],
    [fitStop(2), "AI in a regulated industry: follow the governance line."],
    [emailStop, END],
  ],
  any: [
    [careerStop("2026"), FIRST],
    [careerStop("2025"), "A year earlier: the growth numbers."],
    [careerStop("2023"), "Before that: the award year."],
    [agentStop, "The AI work, in production."],
    [fitStop(0), "A sample role, matched to that work."],
    [emailStop, END],
  ],
};

// ===== Pointing at things =====
/** Two rings where the tour presses something. On the landing page the sheet
 * takes the press as well. */
function press(element) {
  const box = element?.getBoundingClientRect();
  if (!box?.width || box.bottom < 0 || box.top > window.innerHeight) return;
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  tap.style.transform = `translate(${x}px, ${y}px)`;
  tap.classList.remove("is-on");
  void tap.offsetWidth; // so the rings start again
  tap.classList.add("is-on");
  rippleAt(x, y);
}

let framed = []; // the elements inside the frame
let frameBox = null; // where the frame is drawn now
let glideUntil = 0;

function pointAt(elements) {
  if (!framed.length || !elements.length) frameBox = null;
  framed = elements;
  glideUntil = performance.now() + 700;
  frame.classList.toggle("is-on", elements.length > 0);
}

/** Place the frame again on every frame, so it stays on its target while the
 * page scrolls. It glides from one target to the next. */
function drawFrame() {
  if (!framed.length) return;
  const boxes = framed.map((element) => element.getBoundingClientRect());
  const target = [
    Math.max(5, Math.min(...boxes.map((box) => box.left)) - 10),
    Math.min(...boxes.map((box) => box.top)) - 10,
    Math.min(document.documentElement.clientWidth - 5, Math.max(...boxes.map((box) => box.right)) + 10),
    Math.max(...boxes.map((box) => box.bottom)) + 10,
  ];
  const speed = frameBox && !calm.matches && performance.now() < glideUntil ? 0.2 : 1;
  frameBox = (frameBox || target).map((value, i) => value + (target[i] - value) * speed);
  const [left, top, right, bottom] = frameBox;
  frame.style.transform = `translate(${left.toFixed(1)}px, ${top.toFixed(1)}px)`;
  frame.style.width = `${(right - left).toFixed(1)}px`;
  frame.style.height = `${(bottom - top).toFixed(1)}px`;
}

/** Show all of an element between the header and the bar, and keep as much of
 * the page above it as fits. */
function scrollIntoRoom(element) {
  const box = element.getBoundingClientRect();
  const floor = bar.getBoundingClientRect().top - 18;
  scrollPage(window.scrollY + Math.min(box.top - headerHeight() - 12, box.bottom - floor));
}

let stepTimer = 0;
/** Press the steps of the benchmark research application, one after the other. */
function walkAgentSteps() {
  const buttons = byId("agent-steps").querySelectorAll("button");
  let index = 0;
  const show = () => {
    showAgentStep(index);
    press(buttons[index]);
  };
  show();
  clearInterval(stepTimer);
  stepTimer = setInterval(() => {
    if (isPaused || isCovered()) return;
    index += 1;
    if (index === buttons.length) clearInterval(stepTimer);
    else show();
  }, AGENT_STEP_MS);
}

// ===== The tour =====
let tour = null; // { route, index, duration, left, isPlaying }
let isPaused = false;
let isMoving = false; // the tour itself is changing the page
let visit = 0; // goes up with every stop, so a late step of an old one stops
let stopFrames = null;

const wait = (milliseconds) =>
  new Promise((resolve) => setTimeout(resolve, calm.matches ? 0 : milliseconds));

function setPaused(paused) {
  isPaused = paused;
  pauseButton.setAttribute("aria-label", paused ? "Play the tour" : "Pause the tour");
  pauseButton.classList.toggle("is-paused", paused);
  pauseButton.querySelector("use").setAttribute("href", paused ? "#icon-play" : "#icon-pause");
}

function say(name, line, choices = []) {
  const isLast = tour && tour.index === tour.route.length - 1;
  bar.hidden = false;
  askDock.hidden = true;
  byId("tour-place").textContent = name;
  byId("tour-line").textContent = line;
  byId("tour-choices").replaceChildren(...choices.map(([label, action]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", action);
    return button;
  }));
  byId("tour-progress").hidden = !tour;
  pauseButton.hidden = !tour || isLast || calm.matches;
  nextButton.hidden = !tour || isLast;
  setDockSpace(bar.offsetHeight + 34);
}

function drawProgress() {
  [...byId("tour-progress").children].forEach((segment, i) => {
    const done = i < tour.index ? 1 : i > tour.index ? 0 : 1 - tour.left / tour.duration;
    segment.style.setProperty("--done", done.toFixed(3));
  });
}

/** Go to the page of a stop, by the link a visitor would press. */
async function openPage(page) {
  const links = document.querySelectorAll(`.tabs a[href="#${page}"], .hero a[href="#${page}"]`);
  pointAt([]);
  press([...links].find((link) => link.offsetParent));
  await wait(430);
  isMoving = true;
  await goToPage(page);
  isMoving = false;
  await wait(560);
}

async function goToStop(index) {
  const myTour = tour;
  const myVisit = ++visit;
  const isCurrent = () => tour === myTour && visit === myVisit;
  const [stop, line, duration = STOP_MS] = tour.route[index];
  const isLast = index === tour.route.length - 1;
  clearInterval(stepTimer);
  Object.assign(tour, { index, duration, left: duration, isPlaying: false });
  setPaused(false);
  say(stop.name, line, isLast
    ? [["Ask my AI", askInstead], ["Open the resume", () => window.openResumeDrawer()], ["See it again", chooseRoute]]
    : []);
  drawProgress();

  if (stop.page !== currentPage()) {
    await openPage(stop.page);
    if (!isCurrent()) return;
  }
  pointAt(stop.show().filter(Boolean));
  await wait(620);
  if (!isCurrent()) return;
  stop.then?.();
  if (isLast) {
    tour.left = 0;
    drawProgress();
  } else {
    tour.isPlaying = !calm.matches; // with less motion, the visitor presses Next
  }
}

function startRoute(name) {
  tour = { route: ROUTES[name], index: 0 };
  byId("tour-progress").replaceChildren(...tour.route.map(() => document.createElement("i")));
  goToStop(0);
}

/** Stop what plays now; the bar stays. */
function endRoute() {
  visit += 1;
  tour = null;
  clearInterval(stepTimer);
  setPaused(false);
  pointAt([]);
}

function chooseRoute() {
  endRoute();
  say("60-second tour", "What role are you hiring for?", [
    ["AI product", () => startRoute("ai")],
    ["Finance", () => startRoute("finance")],
    ["Any role", () => startRoute("any")],
  ]);
  let lastTime = performance.now();
  stopFrames ??= everyFrame((time) => {
    const passed = Math.min(500, time - lastTime);
    lastTime = time;
    drawFrame();
    // The clock of a stop runs only while nothing covers the page.
    if (!tour?.isPlaying || isPaused || isCovered()) return;
    tour.left -= passed;
    drawProgress();
    if (tour.left <= 0) goToStop(tour.index + 1);
  });
}

function closeTour() {
  if (bar.hidden) return;
  endRoute();
  stopFrames?.();
  stopFrames = null;
  bar.hidden = true;
  askDock.hidden = false;
  setDockSpace(86);
}

function askInstead() {
  closeTour();
  byId("ask-dock-input").focus();
}

export function startTour() {
  byId("tour-open").addEventListener("click", chooseRoute);
  byId("tour-close").addEventListener("click", closeTour);
  pauseButton.addEventListener("click", () => setPaused(!isPaused));
  nextButton.addEventListener("click", () => goToStop(tour.index + 1));

  // When the visitor takes over the page, the tour waits, and when they open
  // another page it ends.
  const waitForVisitor = (event) => {
    if (tour?.isPlaying && !isPaused && !bar.contains(event.target)) setPaused(true);
  };
  ["wheel", "touchmove", "pointerdown"].forEach((type) => {
    window.addEventListener(type, waitForVisitor, { passive: true });
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !isCovered()) closeTour();
    else if (/^(Arrow|Page|Home$|End$)|^ $/.test(event.key)) waitForVisitor(event);
  });
  onPageChange(() => { if (!isMoving) closeTour(); });
}
