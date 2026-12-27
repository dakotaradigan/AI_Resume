// The bouncy fit graph: job requirements tied straight to the work that backs them, on springs.
// Tap one and the things it is tied to line up. Plain canvas, no library.

const LEVEL_STRONG = 3;
const LEVEL_PARTIAL = 2;
const RADIUS = { place: 10, work: 4, need: 8 };
const HUB_RADIUS = 17;
const CAPTIONS = { need: "The job asks for", work: "My work", place: "Where" };

/** A requirement in a few telling words. */
export function shortName(text, max = 44) {
  const lead = /^(we(?:'|’| a)re (?:looking for|seeking|hiring) |hands-on |strong |proven |deep |working |you will |has |an? |the |our |fluency in |knowledge of |experience (?:in|with|building with|of)? ?|own the |managed )/i;
  let name = text.trim();
  while (lead.test(name)) name = name.replace(lead, "");
  // A comma after one word starts a list ("Clear, calm communication"), so the name goes on.
  name = name.split(/(?<= .*),(?!\d)|[;:(]| including | or another | that /)[0].trim().replace(/ experience$/, "");
  if (name.length > max) {
    const part = name.split(/ and | or /)[0];
    name = part.length >= 12 && part.length <= max ? part : `${name.slice(0, max + 1).replace(/\s+\S*$/, "").replace(/(\s+(?:to|and|or|of|for|with|a|the|in|that))+$/i, "")}…`;
  }
  return name.charAt(0).toUpperCase() + name.slice(1);
}

/**
 * Turns scores into ties. `need.evidence[w]` says how well piece of work `w` backs the requirement, 0 to 3.
 * When most of the work at one place backs it (an industry, years in a role), the place itself is the
 * evidence: one tie to the place, not one to each piece. The color is the area that backs it most.
 */
export function weave(data) {
  const at = data.places.map((_, p) => data.works.map((_, w) => w).filter((w) => data.works[w].place === p));
  return data.needs.map(({ evidence }) => {
    const works = evidence.map((_, w) => w).filter((w) => evidence[w] >= LEVEL_PARTIAL).sort((a, b) => evidence[b] - evidence[a]);
    const wholes = at.map((mine, place) => ({ place, of: mine.length, works: works.filter((w) => data.works[w].place === place) }))
      .filter(({ works: backing, of }) => backing.length && (of === 1 || (of >= 5 && backing.length * 3 >= of * 2)))
      .map((whole) => ({ ...whole, level: evidence[whole.works[Math.floor(whole.works.length / 2)]] }))
      .sort((a, b) => b.of - a.of);
    const singles = works.filter((w) => !wholes.some((whole) => whole.place === data.works[w].place));
    const weight = data.areas.map((_, area) => singles.filter((w) => data.works[w].area === area).reduce((sum, w) => sum + (evidence[w] === LEVEL_STRONG ? 3 : 1), 0));
    return { works, wholes, singles, area: wholes.length ? -1 : works.length ? weight.indexOf(Math.max(...weight)) : -1 };
  });
}

/** The same numbers every time, so the graph opens the same way for everyone. */
function seeded(seed) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 4294967296;
  };
}
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const overlaps = (a, b, gap = 2) => a.x0 < b.x1 + gap && a.x1 > b.x0 - gap && a.y0 < b.y1 + gap && a.y1 > b.y0 - gap;

export function createFitGraph(host, data, { onSelect = () => {} } = {}) {
  const canvas = document.createElement("canvas");
  canvas.className = "fg-canvas";
  canvas.setAttribute("aria-hidden", "true");
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const overlay = document.createElement("div");
  overlay.className = "fg-labels";
  overlay.setAttribute("aria-hidden", "true"); // the panel says the same in words
  host.append(canvas, overlay);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

  // ----- Things and ties -----
  const node = (kind, index, area, name, rank, under) => ({ kind, index, area, name, rank, under, r: RADIUS[kind], mass: 1, x: 0, y: 0, vx: 0, vy: 0, home: { x: 0, y: 0 }, base: { x: 0, y: 0 }, glow: 0, wait: 0, seat: "below" });
  const ties = weave(data);
  const scoreOf = (need, work) => data.needs[need].evidence[work];
  const placeOf = (w) => data.works[w].place;
  const crowd = data.places.map((_, p) => data.works.filter((w) => w.place === p).length);
  const backs = data.works.map((_, w) => ties.filter((t) => t.singles.includes(w)).length);
  const places = data.places.map((p, i) => node("place", i, -1, p.name, i ? 1 : 0, p.under));
  // Work that backs more of the job is bigger. Work the job does not ask about stays small and pale.
  const works = data.works.map((w, i) => Object.assign(node("work", i, w.area, w.name, 4 - backs[i] * 0.2), { quiet: !backs[i], spare: false, alone: crowd[w.place] === 1, r: backs[i] ? RADIUS.work + Math.min(6, backs[i]) * 0.6 : 3 }));
  const needs = data.needs.map((n, i) => Object.assign(node("need", i, ties[i].area, shortName(n.text), 2 - n.expected * 0.1), { brief: shortName(n.text, 30) }));
  const leads = works.filter((n) => !n.quiet && !n.alone).sort((a, b) => data.works[b.index].now - data.works[a.index].now || a.rank - b.rank || a.index - b.index).slice(0, 8); // today's work first
  const byKind = { place: places, work: works, need: needs };
  const nodes = [...places, ...works.filter((n) => !n.alone), ...needs]; // a place with one piece of work stands for it
  places[0].r = HUB_RADIUS;
  places.forEach((p, i) => { p.mass = i ? 2 : 6; });

  const links = [];
  const tie = (a, b, level) => links.push({ a, b, level, main: level === 0 || level === LEVEL_STRONG });
  works.forEach((n, i) => { if (!n.alone) tie(n, places[data.works[i].place], 0); }); // level 0: where it was done
  ties.forEach(({ wholes, singles }, i) => {
    wholes.forEach((w) => links.push({ a: needs[i], b: places[w.place], level: w.level, whole: true, main: true }));
    singles.forEach((w) => tie(needs[i], works[w], scoreOf(i, w)));
  });

  nodes.forEach((n) => {
    n.label = document.createElement("span");
    n.label.className = `fg-label fg-label--${n.kind}${n.kind === "need" && ties[n.index].wholes.length ? " is-whole" : ""}`;
    n.label.textContent = n.name;
    if (n.under) n.label.append(Object.assign(document.createElement("small"), { textContent: n.under }));
    overlay.append(n.label);
  });
  const corners = data.areas.map((name, i) => {
    const label = Object.assign(document.createElement("span"), { className: "fg-label fg-label--area", textContent: name });
    label.style.setProperty("--dot", `var(--area-${i})`);
    overlay.append(label);
    return { label, box: null };
  });
  const captions = Object.fromEntries(["need", "place", "work"].map((kind) => {
    const label = Object.assign(document.createElement("span"), { className: "fg-label fg-label--caption" });
    overlay.append(label);
    return [kind, label];
  }));

  function readPaint() {
    const style = getComputedStyle(host);
    const token = (name) => style.getPropertyValue(name).trim();
    paint = { ink: token("--ink"), card: token("--card"), shadow: token("--sun-shadow"), areas: data.areas.map((_, i) => token(`--area-${i}`)) };
  }

  // ----- State -----
  let width = 0;
  let height = 0;
  let insets = { top: 0, bottom: 0, side: 14 };
  let box = { x: 0, y: 0, w: 1, h: 1 };
  let paint = null; // the page's own colors, read from its tokens
  let picked = null; // { kind, index }
  let lit = new Set();
  let lines = []; // in a lined-up view: { a, b, from, to, side }
  let rules = [];
  let rowOrder = [];
  let view = { zoom: 1, x: 0, y: 0 };
  let aim = { zoom: 1, x: 0, y: 0 };
  let stale = true;
  let opened = false;
  let clock = 0;
  let last = 0;
  let turnedAt = 0;
  let raf = 0;
  let held = null;
  let over = null;
  const homes = new Map();
  const isLinedUp = () => Boolean(picked) && picked.kind !== "area";
  const centre = () => ({ x: box.x + box.w / 2, y: box.y + box.h / 2 });
  const toScreen = (p) => {
    const c = centre();
    return { x: c.x + (p.x - c.x) * view.zoom + view.x, y: c.y + (p.y - c.y) * view.zoom + view.y };
  };
  const toWorld = (p) => {
    const c = centre();
    return { x: c.x + (p.x - view.x - c.x) / view.zoom, y: c.y + (p.y - view.y - c.y) / view.zoom };
  };

  // ----- Where everything rests: where I worked in the middle, my work around it, what the job asks for outside -----
  /** Each area gets a corner. Areas that share work share a side, and both sides carry about as many requirements. */
  function corner() {
    const asked = data.areas.map((_, a) => needs.filter((n) => n.area === a).length);
    const across = (a, b) => links.filter((l) => l.level && [l.a.area, l.b.area].sort().join() === [a, b].sort().join()).length;
    const pairs = [[[0, 2], [1, 3]], [[0, 1], [2, 3]], [[0, 3], [2, 1]]];
    const cost = ([l, r]) => Math.abs(asked[l[0]] + asked[l[1]] - asked[r[0]] - asked[r[1]]) - (across(...l) + across(...r)) * 0.5;
    return pairs.sort((a, b) => cost(a) - cost(b))[0];
  }
  const sides = corner();
  let SIDE = [];
  const PLACE_AT = [[0, 0.04], [-0.04, 0.84], [-0.08, -0.88], [0.1, -0.62]]; // the hub, side projects, education, the first employer
  function settle(w, h, seed) {
    const random = seeded(seed);
    const unit = Math.sqrt((w * h) / nodes.filter((n) => !n.spare).length);
    // Try each side both ways up.
    // What nothing backs hangs loose on the side with more room.
    const loose = needs.filter((n) => isLoose(n));
    const asked = sides.map((pair) => needs.filter((n) => pair.includes(n.area)).length);
    const extra = [loose.slice(0, Math.max(0, Math.ceil((asked[1] + loose.length - asked[0]) / 2))), []];
    extra[1] = loose.slice(extra[0].length);
    const stacks = sides.map((pair, i) => ((seed >> i) & 1 ? pair : [...pair].reverse()));
    const at = new Map();
    const columns = [];
    SIDE = [];
    stacks.forEach((pair, i) => {
      const sx = i ? 1 : -1;
      pair.forEach((area, k) => { SIDE[area] = [sx, k ? 1 : -1]; });
      const column = [...pair.map((area) => needs.filter((n) => n.area === area)), extra[i]];
      column.flat().forEach((n, k, all) => at.set(n, [sx, ((k + 0.5) / all.length) * 1.7 - 0.85]));
      columns.push(column);
    });
    // What a whole place backs stands on the line between the places that back it.
    const mids = [0, 0];
    needs.filter((n) => n.area < 0 && !isLoose(n)).forEach((n) => {
      const others = [...new Set(ties[n.index].works.map(placeOf))].map((i) => (PLACE_AT[i] || [0, 0.8])[1]).filter((y) => Math.abs(y) > 0.1);
      const down = others.length ? others.reduce((sum, y) => sum + y, 0) > 0 : mids[0] > mids[1];
      mids[Number(down)] += 1;
      at.set(n, [0, down ? 0.36 + mids[1] * 0.1 : -0.24 - mids[0] * 0.1]);
    });
    const spots = nodes.filter((n) => !n.spare).map((n) => {
      const [sx, sy] = SIDE[n.area] || [0, 0];
      const [ax, ay] = n.kind === "place" ? PLACE_AT[n.index] || [0, 0.8] : n.kind === "need" ? at.get(n) : [sx * 0.4, sy * 0.46];
      const edge = n.kind === "need" && ax ? ax * (w / 2 - Math.min(n.size.w / 2 + 12, w * 0.16)) : ax * w / 2;
      return { n, ax: edge, ay: ay * h / 2, x: edge + (random() - 0.5) * unit, y: ay * h / 2 + (random() - 0.5) * unit, vx: 0, vy: 0 };
    });
    const spot = new Map(spots.map((s) => [s.n, s]));
    const pull = (l) => (l.whole ? 0.05 : l.level === 0 ? 0.03 : l.level === LEVEL_STRONG ? 0.022 : 0.007);
    const springs = links.filter((l) => isDrawn(l)).map((l) => ({ a: l.a, b: l.b, p: spot.get(l.a), q: spot.get(l.b), power: pull(l), length: unit * (l.whole ? 1.7 : l.a.quiet ? 0.8 : l.level === 0 ? 1.3 : 1.1) }));
    const main = [...places, ...needs, ...leads.filter((n) => !n.spare)].map((owner) => ({ s: spot.get(owner), w: owner.size.w / 2, h: (owner.r * 2 + 4 + owner.size.h) / 2, down: (4 + owner.size.h) / 2 }));
    const pairs = main.flatMap((p, i) => main.slice(i + 1).map((q) => [p, q]));
    // Each requirement moves up or down its side to stand level with the work that backs it.
    const level = () => columns.forEach((column) => {
      const mid = (n) => {
        const mine = springs.filter((l) => l.a === n).map((l) => l.q.y);
        return mine.length ? mine.reduce((sum, y) => sum + y, 0) / mine.length : 0;
      };
      column.flatMap((group) => [...group].sort((a, b) => mid(a) - mid(b))).forEach((n, k, all) => {
        const s = spot.get(n);
        s.ay = (((k + 0.5) / all.length) * 1.7 - 0.85) * h / 2;
        s.y = s.ay;
      });
    });
    const inner = w / 2 - Math.max(...needs.map((n) => (ties[n.index].wholes.length ? 0 : n.size.w))) - 14; // work keeps out of the outer names
    const widest = (unit * 1.25) ** 2;
    for (let turn = 0; turn < 220; turn += 1) {
      const heat = 1 - turn / 226;
      if (turn === 45 || turn === 90) level();
      springs.forEach(({ a, b, p, q, power, length }) => {
        const dx = q.x - p.x;
        const dy = q.y - p.y;
        const far = Math.sqrt(dx * dx + dy * dy) || 1;
        const by = ((far - length) / far) * heat * power;
        const share = b.mass / (a.mass + b.mass);
        p.vx += dx * by * share; p.vy += dy * by * share;
        q.vx -= dx * by * (1 - share); q.vy -= dy * by * (1 - share);
      });
      for (let i = 0; i < spots.length; i += 1) {
        const p = spots[i];
        for (let j = i + 1; j < spots.length; j += 1) {
          const q = spots[j];
          const dx = q.x - p.x || 0.01;
          const dy = q.y - p.y || 0.01;
          const square = dx * dx + dy * dy;
          if (square > widest) continue;
          const far = Math.sqrt(square);
          const room = unit * (p.n.mass + q.n.mass > 6 ? 1.1 : 0.82) * (p.n.quiet || q.n.quiet ? 0.7 : 1);
          if (far > room) continue;
          const push = ((room - far) / far) * 0.3;
          p.vx -= dx * push; p.vy -= dy * push;
          q.vx += dx * push; q.vy += dy * push;
        }
      }
      // Main names, each with its mark, stand clear of one another.
      pairs.forEach(([p, q]) => {
        const dx = q.s.x - p.s.x;
        const dy = q.s.y + q.down - p.s.y - p.down;
        const inX = p.w + q.w + 7 - Math.abs(dx);
        const inY = p.h + q.h + 5 - Math.abs(dy);
        if (inX < 0 || inY < 0) return;
        const share = q.s.n.mass / (p.s.n.mass + q.s.n.mass);
        const [axis, gap] = inX < inY ? ["vx", Math.sign(dx || 1) * inX] : ["vy", Math.sign(dy || 1) * inY];
        p.s[axis] -= gap * 0.3 * share;
        q.s[axis] += gap * 0.3 * (1 - share);
      });
      // Keep the space under them free.
      main.forEach(({ s: from }) => {
        const owner = from.n;
        const give = owner.kind === "work" ? 0.2 : owner.kind === "need" && ties[owner.index].wholes.length ? 0.55 : 0.34;
        const wide = owner.size.w / 2 + 6;
        const tall = owner.size.h / 2 + 7;
        const middle = from.y + owner.r + 4 + owner.size.h / 2;
        spots.forEach((s) => {
          const dy = s.y - middle;
          const inY = tall - Math.abs(dy);
          if (inY < 0 || s === from) return;
          const dx = s.x - from.x;
          const inX = wide - Math.abs(dx);
          if (inX < 0) return;
          if (inX < inY) s.vx += Math.sign(dx || 1) * inX * give;
          else s.vy += Math.sign(dy || 1) * inY * give;
        });
      });
      spots.forEach((s) => {
        const need = s.n.kind === "need";
        s.vx += (s.ax - s.x) * (s.n === places[0] ? 0.3 : need ? 0.3 : s.n.kind === "place" ? 0.08 : 0.02) * heat;
        s.vy += (s.ay - s.y) * (s.n === places[0] ? 0.3 : need ? 0.14 : s.n.kind === "place" ? 0.12 : 0.02) * heat;
        s.vx *= 0.58; s.vy *= 0.58;
        const side = s.n.kind === "need" ? Math.min(w / 5, s.n.size.w / 2 + 4) : 16;
        s.x = clamp(s.x + s.vx, -w / 2 + side, w / 2 - side);
        if (s.n.kind === "work" && Math.abs(s.x) > inner) s.x -= (s.x - Math.sign(s.x) * inner) * 0.25;
        s.y = clamp(s.y + s.vy, -h / 2 + 32, h / 2 - (s.n.kind === "need" ? 32 + s.n.size.h * 0.6 : 32));
      });
    }
    return Object.assign(nodes.map((n) => { const { x, y } = spot.get(n.spare ? places[placeOf(n.index)] : n); return { x, y }; }), { side: SIDE });
  }
  /** How many ties cross: fewer is easier to follow. */
  function crossings(spots) {
    const at = new Map(nodes.map((n, i) => [n, spots[i]]));
    const lines = links.filter((l) => l.main && isDrawn(l)).map(({ a, b }) => ({ a, b, p: at.get(a), q: at.get(b) }));
    const turn = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    let count = 0;
    lines.forEach((l, i) => {
      for (let j = i + 1; j < lines.length; j += 1) {
        const m = lines[j];
        if (l.a === m.a || l.b === m.b || l.a === m.b || l.b === m.a) continue;
        if (turn(l.p, l.q, m.p) * turn(l.p, l.q, m.q) < 0 && turn(m.p, m.q, l.p) * turn(m.p, m.q, l.q) < 0) count += 1;
      }
    });
    return count;
  }

  // ----- Lined-up views -----
  const seat = (n, at, side, wait) => {
    Object.assign(n, { base: at, seat: side, wait });
    n.label.style.textAlign = side === "below" ? "" : side === "right" ? "left" : "right";
  };
  const clearWords = () => { rules = []; Object.values(captions).forEach((label) => label.classList.remove("is-shown")); };
  /** A small screen at rest shows shorter names and strong evidence only. The rest waits inside its place until it is tapped. */
  const isTight = () => box.w < 520 || box.h < 360;
  const strong = data.works.map((_, w) => ties.some((t, i) => t.singles.includes(w) && scoreOf(i, w) === LEVEL_STRONG));
  function fitDetail() {
    const tight = isTight();
    needs.forEach((n) => { n.label.textContent = !picked && tight ? n.brief : n.name; });
    works.forEach((n, i) => { n.spare = (n.quiet && placeOf(i) > 0) || (tight && !strong[i]); });
  }
  const isDrawn = ({ a, b, level, whole }) => !a.spare && !b.spare && (whole || level !== LEVEL_PARTIAL || !isTight());
  const isLoose = (n) => n.kind === "need" && !ties[n.index].works.length;
  const allNeeds = needs.map((_, i) => i);

  /** What stands in each row, from the top, and the lines between the rows. */
  function rowsFor({ kind, index }, most) {
    if (kind === "need") { // a tree: the ask, where I did it, the work
      const { works: all } = ties[index];
      const work = all.slice(0, most.work).filter((w) => !works[w].alone);
      const place = [...new Set(all.map(placeOf))];
      return {
        rows: [["need", [index]], ["place", place], ["work", work]], whole: { work: all.length },
        ties: [...place.map((p) => [needs[index], places[p], Math.max(...all.filter((w) => placeOf(w) === p).map((w) => scoreOf(index, w)))]), ...work.map((w) => [places[placeOf(w)], works[w], scoreOf(index, w)])],
      };
    }
    const mine = kind === "work" ? [index] : data.works.map((_, w) => w).filter((w) => placeOf(w) === index);
    const best = (i) => Math.max(...mine.map((w) => scoreOf(i, w)));
    const asked = allNeeds.filter((i) => best(i) >= LEVEL_PARTIAL).sort((a, b) => best(b) - best(a) || data.needs[b].expected - data.needs[a].expected);
    const need = asked.slice(0, most.need);
    const under = kind === "work" ? works[index] : places[index];
    return {
      rows: [["need", need], ...(kind === "work" ? [["work", [index]], ["place", [placeOf(index)]]] : [["place", [index]]])], whole: { need: asked.length },
      ties: [...need.map((i) => [needs[i], under, best(i)]), ...(kind === "work" ? [[works[index], places[placeOf(index)], 0]] : [])],
    };
  }

  /** Lines everything up. A short window gets fewer things: the panel still lists them all. */
  function lineUp() {
    const tries = [[9, 12], [6, 9], [6, 6], [4, 6], [3, 5], [2, 3]].map(([need, work]) => ({ need, work }));
    tries.some((most, i) => setRows(most, i === tries.length - 1));
  }
  function setRows(most, anyway) {
    const pad = 12;
    const wide = box.w >= 620;
    const plan = rowsFor(picked, most);
    const rows = plan.rows.filter(([, list]) => list.length);
    rowOrder = rows.map(([kind]) => kind);
    lines = plan.ties.map(([a, b, level]) => ({ a, b, level }));
    // Keep each thing near what it is tied to in the row above, so no lines cross.
    const order = new Map();
    rows.forEach(([kind, list], r) => {
      const mids = new Map(list.map((i, at) => {
        const above = r ? lines.filter((l) => l.b === byKind[kind][i]).map((l) => order.get(l.a)) : [];
        return [i, above.length ? above.reduce((sum, v) => sum + v, 0) / above.length : at];
      }));
      list.sort((a, b) => mids.get(a) - mids.get(b));
      list.forEach((i, at) => order.set(byKind[kind][i], (at + 0.5) / list.length));
    });

    const across = Math.max(2, Math.min(wide ? 6 : 3, Math.floor(box.w / 112)));
    const bands = rows.map(([kind, indexes]) => {
      const list = indexes.map((i) => byKind[kind][i]);
      const deep = Math.ceil(list.length / across);
      const shelves = [];
      // Deal into shelves in turn, so that a lower shelf sits in the gaps of the one above.
      for (let s = 0; s < deep; s += 1) shelves.push([]);
      list.forEach((n, i) => shelves[i % deep].push(n));
      const level = deep > 1 && shelves[0].length === shelves[1].length;
      return { kind, shelves, shown: list.length, slots: shelves[0].length + (level ? 0.5 : 0) };
    });
    bands.forEach((band) => band.shelves.forEach((shelf) => shelf.forEach((n) => {
      n.label.style.maxWidth = `${Math.floor(Math.min(190, (box.w - pad * 2) / band.slots - 8))}px`;
    })));
    let need = 0;
    bands.forEach((band) => {
      band.heights = band.shelves.map((shelf) => Math.max(...shelf.map((n) => n.r * 2 + 5 + n.label.offsetHeight)));
      band.tall = 18 + band.heights.reduce((sum, v) => sum + v, 0) + (band.shelves.length - 1) * 8;
      need += band.tall;
    });
    if (need + 6 * (bands.length - 1) > box.h && !anyway) return false;
    const gap = clamp((box.h - need) / Math.max(1, bands.length - 1), 4, wide ? 100 : 74);
    let y = box.y + Math.max(0, (box.h - need - gap * (bands.length - 1)) / 2);
    clearWords();
    bands.forEach((band, b) => {
      const caption = captions[band.kind];
      const of = plan.whole[band.kind];
      caption.textContent = `${CAPTIONS[band.kind]}${of > band.shown ? ` (${band.shown} of ${of})` : ""}`;
      caption.style.transform = `translate(${box.x + insets.side}px, ${Math.round(y)}px)`;
      caption.classList.add("is-shown");
      if (b) rules.push(y - gap / 2);
      y += 18;
      band.shelves.forEach((shelf, s) => {
        const slot = (box.w - pad * 2) / band.slots;
        const shift = shelf.length < band.shelves[0].length ? (band.slots - shelf.length) / 2 : (s % 2) * (band.slots % 1);
        const tallest = Math.max(...shelf.map((n) => n.r));
        shelf.forEach((n, i) => seat(n, { x: box.x + pad + slot * (i + 0.5 + shift), y: y + tallest }, "below", b * 0.09 + s * 0.04));
        y += band.heights[s] + 8;
      });
      y += gap - 8;
    });
    lit = new Set(bands.flatMap((band) => band.shelves.flat()));
    return true;
  }

  /** One thing in the middle of a column, and what it is tied to on both sides, grouped by area. */
  function fanOut(fan) {
    // Rather a tighter fan than names cut off at the top and the foot.
    if (!setFan(fan, clamp(box.w * 0.186, 62, 130))) setFan(fan, 50);
  }
  function setFan({ above = [], hub, below = [], items, level }, reach) {
    const column = [...above, hub, ...below];
    rowOrder = column.map((n) => n.kind);
    lines = items.map((n) => ({ a: n, b: hub, side: true, level: level(n) }));
    column.slice(1).forEach((n, i) => lines.push({ a: column[i], b: n, level: LEVEL_STRONG }));
    lit = new Set([...column, ...items]);
    clearWords();
    const c = centre();
    const room = Math.min(230, box.w / 2 - reach - 17);
    items.forEach((n) => { n.label.style.maxWidth = `${Math.floor(room)}px`; });
    column.forEach((n) => { n.label.style.maxWidth = `${Math.floor(Math.max(86, reach * 1.45))}px`; });
    const blocks = column.map((n) => n.r * 2 + 5 + n.label.offsetHeight);
    const space = clamp((box.h - blocks.reduce((sum, v) => sum + v, 0)) / column.length, 12, 34);
    let top = c.y - (blocks.reduce((sum, v) => sum + v, 0) + space * (column.length - 1)) / 2;
    column.forEach((n, i) => { seat(n, { x: c.x, y: top + n.r }, "below", i * 0.05); top += blocks[i] + space; });
    // Two areas to a side, as even as they come. What has no area goes where there is room.
    const count = (areas) => items.filter((n) => areas.includes(n.area)).length;
    const [left, right] = [[[0, 2], [1, 3]], [[0, 1], [2, 3]], [[0, 3], [1, 2]]].sort((a, b) => Math.abs(count(a[0]) - count(a[1])) - Math.abs(count(b[0]) - count(b[1])))[0];
    (count(left) <= count(right) ? left : right).push(-1);
    let fits = true;
    [left, right].forEach((stack, side) => {
      const groups = stack.map((area) => items.filter((n) => n.area === area)).filter((g) => g.length);
      if (!groups.length) return;
      const tall = (n) => Math.max(18, n.label.offsetHeight);
      const total = groups.flat().reduce((sum, n) => sum + tall(n), 0) + groups.length * 22;
      const slots = groups.flat().length + groups.length - 1;
      const gap = clamp((box.h - total) / Math.max(1, slots), 2, 22);
      if (total + gap * slots > box.h) fits = false;
      let y = c.y - (total + gap * slots) / 2;
      groups.forEach((group) => {
        const corner = corners[group[0].area];
        if (corner) corner.at = { x: side ? c.x + reach - 5 : c.x - reach + 5, y, side };
        y += 22;
        group.forEach((n) => {
          const h = tall(n);
          seat(n, { x: c.x + (side ? reach : -reach), y: y + h / 2 }, side ? "right" : "left", 0.05 + ((y - box.y) / box.h) * 0.2);
          y += h + gap;
        });
        y += gap;
      });
    });
    return fits;
  }

  /** Work from several places: a branch for each place, with its work down the line. */
  function branch(index) {
    const ring = needs[index];
    const { works: all } = ties[index];
    const stops = [...new Set(all.map(placeOf))].sort((a, b) => a - b).map((p) => ({ place: places[p], items: all.filter((w) => placeOf(w) === p && !works[w].alone) }));
    rowOrder = ["need", "place", "work"];
    clearWords();
    const wide = Math.min(220, (box.w - 20) / stops.length);
    const left = box.x + (box.w - wide * stops.length) / 2;
    ring.label.style.maxWidth = "220px";
    stops.forEach(({ place, items }) => { [place, ...items.map((w) => works[w])].forEach((n) => { n.label.style.maxWidth = `${Math.floor(wide - 32 - (n === places[0] ? 12 : 0))}px`; }); });
    const head = Math.max(...stops.map(({ place }) => Math.max(place.r * 2, place.label.offsetHeight)));
    const tall = Math.max(...stops.map(({ items }) => items.reduce((sum, w) => sum + Math.max(16, works[w].label.offsetHeight), 0)));
    const most = Math.max(...stops.map(({ items }) => items.length));
    const own = 26 + ring.r * 2 + 5 + ring.label.offsetHeight + 34;
    const gap = clamp((box.h - 8 - own - head - tall) / most, 3, 26);
    const top = box.y + Math.max(0, (box.h - own - head - tall - gap * most) / 2);
    seat(ring, { x: box.x + box.w / 2, y: top + 26 + ring.r }, "below", 0);
    const start = top + own;
    lines = [];
    lit = new Set([ring]);
    stops.forEach(({ place, items }, i) => {
      const x = left + wide * i + Math.min(18, wide / 10);
      lit.add(place);
      seat(place, { x, y: start + head / 2 }, "right", 0.08);
      lines.push({ a: ring, b: place, level: Math.max(0, ...items.map((w) => scoreOf(index, w))) || LEVEL_STRONG });
      let y = start + head + gap;
      items.forEach((w) => {
        const n = works[w];
        const h = Math.max(16, n.label.offsetHeight);
        if (y + h > box.y + box.h) return; // the panel lists them all
        seat(n, { x, y: y + h / 2 }, "right", 0.14 + ((y - box.y) / box.h) * 0.2);
        lit.add(n);
        lines.push({ a: place, b: n, down: true, level: scoreOf(index, w) });
        y += h + gap;
      });
    });
    captions.need.textContent = CAPTIONS.need;
    captions.need.style.transform = `translate(${box.x + insets.side}px, ${Math.round(top + 4)}px)`;
    captions.need.classList.add("is-shown");
  }

  /** Each view in the shape that keeps its lines apart. */
  function follow() {
    const { kind, index } = picked;
    const across = Math.max(2, Math.min(box.w >= 620 ? 6 : 3, Math.floor(box.w / 112)));
    const byBullet = (list) => [...list].sort((a, b) => a - b).map((w) => works[w]).filter((n) => !n.alone);
    if (kind === "need") {
      const { works: all, wholes, singles } = ties[index];
      const whole = wholes.find((w) => w.of > 1);
      const found = [...new Set(all.map(placeOf))].map((p) => places[p]);
      const level = (n) => scoreOf(index, n.index);
      if (whole) { fanOut({ above: [...found.filter((p) => p !== places[whole.place]), needs[index]], hub: places[whole.place], items: byBullet(whole.works), level }); return; }
      if (singles.length > across * 2 || (found.length > 2 && singles.length > across)) {
        if (found.length > 1) branch(index);
        else fanOut({ above: [needs[index]], hub: found[0], items: byBullet(all), level });
        return;
      }
    } else if (kind === "place") {
      const items = byBullet(data.works.map((_, w) => w).filter((w) => placeOf(w) === index));
      if (items.length) { fanOut({ hub: places[index], items, level: () => LEVEL_PARTIAL }); return; }
    } else {
      const asked = needs.filter((_, i) => ties[i].works.includes(index)).sort((a, b) => scoreOf(b.index, index) - scoreOf(a.index, index));
      if (asked.length > across) { fanOut({ hub: works[index], below: [places[placeOf(index)]], items: asked, level: (n) => scoreOf(n.index, index) }); return; }
    }
    lineUp();
  }

  /** An area: move in on its cluster, and keep the hub in sight. */
  function moveIn() {
    const area = picked.index;
    const inside = nodes.filter((n) => n.area === area && !n.spare);
    lit = new Set(inside);
    links.forEach(({ a, b }) => { if (a.area === area) lit.add(b); });
    lines = [];
    clearWords();
    const view = [...inside, places[0]].map((n) => n.home);
    const x0 = Math.min(...view.map((p) => p.x)) - 34;
    const x1 = Math.max(...view.map((p) => p.x)) + 34;
    const y0 = Math.min(...view.map((p) => p.y)) - 34;
    const y1 = Math.max(...view.map((p) => p.y)) + 40;
    const zoom = clamp(Math.min(box.w / (x1 - x0), box.h / (y1 - y0)), 1, 2.6);
    const c = centre();
    aim = { zoom, x: -((x0 + x1) / 2 - c.x) * zoom, y: -((y0 + y1) / 2 - c.y) * zoom };
  }

  function goHome(spots) {
    const c = centre();
    SIDE = spots.side;
    nodes.forEach((n, i) => {
      n.home = { x: c.x + spots[i].x, y: c.y + spots[i].y };
      seat(n, n.home, "below", 0);
    });
  }
  /** Shuffle a few times and keep the layout with the most names in place and the fewest crossed lines. */
  function bestSettle() {
    const worth = new Map([...places.map((n, i) => [n, i ? 2 : 12]), ...needs.map((n) => [n, ties[n.index].wholes.length ? 5 : 3]), ...leads.map((n, i) => [n, i < 4 ? 3 : 1])]);
    const full = [...worth.values()].reduce((sum, v) => sum + v, 0);
    let best = null;
    // A small screen is harder to fill well, and has fewer things to move, so it gets more tries.
    for (let seed = 1; seed <= (isTight() ? 32 : 16); seed += 1) {
      const spots = settle(box.w, box.h, seed);
      goHome(spots);
      placeNames();
      const crossed = crossings(spots);
      const score = [...worth].reduce((sum, [n, v]) => sum + (named.has(n) ? v : 0), 0) - crossed * 0.05 - covered * 6;
      if (!best || score > best.score) best = { spots, score, crossed, seed };
      if (score > full - 3) break;
    }
    return best.spots;
  }

  function arrange() {
    stale = false;
    box = { x: 0, y: insets.top, w: width, h: Math.max(120, height - insets.top - insets.bottom) };
    nodes.forEach((n) => { n.label.style.maxWidth = ""; });
    fitDetail();
    corners.forEach((corner) => { corner.at = null; });
    const measure = () => nodes.forEach((n) => { n.size = { w: n.label.offsetWidth, h: n.label.offsetHeight }; });
    const measureCorners = () => corners.forEach((corner) => {
      corner.label.classList.toggle("is-beside", Boolean(corner.at));
      corner.size = { w: corner.label.offsetWidth, h: corner.label.offsetHeight };
    });
    if (!isLinedUp()) {
      measure();
      measureCorners();
      const key = [box.w, box.h, places[0].size.w, needs[0].size.w].map(Math.round).join();
      if (!homes.has(key)) homes.set(key, bestSettle());
      goHome(homes.get(key));
      lit = new Set();
      lines = [];
      clearWords();
      if (picked) moveIn();
    } else {
      if (!opened) {
        measure();
        goHome(settle(box.w, box.h, 1));
      }
      nodes.forEach((n) => seat(n, n.home, "below", 0));
      follow();
    }
    measureCorners();
    measure();
    if (!opened) {
      opened = true;
      const c = centre();
      const random = seeded(3);
      nodes.forEach((n) => { n.x = c.x + (random() - 0.5) * 30; n.y = c.y + (random() - 0.5) * 30; });
      if (calm.matches) nodes.forEach((n) => { n.x = n.base.x; n.y = n.base.y; });
    }
    if (calm.matches) {
      nodes.forEach((n) => { n.x = n.base.x; n.y = n.base.y; n.vx = 0; n.vy = 0; });
      view = { ...aim };
    }
    placeNames();
  }

  // ----- Names: the most telling first, and never one on top of another -----
  const seatOffset = (n, side, gap = 4) => {
    const r = n.r + gap;
    if (side === "above") return { x: -n.size.w / 2, y: -r - n.size.h };
    if (side === "right") return { x: r + 3, y: -n.size.h / 2 };
    if (side === "left") return { x: -r - 3 - n.size.w, y: -n.size.h / 2 };
    return { x: -n.size.w / 2, y: r };
  };
  let named = new Set();
  let covered = 0; // rings under the hub's name
  function placeNames() {
    if (isLinedUp()) {
      named = new Set(lit);
      corners.forEach((corner) => {
        const { at, size } = corner;
        const x0 = at && clamp(at.side ? at.x : at.x - size.w, box.x + 12, box.x + box.w - 12 - size.w);
        corner.box = at ? { x0, y0: at.y, x1: x0 + size.w, y1: at.y + size.h } : null;
      });
      return;
    }
    const goal = { ...aim };
    const c = centre();
    const spot = (n) => ({ x: c.x + (n.base.x - c.x) * goal.zoom + goal.x, y: c.y + (n.base.y - c.y) * goal.zoom + goal.y });
    const taken = [];
    corners.forEach((corner, i) => {
      const [sx, sy] = SIDE[i];
      const { w, h } = corner.size;
      const show = goal.zoom < 1.15 || picked?.index === i;
      const x0 = sx < 0 ? box.x + insets.side : box.x + box.w - insets.side - w;
      const y0 = sy < 0 ? box.y + 4 : box.y + box.h - 6 - h;
      corner.box = show ? { x0, y0, x1: x0 + w, y1: y0 + h } : null;
      if (show) taken.push(corner.box);
    });
    const spots = new Map(nodes.map((n) => [n, spot(n)]));
    const inView = (b) => b.x0 >= box.x + 3 && b.x1 <= box.x + box.w - 3 && b.y0 >= box.y + 1 && b.y1 <= box.y + box.h - 1;
    named = new Set();
    const list = picked ? [...lit] : nodes.filter((n) => !n.spare);
    const rank = (n) => (picked && n.area === picked.index ? -4 : 0) + (leads.includes(n) ? 2 + leads.indexOf(n) * 0.01 : n.rank);
    const heavies = new Set([...places, ...needs, ...leads]);
    const most = picked ? 40 : Math.round((box.w * box.h * goal.zoom * goal.zoom) / 6500);
    [...list].sort((a, b) => rank(a) - rank(b)).forEach((n) => {
      if (named.size >= most) return;
      const at = spots.get(n);
      if (!inView({ x0: at.x, x1: at.x, y0: at.y, y1: at.y })) return;
      const heavy = heavies.has(n) || Boolean(picked);
      for (const side of [n.seat, "below", "above", "right", "left"]) {
        const off = seatOffset(n, side);
        const b = { x0: at.x + off.x, y0: at.y + off.y, x1: at.x + off.x + n.size.w, y1: at.y + off.y + n.size.h };
        if (!inView(b) || taken.some((t) => overlaps(t, b, 5))) continue;
        const blocks = list.filter((o) => {
          if (o === n || (heavy && o.quiet && !picked)) return false;
          const p = spots.get(o);
          return overlaps({ x0: p.x - o.r, y0: p.y - o.r, x1: p.x + o.r, y1: p.y + o.r }, b, heavy ? -1 : 1);
        });
        if (n === places[0]) covered = blocks.filter((o) => o.kind !== "work").length;
        if (blocks.length > (n === places[0] ? 99 : heavy ? 1 : 0) || (!picked && n !== places[0] && blocks.some((o) => o.kind !== "work"))) continue;
        n.seat = side;
        n.label.style.textAlign = side === "right" ? "left" : side === "left" ? "right" : "";
        named.add(n);
        taken.push(b);
        break;
      }
    });
  }

  // ----- Springs -----
  function spring(dt) {
    const pace = isLinedUp() ? 62 : 24;
    const drag = isLinedUp() ? 7.2 : 4.8;
    nodes.forEach((n) => { n.fx = 0; n.fy = 0; });
    links.forEach(({ a, b, main }) => {
      const k = main ? 22 : 7;
      const dx = (b.x - b.base.x) - (a.x - a.base.x);
      const dy = (b.y - b.base.y) - (a.y - a.base.y);
      a.fx += dx * k; a.fy += dy * k;
      b.fx -= dx * k; b.fy -= dy * k;
    });
    nodes.forEach((n, i) => {
      if (held?.node === n) return;
      if (n.wait > 0) { n.wait -= dt; return; }
      const sway = calm.matches ? 0 : isLinedUp() ? 0.7 : 2.4;
      const bx = n.base.x + Math.sin(clock * 0.7 + i * 2.1) * sway;
      const by = n.base.y + Math.cos(clock * 0.6 + i * 1.3) * sway;
      n.vx += ((bx - n.x) * pace + n.fx / n.mass - n.vx * drag) * dt;
      n.vy += ((by - n.y) * pace + n.fy / n.mass - n.vy * drag) * dt;
      n.x += n.vx * dt;
      n.y += n.vy * dt;
    });
  }
  /** A small shove away from a point, felt less with distance. */
  function shove(from, power) {
    if (calm.matches) return;
    nodes.forEach((n) => {
      const dx = n.x - from.x;
      const dy = n.y - from.y;
      const far = Math.hypot(dx, dy) || 1;
      const push = power / (1 + far / 60);
      n.vx += (dx / far) * push;
      n.vy += (dy / far) * push;
    });
  }

  // ----- Drawing: paint dots on the slope, with the site's one sun (hard shadows, down and left) -----
  const hue = (n) => (n.area < 0 ? paint.ink : paint.areas[n.area]);
  function moon(x, y, r, level, color) {
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7);
    ctx.fillStyle = level === LEVEL_STRONG ? color : paint.card;
    ctx.fill();
    ctx.fillStyle = color;
    if (level === 2) { ctx.beginPath(); ctx.arc(x, y, r, Math.PI / 2, Math.PI * 1.5); ctx.fill(); }
    if (level === 1) {
      ctx.beginPath(); ctx.arc(x, y, r, Math.PI / 2, Math.PI * 1.5);
      ctx.ellipse(x, y, r * 0.62, r, 0, Math.PI * 1.5, Math.PI / 2, true); ctx.fill();
    }
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = color;
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.stroke();
  }
  const diamondPath = (x, y, size) => { ctx.beginPath(); ctx.moveTo(x, y - size); ctx.lineTo(x + size, y); ctx.lineTo(x, y + size); ctx.lineTo(x - size, y); ctx.closePath(); };
  function drawNode(n) {
    const p = toScreen(n);
    const on = lit.size ? lit.has(n) : !n.spare;
    if (n.spare && !on && n.glow < 0.02) return;
    n.glow += ((on ? 1 : 0) - n.glow) * 0.16;
    if (calm.matches) n.glow = on ? 1 : 0;
    const hot = held?.node === n || over === n;
    const faint = n.quiet && !lit.size && !hot;
    const r = n.r * (1 + (view.zoom - 1) * 0.18) * (hot ? 1.25 : 1);
    const round = n.kind === "need";
    const alpha = ((n.spare ? 0 : 0.07) + n.glow * (n.spare ? 1 : 0.93)) * (faint ? 0.45 : 1);
    if (n.glow > 0.4 && !faint) {
      const drop = n.kind === "place" ? 3.5 : 2.6;
      ctx.globalAlpha = n.glow;
      ctx.fillStyle = paint.shadow;
      if (round) { ctx.beginPath(); ctx.arc(p.x - drop, p.y + drop, r, 0, 7); } else diamondPath(p.x - drop, p.y + drop, r);
      ctx.fill();
    }
    ctx.globalAlpha = alpha;
    if (n.kind === "need") moon(p.x, p.y, r, data.needs[n.index].level, hue(n));
    else {
      diamondPath(p.x, p.y, r);
      ctx.fillStyle = hue(n);
      ctx.fill();
      if (n.kind === "place") {
        diamondPath(p.x, p.y, r * 0.42);
        ctx.fillStyle = paint.card;
        ctx.fill();
      }
    }
    if (picked && picked.kind === n.kind && picked.index === n.index) {
      ctx.globalAlpha = 0.7; ctx.lineWidth = 1.2; ctx.strokeStyle = paint.ink;
      ctx.beginPath(); ctx.arc(p.x, p.y, r + 6, 0, 7); ctx.stroke();
    }
  }

  /** The curve of one line in a lined-up view, from under a name to the top of the next row. */
  function curve({ a, b, side, down }) {
    if (down) {
      const [from, to] = [{ x: a.x, y: a.y + a.r + 4 }, { x: b.x, y: b.y - b.r - 2 }];
      return [from, { x: from.x, y: from.y + (to.y - from.y) / 3 }, { x: to.x, y: to.y - (to.y - from.y) / 3 }, to];
    }
    if (side) {
      const way = a.x < b.x ? 1 : -1;
      const from = { x: b.x - way * (b.r + 2), y: b.y };
      const to = { x: a.x + way * (a.r + 3), y: a.y };
      const mid = from.x + (to.x - from.x) * 0.9;
      return [from, { x: mid, y: from.y }, { x: mid, y: to.y }, to];
    }
    const from = { x: a.x, y: a.y + a.r + (a.seat === "below" ? 7 + a.size.h : 4) };
    const to = { x: b.x, y: b.y - b.r - 4 };
    const bend = Math.max(10, (to.y - from.y) * 0.5);
    return [from, { x: from.x, y: from.y + bend }, { x: to.x, y: to.y - bend }, to];
  }
  const along = ([p, q, r, s], t) => {
    const u = 1 - t;
    const mix = (k) => u * u * u * p[k] + 3 * u * u * t * q[k] + 3 * u * t * t * r[k] + t * t * t * s[k];
    return { x: mix("x"), y: mix("y") };
  };
  const rowOf = (n) => rowOrder.indexOf(n.kind);

  function draw() {
    const scale = canvas.width / width;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.lineCap = "round";

    const lined = isLinedUp();
    const since = clock - turnedAt;
    const hot = held?.node || over;
    links.forEach((link) => {
      const { a, b, level, whole } = link;
      if (!isDrawn(link)) return;
      // Ink says where I did it. Color says what the job asks for: heavier is stronger evidence.
      let alpha = whole ? 0.7 : level === 0 ? (a.quiet ? 0.12 : 0.22) : level === LEVEL_STRONG ? 0.8 : 0.34;
      if (lined) alpha = 0.03;
      else if (picked) alpha = a.area === picked.index && lit.has(b) ? Math.min(0.95, alpha * 1.3) : 0.03;
      if (hot && !lined && (a === hot || b === hot)) alpha = 0.95;
      const p = toScreen(a);
      const q = toScreen(b);
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = level ? hue(a) : paint.ink;
      ctx.lineWidth = whole ? 2.4 : level === LEVEL_STRONG ? 1.4 : 0.9;
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
    });
    if (lined) {
      const enter = calm.matches ? 1 : clamp((since - 0.18) / 0.4, 0, 1);
      ctx.strokeStyle = paint.ink; ctx.lineWidth = 0.7;
      rules.forEach((y) => { ctx.globalAlpha = 0.18 * enter; ctx.beginPath(); ctx.moveTo(box.x + insets.side, y); ctx.lineTo(box.x + box.w - insets.side, y); ctx.stroke(); });
      const wave = (since * 0.95) % (rowOrder.length + 0.6);
      lines.forEach((line) => {
        const pts = curve(line);
        ctx.globalAlpha = enter * 0.7;
        ctx.strokeStyle = paint.ink;
        ctx.lineWidth = line.level === LEVEL_STRONG ? 1.9 : 1;
        ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y);
        ctx.bezierCurveTo(pts[1].x, pts[1].y, pts[2].x, pts[2].y, pts[3].x, pts[3].y); ctx.stroke();
        if (calm.matches || since < 0.7) return;
        const start = line.side ? rowOf(line.b) : rowOf(line.a);
        const t = (wave - start) / (line.side ? 1.2 : Math.max(1, rowOf(line.b) - start));
        if (t <= 0 || t >= 1) return;
        const spot = along(pts, t);
        ctx.globalAlpha = Math.sin(t * Math.PI);
        ctx.fillStyle = hue(line.a);
        ctx.beginPath(); ctx.arc(spot.x, spot.y, 3, 0, 7); ctx.fill();
      });
    }
    [...works.filter((n) => !n.alone), ...needs, ...places].forEach(drawNode);
    ctx.globalAlpha = 1;

    const ready = calm.matches || since > 0.24;
    nodes.forEach((n) => {
      const show = (named.has(n) && ready) || (!lined && n === hot);
      if (show !== n.isShown) { n.isShown = show; n.label.classList.toggle("is-shown", show); }
      if (!show) return;
      const p = toScreen(n);
      const off = seatOffset(n, n.seat, lined && n.seat === "below" ? 5 : 4);
      n.label.style.transform = `translate(${(p.x + off.x).toFixed(1)}px, ${(p.y + off.y).toFixed(1)}px)`;
    });
    corners.forEach((corner) => {
      const show = Boolean(corner.box) && ready;
      corner.label.classList.toggle("is-shown", show);
      if (show) corner.label.style.transform = `translate(${corner.box.x0}px, ${corner.box.y0}px)`;
    });
  }

  function frame(now) {
    raf = 0;
    const gone = clamp((now - (last || now)) / 1000, 0, 0.05) || 1 / 60;
    last = now;
    clock += gone;
    if (stale) arrange();
    const steps = Math.max(1, Math.round(gone * 120));
    if (!calm.matches || held) for (let i = 0; i < steps; i += 1) spring(gone / steps);
    const ease = calm.matches ? 1 : 1 - Math.exp(-gone * 9);
    if (!held?.moving) ["zoom", "x", "y"].forEach((k) => { view[k] += (aim[k] - view[k]) * ease; });
    draw();
    wake();
  }
  const resting = () => calm.matches && !held && !stale && nodes.every((n) => Math.hypot(n.vx, n.vy) < 1 && Math.hypot(n.x - n.base.x, n.y - n.base.y) < 0.5);
  function wake() { if (!raf && !resting()) raf = requestAnimationFrame(frame); }
  function redraw() { if (!raf) raf = requestAnimationFrame(frame); }

  // ----- Touch, mouse and wheel -----
  const pointers = new Map();
  let pinch = null;
  const at = (event) => { const b = canvas.getBoundingClientRect(); return { x: event.clientX - b.x, y: event.clientY - b.y }; };
  const inside = (p, b, gap = 6) => b && p.x >= b.x0 - gap && p.x <= b.x1 + gap && p.y >= b.y0 - gap && p.y <= b.y1 + gap;
  function hit(p, reach = 20) {
    const live = nodes.filter((n) => (isLinedUp() ? lit.has(n) : !n.spare));
    const near = live.map((n) => { const s = toScreen(n); return { n, far: Math.hypot(s.x - p.x, s.y - p.y) - n.r }; }).sort((a, b) => a.far - b.far)[0];
    if (near && near.far < 8) return near.n;
    const word = live.find((n) => {
      if (!n.isShown) return false;
      const s = toScreen(n);
      const off = seatOffset(n, n.seat);
      return inside(p, { x0: s.x + off.x, y0: s.y + off.y, x1: s.x + off.x + n.size.w, y1: s.y + off.y + n.size.h }, 3);
    });
    if (word) return word;
    if (corners.some((c) => inside(p, c.box, 4))) return null; // the area's name was meant
    return near && near.far < reach ? near.n : null;
  }
  function limit() {
    const w = Math.max(0, (box.w * aim.zoom - box.w) / 2 + 40 * (aim.zoom - 1));
    const h = Math.max(0, (box.h * aim.zoom - box.h) / 2 + 40 * (aim.zoom - 1));
    aim.x = clamp(aim.x, -w, w);
    aim.y = clamp(aim.y, -h, h);
  }
  function onDown(event) {
    canvas.setPointerCapture?.(event.pointerId);
    pointers.set(event.pointerId, at(event));
    if (pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      pinch = { far: Math.hypot(p.x - q.x, p.y - q.y), zoom: view.zoom, mid: toWorld({ x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }) };
      held = null;
      return;
    }
    if (pointers.size > 2) return;
    const p = at(event);
    const target = hit(p);
    held = { node: null, target, start: p, last: p, time: event.timeStamp, from: { ...view }, moving: false, tap: true };
    redraw();
  }
  function onMove(event) {
    const p = at(event);
    if (!pointers.has(event.pointerId)) {
      if (event.pointerType !== "mouse") return;
      const next = hit(p, 12);
      const corner = !next && corners.some((c) => inside(p, c.box));
      canvas.style.cursor = next || corner ? "pointer" : "grab";
      if (next !== over) { over = next; redraw(); }
      return;
    }
    pointers.set(event.pointerId, p);
    if (pinch && pointers.size >= 2) {
      if (isLinedUp()) return;
      const [a, b] = [...pointers.values()];
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      const zoom = clamp((pinch.zoom * Math.hypot(a.x - b.x, a.y - b.y)) / pinch.far, 0.85, 3);
      const c = centre();
      aim = { zoom, x: mid.x - c.x - (pinch.mid.x - c.x) * zoom, y: mid.y - c.y - (pinch.mid.y - c.y) * zoom };
      view = { ...aim };
      placeNames();
      redraw();
      return;
    }
    if (!held) return;
    if (held.tap && Math.hypot(p.x - held.start.x, p.y - held.start.y) > 7) { held.tap = false; held.node = held.target; held.moving = !held.node; }
    if (held.tap) return;
    if (held.node) {
      const n = held.node;
      const was = { x: n.x, y: n.y };
      Object.assign(n, toWorld(p));
      const gone = Math.max(8, event.timeStamp - held.time) / 1000;
      n.vx = clamp((n.x - was.x) / gone, -900, 900);
      n.vy = clamp((n.y - was.y) / gone, -900, 900);
      held.time = event.timeStamp;
    } else {
      // Empty sky: pull the whole graph. Let go and it springs back.
      const slack = isLinedUp() ? 0.25 : 1;
      view.x = held.from.x + (p.x - held.start.x) * slack;
      view.y = held.from.y + (p.y - held.start.y) * slack;
    }
    redraw();
  }
  function onUp(event) {
    pointers.delete(event.pointerId);
    if (pinch) {
      if (pointers.size < 2) {
        pinch = null;
        if (aim.zoom < 1.08) aim = { zoom: 1, x: 0, y: 0 };
        limit();
        placeNames();
      }
      held = null;
      redraw();
      return;
    }
    if (!held) return;
    const { tap, target, moving, start } = held;
    held = null;
    if (moving && !isLinedUp()) {
      aim.x = view.x; aim.y = view.y;
      limit();
      placeNames();
    }
    redraw();
    if (!tap || event.type === "pointercancel") return;
    const corner = target ? -1 : corners.findIndex((c) => inside(start, c.box, 10));
    if (target) select(target.kind, target.index);
    else if (corner >= 0) select("area", corner);
    else if (picked) resetView();
    else if (aim.zoom > 1) { aim = { zoom: 1, x: 0, y: 0 }; placeNames(); }
  }
  function onWheel(event) {
    event.preventDefault();
    if (isLinedUp()) return;
    const p = at(event);
    const spot = toWorld(p);
    const c = centre();
    const zoom = clamp(aim.zoom * Math.exp(-event.deltaY * 0.0016), 1, 3);
    aim = { zoom, x: p.x - c.x - (spot.x - c.x) * zoom, y: p.y - c.y - (spot.y - c.y) * zoom };
    if (zoom === 1) aim = { zoom: 1, x: 0, y: 0 };
    limit();
    placeNames();
    redraw();
  }
  const onLeave = () => { if (over) { over = null; redraw(); } };
  canvas.addEventListener("pointerdown", onDown);
  canvas.addEventListener("pointermove", onMove);
  canvas.addEventListener("pointerup", onUp);
  canvas.addEventListener("pointercancel", onUp);
  canvas.addEventListener("pointerleave", onLeave);
  canvas.addEventListener("wheel", onWheel, { passive: false });

  // ----- Choosing -----
  function turnTo(next) {
    const from = next && byKind[next.kind]?.[next.index];
    picked = next;
    over = null;
    aim = { zoom: 1, x: 0, y: 0 };
    turnedAt = clock;
    if (from) shove(from, 150);
    onSelect(next?.kind || null, next?.index);
    stale = true;
    redraw();
  }
  const select = (kind, index) => turnTo({ kind, index });
  const resetView = () => { if (picked || aim.zoom !== 1) turnTo(null); };

  function resize() {
    const b = host.getBoundingClientRect();
    if (!b.width || !b.height) return;
    width = b.width;
    height = b.height;
    const scale = Math.min(3, window.devicePixelRatio || 1);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    stale = true;
    // A new size empties the canvas: fill it before the next paint, or the graph blinks.
    if (opened) { arrange(); draw(); }
    redraw();
  }
  const watcher = new ResizeObserver(resize);
  watcher.observe(host);
  readPaint();
  resize();
  // Names are measured, so measure again once the site's fonts are in.
  document.fonts?.ready.then(() => { stale = true; redraw(); });

  return {
    select,
    resetView,
    setInsets(next) {
      if (next.top === insets.top && next.bottom === insets.bottom && next.side === insets.side) return;
      insets = next;
      stale = true;
      redraw();
    },
    destroy() {
      cancelAnimationFrame(raf);
      watcher.disconnect();
      canvas.remove();
      overlay.remove();
    },
  };
}
