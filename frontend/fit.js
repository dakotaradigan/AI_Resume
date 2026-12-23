// The fit graph page (/fit/<id>): loads the saved graph its address names.
import { el, startFitView } from "./fit-view.js";

const $ = (id) => document.getElementById(id);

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
  $("details").replaceChildren(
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
  const view = startFitView(document, body);
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") view.resetView(); });
}
load().catch(() => showMissing("The graph did not load. Please refresh the page."));
