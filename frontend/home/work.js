// Work: the steps of the benchmark research application and "Read more". Side
// projects: the cards.
import { byId } from "./util.js";

const steps = [...byId("agent-steps").children];
const stepMark = window.siteMotion.glideMark(byId("agent-steps"), '[aria-pressed="true"]');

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

// A card shows only while its project is in the resume.
const cards = byId("project-cards");

/** The card of a project, for the tour to point at. */
export const projectCard = (index) => [...cards.children].filter((card) => !card.hidden)[index];

function startProjects() {
  window.resumeSite.resume.then(({ projects = [] }) => {
    for (const card of cards.children) {
      card.hidden = !projects.some((project) => project.name?.startsWith(card.dataset.project));
    }
  }).catch(() => {});
}

export function startWork() {
  steps.forEach((button, index) => button.addEventListener("click", () => showAgentStep(index)));
  startReadMore();
  startProjects();
}
