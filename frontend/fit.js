// The fit graph page (/fit/<id>): loads one saved graph and says in words what
// the picture shows. fit-graph.js draws it.
import { createFitGraph, shortName, weave } from "./fit-graph.js";

const $ = (id) => document.getElementById(id);
const details = $("details");

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(props).forEach(([key, value]) => {
    if (key === "text") node.textContent = value;
    else if (key === "onclick") node.addEventListener("click", value);
    else node.setAttribute(key, value);
  });
  node.append(...children.filter(Boolean));
  return node;
}

/** The page for one saved graph, as GET /api/fit/<id> returns it. */
function startPage(data) {
  const { places, works, needs, areas, levels, parts } = data;
  const ties = weave(data);
  let graph = null;

  const wear = (area) => (area === undefined || area < 0 ? {} : { style: `color: var(--area-${area})` });
  const moon = (level, area) => el("span", { class: "moon", "data-level": level, "aria-hidden": "true", ...wear(area) });
  const diamond = (area) => el("span", { class: "diamond", "aria-hidden": "true", ...wear(area) });
  const dot = (area) => el("span", { class: "dot", "aria-hidden": "true", style: `--dot: var(--area-${area})` });
  const levelName = (level) => (level === 0 ? "Not documented" : `${levels[level]} evidence`);
  const indexes = (list, keep = () => true) => list.map((_, i) => i).filter((i) => keep(list[i], i));
  const needName = (i, max) => shortName(needs[i].text, max);

  const chipParts = {
    place: (i) => [diamond(), places[i].name],
    area: (i) => [dot(i), areas[i]],
    need: (i) => [moon(needs[i].level, ties[i].area), needName(i)],
  };
  /** A titled row of chips, or nothing. */
  const row = (title, kind, list, wrap = false) => (list.length ? [
    el("p", { class: "lead", text: title }),
    el("div", { class: wrap ? "chips chips--wrap" : "chips" }, list.map((i) => {
      const pieces = chipParts[kind](i);
      const text = pieces.pop();
      return el("button", { class: "chip", type: "button", onclick: () => graph?.select(kind, i) }, [...pieces, el("span", { text })]);
    })),
  ] : []);
  /** The words of a bullet that speak to the requirement: it starts at the clause that shares the most with it. */
  function telling(text, ask) {
    const stems = (words) => new Set((words.toLowerCase().match(/[a-z]{4,}|ai|sql|llm|rag|mcp/g) || []).map((w) => w.slice(0, 6)));
    const asked = stems(ask);
    const clauses = text.split(/(?<=[;:])\s+/);
    const shared = clauses.map((c) => [...stems(c)].filter((w) => asked.has(w)).length);
    const best = shared.indexOf(Math.max(...shared));
    return best > 0 && shared[best] > shared[0] ? `… ${clauses.slice(best).join(" ")}` : text;
  }
  /** Pieces of work, each with the resume's own words. */
  const proof = (title, list, ask) => (list.length ? [
    el("p", { class: "lead", text: title }),
    el("div", { class: "list" }, list.map((i) => el("button", { class: "top", type: "button", onclick: () => graph?.select("work", i) }, [
      diamond(works[i].area), el("span", {}, [el("span", { text: works[i].name }), el("small", { text: works[i].text === works[i].name ? works[i].at : ask ? telling(works[i].text, ask) : works[i].text })]),
    ]))),
  ] : []);

  // Strongest evidence first: the order the arrows step through.
  const order = indexes(needs).sort((a, b) => needs[b].expected - needs[a].expected);
  const step = (from, by) => graph?.select("need", order[(from + by + order.length) % order.length]);
  const steps = (at, { back = true } = {}) => el("div", { class: "steps" }, [
    el("button", { type: "button", "aria-label": "Previous requirement", text: "‹", onclick: () => step(Math.max(at, 0), -1) }),
    el("button", { type: "button", "aria-label": "Next requirement", text: "›", onclick: () => step(at, 1) }),
    back ? el("button", { type: "button", "aria-label": "Back to the whole graph", text: "×", onclick: () => graph?.resetView() }) : null,
  ]);
  const bar = (tag, at, options) => el("div", { class: "bar" }, [el("span", { class: "tag" }, tag), steps(at, options)]);
  const total = needs.length;
  const backedBy = (list) => order.filter((i) => ties[i].works.some((w) => list.includes(w)));
  const inPlace = (index) => indexes(works, (w) => w.place === index);

  function overview() {
    return [
      bar([`${total} job requirements`], -1, { back: false }),
      el("dl", { class: "parts tally" }, [3, 2, 1, 0].map((level) => [level, needs.filter((n) => n.level === level).length]).filter(([, n]) => n)
        .map(([level, n]) => el("div", {}, [el("dt", { text: levels[level] }), el("dd", {}, [moon(level), el("span", { text: n })])]))),
      el("p", { text: "Rings are what the job asks for. A fuller ring means stronger evidence. Each line goes to work that backs it. A bigger diamond backs more of the job." }),
      el("p", { class: "lead", text: "Follow one to my work" }),
      el("div", { class: "list" }, order.map((i) => el("button", { type: "button", onclick: () => graph?.select("need", i) }, [
        moon(needs[i].level, ties[i].area), el("span", { text: needName(i) }), el("span", { class: "sr", text: levelName(needs[i].level) }),
      ]))),
      ...row("Where the work was done", "place", indexes(places)),
      ...row("Areas", "area", indexes(areas), true),
      data.expires ? el("p", { class: "note", text: `This link works until ${new Date(`${data.expires}T12:00:00`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}.` }) : null,
      el("p", { class: "note", text: "Drag anything and let go. Tap it to line up its path. Jev, a scoring model, rated each requirement against my resume and against each piece of work. A line means it found partial or strong evidence." }),
    ];
  }

  function need(index) {
    const item = needs[index];
    const tie = ties[index];
    return [
      bar([moon(item.level, tie.area), el("span", { text: levelName(item.level) })], order.indexOf(index)),
      el("h2", { text: item.text }),
      ...(tie.wholes.length ? [
        el("p", { class: "lead", text: "Backed by where I worked" }),
        el("div", { class: "list" }, tie.wholes.map(({ place: p, works: backing, of }) => el("button", { class: "top", type: "button", onclick: () => graph?.select("place", p) }, [
          diamond(), el("span", {}, [el("span", { text: places[p].name }), el("small", { text: of === 1 ? works[backing[0]].at : `${backing.length === of ? `All ${of} pieces` : `${backing.length} of my ${of} pieces`} of work here` })]),
        ]))),
      ] : []),
      ...proof(tie.wholes.length ? "Also" : "My work behind it", tie.singles, item.text),
      tie.works.length ? null : el("p", { class: "note", text: item.level ? "No single piece of work shows this. The scores below are for whole parts of my resume." : "My resume does not show this." }),
      el("p", { class: "lead", text: "Evidence by part of the resume" }),
      el("dl", { class: "parts" }, item.sources.map((level, i) => el("div", {}, [
        el("dt", { text: parts[i] }), el("dd", {}, [moon(level), el("span", { text: level ? levels[level] : "None" })]),
      ]))),
    ];
  }

  function work(index) {
    const item = works[index];
    const asked = backedBy([index]);
    return [
      bar([diamond(item.area), el("span", { text: places[item.place].name })], -1),
      el("h2", { text: item.name }),
      el("p", { class: "note", text: item.at }),
      item.text === item.name ? null : el("p", { text: item.text }),
      ...row(`Backs ${asked.length} of ${total} requirements`, "need", asked),
      ...row("Where", "place", [item.place]),
    ];
  }

  function place(index) {
    const item = places[index];
    return [
      bar([diamond(), el("span", { text: item.kind })], -1),
      el("h2", { text: item.name }),
      item.about ? el("p", { text: item.about }) : null,
      item.roles.length ? el("ul", { class: "list" }, item.roles.map((r) => el("li", {}, [el("span", { text: r.title }), el("time", { text: r.when })]))) : null,
      ...row(`Backs ${backedBy(inPlace(index)).length} of ${total} requirements`, "need", backedBy(inPlace(index))),
      ...proof("What I did here", inPlace(index)),
    ];
  }

  function area(index) {
    return [
      bar([dot(index), areas[index]], -1),
      ...row("The job asks for", "need", order.filter((i) => ties[i].area === index)),
      ...proof("My work here", indexes(works, (w) => w.area === index).sort((a, b) => backedBy([b]).length - backedBy([a]).length)),
    ];
  }

  function show(kind, index) {
    $("window").classList.toggle("is-lined", Boolean(kind));
    $("page").classList.toggle("is-following", Boolean(kind));
    details.replaceChildren(...({ need, work, place, area }[kind]?.(index) || overview()).filter(Boolean));
    details.scrollTop = 0;
    fit();
  }
  /** The graph keeps clear of the title, whatever its height. */
  function fit() {
    const title = $("title").offsetHeight;
    const side = parseFloat(getComputedStyle($("title")).paddingLeft);
    graph?.setInsets(title ? { top: title - 6, bottom: 4, side } : { top: 12, bottom: 12, side });
  }
  new ResizeObserver(fit).observe($("title"));

  graph = createFitGraph($("map"), data, { onSelect: show });
  show(null);
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") graph?.resetView(); });
}

/** Phones get the system's share sheet; the rest copy the link. */
async function share() {
  if (navigator.share) {
    await navigator.share({ title: document.title, url: location.href }).catch(() => {}); // closed by the visitor
    return;
  }
  const said = await navigator.clipboard.writeText(location.href).then(() => "Link copied", () => "Copy the address above");
  $("share").textContent = said;
  setTimeout(() => { $("share").textContent = "Share"; }, 2500);
}

function showMissing(message) {
  $("role").textContent = "No graph here";
  details.replaceChildren(
    el("p", { text: message }),
    el("div", { class: "chips chips--wrap" }, [
      el("a", { class: "chip", href: "/", text: "Go to my site" }),
      el("a", { class: "chip", href: "/#chat", text: "Compare a role again" }),
    ]),
  );
}

async function load() {
  const response = await fetch(`/api${location.pathname}`);
  const body = await response.json();
  if (!response.ok) return showMissing(body.detail);
  $("role").textContent = body.role;
  $("sample-badge").hidden = !body.sample;
  $("share").hidden = false;
  $("share").addEventListener("click", share);
  startPage(body);
}
load().catch(() => showMissing("The graph did not load. Please refresh the page."));
