/* Kindling site navigation: one bar across every space (Home, Blog, Engine, Development, Discovery, Thought leadership).
 *
 * BEFORE PUBLISHING: set ENABLED to false, or delete this file. Pages work without it:
 * the bar disappears, the space offsets drop to zero, and cross-space links (elements with
 * data-space) stay as plain text, so nothing points at a page that is not published.
 * data-path names a page inside the space (default: the space home); data-hash an anchor.
 */
(function () {
  var ENABLED = true;
  if (!ENABLED) return;

  var me = document.currentScript;
  var root = me.src.replace(/shared\/sitenav\.js(\?.*)?$/, "");
  var SPACES = [
    { id: "home", path: "index.html", label: "Kindling" },
    { id: "engine", path: "blog/index.html", label: "Blog" },
    { id: "works", path: "engine/index.html", label: "Engine" },
    { id: "dev", path: "dev-dashboard.html", label: "Development" },
    { id: "discovery", path: "discovery/index.html", label: "Discovery" },
    { id: "thought", path: "thought.html", label: "Thought leadership" }
  ];
  var here = location.href.split("#")[0].split("?")[0];
  function isCurrent(s) {
    var url = root + s.path;
    // Blog holds the posts; Engine holds How Kindling works (engine.html), Look development and Game dev areas.
    if (s.id === "engine") return here.indexOf(root + "blog/") === 0;
    if (s.id === "works") return here === root + "engine.html" || ["engine/", "areas/"].some(function (d) { return here.indexOf(root + d) === 0; });
    if (s.id === "discovery") return here.indexOf(root + "discovery/") === 0;
    if (s.id === "dev") return here === url || here === root + "dev-builds.html";
    return here === url || (s.id === "home" && here === root);
  }

  // Looks come from shared/site.css (.ksn). Only the offset lives here, so it goes away with the bar.
  var style = document.createElement("style");
  style.textContent = ":root{--sitenav-h:48px}body{padding-top:48px}@media print{body{padding-top:0}}";
  document.head.appendChild(style);

  var nav = document.createElement("nav");
  nav.className = "ksn";
  nav.setAttribute("aria-label", "Kindling spaces");
  var main = document.getElementById("main-content") || document.querySelector("main") || document.body;
  if (!main.id) main.id = "main-content";
  var html = "";
  var home = SPACES[0];
  html += '<a class="home" href="' + root + home.path + '"' + (isCurrent(home) ? ' aria-current="page"' : "") + ">" + home.label + "</a>";
  html += '<div class="sp">';
  SPACES.slice(1).forEach(function (s) {
    html += '<a href="' + root + s.path + '"' + (isCurrent(s) ? ' aria-current="page"' : "") + ">" + s.label + "</a>";
  });
  html += "</div>";
  nav.innerHTML = html;
  var skip = document.querySelector("body > .skip");
  document.body.insertBefore(nav, skip ? skip.nextSibling : document.body.firstChild);
  document.documentElement.classList.add("has-sitenav");

  // Cross-space links in page content become links only while the site nav is on.
  var byId = {};
  SPACES.forEach(function (s) { byId[s.id] = root + s.path; });
  document.querySelectorAll("[data-space]").forEach(function (el) {
    var t = byId[el.getAttribute("data-space")];
    var p = el.getAttribute("data-path");
    if (p) t = root + p;
    if (t) el.setAttribute("href", t + (el.getAttribute("data-hash") || ""));
  });
})();
