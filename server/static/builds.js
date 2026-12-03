/* Section 5, Builds (engine task 99, Bengt; Tor judges): gate ledger, build queue, copies and locks, the next merge. */
"use strict";
function bAgo(iso) {
  if (!iso) return "–";
  var t = typeof iso === "number" ? iso * 1000 : Date.parse(iso), s = (Date.now() - t) / 1000;
  return s < 90 ? Math.round(s) + " s ago" : s < 5400 ? Math.round(s / 60) + " min ago" : s < 172800 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " d ago";
}
function verdict(v) {
  if (!v || v === "none") return '<span class="small">–</span>';
  return '<b class="' + (v === "pass" ? "yes" : v === "fail" ? "no" : "") + '">' + E(v) + "</b>";
}
function sec(x) { return x == null ? "–" : (Math.round(x * 10) / 10) + " s"; }

function renderLedger(l) {
  if (!l.items.length) return '<p class="small">No gate has run yet.</p>';
  return '<p class="small">One row per <code>kindling/work</code> commit, newest gate first: <code>' + E(l.dir) + "</code>. " + l.green + " of " + l.total + " green.</p>" +
    '<div class="tablewrap"><table class="t"><thead><tr><th>Commit</th><th>Fast gate</th><th>Build</th><th>Build + smoke</th><th>FPS</th><th>p95</th><th>Night</th><th>Reason</th><th>When</th></tr></thead><tbody>' +
    l.items.map(function (r) {
      var f = r.fast || {}, n = r.night || {};
      return '<tr title="' + E(r.subject) + '"><td><code>' + E(r.short) + '</code><br><span class="small">' + E(r.subject.slice(0, 60)) + "</span></td><td>" + verdict(f.result) +
        "</td><td>" + sec(f.build_seconds) + '</td><td class="num">' + sec(f.seconds) + (f.waited ? '<br><span class="small">waited ' + sec(f.waited) + "</span>" : "") +
        '</td><td class="num">' + E(f.fps == null ? "–" : f.fps) + '</td><td class="num">' + E(f.p95_ms == null ? "–" : f.p95_ms + " ms") + "</td><td>" + verdict(n.result) +
        '</td><td class="small">' + E(f.reason || n.reason || "") + '</td><td class="small">' + E(bAgo(f.finished || n.finished)) + "</td></tr>";
    }).join("") + "</tbody></table></div>" +
    (l.forced.length ? '<details><summary class="small">Forced failures (' + l.forced.length + '): each check made to fail on purpose; never green</summary><div class="tablewrap"><table class="t"><thead><tr><th>Commit</th><th>Forced</th><th>Result</th><th>Reason</th></tr></thead><tbody>' +
      l.forced.map(function (r) { var f = r.fast || {}; return "<tr><td><code>" + E(r.short) + "</code></td><td>" + E(f.forced) + "</td><td>" + verdict(f.result) + '</td><td class="small">' + E(f.reason) + "</td></tr>"; }).join("") +
      "</tbody></table></div></details>" : "");
}

function renderJobs(j) {
  if (!j.items.length) return '<p class="small">No gate or build job yet.</p>';
  return '<div class="tablewrap"><table class="t"><thead><tr><th>Job</th><th>Step</th><th>Commit</th><th>State</th><th>Reason</th><th>Updated</th></tr></thead><tbody>' +
    j.items.map(function (x) {
      return "<tr><td><code>" + E(x.job.slice(0, 26)) + '</code> <span class="small">' + E(x.kind) + "</span></td><td>" + E(x.step) + "</td><td><code>" + E(x.commit) + "</code></td><td>" +
        (x.state === "running" ? "<b>running</b>" : verdict(x.gate || x.state)) + '</td><td class="small">' + E(x.reason || "") + '</td><td class="small">' + E(bAgo(x.updated)) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
}

function renderCopiesLocks(d) {
  var c = d.copies, s = "";
  s += '<p class="lockline"><b>Locks:</b> ' + (d.locks.items.length ? d.locks.items.map(function (l) {
    return "<code>" + E(l.name) + "</code> " + (l.stale ? '<span class="warn">stale</span> ' : "") + "by " + E(l.by) + " since " + E(bAgo(l.since)) + ' <span class="small">(' + E(l.why) + ")</span>";
  }).join("; ") : "none held") + "</p>";
  if (c.blocked) return s + blocked(c, "Copies");
  return s + '<div class="tablewrap"><table class="t"><thead><tr><th>Copy</th><th>At</th><th>Uncommitted</th><th>Library</th><th>Role</th></tr></thead><tbody>' +
    c.items.map(function (x) {
      return "<tr><td><code>" + E(x.name) + "</code></td><td>" + (x.git ? "<code>" + E(x.head) + "</code> " + E(x.branch === "HEAD" ? "detached" : x.branch) : '<span class="small">synced, no git</span>') +
        '</td><td class="num">' + E(x.dirty == null ? "–" : x.dirty) + "</td><td>" + (x.library ? "warm" : '<span class="small">none</span>') + '</td><td class="small">' + E(x.role) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
}

function renderNext(m) {
  var s = '<p>Last merge: ' + (m.last_merge ? "<code>" + E(m.last_merge.merge_id) + "</code> of <code>" + E(String(m.last_merge.work).slice(0, 10)) + "</code>" : "none") +
    ". <code>kindling/work</code> (tip <code>" + E(m.tip) + "</code>) is <b>" + m.ahead + "</b> commits past it; one merge takes at most <b>" + m.cap + "</b>.</p>";
  s += m.chosen ? '<p class="yes"><b>Chosen: <code>' + E(m.chosen.commit) + "</code></b>, commit " + m.position + " of " + m.ahead + " (" + E(m.chosen.subject) + ")</p>" :
    '<p class="no"><b>No commit chosen:</b> ' + E(m.reason) + "</p>";
  s += '<ul class="checks">' + m.preconditions.map(function (p) {
    return '<li><span class="' + (p.ok ? "yes" : "no") + '">' + (p.ok ? "✓" : "✗") + "</span> " + E(p.check) + (p.detail ? ' <span class="small">' + E(p.detail) + "</span>" : "") + "</li>";
  }).join("") + "</ul>";
  s += '<details' + (m.chosen ? "" : " open") + '><summary class="small">The ' + m.window.length + " commits under the cap</summary>" +
    '<div class="tablewrap"><table class="t"><thead><tr><th>#</th><th>Commit</th><th>Fast gate</th><th>Night gate at or after</th><th>Subject</th></tr></thead><tbody>' +
    m.window.map(function (w, i) {
      var ch = m.chosen && m.chosen.full === w.full;
      return "<tr" + (ch ? ' style="font-weight:700"' : "") + '><td class="num">' + (i + 1) + "</td><td><code>" + E(w.commit) + "</code>" + (ch ? " ←" : "") + "</td><td>" + verdict(w.fast) +
        "</td><td>" + (w.night_covered ? '<span class="yes">yes</span>' : '<span class="small">no</span>') + '</td><td class="small">' + E(w.subject) + "</td></tr>";
    }).join("") + "</tbody></table></div></details>";
  if (m.command) s += '<p class="small">Steven runs the merge (rule 8): <code>' + E(m.command) + "</code> in the engine's main checkout.</p>";
  return s;
}

function renderBuilds(d) {
  var el = document.getElementById("tab-builds");
  if (d.blocked) { el.innerHTML = blocked(d, "Builds"); return; }
  var l = d.ledger, j = d.jobs, m = d.next_merge;
  var h = '<p class="lede-s">Read from the gate ledger, job folders, copies and locks (generated ' + E(d.generated_at) + '). <button type="button" id="bu-refresh">Refresh now</button></p>';
  h += '<div class="counts seven">' +
    "<div><b>" + (l.blocked ? "?" : l.green + "/" + l.total) + "</b><span>Green gate rows</span></div>" +
    "<div><b>" + (j.blocked ? "?" : j.running) + "</b><span>Gate jobs running</span></div>" +
    "<div><b>" + d.locks.items.filter(function (x) { return !x.stale; }).length + "</b><span>Locks held</span></div>" +
    '<div class="steven"><b>' + (m.blocked ? "?" : m.ahead) + "</b><span>Work commits after the last merge</span></div>" +
    "<div><b>" + (m.blocked ? "?" : (m.chosen ? m.chosen.commit.slice(0, 7) : "none")) + "</b><span>Next merge takes</span></div></div>";
  h += section("bu-next", "Next merge into the game's main", m, renderNext);
  h += section("bu-ledger", "Gate ledger", l, renderLedger, l.blocked ? null : l.total);
  h += section("bu-jobs", "Build queue", j, renderJobs, j.blocked ? null : j.items.length);
  h += section("bu-copies", "Copies and locks", d, renderCopiesLocks);
  el.innerHTML = h;
}
TABS.builds = {url: "/api/builds", render: renderBuilds, sources: ["builds", "queue"]};
document.addEventListener("click", function (ev) {
  if (ev.target.id === "bu-refresh") { ev.target.textContent = "Reading…"; getJSON("/api/builds?fresh=1").then(renderBuilds); }
});
