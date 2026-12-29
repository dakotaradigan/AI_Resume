// Motion for the page tabs, the job-fit analysis and the "Connect your agent"
// sheet. A plain script that runs before app.js; app.js and home/ call it as
// window.siteMotion. Everything here only moves what is already on the page:
// with less motion asked for, each change simply happens.
//
// data-motion="now" on <html> switches it off.
window.siteMotion = (() => {
  const root = document.documentElement;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const isOn = () => root.dataset.motion !== "now";
  const moves = () => isOn() && !calm.matches;
  const px = (value) => `${value.toFixed(2)}px`;
  const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
  const easeOut = (t) => 1 - (1 - t) ** 3;
  const between = (from, to, t) => from + (to - from) * t;
  const SOFT = "cubic-bezier(0.22, 0.9, 0.24, 1)";

  function make(tag, className, text = "") {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  // ===== The mark that says where you are =====
  // One cobalt mark per row, which slides to the chosen item instead of going
  // out in one place and on in another. The edge in front leaves first and the
  // one behind catches up, so the mark stretches a little on the way.
  /** @param {"line" | "pill"} shape a line under the words, or a filled pill. */
  function glideMark(row, chosen, shape) {
    const mark = make("i", `glide glide--${shape}`);
    mark.setAttribute("aria-hidden", "true");
    row.append(mark);
    const words = document.createRange();
    let place = null;
    let slide = null;

    function boxOf(rect) {
      const home = row.getBoundingClientRect();
      return { x: rect.left - home.left, y: rect.top - home.top, w: rect.width, h: rect.height };
    }

    function measure() {
      const item = row.querySelector(chosen);
      if (!item || !item.offsetWidth) return null;
      const box = boxOf(item.getBoundingClientRect());
      if (shape === "pill") return box;
      words.selectNodeContents(item);
      const { x, w } = boxOf(words.getBoundingClientRect());
      return { x, w, y: box.y + box.h, h: 0 };
    }

    const frame = ({ x, y, w }, full) => (shape === "pill"
      ? { transform: `translate(${px(x)}, ${px(y)})`, width: px(w) }
      : { transform: `translate(${px(x)}, ${px(y)}) scaleX(${(w / full).toFixed(4)})` });

    /** Where the mark is on its way from `from` to `to`. */
    function onTheWay(from, to, t) {
      const front = easeOut(Math.min(1, t / 0.68));
      const back = easeOut(Math.max(0, (t - 0.18) / 0.82));
      const goesRight = to.x + to.w / 2 >= from.x + from.w / 2;
      const left = between(from.x, to.x, goesRight ? back : front);
      const right = between(from.x + from.w, to.x + to.w, goesRight ? front : back);
      return { x: left, w: right - left, y: between(from.y, to.y, easeOut(t)) };
    }

    function move({ animate = true } = {}) {
      const to = measure();
      mark.classList.toggle("is-on", Boolean(to));
      const from = slide?.playState === "running" ? boxOf(mark.getBoundingClientRect()) : place;
      if (from && shape === "line" && place) from.y = place.y;
      slide?.cancel();
      slide = null;
      place = to;
      if (!to) return;
      mark.style.width = px(to.w);
      if (shape === "pill") mark.style.height = px(to.h);
      mark.style.transform = `translate(${px(to.x)}, ${px(to.y)})`;
      if (!animate || !moves()) return;
      if (!from) {
        // The first one on this row grows from its own middle.
        slide = mark.animate([
          { ...frame({ x: to.x + to.w / 2, y: to.y, w: shape === "pill" ? to.h : 0.01 }, to.w), opacity: 0 },
          { ...frame(to, to.w), opacity: 1 },
        ], { duration: 380, easing: SOFT });
        return;
      }
      // A new row is too far for a stretch: there the mark only travels.
      const changesRow = Math.abs(to.y - from.y) > 4;
      const FRAMES = 18;
      slide = mark.animate(
        Array.from({ length: FRAMES + 1 }, (_, i) => {
          const t = i / FRAMES;
          const at = changesRow
            ? { x: between(from.x, to.x, easeOut(t)), y: between(from.y, to.y, easeOut(t)), w: between(from.w, to.w, easeOut(t)) }
            : onTheWay(from, to, t);
          return frame(at, to.w);
        }),
        { duration: shape === "pill" ? 460 : 440 },
      );
    }

    // Fonts and window changes move the words; the mark follows at once.
    const settle = () => { if (slide?.playState !== "running") move({ animate: false }); };
    new ResizeObserver(settle).observe(row);
    document.fonts.ready.then(settle);
    return { move };
  }

  // ===== A sheet that grows out of its button =====
  /** Open and close `dialog` as if `button` itself became it. */
  function growFrom(button, dialog) {
    const skin = make("div", "sheet-skin");
    skin.setAttribute("aria-hidden", "true");
    const name = make("span", "sheet-skin-name", button.textContent.trim());
    skin.append(name);
    let leaving = false;

    /** The dialog's first frame: only as much of it as covers the button. */
    function asButton() {
      const from = button.getBoundingClientRect();
      const box = dialog.getBoundingClientRect();
      const scale = Math.max(1, from.width / box.width);
      const width = from.width / scale;
      const height = from.height / scale;
      const side = (box.width - width) / 2;
      skin.style.setProperty("--button-height", px(height));
      return {
        transform: `translate(${px(from.left + from.width / 2 - box.left - box.width / 2)}, ${px(from.top - box.top)}) scale(${scale.toFixed(4)})`,
        clipPath: `inset(0px ${px(side)} ${px(box.height - height)} ${px(side)} round ${px(height / 2)})`,
      };
    }
    function asSheet() {
      const { borderTopLeftRadius: top, borderBottomLeftRadius: bottom } = getComputedStyle(dialog);
      return { transform: "translate(0px, 0px) scale(1)", clipPath: `inset(0px 0px 0px 0px round ${top} ${top} ${bottom} ${bottom})` };
    }

    function open() {
      dialog.showModal();
      if (!moves()) return;
      dialog.append(skin);
      const body = dialog.firstElementChild;
      const first = asButton();
      button.style.visibility = "hidden";
      dialog.animate([first, asSheet()], { duration: 460, easing: SOFT });
      // The clip cuts the shadow off, so it comes in once the clip is gone.
      dialog.animate([{ boxShadow: "0 0 0 rgba(6, 10, 24, 0)" }, {}], { duration: 260, delay: 460, fill: "backwards" });
      skin.animate([{ opacity: 1 }, { opacity: 1, offset: 0.12 }, { opacity: 0 }], { duration: 250, easing: "ease-out", fill: "forwards" });
      name.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 170, easing: "ease-out", fill: "forwards" });
      body.animate([{ opacity: 0 }, { opacity: 0, offset: 0.2 }, { opacity: 1 }], { duration: 360, easing: "ease-out" });
    }

    async function close() {
      if (leaving || !dialog.open) return;
      if (!moves() || !skin.isConnected) {
        dialog.close();
        return;
      }
      leaving = true;
      dialog.classList.add("is-leaving");
      const options = { duration: 300, easing: "cubic-bezier(0.4, 0, 0.15, 1)", fill: "forwards" };
      const shrink = dialog.animate([asSheet(), asButton()], options);
      const covers = [
        skin.animate([{ opacity: 0 }, { opacity: 1, offset: 0.7 }, { opacity: 1 }], options),
        name.animate([{ opacity: 0 }, { opacity: 0, offset: 0.55 }, { opacity: 1 }], options),
      ];
      await shrink.finished.catch(() => {});
      button.style.visibility = ""; // before close(), which gives it the focus back
      dialog.close();
      [shrink, ...covers].forEach((animation) => animation.cancel());
    }

    dialog.addEventListener("cancel", (event) => {
      if (!moves()) return;
      event.preventDefault();
      close();
    });
    // However it closed, the button is back.
    dialog.addEventListener("close", () => {
      leaving = false;
      dialog.classList.remove("is-leaving");
      button.style.visibility = "";
      skin.remove();
    });
    return { open, close };
  }

  // ===== The button that turns into its own progress bar =====
  // It fills in the steps the server reports. Inside a step it creeps toward
  // the step's end and never reaches it, so it is full only when the work is.
  const NUB = 44; // pixels: what an empty bar still shows
  const LABEL_STAYS_MS = 620;

  /** Turn the composer's send button into the bar. Call it before the button
   * hides. Returns null when the motion is off. */
  function runBar(form, button) {
    if (!isOn()) return null;
    const start = button.getBoundingClientRect();
    const before = form.getBoundingClientRect();
    const words = button.querySelector(".send-label:not([hidden])")?.textContent.trim() || "";

    const bar = make("div", "run-bar");
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-label", "Fit analysis");
    const under = make("span", "run-words");
    const fill = make("span", "run-fill");
    const over = make("span", "run-words");
    fill.setAttribute("aria-hidden", "true");
    under.setAttribute("aria-hidden", "true");
    fill.append(over);
    bar.append(under, fill);

    let step = { from: 0, to: 0.12, ms: 900, since: performance.now() };
    let shown = 1; // the button starts as a full bar
    let frame = 0;
    let last = 0;
    let labelTimer = 0;
    let labelSince = -Infinity;
    let label = "";
    let opening = [];

    function setWords(text, isReady = false) {
      label = text;
      labelSince = performance.now();
      bar.setAttribute("aria-valuetext", text);
      [under, over].forEach((side) => {
        const next = make("span", isReady ? "run-word is-ready" : "run-word", text);
        [...side.children].forEach((old) => {
          if (!moves()) return old.remove();
          old.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-60%)" }], { duration: 220, easing: "ease-in", fill: "forwards" })
            .finished.then(() => old.remove(), () => old.remove());
        });
        side.append(next);
        if (moves() && side.children.length > 1) {
          next.animate([{ opacity: 0, transform: "translateY(60%)" }, { opacity: 1, transform: "none" }], { duration: 300, easing: "ease-out" });
        }
      });
    }

    /** Show `text`, but let the words before it stay long enough to read. */
    function say(text, isReady = false) {
      clearTimeout(labelTimer);
      if (text === label) return;
      const rest = labelSince + LABEL_STAYS_MS - performance.now();
      if (rest <= 0) setWords(text, isReady);
      else labelTimer = setTimeout(() => setWords(text, isReady), rest);
    }

    function draw() {
      fill.style.clipPath = `inset(0 calc((100% - ${Math.min(NUB, bar.offsetHeight)}px) * ${(1 - shown).toFixed(4)}) 0 0 round 999px)`;
      bar.setAttribute("aria-valuenow", String(Math.round(shown * 100)));
    }

    function tick(now) {
      const dt = last ? Math.min(now - last, 60) : 16;
      last = now;
      const creep = 1 - Math.exp(-(now - step.since) / step.ms);
      const target = step.to >= 1 ? 1 : between(step.from, step.to, creep);
      shown += (target - shown) * (1 - Math.exp(-dt / (step.to >= 1 ? 130 : 210)));
      if (step.to >= 1 && shown > 0.997) shown = 1;
      draw();
      frame = requestAnimationFrame(tick);
    }

    const place = (rect, box) => ({
      left: px(rect.left - box.left), right: px(box.right - rect.right),
      bottom: px(box.bottom - rect.bottom), height: px(rect.height),
    });

    form.append(bar);
    form.classList.add("is-running");
    setWords(words || "Reading the role");
    draw();

    return {
      /** Call once the stop button is in place: the button spreads into the bar. */
      spread() {
        const after = form.getBoundingClientRect();
        if (moves()) {
          const options = { duration: 420, easing: SOFT };
          opening = [
            form.animate([{ height: px(before.height) }, { height: px(after.height) }], options),
            bar.animate([place(start, before), place(bar.getBoundingClientRect(), after)], options),
          ];
        }
        frame = requestAnimationFrame(tick);
      },
      /** A step the server has reached: its words, how full it can get (0 to
       * 1), and about how long it takes. A late step never moves it back. */
      step(text, to, ms) {
        if (to <= step.to) return;
        step = { from: Math.min(shown, step.to), to, ms, since: performance.now() };
        say(text);
      },
      /** The work is done: fill up, say so, and let it be read. */
      async finish(text) {
        step = { ...step, to: 1 };
        clearTimeout(labelTimer);
        setWords(text, true);
        await wait(moves() ? 1050 : 600);
      },
      /** The bar draws in to the button that is there now. `resize` fits the
       * composer to its text again, which it can't do while it is a bar. */
      async leave(resize) {
        clearTimeout(labelTimer);
        cancelAnimationFrame(frame);
        const box = form.getBoundingClientRect();
        const from = place(bar.getBoundingClientRect(), box);
        opening.forEach((move) => move.cancel()); // a refusal can come before it ends
        form.classList.remove("is-running");
        resize();
        if (!moves()) return bar.remove();
        const after = form.getBoundingClientRect();
        const to = place(button.getBoundingClientRect(), after);
        shown = Math.max(shown, 0.02);
        bar.classList.add("is-leaving");
        form.classList.add("is-landing");
        fill.animate([{ clipPath: fill.style.clipPath }, { clipPath: "inset(0 0% 0 0 round 999px)" }], { duration: 260, easing: SOFT, fill: "forwards" });
        form.animate([{ height: px(box.height) }, { height: px(after.height) }], { duration: 380, easing: SOFT });
        const spread = bar.animate([from, to], { duration: 380, easing: SOFT, fill: "forwards" });
        await spread.finished.catch(() => {});
        form.classList.remove("is-landing");
        bar.remove();
      },
    };
  }

  // ===== Placeholders =====
  /** Lines in the shape of an analysis. The real words are written over them
   * from the top down, so they go only where there is something to read. */
  function answerPlaceholder() {
    const part = (heading, lines) => [
      Object.assign(make("b", "sk-heading"), { style: `width:${heading}%` }),
      ...lines.map((width, i) => Object.assign(make("i", i % 3 ? "sk-line" : "sk-line sk-line--first"), { style: `width:${width}%` })),
    ];
    const node = make("div", "sk-answer");
    node.setAttribute("aria-hidden", "true");
    node.append(...part(46, [94, 88, 52, 91, 97, 38, 86, 60]), ...part(42, [92, 95, 47, 89, 64]));
    node.childNodes.forEach((line, i) => line.style.setProperty("--n", i));
    return {
      node,
      /** Real words now reach this far down, in pixels. */
      written(height) { node.style.setProperty("--written", px(height)); },
      async leave() {
        node.classList.add("is-leaving");
        await wait(moves() ? 320 : 0);
        node.remove();
      },
    };
  }

  return { isOn, moves, glideMark, growFrom, runBar, answerPlaceholder };
})();
