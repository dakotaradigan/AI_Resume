// Dakota's resume site: the chat turn, the job-fit analysis, the resume
// drawer, and the page chrome. Plain JS, no build step. Resume text reaches
// the page only through el()/textContent; bot markdown is escaped before it
// is parsed.

const chatLog = document.getElementById("chat-log");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const sendButton = chatForm.querySelector('button[type="submit"]');
const stopButton = document.getElementById("chat-stop");
const composerModeBar = document.getElementById("composer-mode-bar");
const composerHint = document.getElementById("composer-hint");
const jdUploadButton = document.getElementById("jd-upload");
const jdFileInput = document.getElementById("jd-file");
const jdFileStatus = document.getElementById("jd-file-status");
const chatInputLabel = document.getElementById("chat-input-label");
const suggestionsEl = document.getElementById("suggestions");
const chatPanel = document.getElementById("chat-panel");

const resumePaper = document.getElementById("resume-paper");
const resumeDrawer = document.getElementById("resume-drawer");
const resumeTab = document.getElementById("resume-tab");

const heroName = document.getElementById("hero-name");
// The feedback mail goes here; /api/resume replaces it with the resume's own.
let contactEmail = "dakotaradigan@gmail.com";

// The server enforces both; these only shape the composer's behaviour.
const CHAT_MAX_CHARS = 2000;
const JD_MAX_CHARS = 15000;

const SESSION_STORAGE_KEY = "resume-assistant-session-id";

function createSessionId() {
  return typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `session-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function getSessionId() {
  try {
    const existing = localStorage.getItem(SESSION_STORAGE_KEY);
    if (existing) return existing;
    const created = createSessionId();
    localStorage.setItem(SESSION_STORAGE_KEY, created);
    return created;
  } catch {
    return createSessionId();
  }
}

const sessionId = getSessionId();

/**
 * Simple markdown parser for bot responses.
 * Handles: **bold**, *italic*, headings, and bullet lists.
 */
function parseMarkdown(text) {
  // Escape HTML to prevent XSS
  const escapeHtml = (str) =>
    str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");

  const applyInlineMarkdown = (input) => {
    let out = escapeHtml(input);
    // Convert **bold** to <strong>
    out = out.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    // Convert *italic* (but not ** which is bold)
    out = out.replace(/(?<!\*)\*([^*]+?)\*(?!\*)/g, "<em>$1</em>");
    return out;
  };

  const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let paragraphLines = [];
  let listItems = [];

  const flushParagraph = () => {
    if (!paragraphLines.length) return;
    const body = paragraphLines.map(applyInlineMarkdown).join("<br>");
    blocks.push(`<p>${body}</p>`);
    paragraphLines = [];
  };

  const flushList = () => {
    if (!listItems.length) return;
    blocks.push(`<ul>${listItems.map((item) => `<li>${item}</li>`).join("")}</ul>`);
    listItems = [];
  };

  for (const rawLine of lines) {
    const line = rawLine ?? "";
    const trimmed = line.trim();

    if (!trimmed) {
      flushParagraph();
      flushList();
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      flushParagraph();
      flushList();
      const level = headingMatch[1].length;
      blocks.push(`<h${level}>${applyInlineMarkdown(headingMatch[2])}</h${level}>`);
      continue;
    }

    const listMatch = line.match(/^\s*[-*+]\s+(.+)$/);
    if (listMatch) {
      flushParagraph();
      listItems.push(applyInlineMarkdown(listMatch[1].trim()));
      continue;
    }

    const continuationMatch = line.match(/^\s{2,}(\S.*)$/);
    if (continuationMatch && listItems.length > 0) {
      const lastIndex = listItems.length - 1;
      listItems[lastIndex] = `${listItems[lastIndex]} ${applyInlineMarkdown(continuationMatch[1].trim())}`;
      continue;
    }

    if (listItems.length > 0) {
      // Non-list text after list starts a new paragraph block.
      flushList();
    }
    paragraphLines.push(trimmed);
  }

  flushParagraph();
  flushList();

  if (!blocks.length) {
    const fallback = applyInlineMarkdown(String(text || "").trim());
    return fallback ? `<p>${fallback}</p>` : "";
  }

  return blocks.join("");
}

// --- Feedback UI ---
let firstResponseFeedbackShown = false;

function addFeedbackUI(messageEl, trigger) {
  const feedback = document.createElement("div");
  feedback.className = "msg-feedback";
  feedback.innerHTML = `
    <button class="feedback-btn" data-rating="up" title="Good response">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/>
      </svg>
    </button>
    <button class="feedback-btn" data-rating="down" title="Could be better">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/>
      </svg>
    </button>
  `;

  const commentBox = document.createElement("div");
  commentBox.className = "feedback-comment";
  commentBox.style.display = "none";
  commentBox.innerHTML = `
    <input type="text" placeholder="What could be better?" maxlength="200" />
    <button type="button">Send</button>
  `;

  feedback.querySelectorAll(".feedback-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.disabled) return;
      feedback.querySelectorAll(".feedback-btn").forEach(b => b.disabled = true);

      const rating = btn.dataset.rating;
      btn.classList.add("selected");

      if (rating === "down") {
        commentBox.style.display = "flex";
        commentBox.querySelector("input").focus();
      } else {
        await submitFeedback(rating, "", trigger);
        feedback.innerHTML = "<span class='feedback-thanks'>Thanks for the feedback. Feel free to keep the conversation going.</span>";
        chatInput.focus();
      }
    });
  });

  const sendBtn = commentBox.querySelector("button");
  sendBtn.addEventListener("click", async () => {
    if (sendBtn.disabled) return;
    sendBtn.disabled = true;
    sendBtn.textContent = "Sending...";
    const comment = commentBox.querySelector("input").value.trim();
    await submitFeedback("down", comment, trigger);
    commentBox.style.display = "none";
    feedback.innerHTML = "<span class='feedback-thanks'>Thanks for the feedback. Feel free to keep the conversation going.</span>";
    chatInput.focus();
  });

  messageEl.appendChild(feedback);
  messageEl.appendChild(commentBox);
}

async function submitFeedback(rating, comment, trigger) {
  try {
    await fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ session_id: sessionId, rating, comment, trigger }),
    });
  } catch (err) {
    console.error("Feedback submission failed:", err);
  }
}

function addMessage(text, role) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;

  const body = document.createElement("div");
  body.className = "msg-body";

  // Bot messages: parse markdown for formatting
  // User messages: plain text for security
  if (role === "bot") {
    body.innerHTML = parseMarkdown(text);
  } else {
    body.textContent = text;
  }

  div.append(body);
  chatLog.appendChild(div);
  requestScrollToBottom();
  return div;
}

// --- Chat autoscroll (robust, low-tech-debt) ---
// We only stick to bottom when the user is already near the bottom.
let autoScrollEnabled = true;
let scrollGlideFrame = 0;
let programmaticScrollTop = -1; // where the glide last put the log

function isChatNearBottom(thresholdPx = 80) {
  if (!chatLog) return true;
  const distance =
    chatLog.scrollHeight - (chatLog.scrollTop + chatLog.clientHeight);
  return distance < thresholdPx;
}

// Follow new text with a short eased glide instead of snapping a whole line
// at a time, so the log drifts down smoothly as the answer grows.
function requestScrollToBottom() {
  if (!chatLog || !autoScrollEnabled || scrollGlideFrame) return;
  const instant = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  let last = 0;
  const step = (now) => {
    scrollGlideFrame = 0;
    if (!chatLog || !autoScrollEnabled) return;
    const bottom = chatLog.scrollHeight - chatLog.clientHeight;
    const gap = bottom - chatLog.scrollTop;
    if (gap <= 1 || instant) {
      chatLog.scrollTop = bottom;
      programmaticScrollTop = chatLog.scrollTop;
      return;
    }
    const dt = last ? Math.min(now - last, 50) : 16;
    last = now;
    chatLog.scrollTop += Math.ceil(gap * (1 - Math.exp(-dt / 200)));
    programmaticScrollTop = chatLog.scrollTop;
    scrollGlideFrame = requestAnimationFrame(step);
  };
  scrollGlideFrame = requestAnimationFrame(step);
}

// --- Room for the answer ---
// When a question is sent, the bubble that will hold its answer reserves the
// rest of the log's height. Scrolling to the bottom then rests the question
// at the top of the log, and the answer grows into empty space below it: the
// page holds still while it streams. Only an answer taller than the log makes
// the log follow it down. The newest turn keeps its room until the next
// question, so nothing snaps shut when the answer ends.
let roomedTurn = null; // { question, answer }

function sizeAnswerRoom() {
  if (!chatLog || !roomedTurn?.answer.isConnected) return;
  const { question, answer } = roomedTurn;
  const style = getComputedStyle(chatLog);
  const inner =
    chatLog.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
  const above = question?.isConnected ? question.offsetHeight + (parseFloat(style.rowGap) || 0) : 0;
  answer.style.minHeight = `${Math.max(0, Math.floor(inner - above))}px`;
}

/** Reserve the log's height below `question` for `answer` (see above). */
function reserveAnswerRoom(question, answer) {
  if (roomedTurn?.answer && roomedTurn.answer !== answer) roomedTurn.answer.style.minHeight = "";
  roomedTurn = { question, answer };
  sizeAnswerRoom();
  // Releasing the old room can clamp the scroll position; that scroll event
  // is not the visitor scrolling away, so mark it as our own.
  programmaticScrollTop = chatLog ? chatLog.scrollTop : -1;
  // The visitor just asked: bring the new turn into view even if they had
  // scrolled up to reread something.
  autoScrollEnabled = true;
  requestScrollToBottom();
}

function initChatAutoScroll() {
  if (!chatLog) return;

  // The room must track the log's height (rotating a phone, the on-screen
  // keyboard opening or closing).
  if (window.ResizeObserver) new ResizeObserver(() => sizeAnswerRoom()).observe(chatLog);

  autoScrollEnabled = true;

  chatLog.addEventListener(
    "scroll",
    () => {
      // The glide's own scrolls say nothing about where the visitor wants to be.
      if (Math.abs(chatLog.scrollTop - programmaticScrollTop) < 2) return;
      autoScrollEnabled = isChatNearBottom();
    },
    { passive: true }
  );

  // Covers both appends and "Thinking…" -> full reply replacements.
  const mo = new MutationObserver(() => requestScrollToBottom());
  mo.observe(chatLog, { childList: true, subtree: true, characterData: true });
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (v === null || v === undefined) return;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v);
  });
  (Array.isArray(children) ? children : [children]).forEach((child) => {
    if (child === null || child === undefined) return;
    node.append(child);
  });
  return node;
}

function safeArray(v) {
  return Array.isArray(v) ? v : [];
}

function slugifyAnchor(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function buildResumeAnchor(prefix, value) {
  const slug = slugifyAnchor(value);
  return slug ? `${prefix}-${slug}` : "";
}

function safeExternalUrl(value) {
  if (!value) return "";
  try {
    const url = new URL(String(value), window.location.origin);
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}

function scrollBehavior() {
  const reduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return reduced ? "auto" : "smooth";
}

// ===== Composer: chat mode and fit mode =====
// One textarea serves both. Chat mode sends on Enter; fit mode takes a
// pasted or uploaded job description (Ctrl / Cmd + Enter to analyze). Each mode keeps
// its own draft so switching never loses a half-typed message.
let sending = false;
// The AbortController of the request in flight; the Stop button aborts it.
let activeRequest = null;
const composerDrafts = { chat: "", fit: "" };
const chatPlaceholder = chatInput.placeholder;

function isSending() {
  return sending;
}

function getComposerMode() {
  return chatForm.dataset.mode || "chat";
}

function autosizeComposer() {
  chatInput.style.height = "auto";
  chatInput.style.height = `${chatInput.scrollHeight}px`;
}

/** Starter chips step aside while the visitor is typing or in fit mode. */
function syncSuggestions() {
  if (!suggestionsEl || !suggestionsEl.isConnected) return;
  suggestionsEl.hidden = getComposerMode() === "fit" || chatInput.value.trim().length > 0;
}

function removeSuggestions() {
  suggestionsEl?.remove();
}

function setComposerMode(mode) {
  if (chatInput.disabled) return;
  const nextMode = mode === "fit" ? "fit" : "chat";
  const previousMode = getComposerMode();
  composerDrafts[previousMode] = chatInput.value;
  chatForm.dataset.mode = nextMode;
  chatInput.value = composerDrafts[nextMode];
  chatInput.setCustomValidity("");
  const isFit = nextMode === "fit";
  chatInput.rows = isFit ? 4 : 1;
  chatInput.placeholder = isFit
    ? "Paste the job description, or upload it as a PDF…"
    : chatPlaceholder;
  chatInputLabel.textContent = isFit ? "Job description" : "Question about Dakota";
  composerModeBar.hidden = !isFit;
  composerHint.textContent = isFit
    ? "Up to 15,000 characters · Enter for a new line · Ctrl / ⌘ + Enter to analyze"
    : "Enter to send · Shift + Enter for a new line";
  sendButton.setAttribute("aria-label", isFit ? "Analyze fit" : "Send message");
  sendButton.querySelector(".send-icon").hidden = isFit;
  sendButton.querySelector(".send-label").hidden = !isFit;
  if (jdUploadButton) jdUploadButton.hidden = !isFit;
  if (!isFit) setFileStatus("");
  syncSuggestions();
  autosizeComposer();
}

function setSending(isNowSending) {
  sending = isNowSending;
  chatInput.disabled = isNowSending;
  chatForm.setAttribute("aria-busy", String(isNowSending));
  if (sendButton) {
    sendButton.disabled = isNowSending;
    sendButton.hidden = isNowSending;
  }
  // Stop takes Send's place while a request runs.
  if (stopButton) stopButton.hidden = !isNowSending;
  if (jdUploadButton) jdUploadButton.disabled = isNowSending;
  const backButton = document.getElementById("back-to-chat");
  if (backButton) backButton.disabled = isNowSending;
}

function looksLikeJD(text) {
  if (text.length <= 800) return false;
  const signals =
    /responsibilit|qualificat|requirement|we are looking for|years of experience|preferred|about the role|equal opportunity|benefits/gi;
  const hits = text.match(signals) || [];
  return new Set(hits.map((h) => h.toLowerCase())).size >= 2;
}

/** What a submit means, given the composer mode. Explicit fit mode never
 * depends on JD wording; the paste heuristic only guards chat mode. */
function composerSubmission(value, mode) {
  const text = value.trim();
  if (!text) return { kind: "empty", text };
  if (text.length > JD_MAX_CHARS) {
    return {
      kind: "error",
      error: "Use up to 15,000 characters for a fit analysis. Please shorten the description.",
    };
  }
  if (mode === "fit") return { kind: "analysis", text };
  if (looksLikeJD(text)) return { kind: "interstitial", text };
  if (text.length > CHAT_MAX_CHARS) {
    return {
      kind: "error",
      error: "Keep chat messages under 2,000 characters. To analyze a job description, choose Upload a JD for a heat map.",
    };
  }
  return { kind: "chat", text };
}

function shouldSubmitOnEnter(event, mode) {
  // Never submit while an IME is confirming a character; keyCode 229 is the
  // Safari fallback where isComposing can already have turned false.
  if (
    event.key !== "Enter" || event.isComposing || event.keyCode === 229 ||
    event.shiftKey || event.altKey
  ) {
    return false;
  }
  if (mode === "fit") return Boolean(event.ctrlKey || event.metaKey);
  return true;
}

/**
 * Open the full chat panel, a modal <dialog>. Every "go to the chat" action
 * comes through here: the ask bar, the Explore cards, project rows and the
 * resume drawer. showModal() traps focus, closes on Escape and makes the
 * page behind it inert.
 */
function openChatPanel() {
  if (!chatPanel || chatPanel.open) return;
  chatPanel.showModal();
  document.body.classList.add("chat-open");
  autosizeComposer();
  chatLog.scrollTop = chatLog.scrollHeight;
}

function closeChatPanel() {
  if (chatPanel?.open) chatPanel.close();
}

/** Open the chat panel and focus the composer. */
function focusChat() {
  openChatPanel();
  chatInput.focus({ preventScroll: true });
}

/** A deliberate job-fit action: switch the composer into analysis mode. */
function startFit() {
  if (isSending()) return;
  setComposerMode("fit");
  focusChat();
}

/** Open the chat, then send a prepared question (project row actions). */
function askAssistant(question) {
  openChatPanel();
  sendMessage(question);
}

// ===== Resume drawer =====
// The drawer renders the same /api/resume payload the agent answers from,
// typeset as an editorial resume. Citations from chat answers open the drawer
// and sweep a highlight across the cited part of the page.

const drawerState = { open: false, lastFocus: null };

function paperLink(href, text) {
  const url = safeExternalUrl(href);
  if (!url) return el("strong", { text });
  return el("a", {
    class: "paper-link",
    href: url,
    target: "_blank",
    rel: "noopener noreferrer",
    text,
  });
}

function paperSection(id, title, children) {
  return el("section", { id, class: "paper-section" }, [
    el("h3", { class: "paper-heading paper-markable", text: title }),
    ...children,
  ]);
}

function renderResumePaper(data) {
  if (!resumePaper) return;
  resumePaper.replaceChildren();

  const personal = data.personal || {};

  const contactBits = [];
  if (personal.location) contactBits.push(el("span", { text: personal.location }));
  if (personal.email) {
    contactBits.push(
      el("a", { class: "paper-link", href: `mailto:${personal.email}`, text: personal.email })
    );
  }
  if (personal.linkedin) contactBits.push(paperLink(personal.linkedin, "LinkedIn"));
  if (personal.github) contactBits.push(paperLink(personal.github, "GitHub"));
  // Spaced by the flex gap, not a text separator.
  const contact = el("p", { class: "paper-contact" }, contactBits);

  resumePaper.append(
    el("header", { class: "paper-head" }, [
      el("div", { class: "paper-head-copy" }, [
        el("h2", { class: "paper-name", text: personal.name || "" }),
        personal.title ? el("p", { class: "paper-title", text: personal.title }) : null,
        contactBits.length ? contact : null,
      ]),
      el("span", { class: "paper-photo", "aria-hidden": "true" }),
    ])
  );

  if (personal.summary) {
    resumePaper.append(el("p", { class: "paper-summary", text: personal.summary }));
  }

  const expEntries = safeArray(data.experience).map((exp) => {
    const achievements = safeArray(exp.achievements);
    const subText = [exp.company, exp.location].filter(Boolean).join(" · ");
    const details = el("div", { class: "paper-entry-head" }, [
      el("div", { class: "paper-entry-role", text: exp.role || "" }),
      subText ? el("div", { class: "paper-entry-sub", text: subText }) : null,
      exp.description ? el("p", { class: "paper-entry-description", text: exp.description }) : null,
      achievements.length
        ? el("ul", { class: "paper-bullets" }, achievements.map((a) => el("li", { text: a })))
        : null,
    ]);
    return el("div", {
      id: buildResumeAnchor("paper-experience", `${exp.role || ""} at ${exp.company || ""}`),
      class: "paper-entry paper-markable",
    }, [
      el("span", { class: "paper-entry-meta", text: exp.duration || "" }),
      details,
    ]);
  });
  if (expEntries.length) {
    resumePaper.append(paperSection("paper-experience", "Experience", expEntries));
  }

  // Projects share the experience layout: timeframe on the left, the name as
  // the heading. Project names here are full sentences, too long for the
  // narrow column the design gives short product names.
  const projectEntries = safeArray(data.projects).map((project) => {
    const description = project.impact || project.description || project.problem_solved || "";
    return el("div", {
      id: buildResumeAnchor("paper-project", project.name || ""),
      class: "paper-entry paper-project paper-markable",
    }, [
      el("span", { class: "paper-entry-meta", text: project.timeframe || "" }),
      el("div", { class: "paper-entry-head" }, [
        el("div", { class: "paper-entry-role", text: project.name || "" }),
        project.tagline ? el("div", { class: "paper-entry-sub", text: project.tagline }) : null,
        description ? el("p", { class: "paper-project-description", text: description }) : null,
      ]),
    ]);
  });
  if (projectEntries.length) {
    resumePaper.append(paperSection("paper-projects", "Current Projects", projectEntries));
  }

  const eduEntries = safeArray(data.education).map((ed) => el("div", { class: "paper-entry" }, [
    el("span", { class: "paper-entry-meta", text: ed.graduation || "" }),
    el("div", { class: "paper-entry-head" }, [
      el("div", { class: "paper-entry-role", text: ed.school || "" }),
      ed.degree ? el("div", { class: "paper-entry-sub", text: ed.degree }) : null,
    ]),
  ]));
  if (eduEntries.length) {
    resumePaper.append(paperSection("paper-education", "Education", eduEntries));
  }

  const certEntries = safeArray(data.certifications).map((c) => {
    const name = c.name || "";
    const li = el("li", {
      id: buildResumeAnchor("paper-certification", name),
      class: "paper-markable",
    });
    // One cell beside the dash: the bullet row is a two-column grid.
    const line = el("span", { class: "paper-cert" });
    line.append(c.credential_url ? paperLink(c.credential_url, name) : el("strong", { text: name }));
    const extras = [c.issuer, c.date].filter(Boolean).join(", ");
    if (extras) line.append(` — ${extras}`);
    const status = String(c.status || "").trim();
    if (status && status.toLowerCase() !== "completed") line.append(` (${status.toLowerCase()})`);
    li.append(line);
    return li;
  });
  if (certEntries.length) {
    resumePaper.append(
      paperSection("paper-certifications", "Certifications", [
        el("ul", { class: "paper-bullets paper-bullets--certs" }, certEntries),
      ])
    );
  }

  const skillLines = Object.entries(data.skills || {}).map(([key, items]) => el(
    "p",
    { class: "paper-skill-line" },
    [
      el("strong", { text: key.replace(/_/g, " ") }),
      el("span", { text: safeArray(items).join(", ") }),
    ]
  ));
  if (skillLines.length) {
    resumePaper.append(paperSection("paper-skills", "Skills", skillLines));
  }

  const askButton = el("button", { class: "paper-signoff", type: "button" }, [
    el("span", { class: "paper-signoff-copy" }, [
      el("strong", { text: "Something not on the page?" }),
      el("span", { text: "Ask Dakota's AI. It knows the details behind each line." }),
    ]),
    el("span", { class: "paper-signoff-arrow", text: "→", "aria-hidden": "true" }),
  ]);
  askButton.addEventListener("click", () => {
    closeResumeDrawer();
    window.setTimeout(focusChat, 80);
  });
  resumePaper.append(askButton);
}

function clearPaperMarks() {
  resumePaper?.querySelectorAll(".is-marked").forEach((n) => n.classList.remove("is-marked"));
}

function drawerFocusables() {
  const panel = resumeDrawer?.querySelector(".resume-drawer-panel");
  if (!panel) return [];
  return Array.from(
    panel.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")
  ).filter((n) => n.offsetParent !== null);
}

function openResumeDrawer() {
  if (!resumeDrawer || drawerState.open) return;
  drawerState.open = true;
  drawerState.lastFocus = document.activeElement;
  resumeDrawer.classList.add("is-open");
  resumeDrawer.setAttribute("aria-hidden", "false");
  // `inert` keeps the closed drawer's links and close button out of the tab
  // order and the accessibility tree.
  resumeDrawer.inert = false;
  resumeTab?.setAttribute("aria-expanded", "true");
  document.body.classList.add("resume-drawer-open");
  document.getElementById("resume-drawer-close")?.focus({ preventScroll: true });
}

function closeResumeDrawer() {
  if (!resumeDrawer || !drawerState.open) return;
  drawerState.open = false;
  resumeDrawer.classList.remove("is-open");
  resumeDrawer.setAttribute("aria-hidden", "true");
  resumeDrawer.inert = true;
  resumeTab?.setAttribute("aria-expanded", "false");
  document.body.classList.remove("resume-drawer-open");
  clearPaperMarks();
  if (drawerState.lastFocus instanceof HTMLElement) {
    drawerState.lastFocus.focus({ preventScroll: true });
  }
  drawerState.lastFocus = null;
}

function initResumeDrawer() {
  if (!resumeDrawer) return;
  resumeTab?.addEventListener("click", () => {
    drawerState.open ? closeResumeDrawer() : openResumeDrawer();
  });
  // The tab floats over the page, so once the footer scrolls into view it
  // would sit on the "Let's talk." heading. Step aside while any part of
  // the footer is visible; the nav link and hero CTA still open the drawer.
  const footer = document.getElementById("contact");
  if (resumeTab && footer && "IntersectionObserver" in window) {
    new IntersectionObserver((entries) => {
      resumeTab.classList.toggle("resume-tab--away", entries.some((e) => e.isIntersecting));
    }).observe(footer);
  }
  document.getElementById("resume-drawer-close")?.addEventListener("click", closeResumeDrawer);
  resumeDrawer.querySelector("[data-drawer-close]")?.addEventListener("click", closeResumeDrawer);
  document.addEventListener("keydown", (e) => {
    if (!drawerState.open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      closeResumeDrawer();
      return;
    }
    // Minimal focus trap: keep Tab inside the dialog.
    if (e.key === "Tab") {
      const focusables = drawerFocusables();
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  });
}

// Every "see the resume" affordance opens the same drawer.
document.querySelectorAll("#hero-resume-cta, #nav-resume, [data-footer-resume]").forEach((node) => {
  node.addEventListener("click", (e) => {
    e.preventDefault();
    openResumeDrawer();
  });
});

const CITATION_RULES = [
  {
    label: "Experience",
    targetId: "paper-experience",
    patterns: [
      /senior product manager/i,
      /\bvp\b/i,
      /parametric/i,
      /morgan stanley/i,
      /\b8\+?\s*years\b/i,
      /operations/i,
      /major financial institution/i,
      /investment integration/i,
    ],
  },
  {
    label: "PCAP certification",
    targetId: "paper-certification-pcap-certified-associate-python-programmer",
    patterns: [
      /\bpcap\b/i,
      /certified associate python programmer/i,
      /python institute/i,
    ],
  },
  {
    label: "AI Product Management",
    targetId: "paper-certification-ai-product-management",
    patterns: [
      /ai product management/i,
      /product faculty/i,
      /benchmark research/i,
      /rag-based assistant/i,
      /\brag\b/i,
      /3,500\+?\s+annual/i,
    ],
  },
  {
    label: "Finance certification",
    targetId: "paper-certification-finance-certification",
    patterns: [/finance certification/i],
  },
  {
    label: "Education",
    targetId: "paper-education",
    sourceTitles: ["Education"],
    patterns: [/\bmba\b/i, /washington state university/i],
  },
  {
    label: "Certifications",
    targetId: "paper-certifications",
    sourceTitles: ["Certifications"],
  },
  {
    label: "Skills",
    targetId: "paper-skills",
    sourceTitles: ["Skills and Expertise"],
  },
];

/**
 * Citation click: slide the drawer out and sweep a highlight across the cited
 * part of the page. Whole sections get their heading marked; specific lines
 * (individual certifications) get marked directly.
 */
function highlightCitationTarget(targetId) {
  const target = document.getElementById(targetId);
  if (!target) return;
  const mark = target.classList.contains("paper-section")
    ? target.querySelector(".paper-markable") || target
    : target;
  const wasOpen = drawerState.open;
  openResumeDrawer();
  // Let the slide-in transition land before scrolling the sheet.
  window.setTimeout(() => {
    clearPaperMarks();
    // Scroll to the mark, not the section: a whole section centered can push
    // its own marked heading off-screen.
    mark.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
    void mark.offsetWidth;
    mark.classList.add("is-marked");
  }, wasOpen ? 60 : 420);
}

function buildAnswerCitations(data) {
  const reply = String(data?.reply || "");
  // Sources arrive as bare titles (/api/chat) or {title, score} objects (SSE).
  const sources = new Set(
    safeArray(data?.sources).map((s) => String((s && s.title) ?? s ?? ""))
  );
  const citations = [];
  const seenTargets = new Set();

  CITATION_RULES.forEach((rule) => {
    const sourceMatch = safeArray(rule.sourceTitles).some((title) => sources.has(title));
    const textMatch = safeArray(rule.patterns).some((pattern) => pattern.test(reply));
    if (!sourceMatch && !textMatch) return;
    if (seenTargets.has(rule.targetId)) return;
    seenTargets.add(rule.targetId);
    citations.push(rule);
  });

  return citations.slice(0, 4);
}

function renderAnswerCitations(data) {
  const citations = buildAnswerCitations(data);
  if (!citations.length) return null;

  const list = el("div", { class: "answer-citation-list" });
  citations.forEach((citation) => {
    const button = el("button", {
      class: "answer-citation",
      type: "button",
      text: citation.label,
    });
    button.addEventListener("click", () => {
      highlightCitationTarget(citation.targetId);
    });
    list.append(button);
  });

  return el("div", { class: "answer-citations" }, [
    el("span", { class: "answer-citations-label", text: "Sources" }),
    list,
  ]);
}

document.getElementById("back-to-chat")?.addEventListener("click", () => {
  setComposerMode("chat");
  chatInput.focus({ preventScroll: true });
});

// "Explore my work your way" rows reuse the same actions; the MCP row is a
// plain in-page anchor and needs no JS.
document.querySelectorAll("[data-explore]").forEach((cardEl) => {
  cardEl.addEventListener("click", () => {
    const mode = cardEl.dataset.explore;
    if (mode === "chat") {
      setComposerMode("chat");
      focusChat();
    } else if (mode === "jd") {
      startUpload();
    } else if (mode === "resume") {
      openResumeDrawer();
    }
  });
});

// Buttons that open the chat with a ready-made question.
document.querySelectorAll("[data-ask]").forEach((button) => {
  button.addEventListener("click", () => askAssistant(button.dataset.ask));
});

// MCP endpoint copy button.
const mcpCopyBtn = document.getElementById("mcp-copy");
if (mcpCopyBtn) {
  mcpCopyBtn.addEventListener("click", async () => {
    const url = document.getElementById("mcp-endpoint")?.textContent?.trim() || "";
    try {
      await copyToClipboard(url);
      mcpCopyBtn.textContent = "Copied";
      mcpCopyBtn.classList.add("is-copied");
      setTimeout(() => {
        mcpCopyBtn.textContent = "Copy";
        mcpCopyBtn.classList.remove("is-copied");
      }, 2000);
    } catch {
      mcpCopyBtn.textContent = "Press Ctrl+C";
    }
  });
}

// "Connect your agent" sheet. The message lives once, in the dialog's HTML;
// the agent links carry it as ?q= so Claude or ChatGPT opens with it filled
// in (on a phone, these https links open the installed app). Nothing is sent
// for the visitor: they read it and press send themselves.
const agentSheet = document.getElementById("agent-connect");
const agentOpenBtn = document.getElementById("agent-connect-open");
if (agentSheet && agentOpenBtn) {
  const promptText = document.getElementById("agent-connect-prompt")?.textContent?.trim() || "";
  agentSheet.querySelectorAll("[data-agent-base]").forEach((link) => {
    link.href = link.dataset.agentBase + encodeURIComponent(promptText);
  });

  agentOpenBtn.addEventListener("click", () => agentSheet.showModal());
  document.getElementById("agent-connect-close")?.addEventListener("click", () => agentSheet.close());
  // A tap on the dimmed backdrop (outside the sheet's body) closes it.
  agentSheet.addEventListener("click", (event) => {
    if (event.target === agentSheet) agentSheet.close();
  });

  const agentCopyBtn = document.getElementById("agent-connect-copy");
  agentCopyBtn?.addEventListener("click", async () => {
    try {
      await copyToClipboard(promptText);
      agentCopyBtn.textContent = "Copied";
      agentCopyBtn.classList.add("is-copied");
      setTimeout(() => {
        agentCopyBtn.textContent = "Copy message";
        agentCopyBtn.classList.remove("is-copied");
      }, 2000);
    } catch {
      agentCopyBtn.textContent = "Select the message to copy";
    }
  });
}

// ===== "Projects" rows =====
// Display copy is tightened for the homepage (problem → built → why it
// matters), but every row is keyed to a project in the /api/resume payload
// and only renders when that project exists — rows can't outlive or drift
// from the source data. Claims stay within what resume.json states.
// Exception: `standalone` rows describe work that lives in its own repo
// (not in resume.json), so they render unconditionally and link out instead
// of offering "Ask my AI" (the assistant only knows the resume data).
const PROJECT_CARDS = [
  {
    match: "Resume Assistant",
    title: "AI Resume",
    blurb:
      "Static resumes can't answer questions. This site is the alternative: a resume you can interview — conversational answers, JD fit analysis, and structured data for AI agents, all from one source of truth.",
    tags: ["RAG", "hybrid retrieval", "model routing", "evals", "MCP", "FastAPI"],
    link: "./how-it-works.html",
    actionLabel: "See how it's built",
  },
  {
    match: "OfferBirds",
    title: "OfferBirds",
    blurb:
      "This site proved a resume can be an agent — OfferBirds turns that into a product. Anyone uploads a resume and gets a hosted AI agent at their own handle, to share instead of a PDF. Live in prelaunch: multi-tenant RAG with strict tenant isolation, plan-aware model routing, and an MCP server for every agent.",
    tags: ["multi-tenant SaaS", "RAG", "tenant isolation", "model routing", "MCP"],
    link: "https://offerbirds.com",
    actionLabel: "See it live",
  },
  {
    match: "Nearby3D",
    title: "Nearby3D",
    blurb:
      "Bring real places into your next game or social app. Nearby3D turns map outlines into little clay-style 3D models you can spin, download, and build with — from neighborhood quests and travel collectibles to playful social check-ins. A reusable building block with a small demo, ready to connect to your own data and services.",
    tags: ["3D models", "location services", "Three.js", "OpenStreetMap"],
    link: "https://github.com/dakotaradigan/Nearby3D",
    actionLabel: "Build with Nearby3D",
  },
];

function renderProjectCards(data) {
  const grid = document.getElementById("project-grid");
  const section = document.getElementById("projects");
  if (!grid || !section) return;

  const projects = safeArray(data.projects);
  const cards = PROJECT_CARDS.filter(
    (card) =>
      card.standalone || projects.some((p) => String(p.name || "").startsWith(card.match))
  );
  if (!cards.length) return; // section stays hidden

  grid.replaceChildren();
  cards.forEach((card) => {
    let action = null;
    if (card.link) {
      const external = /^https:/.test(card.link);
      action = el("a", {
        class: "home-link",
        href: card.link,
        target: external ? "_blank" : null,
        rel: external ? "noopener" : null,
        text: `${card.actionLabel} →`,
      });
    } else if (card.ask) {
      action = el("button", { class: "home-link", type: "button", text: `${card.actionLabel} →` });
      action.addEventListener("click", () => askAssistant(card.ask));
    }
    grid.append(
      el("article", { class: "project-card" }, [
        el("div", { class: "project-side" }, [
          el("h3", { class: "project-title", text: card.title }),
          el("p", { class: "project-tags", text: card.tags.join(", ") }),
        ]),
        el("div", { class: "project-body" }, [
          el("p", { class: "project-blurb", text: card.blurb }),
          action ? el("div", { class: "project-action" }, [action]) : null,
        ]),
      ])
    );
  });
  section.hidden = false;
}

// A link such as index.html#contact scrolls before the Projects section
// exists. The section then pushes the target down, so scroll to it again,
// unless the visitor has already started to scroll.
let visitorScrolled = false;
["wheel", "touchmove", "keydown"].forEach((type) =>
  window.addEventListener(type, () => { visitorScrolled = true; }, { once: true, passive: true })
);

function realignToHash() {
  if (visitorScrolled || !window.location.hash) return;
  document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
}

async function loadAndRenderResume() {
  try {
    const res = await fetch("/api/resume");
    if (!res.ok) throw new Error(`Resume fetch failed: ${res.status}`);
    const data = await res.json();

    const personal = data.personal || {};
    const name = (personal.name || "").trim();
    const email = (personal.email || "").trim();
    if (heroName && name) {
      // First and last name on their own lines, as the hero sets them.
      const splitAt = name.lastIndexOf(" ");
      const firstLine = splitAt > 0 ? name.slice(0, splitAt) : name;
      const lastLine = splitAt > 0 ? name.slice(splitAt + 1) : "";
      const firstNode = heroName.querySelector(".hero-name-first");
      const lastNode = heroName.querySelector(".hero-name-last");
      if (firstNode) firstNode.textContent = firstLine;
      if (lastNode) {
        lastNode.textContent = lastLine;
        lastNode.hidden = !lastLine;
      }
    }
    if (email) contactEmail = email;

    renderResumePaper(data);
    renderProjectCards(data);
    realignToHash();
  } catch (err) {
    console.warn("Resume data unavailable (did you start the backend?)", err);
    // No page to show: hide EVERY "see the resume" affordance — the hero
    // CTA, nav link and footer row open the same drawer as the edge tab, and
    // would otherwise present a blank sheet.
    resumeTab?.setAttribute("hidden", "");
    document.getElementById("hero-resume-cta")?.setAttribute("hidden", "");
    document.getElementById("nav-resume")?.setAttribute("hidden", "");
    document.querySelector("[data-footer-resume]")?.setAttribute("hidden", "");
  }
}

/**
 * Makes a half-written markdown answer safe to draw, so text already on the
 * page never changes shape when the next words arrive. Parse input only.
 *
 * - A last line that is only a block marker so far ("-", "##", "1.") is
 *   held back. Drawn early, it shows as a stray "-" that then turns into a
 *   bullet, and every word after it shifts.
 * - An open **bold** or *italic* on the last line is closed for now, so the
 *   words stream in already bold. (Trimming them instead hid the whole phrase
 *   until its closing marker arrived, and then it popped in at once.)
 */
function stabilizeStreamingMarkdown(text) {
  const nl = text.lastIndexOf("\n");
  const head = text.slice(0, nl + 1);
  let line = text.slice(nl + 1);
  if (/^\s*(?:[-*+]|#{1,6}|\d+[.)])\s*$/.test(line)) return head;

  // A leading "* " is a bullet, not emphasis: leave it out of the count.
  const bullet = line.match(/^\s*[-*+]\s+/)?.[0] ?? "";
  let body = line.slice(bullet.length);
  for (const marker of ["**", "*"]) {
    const plain = marker === "*" ? body.replace(/\*\*/g, "") : body;
    const count = plain.split(marker).length - 1;
    if (count % 2 === 0) continue;
    const open = marker === "**"
      ? body.lastIndexOf("**")
      : Math.max(...[...body.matchAll(/(?<!\*)\*(?!\*)/g)].map((m) => m.index));
    // Nothing after the opener yet: drop it; otherwise close it for now.
    body = body.slice(open + marker.length).trim()
      ? `${body.replace(/\s+$/, "")}${marker}`
      : body.slice(0, open);
  }
  return head + bullet + body;
}

/**
 * Extract a short topic label from the user's query for dynamic step text.
 */
function extractQueryTopic(message) {
  const lower = message.toLowerCase().replace(/[?!.]+$/g, "").trim();
  // Strip common question prefixes to get the core topic
  const prefixes = [
    "tell me about", "what is", "what are", "what's", "what can",
    "does dakota know", "does dakota have", "show me", "describe",
    "how does", "how did", "can you tell me about", "explain",
  ];
  for (const p of prefixes) {
    if (lower.startsWith(p)) return lower.slice(p.length).trim() || null;
  }
  // If short enough, use the whole query
  return lower.length <= 40 ? lower : null;
}

/**
 * POST to an SSE endpoint and dispatch parsed events to handlers.
 * Returns {ok:false, res} for non-2xx responses (callers reuse the existing
 * 403/unlock and error branches); {ok:true} after the stream ends.
 * Aborting `signal` (the Stop button) rejects with an AbortError and closes
 * the connection, which cancels the answer on the server.
 */
// A deploy restarts the server: Railway stops the old container before the
// new one starts (the service has a volume), so for ~10-20 s its proxy
// answers 502/503/504 with its own non-JSON page, or the connection fails.
// Those requests never reached the app, so one retry is safe. The app's own
// 502/503 replies are JSON ({"detail": ...}) and are never retried: a busy
// or failed model call would only fail again, or spend twice.
const RESTART_RETRY_DELAY_MS = 2000;

function isProxyRestartError(res) {
  if (![502, 503, 504].includes(res.status)) return false;
  const type = res.headers.get("content-type") || "";
  return !type.includes("application/json");
}

function waitUnlessAborted(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException("Aborted", "AbortError"));
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("Aborted", "AbortError"));
      },
      { once: true }
    );
  });
}

async function postWithRestartRetry(url, body, signal) {
  const send = () =>
    fetch(url, {
      signal,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // Explicit for clarity (it's the default): quota/unlock ride the HttpOnly
      // visitor cookie; session_id in the body is history-only.
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
  let res;
  try {
    res = await send();
  } catch (err) {
    // A refused or dropped connection (TypeError) can be the restart too.
    if (signal?.aborted || !(err instanceof TypeError)) throw err;
    await waitUnlessAborted(RESTART_RETRY_DELAY_MS, signal);
    return send();
  }
  if (!isProxyRestartError(res)) return res;
  await waitUnlessAborted(RESTART_RETRY_DELAY_MS, signal);
  return send();
}

async function streamChat(url, body, handlers, { signal } = {}) {
  const res = await postWithRestartRetry(url, body, signal);
  if (!res.ok || !res.body) return { ok: false, res };

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (frame) => {
    let eventName = null;
    let data = null;
    for (const line of frame.split("\n")) {
      if (line.startsWith("event: ")) eventName = line.slice(7);
      else if (line.startsWith("data: ")) {
        try {
          data = JSON.parse(line.slice(6));
        } catch {
          data = null;
        }
      }
    }
    if (!eventName || data === null) return;
    if (eventName === "session") handlers.onSession?.(data);
    else if (eventName === "status") handlers.onStatus?.(data);
    else if (eventName === "delta") handlers.onDelta?.(data);
    else if (eventName === "done") handlers.onDone?.(data);
    else if (eventName === "fitmap") handlers.onFitMap?.(data);
    else if (eventName === "fitgraph") handlers.onFitGraph?.(data);
    else if (eventName === "error") handlers.onError?.(data);
  };

  // Network reads split arbitrarily: buffer and only process complete
  // "\n\n"-terminated frames, keeping the remainder for the next read.
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sep;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      dispatch(buffer.slice(0, sep));
      buffer = buffer.slice(sep + 2);
    }
  }
  return { ok: true, res };
}

// ===== Paced reveal =====
// Tokens, and above all cached answers, arrive far faster than anyone reads.
// The reveal shows the received text a word at a time at a calm pace, and
// each new word fades in instead of popping, so the answer flows onto the
// page the way a person would read it. It only delays text that has arrived;
// it never invents any.
//
// Pace: it rests at REVEAL_BASE_CPS. A backlog raises the pace just enough to
// clear it in about REVEAL_DRAIN_MS, never above REVEAL_MAX_CPS. Pace changes
// ease in over REVEAL_EASE_MS (no sudden lurch), and the pace never drops
// mid-burst, so the flow stays even.
const REVEAL_BASE_CPS = 45; // ~8 words a second: calm, but not sluggish
const REVEAL_MAX_CPS = 200; // a long analysis never races past this
const REVEAL_DRAIN_MS = 9000;
const REVEAL_EASE_MS = 700;
const REVEAL_FADE_MS = 700; // keep in step with .reveal-fresh in styles.css

/**
 * Fades in the newest text of `host`. Every reveal step re-renders the whole
 * answer, so each step's new text is remembered by its offset in the rendered
 * text and re-wrapped on later renders with a negative animation-delay: the
 * fade carries on from where it was instead of restarting.
 */
function createFreshTextFader() {
  let renderedLen = 0;
  let stamps = []; // { start: offset in rendered text, at: time revealed }

  return function fadeFresh(host) {
    if (!host) return;
    const now = performance.now();
    const walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let total = 0;
    while (walker.nextNode()) {
      nodes.push(walker.currentNode);
      total += walker.currentNode.length;
    }
    if (total > renderedLen) stamps.push({ start: renderedLen, at: now });
    renderedLen = total;
    stamps = stamps.filter((s) => now - s.at < REVEAL_FADE_MS && s.start < total);
    if (!stamps.length) return;

    // Wrap each still-fading range [start, next start) in its own span.
    let offset = 0;
    for (const node of nodes) {
      const nodeStart = offset;
      offset += node.length;
      let cursor = node;
      let cursorStart = nodeStart;
      for (let i = 0; i < stamps.length; i += 1) {
        const from = Math.max(stamps[i].start, cursorStart);
        const to = Math.min(i + 1 < stamps.length ? stamps[i + 1].start : total, offset);
        if (from >= to) continue;
        if (from > cursorStart) {
          cursor = cursor.splitText(from - cursorStart);
          cursorStart = from;
        }
        const rest = to < offset ? cursor.splitText(to - cursorStart) : null;
        const span = document.createElement("span");
        span.className = "reveal-fresh";
        span.style.animationDelay = `${-Math.round(now - stamps[i].at)}ms`;
        cursor.replaceWith(span);
        span.append(cursor);
        if (!rest) break;
        cursor = rest;
        cursorStart = to;
      }
    }
  };
}

/**
 * @param {(visibleText: string) => void} render draws the visible prefix.
 * @param {() => Element | null} [getHost] the element render draws into; its
 *   newest words fade in.
 * @returns {{update(text: string): void, finish(text?: string): Promise<void>, cancel(): void}}
 */
function createPacedReveal(render, getHost = () => null) {
  const instant = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const fadeFresh = createFreshTextFader();
  let target = "";
  let shown = 0; // characters drawn: always ends on a word boundary
  let pos = 0; // where the pace has reached, in characters (fractional)
  let rate = REVEAL_BASE_CPS; // the pace right now
  let goal = REVEAL_BASE_CPS; // the pace it is easing toward
  let lastTick = 0;
  let frame = 0;
  let settleTimer = 0;
  let finishing = false;
  let resolveDone;
  const done = new Promise((resolve) => {
    resolveDone = resolve;
  });

  // Words appear whole: the last word boundary the pace has reached.
  function lastBoundary(upTo) {
    if (upTo >= target.length) return target.length;
    for (let i = Math.floor(upTo); i > shown; i -= 1) {
      if (/\s/.test(target[i])) return i;
    }
    return shown;
  }

  function tick(now) {
    frame = 0;
    const elapsed = lastTick ? Math.min(now - lastTick, 100) : 16;
    lastTick = now;
    const backlog = target.length - pos;
    if (backlog > 0) {
      const wanted = (backlog * 1000) / REVEAL_DRAIN_MS;
      goal = Math.min(REVEAL_MAX_CPS, Math.max(goal, wanted));
      rate += (goal - rate) * (1 - Math.exp(-elapsed / REVEAL_EASE_MS));
      pos = instant ? target.length : Math.min(target.length, pos + (rate * elapsed) / 1000);
      const next = lastBoundary(pos);
      if (next !== shown) {
        shown = next;
        render(target.slice(0, shown));
        if (!instant) fadeFresh(getHost());
      }
    }
    if (shown < target.length) {
      frame = requestAnimationFrame(tick);
      return;
    }
    // Caught up: the next burst starts again from the calm base pace.
    lastTick = 0;
    rate = REVEAL_BASE_CPS;
    goal = REVEAL_BASE_CPS;
    if (finishing && !settleTimer) {
      // Let the last words finish fading before the caller's final render.
      settleTimer = setTimeout(resolveDone, instant ? 0 : REVEAL_FADE_MS);
    }
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(tick);
  }

  return {
    /** Everything received so far; the reveal catches up at its own pace. */
    update(text) {
      target = text;
      schedule();
    },
    /** Resolves once all of `text` has been shown. */
    finish(text = target) {
      target = text;
      finishing = true;
      schedule();
      return done;
    },
    /** Stop drawing (errors, the unlock wall); resolves any waiting finish. */
    cancel() {
      if (frame) cancelAnimationFrame(frame);
      clearTimeout(settleTimer);
      frame = 0;
      resolveDone();
    },
  };
}

/**
 * Starts a request the Stop button can cancel. Aborting also stops the
 * paced reveal, so a pending reveal.finish() resolves right away.
 */
function startStoppableRequest(reveal) {
  const controller = new AbortController();
  activeRequest = controller;
  controller.signal.addEventListener("abort", () => reveal.cancel(), { once: true });
  return controller;
}

function endStoppableRequest(controller) {
  if (activeRequest === controller) activeRequest = null;
}

/**
 * The visitor stopped a reply: keep whatever text was already shown, settle
 * the status line on "Stopped", and say so under a partial answer.
 */
function showStopped(steps, answerDiv, host) {
  steps?.collapse("Stopped", null);
  if (answerDiv) {
    answerDiv.style.minHeight = "";
    host?.appendChild(el("p", { class: "msg-stopped", text: "Stopped" }));
  }
  requestScrollToBottom();
}

/**
 * Tell the server the visitor pressed Stop. The server alone can't tell Stop
 * from a closed tab, and never sees a stop during the paced reveal. Counts
 * only, no text. Fire and forget: keepalive lets it outlive a page close.
 */
function reportStop({ kind, answerDiv, received, finished, startedAt }) {
  const shown = answerDiv ? answerDiv.textContent.length : 0;
  const phase = !answerDiv ? "before_text" : finished ? "revealing" : "streaming";
  fetch("/api/stop-event", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    keepalive: true,
    body: JSON.stringify({
      session_id: sessionId,
      kind,
      phase,
      chars_shown: Math.min(shown, 100000),
      chars_received: Math.min(received, 100000),
      elapsed_ms: Math.min(Math.max(0, Date.now() - startedAt), 3600000),
    }),
  }).catch(() => {});
}

/**
 * Event-driven status steps. Real pipeline events can arrive faster than the
 * entrance transition plays, so DOM insertion is paced through a short display
 * queue (real data, gated presentation). The queue flushes the moment the
 * first answer token arrives; the answer is never delayed.
 */
function createStatusSteps(container, orbState = "working") {
  container.replaceChildren();
  container.classList.add("has-steps");
  // One live status row — active orb + a single line that updates in
  // place — rather than a stacked checklist. The orb is removed on
  // collapse; motion means "working right now".
  const live = document.createElement("div");
  live.className = "status-live";
  const orb = window.createThinkingOrb?.(orbState, 20) ?? null;
  if (orb) {
    orb.classList.add("thinking-orb");
    live.appendChild(orb);
  }
  const announcer = document.getElementById("step-announcer");
  const prefersReduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MIN_STEP_INTERVAL_MS = 350;

  const stepsWrap = document.createElement("div");
  stepsWrap.className = "status-steps";
  live.appendChild(stepsWrap);
  container.appendChild(live);
  // Every stage is kept for the post-answer disclosure dropdown.
  const history = [];

  const queue = [];
  const stepEls = [];
  let lastRenderAt = 0;
  let timer = null;
  let flushed = false;

  function renderStep({ text, items, announce }) {
    if (!stepsWrap.isConnected) return;
    // Single live line: each stage replaces the previous one. Item lists
    // are not shown live — they surface in the post-answer disclosure.
    stepEls.forEach((el) => el.remove());
    stepEls.length = 0;
    const step = document.createElement("div");
    step.className = "status-step";
    step.setAttribute("aria-hidden", "true");
    const label = document.createElement("span");
    label.className = "step-label";
    label.textContent = text;
    step.appendChild(label);
    stepsWrap.appendChild(step);
    requestAnimationFrame(() => step.classList.add("is-visible"));
    // Screen readers: announce stage completions only, never per-token.
    if (announce && announcer) announcer.textContent = announce;
    stepEls.push(step);
    lastRenderAt = Date.now();
  }

  function pump() {
    if (timer || !queue.length) return;
    const wait =
      prefersReduced || flushed
        ? 0
        : Math.max(0, MIN_STEP_INTERVAL_MS - (Date.now() - lastRenderAt));
    timer = setTimeout(() => {
      timer = null;
      const next = queue.shift();
      if (next) renderStep(next);
      pump();
    }, wait);
  }

  return {
    addStep(text, { items = null, announce = null } = {}) {
      history.push({ text, items });
      queue.push({ text, items, announce: announce ?? text });
      pump();
    },
    /** First delta arrived: render all remaining queued steps in one frame. */
    flush() {
      flushed = true;
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
      while (queue.length) renderStep(queue.shift());
    },
    /**
     * Replace the live line with a collapsed disclosure (called on done):
     * a one-line summary the reader can expand to review every stage and
     * the retrieval sources.
     */
    collapse(summaryText, sourceItems) {
      this.flush();
      orb?.remove();
      if (!stepsWrap.isConnected) return;
      stepEls.forEach((step) => step.remove());
      stepEls.length = 0;
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
      const details = document.createElement("details");
      details.className = "status-details";
      const summary = document.createElement("summary");
      summary.textContent = summaryText;
      details.appendChild(summary);
      const body = document.createElement("div");
      body.className = "status-details-body";
      history.forEach((entry) => {
        const line = document.createElement("div");
        line.className = "status-history-line";
        line.textContent = entry.text;
        body.appendChild(line);
      });
      if (sourceItems && sourceItems.length) {
        const list = document.createElement("ul");
        list.className = "step-items";
        sourceItems.slice(0, 4).forEach((item) => {
          const li = document.createElement("li");
          li.textContent = item;
          list.appendChild(li);
        });
        body.appendChild(list);
      }
      details.appendChild(body);
      stepsWrap.appendChild(details);
    },
  };
}

/** Follow-up chips live only on the latest bot message. */
function removePreviousFollowups() {
  document.querySelectorAll(".msg-followups").forEach((node) => {
    if (node.contains(document.activeElement)) chatInput?.focus();
    node.remove();
  });
}

function getContactEmail() {
  return contactEmail;
}

/**
 * Build the follow-up chip row for a completed answer. When the reply consumed
 * the last free exchange, question chips would only lead to the unlock wall,
 * so conversion chips are shown instead.
 */
function renderFollowups(data) {
  const quotaExhausted = data.quota_remaining === 0;
  let chips;
  if (quotaExhausted) {
    chips = [
      {
        label: "Run a fit analysis for your role",
        action: () => {
          // JD analyses draw from their own budget, so this works even
          // when the chat quota is exhausted — paste the JD right here.
          setComposerMode("fit");
          chatInput.focus({ preventScroll: true });
        },
      },
      {
        label: "Email Dakota",
        action: () => {
          const subject = encodeURIComponent("Reaching out from your resume site");
          window.location.href = `mailto:${getContactEmail()}?subject=${subject}`;
        },
      },
      {
        label: "See full resume",
        action: () => openResumeDrawer(),
      },
    ];
  } else {
    const questions = safeArray(data.followups)
      .map((q) => String(q || "").trim())
      .filter(Boolean)
      .slice(0, 3);
    if (!questions.length) return null;
    chips = questions.map((q) => ({
      label: q.length > 60 ? `${q.slice(0, 59)}…` : q,
      action: () => sendMessage(q),
    }));
  }

  const chipsRow = el(
    "div",
    { class: "chips" },
    chips.map((chip) => {
      const btn = el("button", { class: "chip", type: "button", text: chip.label });
      btn.addEventListener("click", chip.action);
      return btn;
    })
  );
  return el("div", { class: "msg-followups" }, [
    el("span", {
      class: "answer-citations-label",
      text: quotaExhausted ? "Continue" : "Keep exploring",
    }),
    chipsRow,
  ]);
}

/** Free-limit wall: password unlock plus retry of the blocked message. */
function renderUnlockForm(thinkingEl, detail, message, onUnlocked) {
  const body = thinkingEl.querySelector(".msg-body");
  if (!body) return;
  thinkingEl.classList.remove("is-thinking");
  body.replaceChildren();

  const prompt = el("p", { class: "unlock-prompt", text: detail || "You've hit the free chat limit." });
  const passwordInput = el("input", {
    type: "text",
    class: "unlock-input",
    placeholder: "Enter password",
    autocomplete: "off",
    "aria-label": "Chat unlock password",
  });
  const submitBtn = el("button", { type: "submit", class: "unlock-submit", text: "Unlock" });
  const unlockForm = el("form", { class: "unlock-form" }, [passwordInput, submitBtn]);
  const errorEl = el("p", { class: "unlock-error" });

  body.append(prompt, unlockForm, errorEl);
  passwordInput.focus();

  unlockForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = passwordInput.value.trim();

    if (!password) {
      errorEl.textContent = "Please enter a password.";
      errorEl.style.display = "block";
      return;
    }

    try {
      submitBtn.disabled = true;
      const unlockRes = await fetch("/api/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ password, session_id: sessionId }),
      });

      const unlockData = await unlockRes.json();

      if (unlockData.success) {
        thinkingEl.remove();
        if (onUnlocked) {
          onUnlocked();
          return;
        }
        autoScrollEnabled = true;
        requestScrollToBottom();
        setTimeout(() => sendMessage(message, { isRetry: true }), 0);
        return;
      }
      errorEl.textContent = unlockData.message || "Incorrect password.";
      errorEl.style.display = "block";
      passwordInput.focus();
    } catch (unlockErr) {
      errorEl.textContent = "Failed to unlock. Please try again.";
      errorEl.style.display = "block";
      console.error(unlockErr);
      passwordInput.focus();
    } finally {
      submitBtn.disabled = false;
    }
  });
}

async function sendMessage(message, { isRetry = false } = {}) {
  if (isSending()) return;
  setComposerMode("chat");
  removeSuggestions();
  removePreviousFollowups();
  const questionEl = isRetry ? null : addMessage(message, "user");
  const thinkingEl = addMessage("Thinking...", "bot");
  const thinkingBody = thinkingEl.querySelector(".msg-body");
  thinkingEl.classList.add("is-thinking");
  reserveAnswerRoom(questionEl, thinkingEl);
  setSending(true);

  const steps = thinkingBody ? createStatusSteps(thinkingBody, "searching") : null;
  const topic = extractQueryTopic(message);
  steps?.addStep(topic ? `Searching for "${topic}"...` : "Searching Dakota's experience...");

  // Streaming render state: the paced reveal re-parses the visible markdown.
  const FOLLOWUPS_MARKER = "FOLLOWUPS:";
  const startedAt = Date.now();
  let accumulated = "";
  let answerDiv = null;
  let maxAnswerHeight = 0;
  let finalData = null;
  let streamError = null;
  // Set when the free-limit unlock form takes over this bubble: the form
  // owns focus then, and yanking it back would send the password into chat.
  let unlockShown = false;

  // Screen readers: never re-announce the growing answer, only completions.
  chatLog?.setAttribute("aria-live", "off");
  const announcer = document.getElementById("step-announcer");

  function streamRenderText(text) {
    // Hold back a marker-length tail so a FOLLOWUPS line split across SSE
    // frames never flashes on screen; done.reply is the stripped final text.
    let out = text.slice(0, Math.max(0, text.length - FOLLOWUPS_MARKER.length));
    // The hold-back can cut a word in half; show only whole words.
    if (out.length < text.length && !/\s/.test(text[out.length])) {
      out = out.slice(0, Math.max(out.lastIndexOf(" "), out.lastIndexOf("\n"), 0));
    }
    const markerIdx = out.lastIndexOf(`\n${FOLLOWUPS_MARKER}`);
    if (markerIdx !== -1) {
      out = out.slice(0, markerIdx);
    } else {
      const nl = out.lastIndexOf("\n");
      const lastLine = out.slice(nl + 1).trimStart();
      if (lastLine && FOLLOWUPS_MARKER.startsWith(lastLine)) {
        out = nl === -1 ? "" : out.slice(0, nl);
      }
    }
    return stabilizeStreamingMarkdown(out);
  }

  const reveal = createPacedReveal((visible) => {
    if (!answerDiv) return;
    answerDiv.innerHTML = parseMarkdown(streamRenderText(visible));
    // Height ratchet: rendered content only grows during streaming, so the
    // bubble never bounces and autoscroll stays stable.
    const height = answerDiv.offsetHeight;
    if (height > maxAnswerHeight) {
      maxAnswerHeight = height;
      answerDiv.style.minHeight = `${height}px`;
    }
    requestScrollToBottom();
  }, () => answerDiv);
  const request = startStoppableRequest(reveal);
  const reportStopped = () => reportStop({
    kind: "chat",
    answerDiv,
    // Raw markdown received, so the shown share is approximate.
    received: accumulated.length || String(finalData?.reply ?? "").length,
    finished: Boolean(finalData),
    startedAt,
  });

  function sourceItemsFrom(sources) {
    return safeArray(sources).map((s) => {
      const title = String((s && s.title) ?? s ?? "");
      // Hybrid results may be lexical-only, so raw vector scores are not confidence values.
      return title;
    });
  }

  function ensureAnswerDiv() {
    if (answerDiv || !thinkingBody) return;
    steps?.flush();
    thinkingEl.classList.remove("is-thinking");
    answerDiv = document.createElement("div");
    answerDiv.className = "step-answer";
    thinkingBody.appendChild(answerDiv);
  }

  try {
    const result = await streamChat(
      "/api/chat/stream",
      { message, session_id: sessionId },
      {
        onStatus(data) {
          if (data.stage === "cached") {
            steps?.addStep("Answered from cache");
          } else if (data.stage === "rag_search" && data.state === "done") {
            if (data.used_rag && data.sources?.length) {
              const items = sourceItemsFrom(data.sources);
              steps?.addStep(
                `Found ${items.length} relevant section${items.length > 1 ? "s" : ""}`,
                { items }
              );
            } else {
              steps?.addStep("Using full resume context");
            }
          } else if (data.stage === "routing") {
            steps?.addStep(
              data.router ? `Routed to ${data.model} via ${data.router}` : `Routed to ${data.model}`
            );
          } else if (data.stage === "generation" && data.state === "start") {
            steps?.addStep("Generating answer...");
          }
        },
        onDelta(data) {
          ensureAnswerDiv();
          accumulated += data.text || "";
          reveal.update(accumulated);
        },
        onDone(data) {
          finalData = data;
        },
        onError(data) {
          streamError = data;
        },
      },
      { signal: request.signal }
    );

    if (!result.ok) {
      reveal.cancel();
      const errorData = await result.res.json().catch(() => ({}));
      if (result.res.status === 403) {
        unlockShown = true;
        renderUnlockForm(thinkingEl, errorData.detail, message);
      } else {
        const body = thinkingEl.querySelector(".msg-body");
        if (body) {
          thinkingEl.classList.remove("is-thinking");
          body.textContent =
            errorData.detail || "Sorry, something went wrong. Please try again.";
        }
      }
      requestScrollToBottom();
      return;
    }

    if (streamError || !finalData) {
      reveal.cancel();
      const body = thinkingEl.querySelector(".msg-body");
      if (body) {
        thinkingEl.classList.remove("is-thinking");
        body.textContent =
          streamError?.detail || "Sorry, something went wrong. Please try again.";
      }
      if (announcer) announcer.textContent = "Something went wrong.";
      requestScrollToBottom();
      return;
    }

    // The answer is in. Let the reveal finish showing it at its calm pace (a
    // cached reply may arrive whole, in done only) before the final render.
    const answeredAt = Date.now();
    thinkingEl.classList.remove("is-thinking");
    ensureAnswerDiv();
    await reveal.finish(accumulated || String(finalData.reply ?? ""));
    if (request.signal.aborted) {
      // Stopped while the last of the answer was still being revealed.
      reportStopped();
      showStopped(steps, answerDiv, thinkingBody);
      if (announcer) announcer.textContent = "Answer stopped.";
      return;
    }

    // Finalize: authoritative render of the stripped reply, then the step
    // summary, citations, follow-up chips, and feedback UI.
    if (answerDiv) {
      answerDiv.innerHTML = parseMarkdown(finalData.reply ?? "No response received.");
      answerDiv.style.minHeight = "";
    }

    const sourceItems = sourceItemsFrom(finalData.sources);
    const summaryParts = [
      finalData.used_rag
        ? `${sourceItems.length} source${sourceItems.length === 1 ? "" : "s"}`
        : "Full resume context",
    ];
    // "Jev → Sonnet": which router chose, then which model answered.
    if (finalData.model) {
      summaryParts.push(
        finalData.router ? `${finalData.router} → ${finalData.model}` : finalData.model
      );
    }
    // The time to the full answer, not including the reveal's pacing.
    summaryParts.push(`${((answeredAt - startedAt) / 1000).toFixed(1)}s`);
    steps?.collapse(summaryParts.join(" · "), finalData.used_rag ? sourceItems : null);

    if (thinkingBody) {
      const citations = renderAnswerCitations(finalData);
      if (citations) thinkingBody.appendChild(citations);
      const followups = renderFollowups(finalData);
      if (followups) thinkingBody.appendChild(followups);
    }

    if (announcer) {
      // No lookbehind: take up to the first sentence terminator that
      // precedes whitespace (older Safari cannot parse lookbehind).
      const replyText = String(finalData.reply || "");
      const sentenceMatch = replyText.match(/^[\s\S]*?[.!?](?=\s)/);
      const firstSentence = sentenceMatch ? sentenceMatch[0] : replyText;
      announcer.textContent = `Answer ready. ${firstSentence.slice(0, 150)}`;
    }

    if (!firstResponseFeedbackShown) {
      firstResponseFeedbackShown = true;
      addFeedbackUI(thinkingEl, "first_response");
    }

    requestScrollToBottom();
  } catch (err) {
    reveal.cancel();
    if (request.signal.aborted) {
      reportStopped();
      showStopped(steps, answerDiv, thinkingBody);
      if (announcer) announcer.textContent = "Answer stopped.";
      return;
    }
    const body = thinkingEl.querySelector(".msg-body");
    if (body) {
      thinkingEl.classList.remove("is-thinking");
      body.textContent = "Sorry, something went wrong. Please try again.";
    }
    requestScrollToBottom();
    console.error(err);
  } finally {
    endStoppableRequest(request);
    chatLog?.setAttribute("aria-live", "polite");
    thinkingEl?.classList?.remove("is-thinking");
    setSending(false);
    if (!unlockShown) chatInput.focus({ preventScroll: true });
  }
}

stopButton?.addEventListener("click", () => {
  activeRequest?.abort();
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  if (isSending()) return;
  const submission = composerSubmission(chatInput.value, getComposerMode());
  if (submission.kind === "empty") return;
  if (submission.kind === "error") {
    chatInput.setCustomValidity(submission.error);
    chatInput.reportValidity();
    return;
  }
  chatInput.setCustomValidity("");
  // Keep an explicit job description visible while it runs. The JD flow
  // clears it only after success, so a failed request can be retried.
  if (submission.kind !== "analysis") {
    chatInput.value = "";
    autosizeComposer();
  }
  if (submission.kind === "analysis") {
    sendJDMatch(submission.text);
  } else if (submission.kind === "interstitial") {
    renderJDInterstitial(submission.text);
  } else {
    sendMessage(submission.text);
  }
});
chatInput.addEventListener("input", () => {
  chatInput.setCustomValidity("");
  autosizeComposer();
  syncSuggestions();
});
chatInput.addEventListener("keydown", (e) => {
  if (shouldSubmitOnEnter(e, getComposerMode())) {
    e.preventDefault();
    chatForm.requestSubmit();
  }
});

// Seed a friendly greeting.
const introMsg = addMessage(
  "Hey, thanks for stopping by. I'm Dakota's AI, and I answer from his real resume. " +
  "Ask about his experience, a project, or how he'd fit your role.",
  "bot"
);
introMsg.classList.add("intro");

// Robust chat stick-to-bottom behavior.
initChatAutoScroll();

// ===== Chat panel: close =====
chatPanel?.addEventListener("close", () => document.body.classList.remove("chat-open"));
document.getElementById("chat-close")?.addEventListener("click", closeChatPanel);
// A click on the dimmed page around the panel closes it. Clicks inside the
// panel land on its children, so only a press outside its box counts.
chatPanel?.addEventListener("click", (event) => {
  if (event.target !== chatPanel) return;
  const box = chatPanel.getBoundingClientRect();
  const inside =
    event.clientX >= box.left && event.clientX <= box.right &&
    event.clientY >= box.top && event.clientY <= box.bottom;
  if (!inside) closeChatPanel();
});

// ===== Ask bar =====
// The hero's front door to the chat. Typing or tapping a chip opens the full
// panel and hands the question to the real composer, so length limits, JD
// detection and the upload flow behave exactly as they do in the panel.
const askBar = document.getElementById("ask-bar");
const askInput = document.getElementById("ask-input");
askBar?.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = askInput.value.trim();
  setComposerMode("chat");
  focusChat();
  if (!text || isSending()) return;
  chatInput.value = text;
  askInput.value = "";
  autosizeComposer();
  chatForm.requestSubmit();
});
document.querySelectorAll("#ask-chips .chip[data-question]").forEach((chip) => {
  chip.addEventListener("click", () => {
    openChatPanel();
    if (isSending()) return;
    setComposerMode("chat");
    sendMessage(chip.dataset.question);
  });
});
document.querySelector('#ask-chips .chip[data-action="upload"]')?.addEventListener("click", startUpload);

// Links from other pages (How it works: "Chat") arrive as index.html#chat.
if (window.location.hash === "#chat") focusChat();

// Suggestion chips - click to send, remove on use.
suggestionsEl?.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    if (isSending()) return;
    if (chip.dataset.action === "upload") {
      startUpload();
      return;
    }
    setComposerMode("chat");
    sendMessage(chip.textContent.trim());
  });
});

// Feedback dialog
const feedbackDialog = document.getElementById("feedback-dialog");
const feedbackOpenBtn = document.getElementById("feedback-btn");
const feedbackCancelBtn = document.getElementById("feedback-cancel");
const feedbackForm = document.getElementById("feedback-form");
const feedbackText = document.getElementById("feedback-text");

if (feedbackDialog && feedbackOpenBtn) {
  feedbackOpenBtn.addEventListener("click", () => {
    feedbackDialog.showModal();
    feedbackText.value = "";
    feedbackText.focus();
  });

  feedbackCancelBtn?.addEventListener("click", () => feedbackDialog.close());

  feedbackDialog.addEventListener("click", (e) => {
    if (e.target === feedbackDialog) feedbackDialog.close();
  });

  feedbackForm?.addEventListener("submit", (e) => {
    e.preventDefault();
    const body = (feedbackText?.value || "").trim();
    if (!body) return;
    const mailto = `mailto:dakotaradigan@gmail.com?subject=${encodeURIComponent("Resume Site Feedback")}&body=${encodeURIComponent(body)}`;
    window.open(mailto, "_blank");
    feedbackDialog.close();
  });
}

// ===== Job description upload =====
// A PDF or text file is read here, in the browser. Its text lands in the
// composer for review and then travels to the server exactly like pasted
// text; the file itself is never uploaded. pdf.js (vendored, about 1.9 MB)
// loads on the first PDF only, so a visitor who pastes never downloads it.
const JD_FILE_MAX_BYTES = 5 * 1024 * 1024;
const JD_PDF_MAX_PAGES = 30;
// Fewer readable characters than this means a scan (a picture of the page).
const JD_FILE_MIN_CHARS = 50;
const PDF_BULLET_RE = /^\s*(?:[-•*·–—▪●◦○■□➢➤✓✔]|\d{1,2}[.)])\s/;

let pdfJsPromise = null;
let jdFileBusy = false;

function setFileStatus(text, isError = false) {
  if (!jdFileStatus) return;
  jdFileStatus.textContent = text;
  jdFileStatus.hidden = !text;
  jdFileStatus.classList.toggle("is-error", Boolean(text) && isError);
}

function loadPdfJs() {
  if (!pdfJsPromise) {
    pdfJsPromise = import("./vendor/pdfjs/pdf.min.mjs").then((pdfjs) => {
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        "./vendor/pdfjs/pdf.worker.min.mjs",
        document.baseURI
      ).href;
      return pdfjs;
    });
    // A failed download must not poison every later attempt.
    pdfJsPromise.catch(() => { pdfJsPromise = null; });
  }
  return pdfJsPromise;
}

/** One page's text items grouped into the lines drawn on the page, each with
 * its left and right edge, baseline and text height (PDF units). Baseline
 * and height come from the line's longest run of text, so a bullet glyph in
 * another size does not speak for the whole line. */
function pdfPageLines(items) {
  const lines = [];
  let current = null;
  items.forEach((item) => {
    if (typeof item.str !== "string") return;
    if (item.str) {
      const x = item.transform[4];
      if (!current) current = { text: "", left: x, right: x, y: 0, height: 0, longest: 0 };
      current.text += item.str;
      current.left = Math.min(current.left, x);
      current.right = Math.max(current.right, x + item.width);
      if (item.str.length > current.longest) {
        current.longest = item.str.length;
        current.y = item.transform[5];
        current.height = item.height || 0;
      }
    }
    if (item.hasEOL && current) {
      lines.push(current);
      current = null;
    }
  });
  if (current) lines.push(current);
  return lines.filter((line) => line.text.trim());
}

/** A PDF stores the lines as drawn, so one long bullet arrives as two or
 * three. Rejoin them: a line continues the one above when it sits directly
 * below it in the same type size, is not a new bullet, and its first word
 * would not have fitted on the line above. Without this the requirement map
 * would score sentence fragments. */
function joinPdfLines(lines) {
  if (!lines.length) return "";
  const rightMargin = Math.max(...lines.map((line) => line.right));
  let out = lines[0].text.trim();
  for (let i = 1; i < lines.length; i += 1) {
    const prev = lines[i - 1];
    const line = lines[i];
    const text = line.text.trim();
    const height = Math.max(prev.height, line.height) || 12;
    const gap = prev.y - line.y;
    const charWidth = (line.right - line.left) / Math.max(line.text.length, 1);
    const firstWord = text.split(/\s+/)[0].length + 1;
    const continues =
      gap > 0 && gap <= height * 1.6 &&
      Math.abs(prev.height - line.height) <= height * 0.1 &&
      !PDF_BULLET_RE.test(`${text} `) &&
      prev.right + firstWord * charWidth > rightMargin;
    if (!continues) {
      out += (gap > height * 2 || gap < 0 ? "\n\n" : "\n") + text;
    } else if (/[A-Za-z]-$/.test(out) && /^[a-z]/.test(text)) {
      out += text; // a word hyphenated across the break
    } else {
      out += ` ${text}`;
    }
  }
  return out;
}

async function extractPdfText(file) {
  const pdfjs = await loadPdfJs();
  const task = pdfjs.getDocument({
    data: await file.arrayBuffer(),
    isEvalSupported: false,
  });
  try {
    const pdf = await task.promise;
    const pages = Math.min(pdf.numPages, JD_PDF_MAX_PAGES);
    const chunks = [];
    let length = 0;
    // Stop early on a long document: nothing past the limit can be analyzed.
    for (let n = 1; n <= pages && length <= JD_MAX_CHARS * 2; n += 1) {
      const page = await pdf.getPage(n);
      const content = await page.getTextContent();
      const text = joinPdfLines(pdfPageLines(content.items));
      if (text) {
        chunks.push(text);
        length += text.length;
      }
      page.cleanup();
    }
    return chunks.join("\n\n");
  } finally {
    task.destroy();
  }
}

function jdFileKind(file) {
  const name = String(file.name || "").toLowerCase();
  if (file.type === "application/pdf" || name.endsWith(".pdf")) return "pdf";
  if (file.type === "text/plain" || name.endsWith(".txt")) return "text";
  return null;
}

function tidyFileText(text) {
  return String(text || "")
    .replace(/\u0000/g, "")
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** Read a chosen or dropped file into the fit composer. Nothing is sent: the
 * visitor reviews the text and presses Analyze fit, as with a paste. */
async function loadJDFile(file) {
  if (!file || jdFileBusy || isSending()) return;
  setComposerMode("fit");
  const kind = jdFileKind(file);
  if (!kind) {
    setFileStatus("Use a PDF or a plain-text (.txt) file, or paste the description.", true);
    return;
  }
  if (file.size > JD_FILE_MAX_BYTES) {
    setFileStatus("That file is larger than 5 MB. Paste the description text instead.", true);
    return;
  }
  const name = String(file.name || "the file").slice(0, 60);
  jdFileBusy = true;
  if (jdUploadButton) jdUploadButton.disabled = true;
  setFileStatus(`Reading ${name}…`);
  try {
    const text = tidyFileText(kind === "pdf" ? await extractPdfText(file) : await file.text());
    if (text.replace(/\s/g, "").length < JD_FILE_MIN_CHARS) {
      setFileStatus(
        kind === "pdf"
          ? "No text found in that PDF. It may be a scan (a picture of the page). Paste the description text instead."
          : "That file has too little text to analyze.",
        true
      );
      return;
    }
    chatInput.value = text;
    chatInput.setCustomValidity("");
    autosizeComposer();
    syncSuggestions();
    const count = text.length.toLocaleString("en-US");
    if (text.length > JD_MAX_CHARS) {
      setFileStatus(
        `${name} has ${count} characters. The limit is 15,000. Remove text the analysis does not need, such as the company or benefits sections.`,
        true
      );
    } else {
      setFileStatus(`Loaded ${name} (${count} characters). Review the text, then choose Analyze fit.`);
    }
    chatInput.focus({ preventScroll: true });
  } catch (err) {
    console.error(err);
    setFileStatus(
      err?.name === "PasswordException"
        ? "That PDF is password-protected. Paste the description text instead."
        : "That file could not be read. Paste the description text instead.",
      true
    );
  } finally {
    jdFileBusy = false;
    if (jdUploadButton) jdUploadButton.disabled = isSending();
    if (jdFileInput) jdFileInput.value = "";
  }
}

if (jdUploadButton && jdFileInput) {
  jdUploadButton.addEventListener("click", () => jdFileInput.click());
  jdFileInput.addEventListener("change", () => loadJDFile(jdFileInput.files?.[0]));

  // Dropping a file anywhere on the chat card does the same thing.
  const dropZone = chatForm.closest(".chat-card") || chatForm;
  const carriesFile = (event) => Array.from(event.dataTransfer?.types || []).includes("Files");
  dropZone.addEventListener("dragover", (event) => {
    if (!carriesFile(event)) return;
    event.preventDefault();
    chatForm.classList.add("is-dragover");
  });
  dropZone.addEventListener("dragleave", (event) => {
    if (!dropZone.contains(event.relatedTarget)) chatForm.classList.remove("is-dragover");
  });
  dropZone.addEventListener("drop", (event) => {
    if (!carriesFile(event)) return;
    event.preventDefault();
    chatForm.classList.remove("is-dragover");
    loadJDFile(event.dataTransfer.files?.[0]);
  });
}

// --- JD fit analysis (runs inside the chat thread) ---
let jdBusy = false;
let jdAnalysisMarkdown = ""; // raw markdown of the last completed analysis
let jdLastText = ""; // first line of the last analyzed JD feeds the email subject

function announceJD(text) {
  const announcer = document.getElementById("step-announcer");
  if (announcer) announcer.textContent = text;
}

function copyToClipboard(text) {
  if (navigator.clipboard?.writeText) return navigator.clipboard.writeText(text);
  return new Promise((resolve, reject) => {
    const helper = document.createElement("textarea");
    helper.value = text;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.opacity = "0";
    document.body.appendChild(helper);
    helper.select();
    const ok = document.execCommand("copy");
    helper.remove();
    if (ok) resolve();
    else reject(new Error("copy failed"));
  });
}

function makeCopyButton(label, getText, announceText) {
  const btn = el("button", { class: "chip jd-copy-btn", type: "button", text: label });
  btn.addEventListener("click", async () => {
    try {
      // Copy from the raw markdown kept in JS scope — never from innerHTML.
      await copyToClipboard(getText());
      const original = label;
      btn.textContent = "✓ Copied";
      btn.classList.add("is-copied");
      announceJD(announceText);
      setTimeout(() => {
        btn.textContent = original;
        btn.classList.remove("is-copied");
      }, 2000);
    } catch {
      btn.textContent = "Press Ctrl+C";
    }
  });
  return btn;
}

function extractRecruiterSummary(markdown) {
  const match = markdown.match(/##\s*Recruiter Summary\s*\n([\s\S]*?)(?=\n##\s|$)/i);
  return (match ? match[1] : markdown).trim();
}

/** Tag headings for glyph styling; wrap the Recruiter Summary in a card. */
function decorateJDResults(container) {
  const kinds = [
    [/strong matches/i, "strong"],
    [/partial matches/i, "partial"],
    [/honest gaps/i, "gaps"],
    [/recruiter summary/i, "summary"],
  ];
  container.querySelectorAll("h2").forEach((h2) => {
    const kind = kinds.find(([re]) => re.test(h2.textContent));
    if (kind) h2.dataset.jd = kind[1];
  });

  const summaryHeading = container.querySelector('h2[data-jd="summary"]');
  if (summaryHeading) {
    const toWrap = [];
    let node = summaryHeading.nextSibling;
    while (node && !(node.nodeType === 1 && node.tagName === "H2")) {
      toWrap.push(node);
      node = node.nextSibling;
    }
    if (toWrap.length) {
      const card = document.createElement("div");
      card.className = "jd-summary-card";
      summaryHeading.after(card);
      toWrap.forEach((n) => card.appendChild(n));
    }
  }
}

function buildJDMailto() {
  const roleLine =
    jdLastText
      .split("\n")
      .map((l) => l.trim())
      .find(Boolean) || "your role";
  const subject = `Re: ${roleLine.slice(0, 60)} — fit analysis from your site`;
  return `mailto:${getContactEmail()}?subject=${encodeURIComponent(subject)}`;
}

/** The link to this analysis's fit graph. The card takes its place while the
 * graph is still being scored, so the text below never jumps when it comes. */
function fitGraphCard() {
  const url = el("span", { class: "fit-graph-url", text: "Making your link…" });
  const picture = el("a", { class: "fit-graph-picture", tabindex: "-1", "aria-hidden": "true" });
  const open = el("a", { class: "chip chip--primary", role: "link", "aria-disabled": "true", text: "Open fit graph" });
  let link = "";
  const copy = makeCopyButton("Copy", () => link, "Fit graph link copied");
  copy.disabled = true;
  const title = el("h4", { class: "fit-graph-title", text: "Drawing your fit graph…" });
  const card = el("section", { class: "fit-graph-card", "aria-label": "Fit graph link", "aria-busy": "true" }, [
    picture,
    el("div", { class: "fit-graph-body" }, [
      title,
      el("p", { class: "fit-graph-text", text: "Follow each requirement to the work behind it." }),
      el("div", { class: "fit-graph-link" }, [url, copy]),
      open,
      el("p", {
        class: "fit-graph-note",
        text: "Anyone with this link can open the graph for 30 days. It keeps the role, the requirements and the scores, not the full job description.",
      }),
    ]),
  ]);

  return {
    element: card,
    ready(path) {
      link = new URL(path, window.location.origin).href;
      url.textContent = link.replace(/^https?:\/\/(www\.)?/, "");
      title.textContent = "Your fit graph is ready";
      for (const anchor of [picture, open]) {
        // A new tab: leaving this page would cut the analysis off.
        Object.assign(anchor, { href: link, target: "_blank", rel: "noopener" });
      }
      open.removeAttribute("aria-disabled");
      copy.disabled = false;
      card.removeAttribute("aria-busy");
    },
    /** The analysis is over and no link came. */
    settle() {
      if (!link) card.replaceWith(el("p", { class: "fit-map-note", text: "The fit graph could not be drawn this time." }));
    },
  };
}

function renderJDActions(host, openHeat = null) {
  // Only the latest analysis carries live actions — older ones would act
  // on the wrong (current) session state.
  chatLog?.querySelectorAll(".jd-actions:not(.jd-actions--brief)").forEach((n) => n.remove());
  const analysisMarkdown = jdAnalysisMarkdown;

  const briefBtn = el("button", {
    class: "chip chip--primary jd-brief-btn",
    type: "button",
    text: "Generate screening brief",
  });
  briefBtn.addEventListener("click", async () => {
    if (jdBusy) return;
    briefBtn.disabled = true;
    briefBtn.textContent = "Writing brief…";
    await sendJDMatch("Generate a screening brief", { mode: "brief" });
    briefBtn.disabled = false;
    briefBtn.textContent = "Regenerate brief";
  });

  const emailLink = el("a", {
    class: "chip jd-email-btn",
    href: buildJDMailto(),
    text: "Email Dakota about this role",
  });

  // The requirement map's own button sits above a long list; this one is
  // where the analysis ends and the visitor is looking.
  let heatBtn = null;
  if (openHeat) {
    heatBtn = el("button", {
      class: "chip jd-heat-btn",
      type: "button",
      "aria-haspopup": "dialog",
      text: "Open heat map",
    });
    heatBtn.addEventListener("click", () => openHeat());
  }

  const actions = el("div", { class: "jd-actions" }, [
    makeCopyButton("Copy summary", () => extractRecruiterSummary(analysisMarkdown), "Recruiter summary copied"),
    briefBtn,
    heatBtn,
    emailLink,
  ]);
  host.append(actions);
}

async function sendJDMatch(jdText, { mode = "analysis" } = {}) {
  if (jdBusy || isSending()) return;
  jdBusy = true;
  setSending(true);
  removeSuggestions();
  removePreviousFollowups();
  setFileStatus("");
  if (mode === "analysis") jdLastText = jdText;
  let unlockShown = false;
  let analysisDone = false;

  // The analysis streams into a regular bot message so the whole flow
  // lives in the conversation.
  const msg = addMessage("", "bot");
  msg.classList.add("jd-analysis");
  reserveAnswerRoom(null, msg);
  const msgBody = msg.querySelector(".msg-body");
  if (mode === "analysis") {
    const roleLabel = jdText
      .split("\n")
      .map((line) => line.trim())
      .find(Boolean)
      ?.slice(0, 80) || "Pasted role";
    msgBody.append(el("div", { class: "jd-results-header" }, [
      el("h3", { class: "jd-results-heading", text: "Fit analysis" }),
      el("span", { class: "jd-role-label", text: roleLabel }),
    ]));
  }
  const streamHost = el("div", {
    class: mode === "analysis" ? "jd-stream" : "jd-stream jd-stream--brief",
  });
  msgBody.append(streamHost);

  const steps = createStatusSteps(streamHost, "solving");
  steps.addStep("Loading Dakota's full resume...");
  // Jev's requirement map arrives on its own event, usually while the prose
  // is still streaming; it is rendered once the analysis is final.
  let fitMapData = null;
  let graphCard = null;

  let accumulated = "";
  let answerDiv = null;
  let maxAnswerHeight = 0;
  let finalData = null;
  let streamError = null;

  function ensureAnswerDiv() {
    if (answerDiv) return;
    steps.flush();
    answerDiv = el("div", { class: "step-answer" });
    streamHost.appendChild(answerDiv);
  }

  const reveal = createPacedReveal((visible) => {
    if (!answerDiv) return;
    answerDiv.innerHTML = parseMarkdown(stabilizeStreamingMarkdown(visible));
    const height = answerDiv.offsetHeight;
    if (height > maxAnswerHeight) {
      maxAnswerHeight = height;
      answerDiv.style.minHeight = `${height}px`;
    }
    requestScrollToBottom();
  }, () => answerDiv);
  const request = startStoppableRequest(reveal);
  const startedAt = Date.now();
  const reportStopped = () => reportStop({
    kind: mode === "brief" ? "brief" : "fit_analysis",
    answerDiv,
    // Raw markdown received, so the shown share is approximate.
    received: accumulated.length || String(finalData?.reply ?? "").length,
    finished: Boolean(finalData),
    startedAt,
  });

  try {
    const result = await streamChat(
      "/api/jd-match",
      { jd_text: jdText, mode, session_id: sessionId },
      {
        onStatus(data) {
          if (data.stage === "fit_graph") {
            graphCard = fitGraphCard();
            streamHost.before(graphCard.element);
          } else if (data.stage === "context_load" && data.state === "done") {
            steps.addStep("Reviewing the job description...");
          } else if (data.stage === "generation" && data.state === "start") {
            steps.addStep(mode === "brief" ? "Writing screening brief..." : "Writing fit analysis...");
          }
        },
        onFitMap(data) {
          fitMapData = data;
          const count = safeArray(data?.requirements).length;
          steps.addStep(`Jev scored ${count} requirement${count === 1 ? "" : "s"} against the resume`);
        },
        onFitGraph(data) {
          graphCard?.ready(data.path);
          announceJD("Your fit graph link is ready.");
        },
        onDelta(data) {
          ensureAnswerDiv();
          accumulated += data.text || "";
          reveal.update(accumulated);
        },
        onDone(data) {
          finalData = data;
        },
        onError(data) {
          streamError = data;
        },
      },
      { signal: request.signal }
    );

    if (!result.ok || streamError || !finalData) {
      reveal.cancel();
      let detail = streamError?.detail;
      if (!result.ok) {
        const errorData = await result.res.json().catch(() => ({}));
        detail = errorData.detail;
      }
      steps.flush();
      // Free-limit wall: show the actual password form right here instead
      // of a dead-end message, and retry this analysis once unlocked.
      if (result.res && result.res.status === 403) {
        const host = el("div", { class: "jd-unlock" }, [el("div", { class: "msg-body" })]);
        streamHost.append(host);
        unlockShown = true;
        renderUnlockForm(host, detail, null, () => sendJDMatch(jdText, { mode }));
        announceJD("Password required for another analysis.");
        return;
      }
      streamHost.append(
        el("p", { class: "jd-error", text: detail || "Something went wrong. Please try again." })
      );
      announceJD("The analysis could not be completed.");
      return;
    }

    ensureAnswerDiv();
    // Show the rest of the analysis at the reveal's calm pace first.
    await reveal.finish(accumulated || String(finalData.reply ?? ""));
    if (request.signal.aborted) {
      reportStopped();
      showStopped(steps, answerDiv, streamHost);
      announceJD(mode === "brief" ? "Screening brief stopped." : "Fit analysis stopped.");
      return;
    }
    answerDiv.innerHTML = parseMarkdown(finalData.reply ?? "");
    answerDiv.style.minHeight = "";
    steps.collapse(mode === "brief" ? "Screening brief ready" : "Analysis complete");
    decorateJDResults(answerDiv);

    if (mode === "analysis") {
      jdAnalysisMarkdown = String(finalData.reply || "");
      analysisDone = true;
      const fitMap = fitMapData ? renderFitMap(fitMapData) : null;
      if (fitMap) msgBody.append(fitMap.section);
      renderJDActions(msgBody, fitMap?.openHeat);
      announceJD(fitMap ? "Fit analysis and requirement map ready." : "Fit analysis ready.");
    } else {
      const briefMarkdown = String(finalData.reply || "");
      streamHost.append(
        el("div", { class: "jd-actions jd-actions--brief" }, [
          makeCopyButton("Copy brief", () => briefMarkdown, "Screening brief copied"),
        ])
      );
      announceJD("Screening brief ready.");
    }
    requestScrollToBottom();
  } catch (err) {
    reveal.cancel();
    if (request.signal.aborted) {
      reportStopped();
      showStopped(steps, answerDiv, streamHost);
      announceJD(mode === "brief" ? "Screening brief stopped." : "Fit analysis stopped.");
      return;
    }
    console.error(err);
    steps.flush();
    streamHost.append(
      el("p", { class: "jd-error", text: "Something went wrong. Please try again." })
    );
  } finally {
    graphCard?.settle();
    endStoppableRequest(request);
    jdBusy = false;
    setSending(false);
    // A successful analysis of the explicit-fit draft retires that draft and
    // hands the composer back to chat, where the follow-up actions live. A
    // failed one keeps the description in place so it can be retried.
    if (analysisDone && getComposerMode() === "fit") {
      if (chatInput.value.trim() === jdText) chatInput.value = "";
      setComposerMode("chat");
    }
    if (!unlockShown) chatInput.focus({ preventScroll: true });
  }
}

/** Chat interstitial when a pasted message looks like a job description. */
function renderJDInterstitial(text) {
  removeSuggestions();
  removePreviousFollowups();
  const msg = addMessage(
    "This looks like a job description. I can run a structured fit analysis against Dakota's full resume instead of a chat reply.",
    "bot"
  );
  const body = msg.querySelector(".msg-body");
  const clipped = text.slice(0, JD_MAX_CHARS);

  const analyzeChip = el("button", { class: "chip chip--primary", type: "button", text: "Analyze fit" });
  analyzeChip.addEventListener("click", () => {
    if (isSending()) return;
    msg.remove();
    sendJDMatch(clipped);
  });

  const justChat = el("button", { class: "chip", type: "button", text: "Just chat" });
  if (text.length > CHAT_MAX_CHARS) {
    justChat.disabled = true;
    justChat.title = "Chat is limited to 2,000 characters";
  } else {
    justChat.addEventListener("click", () => {
      if (isSending()) return;
      msg.remove();
      sendMessage(text);
    });
  }

  body?.append(el("div", { class: "chips jd-interstitial-chips" }, [analyzeChip, justChat]));
  if (text.length > CHAT_MAX_CHARS) {
    body?.append(
      el("p", {
        class: "jd-interstitial-note",
        text: "Chat is limited to 2,000 characters — use Analyze fit for full text.",
      })
    );
  }
  // The interstitial consumes no quota and sends nothing until a choice is made.
  requestScrollToBottom();
}

// ===== Requirement map (Jev) =====
// Jev scores every requirement in the pasted description against the resume
// in one typed pass and returns a probability for each evidence level. The
// answers are data, so the map regroups (must-haves first) and re-sorts (by
// evidence) right here, without asking the model again.
let fitMapCount = 0;

function percentLabel(probability) {
  return `${Math.round(probability * 100)}%`;
}

/** The legend names every step of the one-hue ramp, weakest to strongest. */
function fitLegend(levels, { matrix = false } = {}) {
  return el(
    "div",
    {
      // In the matrix a silent cell is the normal case, so its swatch recedes.
      class: matrix ? "fit-map-legend fit-map-legend--matrix" : "fit-map-legend",
      "aria-label": "Evidence levels, weakest to strongest",
    },
    levels.map((label, level) => el("span", { class: "fit-legend-item" }, [
      el("span", { class: "fit-swatch", "data-level": String(level), "aria-hidden": "true" }),
      el("span", { text: label }),
    ]))
  );
}

/** "2 strong · 1 partial · 1 not documented", strongest first. */
function fitTally(rows, levels) {
  const counts = levels.map(() => 0);
  rows.forEach((row) => { counts[row.level] += 1; });
  return counts
    .map((count, level) => (count ? `${count} ${levels[level].toLowerCase()}` : null))
    .filter(Boolean)
    .reverse()
    .join(" · ");
}

/** A fitmap payload (the live event, or the saved sample) as the checked
 * model every view draws from. Returns null when there is nothing to draw. */
function fitMapModel(data) {
  const levels = safeArray(data?.levels).map((label) => String(label || ""));
  if (levels.length < 2) return null;
  const clampLevel = (value) => Math.min(levels.length - 1, Math.max(0, Number(value) || 0));
  const distribution = (list) => levels.map((_, level) => {
    const p = Number(safeArray(list)[level]);
    return Number.isFinite(p) ? Math.min(1, Math.max(0, p)) : 0;
  });
  const descriptions = safeArray(data?.level_descriptions).map((text) => String(text || ""));
  // The description as the server split it; each requirement's `line`
  // indexes into this list, so the heat map never re-splits the text.
  const docLines = safeArray(data?.lines).filter((line) => typeof line === "string");
  // The matrix: the resume parts (columns) and, per requirement, one cell each.
  const columns = safeArray(data?.columns)
    .filter((column) => column && typeof column.label === "string" && column.label.trim())
    .map((column) => ({
      label: column.label.trim(),
      items: safeArray(column.items).filter((item) => typeof item === "string"),
    }));
  const rows = safeArray(data?.requirements)
    .filter((item) => item && typeof item.text === "string" && item.text.trim())
    .map((item, index) => {
      const level = clampLevel(item.level);
      const line = Number.isInteger(item.line) && item.line >= 0 && item.line < docLines.length
        ? item.line
        : null;
      const cells = safeArray(item.sources);
      const sources = columns.length >= 2 && cells.length === columns.length
        ? cells.map((cell) => ({
          level: clampLevel(cell?.level),
          probabilities: distribution(cell?.probabilities),
        }))
        : null;
      return {
        index,
        text: item.text.trim(),
        line,
        level,
        probabilities: distribution(item.probabilities),
        expected: Number.isFinite(Number(item.expected)) ? Number(item.expected) : level,
        sources,
        mustHave: false,
        el: null,
      };
    });
  if (rows.length < 2) return null;
  return {
    levels,
    descriptions,
    docLines,
    columns,
    rows,
    // The heat map needs the description and each requirement's place in it.
    hasHeat: rows.filter((row) => row.line !== null).length >= 2,
    hasMatrix: rows.every((row) => row.sources),
  };
}

/** The picture of the whole analysis: one tile per requirement, strongest
 * evidence first. Hover or focus names the requirement in the line below;
 * a click hands the requirement to `onPick`. */
function fitTiles(rows, levels, onPick) {
  const ordered = [...rows].sort((a, b) => b.level - a.level || a.index - b.index);
  const hint = "One tile per requirement, strongest evidence first. Select a tile to see it.";
  const tip = el("p", { class: "fit-tiles-tip", text: hint });
  const strip = el(
    "div",
    { class: "fit-tiles", role: "group", "aria-label": "Requirements by evidence, strongest first" },
    ordered.map((row) => {
      const label = levels[row.level];
      const tile = el("button", {
        class: "fit-tile",
        type: "button",
        "data-level": String(row.level),
        "aria-label": `${label}: ${row.text}`,
      });
      const show = () => {
        tip.textContent = `${label}: ${row.text}`;
        tip.classList.add("is-active");
      };
      const reset = () => {
        tip.textContent = hint;
        tip.classList.remove("is-active");
      };
      tile.addEventListener("mouseenter", show);
      tile.addEventListener("focus", show);
      tile.addEventListener("mouseleave", reset);
      tile.addEventListener("blur", reset);
      tile.addEventListener("click", () => onPick(row));
      return tile;
    })
  );
  return el("div", { class: "fit-tiles-block" }, [strip, tip]);
}

/** Builds the requirement map. Returns its section and, when the event
 * carried the description's lines, a function that opens the heat map
 * (optionally at one requirement). */
function renderFitMap(data) {
  const model = fitMapModel(data);
  if (!model) return null;
  const { levels, rows } = model;

  const mapId = ++fitMapCount;
  const state = { sortByEvidence: false };
  const section = el("section", { class: "fit-map", "aria-label": "Requirement map" });

  const sortButton = el("button", {
    class: "fit-map-tool",
    type: "button",
    "aria-pressed": "false",
    text: "Sort by evidence",
  });
  sortButton.addEventListener("click", () => {
    state.sortByEvidence = !state.sortByEvidence;
    sortButton.setAttribute("aria-pressed", String(state.sortByEvidence));
    render();
  });
  const tools = [sortButton];
  let openHeat = null;
  if (model.hasHeat) {
    openHeat = (focusRow = null) => openHeatMap(model, { focusRow });
    const heatButton = el("button", {
      class: "fit-map-tool fit-map-tool--primary",
      type: "button",
      "aria-haspopup": "dialog",
      text: "Open heat map",
    });
    heatButton.addEventListener("click", () => openHeat());
    tools.unshift(heatButton);
  }
  section.append(
    el("div", { class: "fit-map-head" }, [
      el("div", { class: "fit-map-heading" }, [
        el("span", { class: "fit-map-kicker", text: "Requirement map" }),
        el("span", {
          class: "fit-map-meta",
          text: `Judged by Jev · ${rows.length} requirements found in the description`,
        }),
      ]),
      el("div", { class: "fit-map-tools" }, tools),
    ])
  );

  // A tile opens the heat map at its requirement.
  if (openHeat) section.append(fitTiles(rows, levels, (row) => openHeat(row)));

  const summary = el("p", { class: "fit-map-summary", "aria-live": "polite" });
  section.append(summary);

  // One hue, light to dark: the legend names every step the bars use.
  section.append(fitLegend(levels));

  const list = el("div", { class: "fit-map-rows", role: "list" });
  section.append(list);

  // Rows are built once; render() only reorders and restyles them, so the
  // toggle the visitor just pressed keeps its identity (and focus).
  rows.forEach((row) => {
    const descriptionId = `fit-map-${mapId}-row-${row.index}`;
    const toggle = el("button", {
      class: "fit-musthave",
      type: "button",
      "aria-pressed": "false",
      "aria-describedby": descriptionId,
      text: "Must-have",
    });
    toggle.addEventListener("click", () => {
      row.mustHave = !row.mustHave;
      toggle.setAttribute("aria-pressed", String(row.mustHave));
      render();
      toggle.focus({ preventScroll: true });
    });

    const bar = el(
      "div",
      { class: "fit-bar", "aria-hidden": "true" },
      row.probabilities.map((probability, level) => {
        const segment = el("span", {
          class: "fit-seg",
          "data-level": String(level),
          title: `${levels[level]} · ${percentLabel(probability)}`,
        });
        segment.style.flexGrow = String(Math.max(probability, 0.001));
        return segment;
      })
    );
    const distribution = row.probabilities
      .map((probability, level) => `${levels[level]} ${percentLabel(probability)}`)
      .join(", ");

    row.el = el("div", { class: "fit-row", role: "listitem" }, [
      toggle,
      el("div", { class: "fit-row-main" }, [
        el("p", { class: "fit-row-text", text: row.text }),
        bar,
        el("span", { class: "sr-only", id: descriptionId, text: `Evidence: ${distribution}.` }),
      ]),
      el("span", { class: "fit-level" }, [
        el("span", { class: "fit-swatch", "data-level": String(row.level), "aria-hidden": "true" }),
        el("span", { text: levels[row.level] }),
      ]),
    ]);
  });

  function ordered(group) {
    const copy = [...group];
    if (state.sortByEvidence) {
      copy.sort((a, b) => b.expected - a.expected || a.index - b.index);
    } else {
      copy.sort((a, b) => a.index - b.index);
    }
    return copy;
  }

  function render() {
    const mustHaves = rows.filter((row) => row.mustHave);
    const others = rows.filter((row) => !row.mustHave);
    [...ordered(mustHaves), ...ordered(others)].forEach((row) => {
      row.el.classList.toggle("is-must", row.mustHave);
      list.append(row.el);
    });
    summary.textContent = mustHaves.length
      ? `Must-haves: ${fitTally(mustHaves, levels)}${others.length ? ` · Others: ${fitTally(others, levels)}` : ""}`
      : `All ${rows.length} requirements: ${fitTally(rows, levels)}. Mark your must-haves to regroup.`;
  }
  render();

  section.append(
    el("p", {
      class: "fit-map-note",
      text:
        "Jev scored each requirement against the resume in one pass: a probability for " +
        "every level, no prose. Bars show the whole distribution; the label is the most " +
        "likely level. “Not documented” means the resume is silent, not that the " +
        "experience is missing. Worth asking Dakota directly.",
    })
  );
  return { section, openHeat };
}

// --- Resume PDF download (password-gated; unlocked with the chat password) ---

function clearPdfChatHelpers() {
  removeSuggestions();
  chatLog?.querySelector(".msg.intro")?.remove();
  removePreviousFollowups();
  autoScrollEnabled = true;
}

async function downloadResumePdf() {
  const controls = document.querySelectorAll("[data-pdf-download]");
  controls.forEach((control) => { control.disabled = true; });
  try {
    const res = await fetch("/api/resume.pdf", { credentials: "same-origin" });
    if (res.ok) {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = el("a", { href: url, download: "Dakota-Radigan-Resume.pdf" });
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      return;
    }
    let detail = "Unable to download the PDF right now.";
    try {
      detail = (await res.json()).detail || detail;
    } catch (_) {
      /* non-JSON error body */
    }

    // The unlock form lives in the chat: close the drawer if the request
    // came from there, open the chat panel, clear the starter helpers, and
    // bring the form into view.
    closeResumeDrawer();
    openChatPanel();
    clearPdfChatHelpers();

    // 403 = locked: reuse the chat unlock form inside a bot message, then
    // retry the download once the password is accepted.
    const host = addMessage(detail, "bot");
    if (res.status === 403) {
      renderUnlockForm(host, detail, null, () => downloadResumePdf());
    }
    requestScrollToBottom();
    (host.querySelector(".unlock-form") || host).scrollIntoView({
      behavior: scrollBehavior(),
      block: "center",
    });
  } catch (err) {
    console.error("PDF download failed", err);
    closeResumeDrawer();
    openChatPanel();
    clearPdfChatHelpers();
    const host = addMessage("Unable to download the PDF right now. Please try again soon.", "bot");
    requestScrollToBottom();
    host.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
  } finally {
    controls.forEach((control) => { control.disabled = false; });
  }
}

// Footer and drawer PDF controls share one download flow.
document.querySelectorAll("[data-pdf-download]").forEach((control) => {
  control.addEventListener("click", downloadResumePdf);
});

// Resume drawer: tab, close button, backdrop, Escape, focus trap.
initResumeDrawer();

// Render the resume drawer and project rows from /api/resume.
loadAndRenderResume();

// ===== Heat map (pop-up) =====
// The same Jev answers as the requirement map, drawn on the job description
// itself: every line Jev judged a requirement is shaded by its most likely
// evidence level, and opens to show the full distribution. Lines Jev did not
// judge, or judged not to be requirements, stay plain.
let heatDialog = null;

function heatMapDialog() {
  if (heatDialog) return heatDialog;
  heatDialog = el("dialog", { class: "heat-dialog", "aria-labelledby": "heat-dialog-title" });
  // A click on the backdrop lands on the dialog element itself.
  heatDialog.addEventListener("click", (event) => {
    if (event.target === heatDialog) heatDialog.close();
  });
  document.body.append(heatDialog);
  return heatDialog;
}

/** Where the evidence sits: the resume parts (matrix columns) that score
 * above "Not documented" for this requirement, strongest first. Jev returns
 * no reasons, so this is the closest answer to "why this grade?" without a
 * second model call. Returns null when the analysis has no matrix. */
function heatEvidenceSources(row, columns, levels) {
  if (!row.sources) return null;
  const found = row.sources
    .map((cell, column) => ({ cell, column }))
    .filter(({ cell }) => cell.level > 0)
    .sort((a, b) => b.cell.level - a.cell.level || a.column - b.column);
  if (!found.length) {
    return el("p", {
      class: "heat-evidence",
      text: "Evidence found in: no single part of the resume on its own.",
    });
  }
  return el("p", { class: "heat-evidence" }, [
    el("span", { class: "heat-evidence-title", text: "Evidence found in: " }),
    ...found.flatMap(({ cell, column }, index) => [
      index ? ", " : "",
      el("span", { class: "heat-evidence-part", "data-level": String(cell.level) }, [
        el("span", { class: "fit-swatch", "data-level": String(cell.level), "aria-hidden": "true" }),
        `${columns[column].label} (${levels[cell.level].toLowerCase()})`,
      ]),
    ]),
  ]);
}

/** The probability of each level as four small bars with their values. */
function heatDistribution(probabilities, levels) {
  return el(
    "div",
    { class: "heat-dist", role: "list", "aria-label": "How sure Jev is of each evidence level" },
    levels.map((label, level) => {
      const fill = el("span", { class: "heat-dist-fill", "data-level": String(level) });
      fill.style.width = percentLabel(probabilities[level]);
      return el("div", { class: "heat-dist-row", role: "listitem" }, [
        el("span", { class: "heat-dist-label", text: label }),
        el("span", { class: "heat-dist-track", "aria-hidden": "true" }, [fill]),
        el("span", { class: "heat-dist-value", text: percentLabel(probabilities[level]) }),
      ]);
    })
  );
}

/** A chip that closes the dialog and puts `question` to the chat. */
function heatAskButton(dialog, label, question) {
  const button = el("button", { class: "chip", type: "button", text: label });
  button.addEventListener("click", () => {
    if (isSending()) return;
    dialog.close();
    setComposerMode("chat");
    askAssistant(question);
  });
  return button;
}

/** Tab 1: the description itself. Every line Jev judged a requirement is
 * shaded by its most likely level and opens to show the distribution. */
function heatDescriptionPanel(model, dialog) {
  const { levels, descriptions, docLines, rows } = model;
  const byLine = new Map(rows.filter((row) => row.line !== null).map((row) => [row.line, row]));
  const doc = el("div", { class: "heat-doc" });
  const controls = new Map(); // row.index -> { button, expand }
  let open = null; // { button, detail } of the expanded line

  function collapse() {
    if (!open) return;
    open.button.setAttribute("aria-expanded", "false");
    open.detail.hidden = true;
    open = null;
  }

  docLines.forEach((text, index) => {
    const row = byLine.get(index);
    if (!row) {
      doc.append(el("p", { class: "heat-line", text }));
      return;
    }
    const detailId = `heat-detail-${index}`;
    const button = el(
      "button",
      {
        class: "heat-line heat-line--req",
        type: "button",
        "data-level": String(row.level),
        "aria-expanded": "false",
        "aria-controls": detailId,
      },
      [
        el("span", { class: "heat-line-text", text }),
        el("span", { class: "heat-line-meta" }, [
          row.mustHave ? el("span", { class: "heat-line-must", text: "Must-have" }) : null,
          el("span", {
            class: "heat-line-level",
            text: levels[row.level],
          }),
        ]),
      ]
    );
    const detail = el("div", { class: "heat-detail", id: detailId, hidden: "" });
    function expand() {
      if (open?.button === button) return;
      collapse();
      // Built on first open: most lines are never expanded.
      if (!detail.childElementCount) {
        const level = levels[row.level].toLowerCase();
        detail.append(
          el("p", {
            class: "heat-detail-lead",
            text: descriptions[row.level]
              ? `Most likely ${level}. ${descriptions[row.level]}`
              : `Most likely ${level}.`,
          }),
          ...[heatEvidenceSources(row, model.columns, levels)].filter(Boolean),
          el("p", { class: "heat-dist-title", text: "How sure Jev is" }),
          heatDistribution(row.probabilities, levels),
          heatAskButton(
            dialog,
            "Ask about this requirement",
            `What in Dakota's experience relates to this requirement: "${row.text}"?`
          )
        );
      }
      button.setAttribute("aria-expanded", "true");
      detail.hidden = false;
      open = { button, detail };
    }
    button.addEventListener("click", () => {
      if (open?.button === button) collapse();
      else expand();
    });
    controls.set(row.index, { button, expand });
    doc.append(el("div", { class: "heat-item" }, [button, detail]));
  });

  const panel = el("div", { class: "heat-panel", role: "tabpanel" }, [
    fitLegend(levels),
    doc,
    el("p", {
      class: "fit-map-note",
      text:
        "Darker means stronger evidence in the resume. A white box means “Not " +
        "documented”: the resume is silent, not that the experience is missing. " +
        "Plain text with no box was not scored: Jev judged it not to be a " +
        "requirement, or the description was longer than one pass covers. Open a " +
        "line to see how sure Jev is of each level.",
    }),
  ]);
  return {
    panel,
    /** Open one requirement's line and bring it into view. */
    reveal(row) {
      const control = controls.get(row.index);
      if (!control) return;
      control.expand();
      control.button.scrollIntoView({ block: "center" });
      control.button.focus({ preventScroll: true });
    },
  };
}

/** Tab 2: a grid, one row per requirement and one column per part of the
 * resume. Each cell is the same judgment as the row's overall level, asked
 * of that part alone, so the grid shows where the evidence comes from. */
function heatMatrixPanel(model, dialog) {
  const { levels, columns, rows } = model;
  const grid = el("div", {
    class: "heat-matrix",
    role: "table",
    "aria-label": "Evidence for each requirement, by part of the resume",
  });
  grid.style.setProperty("--heat-columns", String(columns.length));
  grid.append(
    el("div", { class: "heat-matrix-row", role: "row" }, [
      el("span", { class: "heat-matrix-corner", role: "columnheader", text: "Requirement" }),
      ...columns.map((column) => el("span", {
        class: "heat-matrix-col",
        role: "columnheader",
        text: column.label,
      })),
    ])
  );

  const hint = "Select a cell to see what that part of the resume covers.";
  const detail = el("div", { class: "heat-matrix-detail", "aria-live": "polite" }, [
    el("p", { class: "heat-detail-lead", text: hint }),
  ]);
  let selected = null;
  function pick(row, columnIndex, button) {
    selected?.classList.remove("is-selected");
    selected = button;
    button.classList.add("is-selected");
    const column = columns[columnIndex];
    const cell = row.sources[columnIndex];
    // Kept short so the grid above stays in view: the distribution is one
    // stacked bar with its values in words, not four rows.
    const bar = el(
      "div",
      { class: "fit-bar", "aria-hidden": "true" },
      cell.probabilities.map((probability, level) => {
        const segment = el("span", { class: "fit-seg", "data-level": String(level) });
        segment.style.flexGrow = String(Math.max(probability, 0.001));
        return segment;
      })
    );
    detail.replaceChildren(
      el("p", { class: "heat-matrix-detail-req", text: row.text }),
      el("p", {
        class: "heat-detail-lead",
        text: `${column.label}: most likely ${levels[cell.level].toLowerCase()}. ` +
          (column.items.length ? `This part covers ${column.items.join("; ")}.` : ""),
      }),
      bar,
      el("p", {
        class: "heat-matrix-detail-values",
        text: cell.probabilities
          .map((probability, level) => `${levels[level]} ${percentLabel(probability)}`)
          .join(" · "),
      }),
      heatAskButton(
        dialog,
        "Ask about this",
        `Looking at "${column.label}" in Dakota's resume, what relates to this requirement: "${row.text}"?`
      )
    );
    detail.scrollIntoView({ block: "nearest" });
  }

  rows.forEach((row) => {
    grid.append(
      el("div", { class: "heat-matrix-row", role: "row" }, [
        el("span", { class: "heat-matrix-req", role: "rowheader", title: row.text, text: row.text }),
        ...row.sources.map((cell, columnIndex) => {
          const label = levels[cell.level];
          const button = el("button", {
            class: "heat-cell",
            type: "button",
            "data-level": String(cell.level),
            title: `${columns[columnIndex].label}: ${label}`,
            "aria-label": `${columns[columnIndex].label}: ${label}`,
          });
          button.addEventListener("click", () => pick(row, columnIndex, button));
          return el("span", { class: "heat-matrix-cell", role: "cell" }, [button]);
        }),
      ])
    );
  });

  const panel = el("div", { class: "heat-panel", role: "tabpanel", hidden: "" }, [
    fitLegend(levels, { matrix: true }),
    el("div", { class: "heat-matrix-scroll" }, [grid]),
    detail,
    el("p", {
      class: "fit-map-note",
      text:
        "Each cell asks the same question of one part of the resume on its own. " +
        "A row can be stronger overall than any single cell, because the overall " +
        "level reads the whole resume together.",
    }),
  ]);
  return { panel };
}

/** Open the heat map for a checked model (see fitMapModel). `focusRow`
 * opens it at one requirement; `sampleRole` marks the saved example, and
 * `graphPath` links to its fit graph. */
function openHeatMap(model, { focusRow = null, sampleRole = "", graphPath = "" } = {}) {
  const dialog = heatMapDialog();
  const { levels, rows } = model;
  const closeButton = el("button", { class: "heat-close", type: "button", text: "Close" });
  closeButton.addEventListener("click", () => dialog.close());

  const description = heatDescriptionPanel(model, dialog);
  const views = [{ label: "Description", view: description }];
  if (model.hasMatrix) views.push({ label: "Matrix", view: heatMatrixPanel(model, dialog) });

  function select(index, { focus = false } = {}) {
    views.forEach((item, i) => {
      const isSelected = i === index;
      item.tab.setAttribute("aria-selected", String(isSelected));
      item.tab.tabIndex = isSelected ? 0 : -1;
      item.view.panel.hidden = !isSelected;
    });
    if (focus) views[index].tab.focus();
  }
  views.forEach((item, index) => {
    const panelId = `heat-panel-${index}`;
    item.tab = el("button", {
      class: "heat-tab",
      type: "button",
      role: "tab",
      id: `heat-tab-${index}`,
      "aria-controls": panelId,
      text: item.label,
    });
    item.view.panel.id = panelId;
    item.view.panel.setAttribute("aria-labelledby", item.tab.id);
    item.tab.addEventListener("click", () => select(index));
    // Arrow keys move between tabs, as the tab pattern expects.
    item.tab.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      select((index + step + views.length) % views.length, { focus: true });
    });
  });

  const mapped = rows.filter((row) => row.line !== null);
  dialog.replaceChildren(
    el("div", { class: "heat-head" }, [
      el("div", { class: "fit-map-heading" }, [
        el("span", { class: "fit-map-kicker" }, [
          "Heat map",
          sampleRole ? el("span", { class: "heat-sample-badge", text: "Sample role" }) : null,
        ]),
        el("h3", {
          class: "heat-title",
          id: "heat-dialog-title",
          text: sampleRole || "Evidence for this role",
        }),
      ]),
      closeButton,
    ]),
    el("p", {
      class: "heat-summary",
      text: `${mapped.length} requirements: ${fitTally(mapped, levels)}.` +
        (sampleRole ? " This role is an example; the scores are Jev's real answers for it." : ""),
    }),
    graphPath
      ? el("a", { class: "chip heat-graph-link", href: graphPath, target: "_blank", rel: "noopener", text: "Open the fit graph for this role" })
      : null,
    fitTiles(mapped, levels, (row) => {
      select(0);
      description.reveal(row);
    }),
    views.length > 1
      ? el("div", { class: "heat-tabs", role: "tablist", "aria-label": "Heat map views" },
        views.map((item) => item.tab))
      : null,
    ...views.map((item) => item.view.panel)
  );
  dialog.showModal();
  select(0);
  if (focusRow) description.reveal(focusRow);
}

// ===== Ways in =====
/** Switch to fit mode and open the file picker in one step. Cancelling the
 * picker leaves the composer ready for a pasted description. */
function startUpload() {
  if (isSending()) return;
  startFit();
  jdFileInput?.click();
}

// The sample is a saved analysis of an invented role (built by
// scripts/build_sample_fitmap.py from real Jev answers). Its link stays
// hidden until that file holds a map, so the page never shows made-up scores.
const heroSample = document.getElementById("hero-sample");
if (heroSample) {
  fetch("./sample-fitmap.json")
    .then((response) => (response.ok ? response.json() : null))
    .then((sample) => {
      const model = fitMapModel(sample?.fitmap);
      if (!model || !model.hasHeat) return;
      const sampleRole = String(sample.role || "").trim() || "Sample role";
      heroSample.hidden = false;
      const graphPath = sample.graph ? "/fit/sample" : "";
      heroSample.addEventListener("click", () => openHeatMap(model, { sampleRole, graphPath }));
    })
    .catch(() => {});
}
