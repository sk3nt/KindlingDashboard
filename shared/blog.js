/* Kindling Blog: relative dates and the tag filter on the blog index. Pages work without it: dates stay exact, and
 * each filter is a link to its tag page. The built pages hold exact dates only, so a rebuild never changes with the day.
 */
(function () {
  // A title clip loops on its own, unless the reader has asked for less motion: then it waits for the play button.
  if (matchMedia("(prefers-reduced-motion: reduce)").matches)
    document.querySelectorAll("video[data-hero]").forEach(function (v) { v.removeAttribute("autoplay"); v.pause(); });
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

/* Run 6 (2026-11-29): persona cards, card videos, the condensed post header, old index anchors. All optional: without
 * scripts the cards show on hover and focus (CSS), covers stay still images, and the header simply does not appear. */
(function () {
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Old anchors of the blog index (#more, #g-look, #g-areas, #g-how) moved to the Engine page: forward the hash.
  if (location.hash) {
    var old = document.querySelector(".bmoved a[id='" + location.hash.slice(1).replace(/'/g, "") + "']");
    if (old) location.replace(old.href);
  }

  // Narrow screens: the team folds into one summary row (the details element starts open, so no script means open).
  var team = document.querySelector(".personas .pteam");
  if (team) {
    var mq = matchMedia("(max-width: 1499px)");
    var fold = function () { team.open = !mq.matches; };
    fold();
    (mq.addEventListener ? mq.addEventListener("change", fold) : mq.addListener(fold));
  }

  // Persona strip: hover or focus shows a card (CSS); a tap or click pins it; Esc closes and returns focus.
  var pps = [].slice.call(document.querySelectorAll(".personas .pp"));
  function closeAll(except) {
    pps.forEach(function (li) {
      if (li === except) return;
      li.classList.remove("is-open");
      li.querySelector(".pbtn").setAttribute("aria-expanded", "false");
    });
  }
  pps.forEach(function (li) {
    var b = li.querySelector(".pbtn");
    b.addEventListener("click", function () {
      var on = !li.classList.contains("is-open");
      closeAll(li);
      li.classList.toggle("is-open", on);
      b.setAttribute("aria-expanded", on ? "true" : "false");
    });
  });
  if (pps.length) {
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      var a = document.activeElement, li = a && a.closest && a.closest(".pp");
      closeAll();
      if (li) { li.classList.add("quiet"); li.querySelector(".pbtn").focus(); }
    });
    document.addEventListener("focusin", function (e) {
      pps.forEach(function (li) { if (!li.contains(e.target)) li.classList.remove("quiet"); });
    });
    document.addEventListener("click", function (e) { if (!e.target.closest(".personas")) closeAll(); });
  }

  // Card covers with a video: hovering the cover plays it muted. Nothing loads before that (preload none, src set on
  // first hover). Touch: a tap opens the post. Reduced motion: never plays.
  if (!reduce && matchMedia("(hover: hover)").matches) {
    document.querySelectorAll(".card.has-video .cov").forEach(function (cov) {
      var v = cov.querySelector("video"), card = cov.closest(".card");
      cov.addEventListener("mouseenter", function () {
        if (!v.getAttribute("src")) v.setAttribute("src", v.getAttribute("data-src"));
        var p = v.play();
        if (p && p.then) p.then(function () { card.classList.add("playing"); }, function () {});
        else card.classList.add("playing");
      });
      cov.addEventListener("mouseleave", function () {
        v.pause();
        try { v.currentTime = 0; } catch (err) {}
        card.classList.remove("playing");
      });
    });
  }

  // Condensed header on posts: appears once the post title has scrolled away; shows the post title, the section being
  // read, and a link back to the top. It sits under the site bar, never over it.
  var bar = document.querySelector(".psticky"), h1 = document.querySelector(".band h1");
  if (!bar || !h1 || !("IntersectionObserver" in window)) return;
  var sec = bar.querySelector(".pst-s");
  bar.hidden = false;
  new IntersectionObserver(function (es) {
    var gone = !es[0].isIntersecting && es[0].boundingClientRect.top < 0;
    bar.classList.toggle("on", gone);
    bar.setAttribute("aria-hidden", gone ? "false" : "true");
  }).observe(h1);
  var heads = [].slice.call(document.querySelectorAll("main section[id] > h2"));
  function current() {
    var top = Math.max(bar.getBoundingClientRect().bottom + 24, innerHeight * 0.35), name = "";
    heads.forEach(function (h) { if (h.getBoundingClientRect().top <= top) name = h.textContent; });
    sec.textContent = name;
  }
  var io = new IntersectionObserver(current, { rootMargin: "0px 0px -60% 0px", threshold: [0, 1] });
  heads.forEach(function (h) { io.observe(h); });
  addEventListener("scroll", function () { if (bar.classList.contains("on")) current(); }, { passive: true });
  bar.querySelector(".pst-top").addEventListener("click", function (e) {
    e.preventDefault();
    scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
    h1.setAttribute("tabindex", "-1");
    h1.focus({ preventScroll: true });
  });
})();
