/* Dashboard v2 front end: plain JavaScript, no build step. Data from /api/*, live updates from /api/stream. */
"use strict";
var STATUS = null, TABS = {}, state = {filter: null};

function E(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
function code(s) { return E(s).replace(/`([^`]+)`/g, "<code>$1</code>"); }
function chip(k, kind, word) {
  var s = STATUS && STATUS[kind || "work"] && STATUS[kind || "work"][k];
  if (!s) return '<span class="st sh-dashed ink-slate">' + E(word || k) + "</span>";
  return '<span class="st sh-' + s.shape + " ink-" + s.ink + '">' + E(word || s.word) + "</span>";
}
/* provenance on hover: every number says where it came from (file, when it changed, when it was read) */
function prov(p) {
  if (!p || !p.length) return "";
  var more = 0;
  if (p.length > 4) {  /* the split queue is ~90 files: show the three changed last */
    more = p.length - 3;
    p = p.slice().sort(function (a, b) { return (b.mtime || "").localeCompare(a.mtime || ""); }).slice(0, 3);
  }
  var t = p.map(function (x) { return x.file + " (changed " + (x.mtime || "?") + ", read " + x.read_at + ")"; }).join("\n") + (more ? "\nand " + more + " more files" : "");
  return ' data-prov title="From ' + E(t) + '"';
}
function blocked(t, name) {
  return '<div class="blocked-tile" role="status"><b>Blocked: ' + E(name || t.source) + "</b> " + E(t.reason) + "</div>";
}
function section(id, title, t, body, cnt) {
  var h = '<section id="' + id + '"><h2' + (t && t.prov ? prov(t.prov) : "") + ">" + E(title) + (cnt != null ? ' <span class="cnt">' + cnt + "</span>" : "") + "</h2>";
  return h + (t && t.blocked ? blocked(t, title) : body(t)) + "</section>";
}
function getJSON(url) { return fetch(url, {cache: "no-store"}).then(function (r) { return r.json(); }); }

/* ---------- Section 1: Track development ---------- */
var WORDS = {active: "In progress", ready: "Ready", blocked: "Waiting on a task", steven: "Waiting on Steven", review: "Done, to accept", done: "Done", parked: "Parked"};
var STEP_WORDS = {not_started: ["ready", "Not started"], in_progress: ["active", "In progress"], awaiting_acceptance: ["review", "To accept"], accepted: ["done", "Accepted"], report_filed: ["review", "Report filed"]};

function renderDev(d) {
  var el = document.getElementById("tab-dev");
  if (d.blocked) { el.innerHTML = blocked(d, "Track development"); return; }
  var h = "";
  var c = d.counts;
  if (c.blocked) h += blocked(c, "Counts");
  else {
    h += '<div class="counts seven"' + prov(c.prov) + ">" + d.order.map(function (k) {
      return '<div class="' + (k === "steven" ? "steven" : "") + '"><b>' + c.counts[k] + "</b><span>" + WORDS[k] + "</span></div>";
    }).join("") + "</div>";
    h += '<div class="statebar" role="img" aria-label="Tasks by state"' + prov(c.prov) + ">" + d.order.map(function (k) {
      return c.counts[k] ? '<span class="k-' + k + '" style="flex:' + c.counts[k] + '" title="' + WORDS[k] + ": " + c.counts[k] + '"></span>' : "";
    }).join("") + "</div>";
  }
  h += section("needs", "Needs Steven", d.needs, function (n) {
    var s = "";
    if (n.todo.length) s += '<h3 class="nsub">Steven\'s to-do (queue)</h3><ul class="needs ntodo">' + n.todo.map(function (t, i) {
      return '<li class="todo"><span class="n">' + (i + 1) + '</span><span><b class="tk">' + E(t.kind) + "</b> " + code(t.what) + "</span><em>Why you: " + code(t.why) + "</em></li>";
    }).join("") + "</ul>";
    s += '<h3 class="nsub">Tasks awaiting approval or acceptance <span class="cnt">' + n.tasks.length + '</span></h3><ul class="needs">' + n.tasks.map(function (t) {
      return '<li><span class="n"><a href="#T' + E(t.id) + '" data-task="' + E(t.id) + '">T' + E(t.id) + "</a></span><span>" + E(t.title) + " " + chip(t.k) + "</span><em>" + code(t.status) + "</em></li>";
    }).join("") + "</ul>";
    s += '<h3 class="nsub">Open decisions</h3>' + (n.decisions.blocked ? blocked(n.decisions, "Open decisions") :
      (n.decisions.length ? '<ul class="needs">' + n.decisions.map(function (x) { return "<li><span>" + code(x.what || x.title || JSON.stringify(x)) + "</span><em>" + code(x.why || "") + "</em></li>"; }).join("") + "</ul>" : '<p class="small">None open.</p>'));
    s += '<h3 class="nsub">Watcher to-dos <span class="cnt">' + (n.watcher.blocked ? "?" : n.watcher.length) + "</span></h3>" + (n.watcher.blocked ? blocked(n.watcher, "Watcher to-dos") :
      '<ul class="needs">' + n.watcher.map(function (t) { return "<li><span class=\"n\">" + E(t.ts.slice(0, 10)) + "</span><span>" + code(t.action) + "</span><em>Why you: " + code(t.why) + (t.cost ? "; waiting costs: " + code(t.cost) : "") + "</em></li>"; }).join("") + "</ul>");
    return s;
  }, d.needs.blocked ? null : d.needs.tasks.length + d.needs.todo.length + (d.needs.watcher.length || 0));
  h += section("experiments", "Experiments", d.experiments, function (x) {
    return '<ul class="exps">' + x.items.map(function (e) {
      return '<li class="xp"><div class="xh"><b>' + E(e.e) + "</b>" + chip(e.k) + "</div><h3>" + E(e.name) + '</h3><p class="o">' + E(e.owner || "owner not set") +
        '; <a href="#T' + E(e.task) + '" data-task="' + E(e.task) + '">task ' + E(e.task) + "</a></p>" +
        (e.waits ? '<p class="done-when"><b>Waits on:</b> ' + code(e.waits) + "</p>" : "") + "</li>";
    }).join("") + "</ul>";
  });
  h += section("build", "Engine build order", d.steps, function (s) {
    return '<p class="small">State from <code>step.status</code> events; "Report filed" means a report is in <code>reports/</code> but no status event says where it stands.</p><ol class="steps">' + s.items.map(function (x) {
      var w = STEP_WORDS[x.state] || ["blocked", x.state];
      var files = (x.evidence ? [x.evidence] : []).concat(x.reports.map(function (r) { return "reports/" + r; }));
      files = files.filter(function (f, i) { return files.indexOf(f) === i; });
      return "<li><span><b>" + E(x.id + ". " + x.name) + '</b><span class="small">' + (files.length ? files.map(E).join(", ") : "no report") + "</span></span>" + chip(w[0], "work", w[1]) + "</li>";
    }).join("") + "</ol>";
  });
  h += section("standards", "Standards", d.standards, function (s) {
    return '<div class="tablewrap"><table class="t"><thead><tr><th>#</th><th>Standard</th><th>State</th></tr></thead><tbody>' + s.items.map(function (x) {
      return '<tr><td class="num">' + E(x.id) + "</td><td>" + E(x.name) + "</td><td>" + E(x.state) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
  });
  h += section("alltasks", "All tasks", d.tasks, function (t) {
    var f = '<div class="filters" role="group" aria-label="Filter by state">' + d.order.map(function (k) {
      var n = t.items.filter(function (x) { return x.k === k; }).length;
      return n ? '<button type="button" data-k="' + k + '" aria-pressed="' + (state.filter === k) + '">' + chip(k) + " <b>" + n + "</b></button>" : "";
    }).join("") + "</div>";
    return f + '<div class="tablewrap"><table class="t" id="tasks"><thead><tr><th>ID</th><th>Task</th><th>State</th><th>Status line</th></tr></thead><tbody>' + t.items.map(function (x) {
      return '<tr class="clk" id="T' + E(x.id) + '" data-task="' + E(x.id) + '" data-k="' + x.k + '"' + (state.filter && state.filter !== x.k ? " hidden" : "") + '><td class="num">T' + E(x.id) + "</td><td>" + E(x.title) + "</td><td>" + chip(x.k) + '</td><td class="stl">' + code(x.status) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
  }, d.tasks.blocked ? null : d.tasks.items.length);
  h += section("decisions", "Latest decisions", d.decisions, function (x) {
    return '<ul class="dec">' + x.items.map(function (s) { return "<li>" + code(s.slice(0, 420)) + "</li>"; }).join("") + "</ul>";
  });
  el.innerHTML = h;
}

function openTask(id) {
  getJSON("/api/task/" + encodeURIComponent(id)).then(function (r) {
    var b = document.getElementById("detail-body");
    if (r.blocked) b.innerHTML = blocked(r, "Task " + id);
    else {
      var t = r.task;
      b.innerHTML = "<h2" + prov(r.prov) + ">T" + E(t.id) + ". " + E(t.title) + " " + chip(t.k) + "</h2><p><b>Status:</b> " + code(t.status) + "</p>" +
        (t.notes ? "<h3>Claude Code notes</h3><pre>" + E(t.notes) + "</pre>" : "") + "<details><summary>Whole task</summary><pre>" + E(t.body) + "</pre></details>";
    }
    document.getElementById("detail").showModal();
  });
}

/* ---------- tabs, live updates ---------- */
TABS.dev = {url: "/api/dev", render: renderDev, sources: ["queue", "events", "config", "reports"]};
TABS.morning = {placeholder: "Morning review is part 2 of task 59: built after part 1's evidence passes."};
TABS.engine = {placeholder: "Track and run the engine is part 3 of task 59: built after part 2."};

function current() { var h = location.hash.replace("#", ""); return TABS[h] ? h : "dev"; }
function load(name) {
  var t = TABS[name], el = document.getElementById("tab-" + name);
  if (t.placeholder) { el.innerHTML = '<p class="placeholder">' + E(t.placeholder) + "</p>"; return Promise.resolve(); }
  return getJSON(t.url).then(function (d) { t.render(d); }).catch(function (e) {
    el.innerHTML = blocked({source: "server", reason: "the dashboard server did not answer: " + e}, "Server");
  });
}
function show() {
  var name = current();
  Object.keys(TABS).forEach(function (k) {
    document.getElementById("tab-" + k).hidden = k !== name;
    var a = document.querySelector('.tabs a[data-tab="' + k + '"]');
    if (k === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  return load(name);
}
function stamp(msg, stale) { var l = document.getElementById("live"); l.textContent = msg; l.classList.toggle("stale", !!stale); }

document.addEventListener("click", function (ev) {
  var b = ev.target.closest(".filters button");
  if (b) { state.filter = state.filter === b.dataset.k ? null : b.dataset.k; load("dev"); return; }
  var t = ev.target.closest("[data-task]");
  if (t) { ev.preventDefault(); openTask(t.dataset.task); }
});
window.addEventListener("hashchange", function () { if (TABS[location.hash.slice(1)]) show(); });

getJSON("/shared/status.json").then(function (s) { STATUS = s; }).catch(function () { STATUS = {}; }).then(function () {
  show().then(function () { stamp("Live from the local engine repo. Updated " + new Date().toLocaleTimeString() + "."); });
  var es = new EventSource("/api/stream");
  es.addEventListener("change", function (m) {
    var changed = JSON.parse(m.data), name = current(), t = TABS[name];
    if (t.sources && t.sources.some(function (s) { return changed.indexOf(s) >= 0; })) {
      load(name).then(function () {
        stamp("Live. " + changed.join(", ") + " changed; updated " + new Date().toLocaleTimeString() + ".");
        document.getElementById("tab-" + name).classList.remove("flash"); void document.body.offsetWidth;
        document.getElementById("tab-" + name).classList.add("flash");
      });
    }
  });
  es.onerror = function () { stamp("Lost the live connection to the dashboard server; retrying…", true); };
  es.onopen = function () { stamp("Live from the local engine repo. Connected " + new Date().toLocaleTimeString() + "."); };
});
