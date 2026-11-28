/* Kindling Blog: relative dates and the tag filter on the blog index. Pages work without it: dates stay exact, and
 * each filter is a link to its tag page. The built pages hold exact dates only, so a rebuild never changes with the day.
 */
(function () {
  var DAY = 864e5, now = new Date(), today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  function rel(iso) {
    var p = iso.split("-"), d = Math.round((today - Date.UTC(+p[0], p[1] - 1, +p[2])) / DAY);
    if (d < 0) return null;
    if (d === 0) return "Today";
    if (d === 1) return "Yesterday";
    if (d < 7) return d + " days ago";
    if (d < 14) return "Last week";
    if (d < 28) return Math.floor(d / 7) + " weeks ago";
    return null; // older: keep the exact date
  }
  document.querySelectorAll("time[data-rel]").forEach(function (t) {
    var r = rel(t.getAttribute("datetime"));
    if (!r) return;
    // The article date line shows both; cards show the relative date with the exact one in the title.
    t.textContent = t.closest(".art-date") ? r + ", " + t.getAttribute("title") : r;
  });

  var nav = document.querySelector(".bfilt[data-live]");
  if (!nav) return;
  var cards = [].slice.call(document.querySelectorAll(".bgrid .card")), empty = document.querySelector("#articles .empty");
  var chips = [].slice.call(nav.querySelectorAll("a[data-tag]"));
  function apply(tag) {
    var n = 0;
    cards.forEach(function (c) {
      var on = !tag || (" " + c.getAttribute("data-tags") + " ").indexOf(" " + tag + " ") >= 0;
      c.hidden = !on;
      if (on) n++;
    });
    if (empty) empty.hidden = n > 0;
    chips.forEach(function (a) {
      a.removeAttribute("aria-current");
      a.setAttribute("aria-pressed", a.getAttribute("data-tag") === tag ? "true" : "false");
    });
  }
  chips.forEach(function (a) {
    a.setAttribute("role", "button");
    a.addEventListener("click", function (e) {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      var tag = a.getAttribute("data-tag");
      apply(tag);
      history.replaceState(null, "", tag ? "#tag-" + tag : location.pathname);
    });
  });
  var m = /^#tag-(.+)$/.exec(location.hash);
  apply(m ? m[1] : "");
})();
