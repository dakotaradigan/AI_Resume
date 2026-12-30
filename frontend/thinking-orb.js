// Vanilla adapter for the thinking-orbs engine (vendor/thinking-orbs.js,
// MIT — Jakub Antalik). The upstream package ships a React component; this
// site has no React, so this file reimplements that wrapper's behavior in
// plain JS: a per-orb rAF loop on a shared clock, paused when offscreen or
// on hidden tabs, and a static frame under prefers-reduced-motion.
//
// API: createThinkingOrb(state) -> canvas element (or null when the engine
// is unavailable). Removal from the DOM stops its loop.

(function () {
  "use strict";

  // The size in CSS pixels, and the engine's preset for an orb this small.
  const SIZE = 20;
  const LABELS = { searching: "Searching…", solving: "Solving…" };

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function createThinkingOrb(state) {
    if (typeof ThinkingOrbs === "undefined") return null;
    const { MODE_DRAWS, resolvePreset } = ThinkingOrbs;

    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", LABELS[state] || "Thinking…");
    canvas.style.width = SIZE + "px";
    canvas.style.height = SIZE + "px";
    canvas.style.display = "block";

    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(SIZE * dpr);
    canvas.height = Math.round(SIZE * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    const { mode, speed, opts } = resolvePreset(state, SIZE);
    const draw = MODE_DRAWS[mode];

    const frame = (tSec) => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, SIZE, SIZE);
      draw(ctx, SIZE, tSec, false, opts); // false: dark ink, for a light page
    };

    if (reducedMotion.matches) {
      frame(0.6);
      return canvas;
    }

    let raf = 0;
    let running = false;
    const loop = () => {
      // Self-cleanup: the collapse() path just removes the element.
      if (!canvas.isConnected && started) {
        stop();
        io?.disconnect();
        document.removeEventListener("visibilitychange", onVis);
        return;
      }
      frame((performance.now() / 1000) * speed);
      if (running) raf = requestAnimationFrame(loop);
    };
    const start = () => {
      if (running) return;
      running = true;
      raf = requestAnimationFrame(loop);
    };
    const stop = () => {
      running = false;
      cancelAnimationFrame(raf);
    };

    // First frame immediately, even before visibility is known.
    frame((performance.now() / 1000) * speed);
    let started = false;

    // Pause offscreen and on hidden tabs — free when not visible.
    let visible = true;
    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(([entry]) => {
            visible = entry.isIntersecting;
            started = true;
            if (visible && document.visibilityState !== "hidden") start();
            else stop();
          })
        : null;
    io?.observe(canvas);
    const onVis = () => {
      if (document.visibilityState === "hidden") stop();
      else if (visible) start();
    };
    document.addEventListener("visibilitychange", onVis);
    if (!io) {
      started = true;
      start();
    }

    return canvas;
  }

  window.createThinkingOrb = createThinkingOrb;
})();
