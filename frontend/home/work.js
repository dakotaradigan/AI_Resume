// Work: the steps of the benchmark research application, "Read more", and the project cards.
import { byId, calm, clamp } from "./util.js";

const steps = [...byId("agent-steps").children];
const stepMark = window.siteMotion.glideMark(byId("agent-steps"), '[aria-pressed="true"]', "pill");

/** Mark one step of the application and say what happens in it. */
export function showAgentStep(index) {
  steps.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
  stepMark.move();
  byId("agent-step-text").textContent = steps[index].dataset.step;
}

function startReadMore() {
  document.querySelectorAll("#page-work [aria-controls]").forEach((button) => {
    const more = byId(button.getAttribute("aria-controls"));
    button.addEventListener("click", () => {
      more.hidden = !more.hidden;
      button.textContent = more.hidden ? "Read more" : "Read less";
      button.setAttribute("aria-expanded", String(!more.hidden));
    });
  });
}

// On a phone the projects are one row that scrolls sideways.
const cards = byId("project-cards");
const shownProjects = () => [...cards.children].filter((card) => !card.hidden);

function projectAtHand() {
  const projects = shownProjects();
  const width = projects[0].offsetWidth + parseFloat(getComputedStyle(cards).columnGap);
  return clamp(Math.round(cards.scrollLeft / width), 0, projects.length - 1);
}

export function goToProject(index) {
  const projects = shownProjects();
  const target = projects[clamp(index, 0, projects.length - 1)];
  cards.scrollTo({
    left: target.offsetLeft - projects[0].offsetLeft,
    behavior: calm.matches ? "auto" : "smooth",
  });
  return target;
}

function startProjects() {
  const previous = byId("project-previous");
  const next = byId("project-next");
  const sync = () => {
    const index = projectAtHand();
    previous.disabled = index === 0;
    next.disabled = index === shownProjects().length - 1;
  };
  previous.addEventListener("click", () => goToProject(projectAtHand() - 1));
  next.addEventListener("click", () => goToProject(projectAtHand() + 1));
  cards.addEventListener("scroll", sync, { passive: true });
  cards.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step || event.target !== cards) return;
    event.preventDefault();
    goToProject(projectAtHand() + step);
  });
  previous.disabled = true;

  window.resumeSite.resume.then(({ projects = [] }) => {
    for (const card of cards.children) {
      card.hidden = !projects.some((project) => project.name?.startsWith(card.dataset.project));
    }
    byId("projects").hidden = cards.hidden = !shownProjects().length;
  }).catch(() => {});
}

export function startWork() {
  steps.forEach((button, index) => button.addEventListener("click", () => showAgentStep(index)));
  startReadMore();
  startProjects();
}
