/* Kindling lightbox: every content image link (a[data-lb], written by tools/site_lib.py) opens the full-size file in
 * a floating window over the page instead of a new browser window. No libraries.
 * Keys: Esc closes, Left and Right step through this page's images, Tab stays inside the window. Focus goes back to
 * the image that opened it. Without JavaScript the link simply opens the full file.
 * Test hook: ?lightbox=N on any page opens image N (1-based) on load; it changes nothing else.
 */
(function () {
  var links = [].slice.call(document.querySelectorAll("a[data-lb]"));
  if (!links.length || typeof HTMLDialogElement !== "function") return;

  var d = document.createElement("dialog");
  d.className = "lb";
  d.setAttribute("aria-label", "Image viewer");
  d.innerHTML =
    '<div class="lb-bar"><p class="lb-count" aria-live="polite"></p>' +
    '<a class="lb-open" href="#">Open the full file</a>' +
    '<button type="button" class="lb-close">Close<span aria-hidden="true"> ×</span></button></div>' +
    '<figure class="lb-fig"><div class="lb-stage"><img alt=""></div><figcaption></figcaption></figure>' +
    '<button type="button" class="lb-step lb-prev" aria-label="Previous image"><span aria-hidden="true">‹</span></button>' +
    '<button type="button" class="lb-step lb-next" aria-label="Next image"><span aria-hidden="true">›</span></button>';
  document.body.appendChild(d);
  var img = d.querySelector("img"), cap = d.querySelector("figcaption"), count = d.querySelector(".lb-count");
  var open = d.querySelector(".lb-open"), prev = d.querySelector(".lb-prev"), next = d.querySelector(".lb-next");
  var at = 0, opener = null;

  function caption(a) {
    var fig = a.closest("figure"), t = "";
    if (fig) { var fc = fig.querySelector("figcaption"); if (fc) t = fc.textContent; }
    if (!t) { var i = a.querySelector("img"); t = i ? i.getAttribute("alt") || "" : ""; }
    return t.replace(/\s+/g, " ").trim();
  }
  function show(i) {
    at = (i + links.length) % links.length;
    var a = links[at], th = a.querySelector("img");
    img.src = a.getAttribute("href");
    img.alt = th ? th.getAttribute("alt") || "" : "";
    cap.textContent = caption(a);
    cap.hidden = !cap.textContent;
    open.href = a.getAttribute("href");
    count.textContent = "Image " + (at + 1) + " of " + links.length;
    prev.hidden = next.hidden = links.length < 2;
  }
  function start(i, from) {
    opener = from || links[i];
    show(i);
    d.showModal();
    document.documentElement.classList.add("lb-on");
    d.querySelector(".lb-close").focus();
  }
  function stop() { if (d.open) d.close(); }
  d.addEventListener("close", function () {
    document.documentElement.classList.remove("lb-on");
    img.removeAttribute("src");
    if (opener) opener.focus();
  });
  links.forEach(function (a, i) {
    a.addEventListener("click", function (e) {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // new tab stays a new tab
      e.preventDefault();
      start(i, a);
    });
  });
  d.querySelector(".lb-close").addEventListener("click", stop);
  prev.addEventListener("click", function () { show(at - 1); });
  next.addEventListener("click", function () { show(at + 1); });
  d.addEventListener("click", function (e) { if (e.target === d) stop(); }); // the backdrop
  d.addEventListener("keydown", function (e) {
    if (e.key === "ArrowLeft") { e.preventDefault(); show(at - 1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); show(at + 1); }
    else if (e.key === "Tab") {
      var f = [].slice.call(d.querySelectorAll("a[href],button")).filter(function (x) { return !x.hidden; });
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  var q = /[?&]lightbox=(\d+)/.exec(location.search);
  if (q) start(Math.min(links.length, Math.max(1, +q[1])) - 1);
})();
