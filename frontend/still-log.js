// A chat log that holds still while an answer is written. A plain script that
// runs before app.js, which calls it as window.stillLog.
//
// The log used to scroll after the newest line. Safari on an iPhone can put a
// scrolling log back to its top while the text in it is drawn again, and then
// the answer is written out of sight. So nothing follows any more:
//
// - A new question goes to the top of the log, once, before its answer starts.
//   The log keeps room under it, and the words fill that room.
// - An answer longer than the log goes on under its lower edge. The text fades
//   out there, and a round button (.log-edge in styles.css) goes on.
//
// Until the answer is in and settled, a log that leaves its place with no hand
// on it is put back at once. The reader's hand (a wheel, a press, a key) ends
// that.
window.stillLog = (log, edge) => {
  const BELOW = 12; // less than this under the edge is padding, not text
  const GLIDE_MS = 80; // the glide closes most of a gap in about this long
  const SETTLE_MS = 1000; // what comes after an answer (chips, sources) is in by then
  const LEAD = 12; // a question rests this far under the top edge
  const QUESTION_SHARE = 0.4; // the most of the log a long question may take
  const OVERLAP = 48; // what the button keeps in view: about two lines

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const button = edge.querySelector("button");
  let turn = null; // { top, answer }: the turn that has the room
  let place = null; // () => px: where the log is held, or null
  let frame = 0;
  let lastFrame = 0;
  let left = 0; // where the last step of the glide left the log
  let settling = 0;

  // The offsets below are measured from the log. The browser must not move it
  // by itself: Safari 27 added scroll anchoring, which shifts a log when the
  // text in it is drawn again.
  log.style.position = "relative";
  log.style.scrollBehavior = "auto";
  log.style.overflowAnchor = "none";

  const end = () => Math.max(0, log.scrollHeight - log.clientHeight);
  const goal = () => (place ? Math.min(place(), end()) : log.scrollTop);

  /** Where `node` starts in the log. Not its box on the screen, which moves
   * while the node fades in. */
  function offset(node) {
    let top = 0;
    for (let at = node; at && at !== log; at = at.offsetParent) top += at.offsetTop;
    return top;
  }

  function step(now) {
    frame = 0;
    const gap = goal() - log.scrollTop;
    // A log that is moved under the glide goes there in one move: gliding again
    // from wherever it was put would look like a bounce.
    const moved = lastFrame && Math.abs(log.scrollTop - left) > 1;
    const whole = Math.abs(gap) <= 1 || moved || calm.matches;
    const elapsed = lastFrame ? Math.min(now - lastFrame, 50) : 16;
    const before = log.scrollTop;
    const part = Math.ceil(Math.abs(gap) * (1 - Math.exp(-elapsed / GLIDE_MS)));
    if (gap) log.scrollTop = before + (whole ? gap : Math.sign(gap) * part);
    // There, or as near as this screen lets the log go.
    const arrived = whole || log.scrollTop === before;
    lastFrame = arrived ? 0 : now;
    left = log.scrollTop;
    if (!arrived) frame = requestAnimationFrame(step);
    showEdge();
  }

  function go(where) {
    clearTimeout(settling);
    place = where;
    if (!frame) frame = requestAnimationFrame(step);
  }

  function release() {
    place = null;
  }

  function settle() {
    clearTimeout(settling);
    settling = setTimeout(release, SETTLE_MS);
  }

  /** Where the log rests for this turn: its top at the top. */
  function turnPlace() {
    if (!turn) return end();
    return Math.max(
      offset(turn.top) - LEAD,
      offset(turn.answer) - log.clientHeight * QUESTION_SHARE
    );
  }

  /** From that place to its end, the turn is as tall as the log. */
  function makeRoom() {
    if (!turn) return;
    const { paddingBottom } = getComputedStyle(log);
    const above = offset(turn.answer) - turnPlace();
    const room = Math.floor(log.clientHeight - (parseFloat(paddingBottom) || 0) - above);
    turn.answer.style.minHeight = `${Math.max(0, room)}px`;
  }

  function giveBackRoom() {
    if (turn) turn.answer.style.minHeight = "";
    turn = null;
  }

  function showEdge() {
    const below = end() - goal() > BELOW;
    if (edge.hidden !== below) return;
    if (!below && edge.contains(document.activeElement)) log.focus({ preventScroll: true });
    edge.hidden = !below;
  }

  log.addEventListener("scroll", () => {
    if (place && !frame && Math.abs(goal() - log.scrollTop) > 1) log.scrollTop = goal();
    showEdge();
  }, { passive: true });
  log.addEventListener("wheel", release, { passive: true });
  log.addEventListener("pointerdown", release, { passive: true });
  document.addEventListener("keydown", release, true);

  button.addEventListener("click", () => {
    const to = goal() + log.clientHeight - OVERLAP;
    go(() => to);
  });

  new MutationObserver(showEdge).observe(log, { childList: true, subtree: true, characterData: true });
  // A phone's keyboard or a turned screen changes the height of the log.
  new ResizeObserver(() => {
    makeRoom();
    if (place) go(place);
    showEdge();
  }).observe(log);

  return {
    /** A new turn: `top` (the question) goes to the top of the log, and
     * `answer`, the last message in it, gets the room under that. */
    startTurn(top, answer) {
      giveBackRoom();
      turn = { top, answer };
      makeRoom();
      go(turnPlace);
    },
    /** A message that is no answer: bring it into view. */
    showNewest() {
      giveBackRoom();
      go(end);
      settle();
    },
    /** The chat opens again: back to its last turn, with no glide. */
    showTurn() {
      makeRoom();
      go(turnPlace);
      log.scrollTop = goal();
      settle();
    },
    /** The answer is in: soon only the reader moves the log. */
    settle,
  };
};
