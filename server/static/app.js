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

/* ---------- Steven's levers: token kept for this browser session only ---------- */
var LEVERS = null;
function token() { try { return sessionStorage.getItem("kindling-steven-token") || ""; } catch (e) { return ""; } }
function setToken(v) { try { sessionStorage.setItem("kindling-steven-token", v); } catch (e) {} }
function leverBox() {
  if (LEVERS && !LEVERS.on) return blocked({source: "levers", reason: LEVERS.reason}, "Steven-only writes");
  return '<div class="levers"><label>Steven token (this browser session only) <input type="password" id="tok" autocomplete="off" value="' + E(token()) + '"></label>' +
    '<span class="small">Kept in this tab until you close it; checked by the server on every click.</span></div>';
}
function post(url, body) {
  var t = (document.getElementById("tok") || {}).value || token();
  if (t) setToken(t);
  var h = {"Content-Type": "application/json"};
  if (t) h[LEVERS ? LEVERS.header : "X-Kindling-Steven-Token"] = t;
  return fetch(url, {method: "POST", headers: h, body: JSON.stringify(body)}).then(function (r) { return r.json(); });
}
function said(el, r) {
  el.innerHTML = r.refused ? '<b class="no">' + E(r.refused) + "</b>" : '<b class="yes">Saved.</b> ' + E(r.queue ? r.queue.line + " (" + r.queue.file + ")" : (r.written || "event " + r.event_id));
}

/* ---------- Section 2: Morning review ---------- */
function renderMorning(d) {
  var el = document.getElementById("tab-morning");
  if (d.blocked) { el.innerHTML = blocked(d, "Morning review"); return; }
  var h = '<p class="lede-s">Last night means ' + E(d.window.why) + ": " + E(d.window.start.replace("T", " ")) + " to " + E(d.window.end.replace("T", " ")) + ".</p>";
  h += section("nightbuild", "Last night's build", d.night, function (n) {
    var c = n.commits, s = '<div class="tablewrap"><table class="t"><tbody>' + ["main", "main-snapshot", "kindling/work"].map(function (k) {
      var v = c[k]; return "<tr><th>" + E(k) + "</th><td>" + (v && v.blocked ? blocked(v, k) : "<code>" + E((v || "").slice(0, 7)) + "</code> " + E((v || "").slice(8))) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
    var b = n.build;
    if (b.blocked) return s + blocked(b, "Build");
    s += "<h3>Player build " + E(b.id) + " " + chip(b.status === "passed" ? "proven" : "dead", "result", "Build " + b.status) + " " + chip(b.smoke === "pass" ? "proven" : "dead", "result", "Smoke " + b.smoke) + "</h3>";
    if (!b.fresh) s += '<div class="blocked-tile"><b>No build last night.</b> The latest build is from ' + E((b.started_at || "?").slice(0, 16).replace("T", " ")) + " (work commit " + E(b.work_commit) + ").</div>";
    s += '<p class="small">' + b.checks.map(E).join("; ") + "</p>";
    if (b.folder) s += '<p><a class="play" href="file:///' + E(b.folder.replace(/\\/g, "/")) + '">Play: open the build folder</a> <button type="button" class="copy" data-copy="' + E(b.folder) + '">Copy path</button> <span class="small">The dashboard never launches the game; start the player from the folder.</span></p>';
    return s;
  });
  h += section("changes", "What changed overnight", d.changes, function (x) {
    if (!x.items.length) return '<p class="small">No commits on kindling/work in this window.</p>';
    return '<ul class="needs">' + x.items.map(function (c) {
      return '<li><span class="n"><code>' + E(c.commit) + "</code></span><span>" + E(c.subject) + "</span><em>" + E(c.at.slice(0, 16).replace("T", " ")) +
        (c.job ? "; job " + E(c.job) : "; no job id") + (c.evidence.length ? "; evidence " + c.evidence.map(function (f) { return "<code>" + E(f) + "</code>"; }).join(", ") : "; no evidence file found") + "</em></li>";
    }).join("") + "</ul>";
  }, d.changes.blocked ? null : d.changes.items.length);
  h += section("judges", "Judges", d.judges, function (j) {
    return '<div class="tablewrap"><table class="t"><thead><tr><th>Judge</th><th>Score</th><th>Verdict</th><th>Report</th></tr></thead><tbody>' + j.items.map(function (x) {
      if (!x.latest) return "<tr><td>" + E(x.judge) + '</td><td>–</td><td colspan="2"><span class="small">No verdict in this window.</span></td></tr>';
      return "<tr><td><b>" + E(x.judge) + '</b></td><td class="num"><b>' + x.latest.score + "</b>/10" + (x.earlier.length ? '<br><span class="small">before: ' + x.earlier.join(", ") + "</span>" : "") +
        "</td><td>" + E(x.latest.line) + "</td><td><code>" + E(x.latest.report) + "</code></td></tr>";
    }).join("") + "</tbody></table></div>";
  });
  h += section("blockedsteps", "Blocked steps and escalations", d.stuck, function (x) {
    if (!x.items.length) return '<p class="small">Nothing blocked or escalated in this window.</p>';
    return '<ul class="needs">' + x.items.map(function (b) { return '<li><span class="n">' + E(b.kind) + "</span><span>" + E(b.what || "") + "</span><em>" + E(b.reason) + "</em></li>"; }).join("") + "</ul>";
  }, d.stuck.blocked ? null : d.stuck.items.length);
  h += '<section id="levers"><h2>Your scores and acceptances</h2>' + leverBox();
  h += section("score", "Score last night", d.scores, function (s) {
    var cur = s.this_night;
    return (cur ? '<p class="small">Scored for this night: Fun ' + cur.fun + ", Look " + cur.look + (cur.note ? ", “" + E(cur.note) + "”" : "") + ". A new score adds another.</p>" : "") +
      '<form id="scoreform" class="scoreform"><label>Fun <input type="number" name="fun" min="1" max="10" required></label><label>Look <input type="number" name="look" min="1" max="10" required></label>' +
      '<label class="wide">Note <input type="text" name="note" maxlength="1000"></label><button type="submit">Save score</button> <span class="said"></span></form>';
  });
  h += section("accept", "Accept or send back", d.accept, function (a) {
    if (!a.items.length) return '<p class="small">Nothing is waiting for your acceptance.</p>';
    return '<ul class="needs accept">' + a.items.map(function (x, i) {
      if (x.kind === "blocked") return "<li>" + blocked(x, "Queue") + "</li>";
      return '<li data-i="' + i + '"><span class="n">' + (x.kind === "task" ? '<a href="#morning" data-task="' + E(x.id) + '">T' + E(x.id) + "</a>" : "Step " + E(x.id)) + "</span><span>" + E(x.title) + (x.evidence ? " <code>" + E(x.evidence) + "</code>" : "") +
        "</span><em>" + code(x.status) + '</em><div class="acc"><input type="text" placeholder="Note (needed to send back)" maxlength="400"><button type="button" data-acc="accept">Accept</button><button type="button" data-acc="send_back">Send back</button> <span class="said"></span></div></li>';
    }).join("") + "</ul>";
  }, d.accept.blocked ? null : d.accept.items.length);
  h += '<p><button type="button" id="seen">Done reviewing</button> <span class="small">Starts the next night\'s window from now.</span> <span class="said" id="seen-said"></span></p></section>';
  h += section("trend", "Trend", d.scores, function (s) {
    if (!s.trend.length) return '<p class="small">No scores yet. Each score you save adds a night here, with what that night cost.</p>';
    return '<div class="tablewrap"><table class="t"><thead><tr><th>Night of</th><th>Fun</th><th>Look</th><th>Spend that night</th><th>Fun per $</th><th>Look per $</th><th>Note</th></tr></thead><tbody>' + s.trend.slice().reverse().map(function (t) {
      return "<tr><td>" + E(t.night) + '</td><td class="num">' + bar(t.fun) + '</td><td class="num">' + bar(t.look) + '</td><td class="num">$' + t.cost_usd.toFixed(2) + '</td><td class="num">' + (t.fun_per_usd == null ? "– ($0)" : t.fun_per_usd) + '</td><td class="num">' + (t.look_per_usd == null ? "– ($0)" : t.look_per_usd) + "</td><td>" + E(t.note) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
  });
  el.innerHTML = h;
  MORNING = d;
}
var MORNING = null;
function bar(v) { return '<span class="bar" style="--v:' + (v || 0) + '"></span> ' + E(v); }

document.addEventListener("submit", function (ev) {
  if (ev.target.id !== "scoreform") return;
  ev.preventDefault();
  var f = ev.target, out = f.querySelector(".said");
  post("/api/morning/score", {fun: parseInt(f.fun.value, 10), look: parseInt(f.look.value, 10), note: f.note.value}).then(function (r) { said(out, r); if (!r.refused) load("morning"); });
});
document.addEventListener("click", function (ev) {
  var b = ev.target.closest("[data-acc]");
  if (b) {
    var li = b.closest("li"), x = MORNING.accept.items[+li.dataset.i], out = li.querySelector(".said");
    post("/api/morning/accept", {kind: x.kind, id: x.id, decision: b.dataset.acc, note: li.querySelector("input").value, expect_status: x.status})
      .then(function (r) { said(out, r); if (!r.refused) setTimeout(function () { load("morning"); }, 1500); });
    return;
  }
  if (ev.target.id === "seen") { post("/api/morning/seen", {}).then(function (r) { said(document.getElementById("seen-said"), r); }); return; }
  var c = ev.target.closest("[data-copy]");
  if (c && navigator.clipboard) navigator.clipboard.writeText(c.dataset.copy);
});

/* ---------- tabs, live updates ---------- */
TABS.dev = {url: "/api/dev", render: renderDev, sources: ["queue", "events", "config", "reports"]};
TABS.morning = {url: "/api/morning", render: renderMorning, sources: ["queue", "events", "reports"]};
TABS.engine = {url: "/api/engine", render: renderEngine, sources: ["events", "spend", "config"]};

/* ---------- Section 3: Track and run the engine ---------- */
var JOBFILTER = "";
function money(v) { return v == null ? "–" : "$" + Number(v).toFixed(2); }
function jobRow(j) {
  var act = j.state === "error" ? '<button type="button" data-job="retry" data-id="' + E(j.job_id) + '">Retry</button>' :
    (["queued", "held", "running"].indexOf(j.state) >= 0 ? '<button type="button" data-job="cancel" data-id="' + E(j.job_id) + '">Cancel</button>' : "");
  var st = {running: "active", queued: "ready", held: "steven", ok: "done", error: "blocked", cancelled: "parked"}[j.state] || "blocked";
  return '<tr><td><code>' + E((j.job_id || "").slice(0, 8)) + "</code></td><td>" + E(j.step) + '<br><span class="small">' + E(j.step_version || "") + "</span></td><td>" + chip(st, "work", j.state) +
    (j.hold_reason || j.reason ? '<br><span class="small">' + E(j.hold_reason || j.reason) + "</span>" : "") + "</td><td>" + E(j.model || "–") + '</td><td class="num">' +
    (j.tokens_in == null ? "–" : E(j.tokens_in + " / " + j.tokens_out)) + '</td><td class="num">' + money(j.cost_usd) + (j.estimate_usd != null ? '<br><span class="small">est ' + money(j.estimate_usd) + "</span>" : "") +
    "</td><td>" + act + ' <a href="#engine" data-filter="' + E(j.job_id) + '">log</a></td></tr>';
}
function renderEngine(d) {
  var el = document.getElementById("tab-engine"), h = "";
  h += section("jobs", "Jobs per lane", d.jobs, function (j) {
    var r = j.runner, s = '<p class="small">Runner: ' + (r.running ? "running in this server" + (r.last_error ? "; last error: " + E(r.last_error) : "") : E(r.note)) + ".</p>";
    var head = '<thead><tr><th>Job</th><th>Step, version</th><th>State</th><th>Model</th><th>Tokens in / out</th><th>Cost</th><th></th></tr></thead>';
    Object.keys(j.lanes).forEach(function (l) {
      var x = j.lanes[l];
      s += "<h3>" + E(l) + ' <span class="cnt">' + x.active.length + " running or queued</span></h3>" +
        (x.active.length ? '<div class="tablewrap"><table class="t">' + head + "<tbody>" + x.active.map(jobRow).join("") + "</tbody></table></div>" : '<p class="small">Nothing running or queued.</p>') +
        (x.recent.length ? '<details><summary class="small">Recent in ' + E(l) + " (" + x.recent.length + ')</summary><div class="tablewrap"><table class="t">' + head + "<tbody>" + x.recent.map(jobRow).join("") + "</tbody></table></div></details>" : "");
    });
    return s;
  });
  h += section("spend", "Spend", d.spend, function (s) {
    var t = '<div class="tablewrap"><table class="t"><thead><tr><th>Game</th><th>Today</th><th>To date</th><th>Reserved</th><th>Ceiling</th><th>Warn at</th><th>Per-run caps</th></tr></thead><tbody>' + s.games.map(function (g) {
      if (g.blocked) return '<tr><td>' + E(g.game) + '</td><td colspan="6">' + blocked(g, "Ledger") + "</td></tr>";
      var caps = g.per_run_cap_usd ? Object.keys(g.per_run_cap_usd).map(function (k) { return k + " $" + g.per_run_cap_usd[k]; }).join(", ") : "–";
      return "<tr><td><b>" + E(g.game) + '</b></td><td class="num">' + money(g.spent_today_usd) + '</td><td class="num">' + money(g.spent_total_usd) + '</td><td class="num">' + money(g.reserved_usd) +
        '</td><td class="num">' + (g.ceiling_usd ? money(g.ceiling_usd) : "not set") + '</td><td class="num">' + (g.warn_usd ? money(g.warn_usd) : "not set") + "</td><td>" + E(caps) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
    t += "<h3>Held runs</h3>" + (s.held_jobs.length ? '<ul class="needs">' + s.held_jobs.map(function (j) { return '<li><span class="n"><code>' + E(j.job_id.slice(0, 8)) + "</code></span><span>" + E(j.step) + " (" + E(j.lane) + ")</span><em>" + E(j.kind) + ": " + E(j.reason) + "</em></li>"; }).join("") + "</ul>" : '<p class="small">No held runs.</p>');
    if (s.budget_holds.length) t += '<p class="small">Latest budget holds: ' + s.budget_holds.map(function (b) { return E(b.ts.slice(0, 10) + " " + b.reason); }).join("; ") + "</p>";
    return t;
  });
  h += '<section id="actions"><h2>Actions (Steven only)</h2>' + leverBox();
  h += section("startjob", "Start a job", d.steps, function (s) {
    return '<form id="startform" class="scoreform"><label>Step <select name="step">' + s.items.filter(function (x) { return !x.error; }).map(function (x) { return "<option>" + E(x.name) + "</option>"; }).join("") +
      '</select></label><label>Lane <select name="lane"><option value="">(the step\'s own)</option>' + s.lanes.map(function (l) { return "<option>" + E(l) + "</option>"; }).join("") +
      '</select></label><label class="wide">Args (JSON) <input type="text" name="args" value="{}"></label><button type="submit">Start</button> <span class="said"></span></form>' +
      '<p class="small">Every job goes through the engine runner\'s gates: editor check, profile check, estimate and budget guard. Paid work waits for its approval; the dashboard never spends.</p>';
  });
  h += '<h3>Merge kindling/work into main</h3><p><button type="button" id="dryrun">Dry run: show what would change</button> <span class="said" id="dry-said"></span></p><div id="dry"></div></section>';
  h += section("logs", "Logs", d.logs, function (x) {
    return '<form id="logform" class="scoreform"><label>Job id starts with <input type="text" name="job" value="' + E(x.filter) + '" style="width:16ch"></label><button type="submit">Filter</button></form>' +
      (x.bad_lines ? '<p class="small">' + x.bad_lines + " unreadable lines in the events file.</p>" : "") +
      '<div class="tablewrap logs"><table class="t"><thead><tr><th>When</th><th>Type</th><th>Job</th><th>Payload</th></tr></thead><tbody>' + x.lines.map(function (l) {
        return "<tr><td>" + E((l.ts || "").slice(0, 19).replace("T", " ")) + "</td><td>" + E(l.type) + "</td><td><code>" + E((l.job_id || "").slice(0, 8)) + '</code></td><td class="stl">' + E(l.payload) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  });
  el.innerHTML = h;
  if (LASTDRY) renderDry(LASTDRY);
}
var LASTDRY = null;
function renderDry(r) {
  LASTDRY = r;
  var el = document.getElementById("dry");
  if (!el) return;
  if (r.refused) { el.innerHTML = blocked({reason: r.refused}, "Dry run"); return; }
  var s = "<p><b>" + r.files_total + " files</b> would change in main (" + Object.keys(r.by_status).map(function (k) { return ({A: "added", M: "modified", D: "deleted"}[k] || k) + " " + r.by_status[k]; }).join(", ") +
    "), from kindling/work <code>" + E(r.work.slice(0, 10)) + "</code> against snapshot <code>" + E(r.snapshot.slice(0, 10)) + "</code>. Checked " + E(r.checked_at) + ". Nothing was written.</p>";
  s += '<div class="tablewrap"><table class="t"><thead><tr><th>Folder</th><th>Files</th></tr></thead><tbody>' + r.by_folder.map(function (f) { return "<tr><td><code>" + E(f[0]) + '</code></td><td class="num">' + f[1] + "</td></tr>"; }).join("") + "</tbody></table></div>";
  s += r.problems.length ? '<div class="blocked-tile"><b>Cannot merge now:</b><ul>' + r.problems.map(function (p) { return "<li>" + E(p) + "</li>"; }).join("") + "</ul></div>" :
    '<p><button type="button" id="domerge" data-work="' + E(r.work) + '" data-snapshot="' + E(r.snapshot) + '">Merge these ' + r.files_total + ' files into main</button> <span class="small">Uncommitted writes into main\'s working tree, with a restore point.</span> <span class="said" id="merge-said"></span></p>';
  s += '<details><summary class="small">All files</summary><pre class="small">' + r.files.map(function (f) { return E(f.status + "  " + f.path); }).join("\n") + "</pre></details>";
  el.innerHTML = s;
}
document.addEventListener("submit", function (ev) {
  var f = ev.target;
  if (f.id === "startform") {
    ev.preventDefault();
    var args; try { args = JSON.parse(f.args.value || "{}"); } catch (e) { f.querySelector(".said").innerHTML = '<b class="no">Args are not valid JSON.</b>'; return; }
    post("/api/engine/start", {step: f.step.value, lane: f.lane.value, args: args}).then(function (r) {
      f.querySelector(".said").innerHTML = r.refused ? '<b class="no">' + E(r.refused) + "</b>" : '<b class="yes">Queued</b> job <code>' + E(r.job_id.slice(0, 8)) + "</code> in " + E(r.lane) + ".";
      if (!r.refused) setTimeout(function () { load("engine"); }, 1200);
    });
  } else if (f.id === "logform") { ev.preventDefault(); JOBFILTER = f.job.value.trim(); TABS.engine.url = "/api/engine?job=" + encodeURIComponent(JOBFILTER); load("engine"); }
});
document.addEventListener("click", function (ev) {
  var b = ev.target.closest("[data-job]");
  if (b) { post("/api/engine/" + b.dataset.job, {job_id: b.dataset.id}).then(function (r) { if (r.refused) alert(r.refused); load("engine"); }); return; }
  var fl = ev.target.closest("[data-filter]");
  if (fl) { ev.preventDefault(); JOBFILTER = fl.dataset.filter.slice(0, 8); TABS.engine.url = "/api/engine?job=" + encodeURIComponent(JOBFILTER); load("engine").then(function () { document.getElementById("logs").scrollIntoView(); }); return; }
  if (ev.target.id === "dryrun") { document.getElementById("dry-said").textContent = "Checking…"; post("/api/engine/merge-dry-run", {}).then(function (r) { document.getElementById("dry-said").textContent = ""; renderDry(r); }); return; }
  if (ev.target.id === "domerge") {
    if (!confirm("Write " + ev.target.textContent.replace("Merge these ", "").replace(" into main", "") + " into main's working tree (uncommitted, restore point first)?")) return;
    post("/api/engine/merge", {work: ev.target.dataset.work, snapshot: ev.target.dataset.snapshot}).then(function (r) { said(document.getElementById("merge-said"), r.refused ? r : {written: "merged: " + (r.merge_id || "")}); });
  }
});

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

getJSON("/api/levers").then(function (l) { LEVERS = l; }).catch(function () {});
getJSON("/shared/status.json").then(function (s) { STATUS = s; }).catch(function () { STATUS = {}; }).then(function () {
  show().then(function () { stamp("Live from the local engine repo. Updated " + new Date().toLocaleTimeString() + "."); });
  var es = new EventSource("/api/stream");
  es.addEventListener("change", function (m) {
    var changed = JSON.parse(m.data), name = current(), t = TABS[name];
    var typing = document.activeElement && document.activeElement.closest && document.activeElement.closest("#tab-" + name + " input");
    if (typing) { stamp("Live. " + changed.join(", ") + " changed; not redrawn while you type (reload to see it)."); return; }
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
