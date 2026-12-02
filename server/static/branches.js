/* Dashboard v2, section 4: Branches and merges (engine task 98). Read-only: everything comes from /api/branches,
   which reads git, the lock files, the queue and the merge records on every refresh. Uses E, code, chip, prov,
   blocked, section and getJSON from app.js. */
"use strict";

/* persona identity: the validated categorical order (dataviz reference palette), assigned in a fixed order over the
   persona names sorted, so a colour follows the persona, never its rank. Roles (coordinator, Kindling jobs) are neutral. */
var BR_PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
var BR_NEUTRAL = {"Coordinator": "#55606A", "Kindling jobs": "#22292E"};
var BR_COLORS = {};
function brColor(p) { return !p ? "#9AA3A8" : (BR_NEUTRAL[p] || BR_COLORS[p] || "#9AA3A8"); }
function brAssign(d) {
  var names = {};
  (d.repos || []).forEach(function (r) { (r.branches || []).forEach(function (b) { if (b.persona) names[b.persona] = 1; }); });
  ((d.checkouts || {}).items || []).forEach(function (c) { if (c.persona && !BR_NEUTRAL[c.persona]) names[c.persona] = 1; });
  BR_COLORS = {};
  Object.keys(names).sort().forEach(function (p, i) { if (i < BR_PALETTE.length) BR_COLORS[p] = BR_PALETTE[i]; });
}
function ago(t) {
  if (!t) return "–";
  var s = Date.now() / 1000 - t;
  if (s < 3600) return Math.max(1, Math.round(s / 60)) + " min ago";
  if (s < 86400 * 2) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " days ago";
}
function when(t) { return t ? new Date(t * 1000).toLocaleString([], {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"}) : "–"; }
function who(p) { return p ? '<span class="who"><i style="background:' + brColor(p) + '"></i>' + E(p) + "</span>" : '<span class="small">–</span>'; }
function taskLink(id) { return id ? '<a href="#T' + E(id) + '" data-task="' + E(id) + '">T' + E(id) + "</a>" : ""; }
function shortPath(p) { return String(p || "").replace(/^D:[\\/]AIGameDev[\\/]/i, "").replace(/^D:[\\/]UnityProjects[\\/]/i, ""); }

/* ---------- the lane diagram: one row per branch on a shared time axis ---------- */
/* row order: each train with the branches it brought in right under it (a stack), then the older train it carries;
   then the other open branches, each followed by the branches stacked on it; merged branches last */
function laneRows(r, trains) {
  var by = {}, placed = {}, rows = [];
  r.branches.forEach(function (b) { by[b.branch] = b; });
  function put(b, depth, into) { if (!b || placed[b.branch]) return; placed[b.branch] = 1; rows.push({b: b, depth: depth, into: into}); kids(b, depth); }
  function kids(b, depth) { r.branches.forEach(function (k) { if (k.stacked_on === b.branch) put(k, depth + 1, null); }); }
  function train(t, depth) {
    if (!t || placed[t.train]) return;
    put(by[t.train], depth, null);
    t.order.forEach(function (o) { if (o.branch && by[o.branch] && !by[o.branch].is_main && !by[o.branch].merged) put(by[o.branch], depth + 1, {train: t.train, time: o.time}); });
    t.carried_trains.slice().reverse().forEach(function (c) { train(trains.filter(function (x) { return x.train === c; })[0], depth + 1); });
  }
  (trains || []).slice().reverse().forEach(function (t) { train(t, 0); });
  r.branches.forEach(function (b) { if (!b.is_main && !b.merged && !b.stacked_on) put(b, 0, null); });
  r.branches.forEach(function (b) { if (!b.is_main && !b.merged) put(b, 0, null); });
  r.branches.forEach(function (b) { if (!b.is_main) put(b, 0, null); });
  return rows;
}
function laneSVG(r, trains) {
  var lr = laneRows(r, trains), rows = lr.map(function (x) { return x.b; }), Y = {};
  var W = 1040, L = 250, R = 96, H0 = 34, RH = 24, n = rows.length;
  rows.forEach(function (b, i) { Y[b.branch] = H0 + RH * (i + 1) + 6; });
  var H = H0 + RH * (n + 1) + 22, now = Date.now() / 1000, t0 = r.window_start;
  function x(t) { return L + (W - L - R) * Math.max(0, Math.min(1, (t - t0) / (now - t0))); }
  var s = '<svg class="lanes" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Branches of ' + E(r.name) + ' on a time axis: one row per branch">';
  /* day grid */
  for (var d = Math.ceil(t0 / 86400) * 86400; d < now; d += 86400) {
    s += '<line class="grid" x1="' + x(d) + '" x2="' + x(d) + '" y1="' + (H0 - 8) + '" y2="' + (H - 18) + '"/><text class="ax" x="' + x(d) + '" y="' + (H - 4) + '" text-anchor="middle">' +
      E(new Date(d * 1000).toLocaleDateString([], {month: "short", day: "numeric"})) + "</text>";
  }
  var ty = H0 + 6;
  s += '<text class="lb" x="8" y="' + (ty + 4) + '"><tspan font-weight="700">' + E(r.main) + "</tspan> " + E(r.main_sha || "") + "</text>";
  s += '<line class="trunk" x1="' + L + '" x2="' + (W - R) + '" y1="' + ty + '" y2="' + ty + '"/>';
  r.main_commits.forEach(function (t) { s += '<circle class="tc" cx="' + x(t) + '" cy="' + ty + '" r="3.5"><title>' + E(r.main + " commit " + when(t)) + "</title></circle>"; });
  if (r.upstream) s += '<text class="rt" x="' + (W - R + 8) + '" y="' + (ty + 4) + '">' + (r.upstream.behind ? "−" + r.upstream.behind + " vs origin" : "= origin") + "</text>";
  lr.forEach(function (row) {
    var b = row.b, y = Y[b.branch], c = b.merged ? "#B8C0C4" : brColor(b.persona), train = /merge-train/.test(b.branch);
    var fx = b.fork_time ? x(b.fork_time) : L, tx = x(b.time), old = b.fork_time && b.fork_time < t0;
    var tr = train ? (trains || []).filter(function (t) { return t.train === b.branch; })[0] : null, dots = b.commits;
    if (tr) {  /* a train: its dots are its own merges; it grows out of the older train it carries */
      dots = tr.order.map(function (o) { return o.time; });
      var prev = tr.carried_trains[tr.carried_trains.length - 1], pb = prev && r.branches.filter(function (x) { return x.branch === prev; })[0];
      if (pb && Y[prev]) { b = Object.assign({}, b, {stacked_on: prev, fork_time: pb.time}); fx = x(pb.time); old = false; }
    }
    var fy = b.stacked_on && Y[b.stacked_on] ? Y[b.stacked_on] : ty, name = b.branch.length > 32 - 2 * row.depth ? b.branch.slice(0, 31 - 2 * row.depth) + "…" : b.branch;
    s += '<g class="lane' + (b.merged ? " merged" : "") + '"><title>' + E(b.branch + ": " + (b.merged ? "merged into " + r.main : "+" + b.ahead + " ahead, −" + b.behind + " behind " + r.main) +
      (b.stacked_on ? "; stacked on " + b.stacked_on + " (" + b.own + " own commits)" : "") + (row.into ? "; in " + row.into.train : "") + "; last commit " + when(b.time) + " by " + b.author + "; " + b.subject) + "</title>";
    s += '<text class="lb" x="' + (8 + 14 * row.depth) + '" y="' + (y + 4) + '">' + (row.depth ? "└ " : "") + (train ? "▤ " : "") + E(name) + "</text>";
    if (row.into && Y[row.into.train]) {  /* the train took this branch in at this time */
      var mx = x(row.into.time);
      s += '<path class="into" d="M' + Math.min(tx, mx) + " " + y + " L " + mx + " " + y + " L " + mx + " " + (Y[row.into.train] + 4) + '" stroke="' + c + '"/>';
    }
    if (!b.merged) {
      s += '<path class="fork" d="M' + fx + " " + fy + " C " + fx + " " + (y - 6) + ", " + fx + " " + y + ", " + (fx + 6) + " " + y + '" stroke="' + c + '"/>';
      s += '<line x1="' + fx + '" x2="' + Math.max(tx, fx + 6) + '" y1="' + y + '" y2="' + y + '" stroke="' + c + '" stroke-width="' + (train ? 5 : 2) + '" stroke-linecap="round"/>';
      dots.forEach(function (t) { if (t >= t0) s += '<circle cx="' + x(t) + '" cy="' + y + '" r="3.2" fill="' + c + '" class="bc"/>'; });
      if (old) s += '<text class="ax" x="' + (L - 4) + '" y="' + (y + 4) + '" text-anchor="end">‹</text>';
    } else {
      s += '<line x1="' + tx + '" x2="' + tx + '" y1="' + y + '" y2="' + (ty + 4) + '" stroke="' + c + '" stroke-dasharray="2 3"/><circle cx="' + tx + '" cy="' + y + '" r="3" fill="' + c + '"/>';
    }
    s += '<text class="rt" x="' + (W - R + 8) + '" y="' + (y + 4) + '">' + (b.merged ? "merged" : (b.stacked_on && !train ? "+" + b.own + " own" : "+" + b.ahead + " −" + b.behind)) + (b.stale ? " ⏸" : "") + "</text></g>";
  });
  return s + "</svg>";
}

function branchTable(r) {
  return '<div class="tablewrap"><table class="t"><thead><tr><th>Branch</th><th>Who</th><th>Task</th><th class="num">Ahead</th><th class="num">Behind</th><th>State</th><th>Last commit</th><th>Worktree</th></tr></thead><tbody>' +
    r.branches.map(function (b) {
      var st = b.is_main ? chip("active", "work", "trunk") : b.merged ? chip("done", "work", "merged") : b.stale ? chip("parked", "work", "stale " + b.age_days + " d") : chip("review", "work", "open");
      return "<tr><td><code>" + E(b.branch) + '</code><br><span class="small">' + E(b.sha) + "</span></td><td>" + who(b.persona) + "</td><td>" + taskLink(b.task) + '</td><td class="num">' + E(b.ahead) +
        '</td><td class="num">' + E(b.behind) + "</td><td>" + st + "</td><td>" + E(ago(b.time)) + '<br><span class="small">' + E(b.author) + ": " + E(b.subject.slice(0, 70)) + "</span></td><td class=\"small\">" + E(shortPath(b.worktree || "")) + "</td></tr>";
    }).join("") + "</tbody></table></div>";
}

/* ---------- a train drawn as a stack: main at the bottom, each merge on top in the order it went in ---------- */
function trainStack(t) {
  var blocks = [];
  t.order.forEach(function (o) {
    var m = o.branch ? t.members.filter(function (x) { return x.branch === o.branch; })[0] : null;
    blocks.push({label: o.branch || "fix: " + o.subject.replace(/^Merge train[^:]*: /, "").slice(0, 70), sha: o.sha, persona: m ? m.persona : o.persona, moved: m ? m.moved_since : (o.moved_since || 0), fix: !o.branch, time: o.time});
  });
  var s = '<div class="stack" aria-label="' + E(t.train) + ' as a stack, newest on top">';
  blocks.slice().reverse().forEach(function (b) {
    s += '<div class="blk' + (b.fix ? " fix" : "") + '" style="--c:' + brColor(b.persona) + '" title="' + E(b.sha + " " + when(b.time)) + '"><b>' + E(b.label) + "</b>" +
      (b.persona ? " " + who(b.persona) : "") + (b.moved ? ' <span class="moved">' + b.moved + " new commit" + (b.moved > 1 ? "s" : "") + " since</span>" : "") + "</div>";
  });
  t.carried_trains.forEach(function (c) { s += '<div class="blk carried">carries <b>' + E(c) + "</b></div>"; });
  s += '<div class="blk base">main (at the train\'s base)</div></div>';
  return s;
}
function renderTrains(tr) {
  var g = tr.guide || {};
  var s = '<p class="small">A train is a stack of branches the coordinator merges into one branch for Steven to merge once. Members come from <code>git branch --merged &lt;train&gt;</code>; the order from the train\'s own merge commits.</p>';
  s += '<div class="trains">' + tr.items.slice().reverse().map(function (t) {
    var head = "<h3><code>" + E(t.train) + "</code> " + E(t.sha || "") + "</h3>" +
      '<p class="small">' + (t.merged_into_main ? chip("done", "work", "in main") : chip("steven", "work", "waiting for Steven")) + " +" + E(t.ahead) + " ahead of main, −" + E(t.behind) + " behind; last commit " + E(ago(t.time)) +
      (t.worktree ? "; worktree " + E(shortPath(t.worktree)) : "") + (t.big_bang ? ' <b class="warn">big-bang</b>' : "") + "</p>";
    var suite = t.suite ? '<p class="small"><b>Tests recorded</b> (' + E(t.suite.from) + "): " + t.suite.lines.map(E).join("; ") + "</p>" : '<p class="small"><b>Suite result:</b> not recorded in the train\'s merge commits' + (g.file ? " or " + E(g.file) : "") + ".</p>";
    var news = '<p class="small"><b>New in this train (' + t.new.length + "):</b> " + t.new.map(function (b) { return "<code>" + E(b) + "</code>"; }).join(", ") + "</p>";
    return '<div class="train">' + head + trainStack(t) + suite + news + "</div>";
  }).join("") + "</div>";
  s += "<h3>Merge order from the guide</h3>" + (g.blocked ? blocked(g, "Merge guide") : g.file ?
    '<p class="small"' + prov([{file: g.file, mtime: g.mtime, read_at: ""}]) + ">From <code>" + E(g.file) + "</code>.</p><ol class=\"guide\">" + g.steps.map(function (x) { return "<li>" + code(x) + "</li>"; }).join("") + "</ol>" :
    '<p class="small">' + E(g.note) + ". Until one is written, the order is the train's own: the stack above, bottom to top.</p>");
  return s;
}

/* ---------- who works where ---------- */
function renderWho(d) {
  var items = d.checkouts.items, groups = {};
  items.forEach(function (c) { var k = c.persona || "No persona named"; (groups[k] = groups[k] || []).push(c); });
  var order = Object.keys(groups).sort(function (a, b) {
    var ta = Math.max.apply(null, groups[a].map(function (c) { return c.last_time || 0; })), tb = Math.max.apply(null, groups[b].map(function (c) { return c.last_time || 0; }));
    return tb - ta;
  });
  var s = '<div class="people">' + order.map(function (p) {
    var cs = groups[p], recent = Math.max.apply(null, cs.map(function (c) { return c.last_time || 0; }));
    var locks = d.locks.items.filter(function (l) { return l.persona === p; });
    return '<div class="person" style="--c:' + brColor(p === "No persona named" ? null : p) + '"><h3>' + E(p) + ' <span class="small">active ' + E(ago(recent)) + "</span></h3>" +
      (locks.length ? '<p class="lockline">🔒 holds ' + locks.map(function (l) { return "<b>" + E(l.name) + "</b>" + (l.stale ? " (stale)" : ""); }).join(", ") + ": " + E(locks[0].why) + "</p>" : "") +
      "<ul>" + cs.map(function (c) {
        var where = c.kind === "unity" ? "Unity copy" : c.kind === "game" ? "game main" : c.kind + " worktree";
        return "<li><span class=\"small\">" + E(where) + "</span> <code>" + E(shortPath(c.path)) + "</code>" + (c.branch ? " on <code>" + E(c.branch) + "</code>" : "") +
          (c.task ? " · " + taskLink(c.task) + (c.task_title ? " " + E(c.task_title.slice(0, 60)) : "") : "") +
          '<br><span class="small">' + (c.merging ? '<b class="warn">merging ' + E(c.merging.merge_head) + ", " + c.merging.conflicts + " conflicted</b>; " : "") + (c.note ? E(c.note) + "; " : "") + (c.last_time ? "last commit " + E(ago(c.last_time)) + (c.step ? " (" + E(c.step) + ")" : "") : "") +
          (c.dirty != null ? '; <b class="' + (c.dirty ? "warn" : "") + '">' + c.dirty + " uncommitted</b>" : "") + "</span></li>";
      }).join("") + "</ul></div>";
  }).join("") + "</div>";
  s += "<h3>Locks <span class=\"cnt\">" + d.locks.items.length + '</span></h3><p class="small">The lock files <code>tools/lock.py status</code> reads, in <code>' + E(d.locks.dir) + "</code>. Nothing here takes or releases a lock.</p>";
  s += d.locks.items.length ? '<div class="tablewrap"><table class="t"><thead><tr><th>Lock</th><th>Held by</th><th>Why</th><th>Since</th><th>State</th></tr></thead><tbody>' + d.locks.items.map(function (l) {
    return "<tr><td><b>" + E(l.name) + "</b></td><td>" + E(l.by) + (l.persona ? " " + who(l.persona) : "") + "</td><td>" + E(l.why) + "</td><td>" + E((l.since || "").replace("T", " ").slice(0, 16)) + " UTC (" + E(l.held_hours) + " h)</td><td>" +
      (l.stale ? chip("blocked", "work", "stale") : chip("active", "work", "held, pid " + (l.pid || "–"))) + "</td></tr>";
  }).join("") + "</tbody></table></div>" : '<p class="small">No locks held: unity-work, gpu and gaea are free.</p>';
  return s;
}

/* ---------- the merge queue into the game's main ---------- */
function renderQueue(q) {
  var lm = q.last_merge, p = q.pending, s = "";
  s += "<p>" + (lm ? "Last merge into the game's main: <b>" + E(lm.merge_id) + "</b> (" + E(lm.state) + ", " + E(lm.files) + " files, " + E((lm.at || "").slice(0, 16).replace("T", " ")) + " UTC) from kindling/work <code>" + E(lm.work.slice(0, 10)) + "</code>." :
    "No merge into the game's main recorded in <code>logs/merges</code>.") + " Since then: <b>" + p.count + " commits</b> on <code>" + E(p.range) + "</code> (plus " + p.catch_up_merges + " catch-up merges).</p>";
  var max = Math.max.apply(null, p.by_task.map(function (x) { return x[1]; }).concat([1]));
  s += '<div class="bytask">' + p.by_task.map(function (x) {
    return '<div><span>' + (x[0] === "-" ? "no step" : /^\d/.test(x[0]) ? taskLink(x[0]) : '<span class="small">' + E(x[0]) + "</span>") + '</span><span class="bar" style="--v:' + (40 * x[1] / max).toFixed(1) + '"></span> <b>' + x[1] + "</b></div>";
  }).join("") + "</div>";
  s += "<h3>merge_into_main.py preconditions</h3><ul class=\"checks\">" + q.preconditions.map(function (c) {
    return "<li>" + (c.ok ? '<b class="yes">✓</b>' : '<b class="no">✗</b>') + " <b>" + E(c.check) + "</b> <span class=\"small\">" + E(c.detail) + "</span></li>";
  }).join("") + "</ul>";
  var dr = q.dry_run || {};
  s += '<h3>Dry run <span class="small">(<code>tools/merge_into_main.py</code> with no flags: no lock, writes nothing)</span></h3>';
  if (dr.state === "running") s += '<p class="small">Running since ' + E(dr.started) + " (it takes a few minutes on a big plan); this panel updates when it finishes.</p>";
  else if (dr.state === "done") {
    s += "<p>" + (dr.exit === 0 ? '<b class="yes">Passes its own checks</b>' : '<b class="no">Cannot merge</b>') + ": " + E(dr.summary) + ' <span class="small">(finished ' + E(dr.finished) + ", " + E(dr.seconds) + " s" + (dr.current ? "" : "; repos changed since, a new run starts") + ")</span></p>";
    if (dr.problems.length) s += '<div class="blocked-tile"><b>Problems:</b><ul>' + dr.problems.map(function (x) { return "<li>" + E(x) + "</li>"; }).join("") + "</ul></div>";
    if (dr.top_folders.length) s += '<details><summary class="small">New files by folder</summary><pre class="small">' + dr.top_folders.map(E).join("\n") + "</pre></details>";
    s += '<p class="small">The dry run does not check the smoke record; <code>--auto</code> does (the list above).</p>';
  } else s += '<p class="small">' + E(dr.note || dr.state) + "</p>";
  s += '<details><summary>The ' + p.count + " commits, newest first</summary><div class=\"tablewrap logs\"><table class=\"t\"><thead><tr><th>Commit</th><th>When</th><th>Task</th><th>Step / job</th><th>Author</th><th>Subject</th></tr></thead><tbody>" + p.commits.map(function (c) {
    return "<tr><td><code>" + E(c.sha.slice(0, 7)) + "</code></td><td>" + E(when(c.time)) + "</td><td>" + taskLink(c.task) + '</td><td class="small">' + E(c.step) + (c.job ? "<br>" + E(c.job) : "") + "</td><td" + (c.kindling ? "" : ' class="warn"') + ">" + E(c.author) + '</td><td class="stl">' + E(c.subject) + "</td></tr>";
  }).join("") + "</tbody></table></div></details>";
  return s;
}

function renderFlags(f) {
  var bk = f.backups;
  var s = '<p class="small">In Tor\'s terms (<code>docs/skills/tor.md</code>). Backups: ' + (bk.newest ? "newest <code>" + E(bk.newest) + "</code>, " + E(bk.age_hours) + " h old, " + (bk.bytes / 1e9).toFixed(2) + " GB, " + bk.count + " kept" : "none in " + E(bk.folder)) + ".</p>";
  if (!f.items.length) return s + "<p>No flags.</p>";
  return s + '<ul class="flags">' + f.items.map(function (x) {
    return '<li class="' + x.level + '"><b>' + E(x.flag) + '</b> <span class="small">' + E(x.where || "") + "</span><br>" + E(x.what) +
      (x.commits ? '<details><summary class="small">commits</summary><pre class="small">' + x.commits.map(function (c) { return E(c.sha + " " + c.author + " " + c.subject); }).join("\n") + "</pre></details>" : "") + "</li>";
  }).join("") + "</ul>";
}

function renderBranches(d) {
  var el = document.getElementById("tab-branches");
  if (d.blocked) { el.innerHTML = blocked(d, "Branches and merges"); return; }
  brAssign(d);
  var unmerged = 0, ais = {};
  d.repos.forEach(function (r) { (r.branches || []).forEach(function (b) { if (!b.merged) unmerged++; }); });
  (d.checkouts.items || []).forEach(function (c) { if (c.persona && !BR_NEUTRAL[c.persona] && c.last_time && Date.now() / 1000 - c.last_time < 86400) ais[c.persona] = 1; });
  var mq = d.merge_queue, fl = d.flags;
  var h = '<p class="lede-s">Read from git on every refresh (generated ' + E(d.generated_at) + '). <button type="button" id="br-refresh">Refresh now</button></p>';
  h += '<div class="counts seven">' +
    "<div><b>" + unmerged + "</b><span>Unmerged branches</span></div>" +
    "<div><b>" + Object.keys(ais).length + "</b><span>Personas with a commit in 24 h</span></div>" +
    "<div><b>" + d.locks.items.filter(function (l) { return !l.stale; }).length + "</b><span>Locks held</span></div>" +
    "<div><b>" + (d.trains.blocked ? "?" : d.trains.items.filter(function (t) { return !t.merged_into_main; }).length) + "</b><span>Trains waiting</span></div>" +
    '<div class="steven"><b>' + (mq.blocked ? "?" : mq.pending.count) + "</b><span>Work commits not in game main</span></div>" +
    "<div><b>" + (fl.blocked ? "?" : fl.items.filter(function (x) { return x.level === "warn"; }).length) + "</b><span>Health warnings</span></div></div>";
  h += '<p class="legend small">' + Object.keys(BR_COLORS).concat(Object.keys(BR_NEUTRAL)).map(who).join(" ") + ' <span class="who"><i style="background:#B8C0C4"></i>merged</span></p>';
  h += section("br-flags", "Health flags", fl, renderFlags, fl.blocked ? null : fl.items.length);
  h += section("br-who", "Which AI is working where", d.checkouts, function () { return renderWho(d); }, d.checkouts.blocked ? null : d.checkouts.items.length);
  h += section("br-trains", "Merge trains", d.trains, renderTrains, d.trains.blocked ? null : d.trains.items.length);
  h += section("br-queue", "kindling/work into the game's main", mq, renderQueue);
  d.repos.forEach(function (r) {
    var title = {engine: "Branching: the Kindling engine", work: "Branching: the game work repo", "game-main": "Branching: the game's main checkout"}[r.name] || r.name;
    h += section("br-repo-" + (r.name || r.source), title, r, function (r) {
      return '<p class="small"><code>' + E(r.path) + "</code>, trunk <code>" + E(r.main) + "</code>" + (r.checked_out ? ", checked out: <code>" + E(r.checked_out) + "</code>" : "") +
        (r.upstream ? "; against <code>" + E(r.upstream.ref) + "</code> " + E(r.upstream.sha) + ": +" + r.upstream.ahead + " −" + r.upstream.behind : "") + ". One row per branch, dots are its own commits on a shared time axis; a curve is where it forked (from main, or from the branch it is stacked on); ▤ a train, └ a branch it took in (the elbow is the merge); ‹ forked before the window; ⏸ stale.</p>" +
        '<div class="lanewrap">' + laneSVG(r, r.name === "engine" && !d.trains.blocked ? d.trains.items : []) + '</div><details><summary class="small">Table</summary>' + branchTable(r) + "</details>";
    }, r.blocked ? null : r.branches.length);
  });
  el.innerHTML = h;
  clearTimeout(BR_TIMER);
  if (!mq.blocked && mq.dry_run && mq.dry_run.state === "running" && current() === "branches") BR_TIMER = setTimeout(function () { load("branches"); }, 15000);
}
var BR_TIMER = null;
TABS.branches = {url: "/api/branches", render: renderBranches, sources: ["queue"]};
document.addEventListener("click", function (ev) {
  if (ev.target.id === "br-refresh") { ev.target.textContent = "Reading git…"; getJSON("/api/branches?fresh=1").then(renderBranches); }
});
