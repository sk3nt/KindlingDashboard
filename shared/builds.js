/* The Builds page of dev-dashboard.html (engine task 99, step 6; Bengt). Read-only, from GET /api/builds
   (server/builds.py): the daily gate on game main (Steven 2026-12-14: "daily main only makes sense"), its ledger,
   the gate locks and copy, and the main build Play opens. Refreshes every 60 s while the page is open. */
window.kmBuilds = (function(){
  var el=null, base='', D=null, at=0, busy=false;
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]}); }
  function hm(iso){ if(!iso) return ''; var d=new Date(iso); return isNaN(d)?esc(iso):d.toLocaleString([], {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}); }
  function pill(r){ if(!r) return '<span class="small jna">not run</span>';
    // yielded (Tor 2026-12-17): the gate gave way to the day lane or Steven's playtest; says nothing about the game, runs again
    return r.result==='pass'?'<span class="wf-pill fr">pass</span>':r.result==='yielded'?'<span class="wf-pill wt" title="Gave way (day lane or playtest); runs again">yielded</span>':'<span class="wf-pill bad">'+esc(r.result||'?')+'</span>'; }
  // contaminated (engine gates.settle): Steven's playtest overlapped this run, so its frame times are not clean
  function dirty(x){ return x&&x.contaminated?'<br><span class="small"><span class="wf-flag" title="'+esc(x.contaminated)+'">contaminated</span> playtest overlapped: times not clean</span>':''; }
  // skipped (Steven 2026-12-22, "Yes, mark skipped"): a check that was skipped lets the gate pass, never silently
  function skipNote(x){ return x&&x.skipped&&x.skipped.length?'<br>'+x.skipped.map(function(s){ return '<span class="wf-pill wt" title="Passed without this check">skipped</span> <span class="small">'+esc(s.check)+': '+esc(String(s.why||'').replace(/^skipped:\s*/,''))+'</span>'; }).join('<br>'):''; }
  function num(v, unit){ return v==null?'':esc(v)+(unit||''); }
  function blocked(x, what){ return '<div class="jblocked"><b>Blocked:</b> '+esc(what)+': '+esc(x.reason)+'</div>'; }
  function fastCell(f){ if(!f) return '<td>'+pill(null)+'</td>';
    return '<td>'+pill(f)+(f.forced?' <span class="wf-flag">forced '+esc(f.forced)+'</span>':'')+'<br><span class="small">'+
      (f.p95_ms!=null?'smoke p95 '+num(f.p95_ms,' ms'):'')+(f.build_s!=null?' · build '+Math.round(f.build_s)+' s':'')+'</span>'+
      (f.result!=='pass'&&f.reason?'<br><span class="small">'+esc(f.reason)+'</span>':'')+dirty(f)+'</td>'; }
  function nightCell(n){ if(!n) return '<td>'+pill(null)+'</td>';
    return '<td>'+pill(n)+'<br><span class="small">'+(n.route_done!=null?'route '+(n.route_done?'completed':'not completed')+', '+num(n.falls)+' falls, '+num(n.route_m,' m'):'')+
      (n.p99_ms!=null?' · p99 '+num(n.p99_ms,' ms'):'')+'</span>'+skipNote(n)+
      (n.result!=='pass'&&n.reason?'<br><span class="small">'+esc(n.reason)+'</span>':'')+dirty(n)+'</td>'; }
  function dailyCell(d){ if(!d) return '<td>'+pill(null)+'</td>';
    return '<td>'+pill(d)+(d.result==='pass'&&d.skipped&&d.skipped.length?' <span class="wf-pill wt">skipped</span>':'')+(d.on_main===false?' <span class="wf-flag" title="Gated by hand on a commit not in game main">not main</span>':'')+'<br><span class="small">'+esc(hm(d.finished))+'</span>'+(d.result!=='pass'&&d.reason?'<br><span class="small">'+esc(d.reason)+'</span>':'')+'</td>'; }
  function row(r, head){ return '<tr'+(head?' class="wf-cur"':'')+'><td><span class="mono">'+esc(r.short)+'</span>'+(head?' <span class="wf-pill fr">main</span>':'')+
      '<br><span class="small">'+esc(r.subject)+'</span></td>'+dailyCell(r.daily)+fastCell(r.fast)+nightCell(r.night)+
      '<td><span class="small">'+esc(hm(r.last))+(r.earlier_runs?'<br>'+r.earlier_runs+' earlier run'+(r.earlier_runs>1?'s':''):'')+'</span></td></tr>'; }
  var NEXT={off:'Off', done:'Done', due:'Due today', waiting:'Waiting for the day lane', blocked:'Blocked'};
  function html(){
    var h='';
    if(!D) return h+'<p class="small">Reading the gate ledger…</p>';
    if(D.error) return h+'<div class="jblocked"><b>Live only</b> needs the dashboard server (python -m server in KindlingDashboard): '+esc(D.error)+'</div>';
    var m=D.main||{}, p=m.play||{}, nx=D.next||{}, g=D.gate||{};
    // 1. game main now: its gate and the build Play opens
    h+='<h3>Game main '+(m.head?'<span class="mono">'+esc(m.head)+'</span>':'')+'</h3>';
    if(m.blocked) h+=blocked(m, 'game main');
    else h+='<p class="small">'+esc(m.subject)+'</p>';
    if(m.row){ var dd=m.row.daily; h+='<p>Daily gate on main\'s head: '+pill(dd)+(dd&&dd.reason?' <span class="small">'+esc(dd.reason)+'</span>':'')+skipNote(dd)+'</p>'; }
    else if(m.head) h+='<p>Daily gate on main\'s head: <span class="wf-flag">not gated</span> <span class="small">no ledger row for '+esc(m.head)+' yet.</span></p>';
    if(p.blocked) h+=blocked(p, 'Play main');
    else if(p.folder) h+='<p>Play main opens <span class="mono">'+esc(p.folder)+'</span> '+(p.current?'<span class="wf-pill fr">current</span>':'<span class="wf-flag stop">stale</span>')+
      ' <span class="small">'+esc(p.why||'')+(p.built?' · built '+esc(hm(p.built)):'')+'</span>'+(p.building?'<br><span class="small"><b>Being made now:</b> '+esc(p.building)+'</span>':'')+'</p>';
    else h+='<p><span class="wf-flag stop">No main build</span> <span class="small">'+esc(p.missing||'')+'</span></p>';
    // 2. the next daily gate
    h+='<h3>Next daily gate <span class="wf-pill'+(nx.state==='off'||nx.state==='blocked'?' bad':nx.state==='due'?' wt':' fr')+'">'+esc(NEXT[nx.state]||nx.state)+'</span></h3><p class="small">'+esc(nx.why)+'</p>';
    h+='<p class="small">[gate] '+(g.enabled?'on':'off')+' · daily at '+esc(g.daily_at||'not set')+' · day lane ends '+esc(g.day_lane_end)+' · player '+esc(g.route_player_name)+
      ' · reconciled levels checked: '+(g.night_levels&&g.night_levels.length?esc(g.night_levels.join(', ')):'none')+'</p>';
    // 3. bench and copy
    var L=D.locks||{}, C=D.copy||{};
    h+='<h3>Bench the gate needs</h3>';
    if(L.blocked) h+=blocked(L, 'locks');
    else h+='<ul class="wf-bl">'+(L.items||[]).map(function(l){ return '<li><b>'+esc(l.name)+'</b> '+(l.held?'held by '+esc(l.by)+(l.stale?' <span class="wf-flag stop">stale</span>':'')+' since '+esc(hm(l.since))+' <span class="small">'+esc(l.why||'')+'</span>':'<span class="wf-pill fr">free</span>')+
      (l.waiting&&l.waiting.length?' <span class="small">· '+l.waiting.length+' waiting: '+esc(l.waiting.map(function(w){return w.by;}).join(', '))+'</span>':'')+'</li>'; }).join('')+'</ul>';
    h+='<p class="small">Gate copy <span class="mono">'+esc(C.path||'copies/gate')+'</span>: '+(C.blocked?esc(C.reason):!C.exists?esc(C.note):'at <span class="mono">'+esc(C.commit)+'</span>, '+(C.clean?'clean':C.changed+' changed files'))+'</p>';
    // 4. the ledger
    var Lg=D.ledger||{};
    h+='<h3>Gate ledger'+(Lg.total!=null?' <span class="cnt">'+Lg.total+' commits, '+Lg.daily_pass+' daily passes'+(Lg.daily_pass_skipped?', '+Lg.daily_pass_skipped+' of them with a check skipped':'')+'</span>':'')+'</h3>';
    if(Lg.blocked) h+=blocked(Lg, 'ledger');
    else h+='<div class="wf-qt-wrap"><table class="wf-qt"><thead><tr><th>Commit</th><th>Daily</th><th>Fast: build and smoke</th><th>Night: route bot</th><th>Last run</th></tr></thead><tbody>'+
      (Lg.items||[]).map(function(r){ return row(r, m.head&&r.short===m.head); }).join('')+'</tbody></table></div>';
    return h+'<p class="small jsrc">From the engine\'s logs/gates/&lt;commit&gt;.json, config/runner.toml [gate], logs/locks, copies/gate and game Builds/main-*-playtest, read '+esc(hm(D.at))+' (refreshed every minute while this page is open). Read-only.</p>';
  }
  function draw(){ if(el) el.innerHTML=html(); }
  function load(force){
    if(busy || (!force && D && Date.now()-at<60000)) return;
    busy=true; fetch(base+'/api/builds'+(force?'?fresh=1':''),{cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(function(j){ D=j; }).catch(function(e){ D={error:String(e.message||e)}; })
      .then(function(){ busy=false; at=Date.now(); draw(); });
  }
  function watch(){ if(document.body.dataset.page==='builds') load(false); }
  return {init:function(node, b){ el=node; base=b||''; draw(); watch(); window.addEventListener('hashchange', function(){ setTimeout(watch, 0); }); setInterval(watch, 15000); },
          _html:function(d){ D=d; return html(); }};
})();
