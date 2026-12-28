// Trial only, not for main: ?idea=1, 2 or 3 in the address picks a version of
// the home page to compare. Runs in the head, so the page never shows the
// current version first. home/trial.js makes the changes.
(function () {
  var idea = new URLSearchParams(window.location.search).get("idea");
  if (/^[123]$/.test(idea || "")) document.documentElement.dataset.idea = idea;
})();
