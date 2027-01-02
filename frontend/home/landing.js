// The landing page: the letters of the headline, and the example questions in
// the ask box. The blocks beside it are in blocks.js.
import { currentPage, onPageChange } from "./pages.js";
import { byId, calm, isCovered } from "./util.js";

const headline = byId("headline");
const askInput = byId("ask-input");

/** Put each letter in a box of its own, so they can rise one by one. */
function splitHeadline() {
  let index = 0;
  headline.replaceChildren(...headline.textContent.trim().split(/\s+/).map((word) => {
    const box = document.createElement("span");
    for (const character of word) {
      const letter = document.createElement("b");
      letter.textContent = character;
      letter.style.setProperty("--i", index++);
      box.append(letter);
    }
    return box;
  }));
}

// ===== The ask box =====
// The box offers one question after another, each in words that fit a phone. A
// press on Ask with nothing typed sends the full question (data-example; see the
// ask boxes in ../app.js). These, and the one each other page offers
// (data-ask-example in ../index.html), are in STARTER_QUESTIONS in
// backend/app/chat_service.py, so a saved answer comes at once.
const EXAMPLES = [
  ["Dakota's background?", "What's Dakota's background?"],
  ["Dakota's AI projects?", "Tell me about Dakota's AI projects"],
  ["Dakota at my company?", "What can Dakota do for my company?"],
  ["How was this site built?", "How was this site built?"],
];

function rotateExamples() {
  const hints = [[askInput.placeholder, ""], ...EXAMPLES];
  let shown = 0;
  setInterval(() => {
    if (calm.matches || currentPage() !== "home" || isCovered()) return;
    if (document.activeElement === askInput || askInput.value) return;
    shown = (shown + 1) % hints.length;
    askInput.classList.add("is-turning");
    setTimeout(() => {
      [askInput.placeholder, askInput.dataset.example] = hints[shown];
      askInput.classList.remove("is-turning");
    }, 320);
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
  splitHeadline();
  rotateExamples();

  // Once the ask box is out of view, the one at the foot of the page takes over.
  new IntersectionObserver(([entry]) => {
    document.documentElement.toggleAttribute("data-past-hero", !entry.isIntersecting && entry.boundingClientRect.top < 0);
  }).observe(byId("ask-bar"));

  onPageChange(syncAskDock);
}
