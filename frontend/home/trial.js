// Trial only, not for main: three versions of the home page to compare, picked
// by ?idea= in the address (see home/trial-flag.js).
//   1  the page as it is, with plain names in place of the catchy ones
//   2  one screen: a line that says what the site is, and three plain doors
//   3  one screen: the site as a resume-style outline
// It runs before the site's own scripts, so they find the page already changed.
(function () {
  var root = document.documentElement;
  var idea = root.dataset.idea;
  if (!idea) return;

  var CAREER = "My career, year by year";
  var AGENTS = "Connect your AI";
  var CONTACT = "Contact me";

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  /** The small arrow the site's round buttons use. */
  function arrow() {
    return document.querySelector(".header-resume .icon").cloneNode(true);
  }

  function rename(selector, from, to) {
    document.querySelectorAll(selector).forEach(function (node) {
      if (node.textContent.trim() === from) node.textContent = to;
    });
  }

  try {
  // ===== Plain names, in every version =====
  rename(".section-heading", "Explore my work your way", "On this site");
  rename(".tile h3, .page-title", "Roll back time", CAREER);
  rename(".tile h3", "Bring your own AI", AGENTS);
  rename(".page-title", "Built for humans and agents", AGENTS);
  rename(".tile h3, .page-title, .text-link", "Let\u2019s talk", CONTACT);

  if (idea !== "1") {
    var headline = document.getElementById("headline");
    var doors = document.querySelector(".doors");
    var foot = document.querySelector(".hero-foot");

    headline.after(element("p", "hero-line", "A resume you can talk to."));
    foot.querySelector(".scroll-cue").remove();

    if (idea === "2") {
      var list = element("ul");
      [["#career", CAREER], ["#work", "AI I build at work"], ["#fit", "See how I fit a role"]].forEach(function (door) {
        var link = element("a", "", door[1]);
        link.href = door[0];
        link.append(arrow());
        var item = element("li");
        item.append(link);
        list.append(item);
      });
      doors.classList.add("doors--plain");
      doors.setAttribute("aria-label", "Start here");
      doors.replaceChildren(list);

      var more = element("nav", "hero-more");
      more.setAttribute("aria-label", "More");
      [["#agents", AGENTS], ["#contact", CONTACT]].forEach(function (door) {
        var link = element("a", "", door[1]);
        link.href = door[0];
        more.append(link);
      });
      foot.append(more);
    }

    if (idea === "3") {
      doors.classList.add("outline");
      doors.setAttribute("aria-label", "On this site");
      doors.replaceChildren.apply(doors, [
        ["#career", "Experience", "Year by year, 2016 to 2026"],
        ["#work", "Projects", "AI agents and side projects"],
        ["#fit", "Job fit", "Match a job description"],
        ["#agents", "AI agents", "Connect your own AI"],
        ["#contact", "Contact", "Email or LinkedIn"],
      ].map(function (row) {
        var link = element("a", "outline-row");
        link.href = row[0];
        // The space keeps the two apart when a screen reader reads the link.
        link.append(element("span", "outline-label", row[1]), " ", element("span", "outline-item", row[2]), arrow());
        return link;
      }));
    }
  }

  } finally {
    // Whatever happens, the home page must show.
    root.setAttribute("data-trial-ready", "");
  }
})();
