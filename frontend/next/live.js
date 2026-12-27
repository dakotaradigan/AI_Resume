/* The live half of the new design: every call this page makes to its own server.
   A classic script, loaded before app.js. It draws nothing; app.js decides what the visitor sees.

   The first part is copied word for word from ../app.js, the script of the classic page: the session id,
   the markdown renderer (the only path from model text to HTML, and it escapes every line first), the
   stream reader, the reader for a job-description file, and the paced reveal of an answer. backend/tests/test_next_page.py fails when
   a copy and its original differ, so change both together. The second part is written for this page. */

/* ================= Copied from ../app.js ================= */
const CHAT_MAX_CHARS = 2000;
const JD_MAX_CHARS = 15000;
const SESSION_STORAGE_KEY = "resume-assistant-session-id";
const RESTART_RETRY_DELAY_MS = 2000;
const JD_FILE_MAX_BYTES = 5 * 1024 * 1024;
const JD_PDF_MAX_PAGES = 30;
const JD_FILE_MIN_CHARS = 50;
const PDF_BULLET_RE = /^\s*(?:[-•*·–—▪●◦○■□➢➤✓✔]|\d{1,2}[.)])\s/;
const REVEAL_BASE_CPS = 45; // ~8 words a second: calm, but not sluggish
const REVEAL_MAX_CPS = 200; // a long analysis never races past this
const REVEAL_DRAIN_MS = 9000;
const REVEAL_EASE_MS = 700;
const REVEAL_FADE_MS = 700; // keep in step with .reveal-fresh in styles.css

function createSessionId() {
  return typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `session-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function getSessionId() {
  try {
    const existing = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (existing) return existing;
    const created = createSessionId();
    sessionStorage.setItem(SESSION_STORAGE_KEY, created);
    return created;
  } catch {
    return createSessionId();
  }
}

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

function looksLikeJD(text) {
  if (text.length <= 800) return false;
  const signals =
    /responsibilit|qualificat|requirement|we are looking for|years of experience|preferred|about the role|equal opportunity|benefits/gi;
  const hits = text.match(signals) || [];
  return new Set(hits.map((h) => h.toLowerCase())).size >= 2;
}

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
      // Explicit for clarity (it's the default): the HttpOnly visitor cookie
      // must ride along, or the conversation has no memory.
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
    /** Stop drawing (errors); resolves any waiting finish. */
    cancel() {
      if (frame) cancelAnimationFrame(frame);
      clearTimeout(settleTimer);
      frame = 0;
      resolveDone();
    },
  };
}

/* ================= Written for this page ================= */

const sessionId = getSessionId();
const FOLLOWUPS_MARKER = "FOLLOWUPS:";
const JSON_POST = { method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin" };

/** The text to draw while an answer streams. A reply can end with a
 * "FOLLOWUPS: a | b" line; it never shows, even when it arrives in pieces.
 * The finished reply (the done event) comes without it. */
function streamingText(text) {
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

/** The server's own words for a failed request. A schema error (422) carries
 * a list in place of a sentence, so anything that is not a string falls back. */
async function failureDetail(res) {
  const data = await res.json().catch(() => ({}));
  return typeof data.detail === "string" && data.detail
    ? data.detail
    : "Sorry, something went wrong. Please try again.";
}

let resumePromise = null;

/** The resume, fetched once. A failed fetch is forgotten, so the next open tries again. */
function loadResume() {
  if (!resumePromise) {
    resumePromise = fetch("/api/resume", { credentials: "same-origin" }).then((res) => {
      if (!res.ok) throw new Error(`resume ${res.status}`);
      return res.json();
    });
    resumePromise.catch(() => { resumePromise = null; });
  }
  return resumePromise;
}

function sendFeedback(rating, comment = "") {
  return fetch("/api/feedback", {
    ...JSON_POST,
    body: JSON.stringify({
      session_id: sessionId,
      rating,
      comment: comment.slice(0, 200),
      trigger: "first_response",
    }),
  });
}

/** Tell the server the visitor pressed Stop: counts only, never text. Fire
 * and forget; keepalive lets it outlive a closed page. */
function reportStop({ kind, shown, received, finished, startedAt }) {
  fetch("/api/stop-event", {
    ...JSON_POST,
    keepalive: true,
    body: JSON.stringify({
      session_id: sessionId,
      kind,
      phase: !shown ? "before_text" : finished ? "revealing" : "streaming",
      chars_shown: Math.min(shown, 100000),
      chars_received: Math.min(received, 100000),
      elapsed_ms: Math.min(Math.max(0, Date.now() - startedAt), 3600000),
    }),
  }).catch(() => {});
}

let pdfJsPromise = null;

/** pdf.js, this site's own copy, fetched only when a visitor chooses a PDF. */
function loadPdfJs() {
  if (!pdfJsPromise) {
    pdfJsPromise = import("/vendor/pdfjs/pdf.min.mjs").then((pdfjs) => {
      pdfjs.GlobalWorkerOptions.workerSrc = "/vendor/pdfjs/pdf.worker.min.mjs";
      return pdfjs;
    });
    pdfJsPromise.catch(() => { pdfJsPromise = null; });
  }
  return pdfJsPromise;
}

/** A sentence about a job description that cannot be analysed as it is, or "". */
function jdProblem(text) {
  if (text.replace(/\s/g, "").length < JD_FILE_MIN_CHARS) {
    return "Paste the job description first. A few lines are enough.";
  }
  if (text.length > JD_MAX_CHARS) {
    const count = text.length.toLocaleString("en-US");
    return `That is ${count} characters. The limit is 15,000. Remove text the analysis does not need, such as the company or benefits sections.`;
  }
  return "";
}

/** Read a chosen file into job-description text, in the browser: the file
 * itself is never uploaded. Resolves to { name, text }. Rejects with an Error
 * whose message is written for the visitor. */
async function readJDFile(file) {
  const kind = jdFileKind(file);
  if (!kind) throw new Error("Use a PDF or a plain-text (.txt) file, or paste the description.");
  if (file.size > JD_FILE_MAX_BYTES) {
    throw new Error("That file is larger than 5 MB. Paste the description text instead.");
  }
  let text;
  try {
    text = tidyFileText(kind === "pdf" ? await extractPdfText(file) : await file.text());
  } catch (err) {
    console.error(err);
    throw new Error(
      err?.name === "PasswordException"
        ? "That PDF is password-protected. Paste the description text instead."
        : "That file could not be read. Paste the description text instead."
    );
  }
  if (text.replace(/\s/g, "").length < JD_FILE_MIN_CHARS) {
    throw new Error(
      kind === "pdf"
        ? "No text found in that PDF. It may be a scan (a picture of the page). Paste the description text instead."
        : "That file has too little text to analyze."
    );
  }
  return { name: String(file.name || "the file").slice(0, 60), text };
}

/** The Fit view's chart for a visitor's role is as small as the sample it
 * replaces: this many requirements, each tied to at most MAP_TIES_MAX of this
 * many pieces of work. The full graph page has them all. */
const MAP_ASKS_MAX = 6;
const MAP_TIES_MAX = 2;
const MAP_WORKS_MAX = 7;
const MAP_NAME_CHARS = 44;

/** One saved fit graph (what GET /api/fit/<id> returns) as the Fit view's two
 * columns: the requirements with the strongest evidence, and the work behind
 * each. `links` are [row of asks, row of works]; `total` is how many
 * requirements the graph has; `title` is the job title the server read from
 * the posting ("Your role" when it gives none). The ties are fit-graph.js's
 * own (weave), so this chart and the full graph page say the same. */
function roleMap(data, weave, shortName) {
  const ties = weave(data);
  const order = data.needs
    .map((_, i) => i)
    .sort((a, b) => data.needs[b].expected - data.needs[a].expected)
    .slice(0, MAP_ASKS_MAX);
  // What backs each requirement, strongest first: a whole place, or one piece of work.
  const backing = order.map((n) =>
    [
      ...ties[n].wholes.map(({ place, level }) => ({ key: `place ${place}`, name: data.places[place].name, level })),
      ...ties[n].singles.map((w) => ({ key: `work ${w}`, name: data.works[w].name, level: data.needs[n].evidence[w] })),
    ]
      .sort((a, b) => b.level - a.level)
      .slice(0, MAP_TIES_MAX),
  );
  // A requirement always keeps its strongest tie. Its second stays only while the right column is short.
  const shown = new Set(backing.flatMap(([first]) => (first ? [first.key] : [])));
  const kept = backing.map((row) =>
    row.filter(({ key }, at) => {
      if (at && !shown.has(key) && shown.size >= MAP_WORKS_MAX) return false;
      shown.add(key);
      return true;
    }),
  );
  const works = [];
  const rows = new Map();
  const links = [];
  kept.forEach((row, at) =>
    row.forEach(({ key, name }) => {
      if (!rows.has(key)) rows.set(key, works.push(name) - 1);
      links.push([at, rows.get(key)]);
    }),
  );
  return {
    asks: order.map((n) => shortName(data.needs[n].text, MAP_NAME_CHARS)),
    works,
    links,
    total: data.needs.length,
    title: String(data.role || ""),
  };
}

/** Load a saved fit graph for the Fit view. fit-graph.js comes with it, on
 * demand. Resolves to null when the graph is not there or ties nothing. */
async function loadRoleMap(path) {
  const [response, { weave, shortName }] = await Promise.all([fetch(`/api${path}`), import("/fit-graph.js")]);
  if (!response.ok) return null;
  const map = roleMap(await response.json(), weave, shortName);
  return map.links.length ? map : null;
}
