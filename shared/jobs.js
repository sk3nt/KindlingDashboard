/* The Jobs section of dev-dashboard.html (task 108; Steven 2026-12-11: "make dev-dashboard.html interactive. 'Jobs'
   view that shows what needs Steven, runs playtests, takes replies to Claude Code, shows the queue and the cost of each
   run."). Live from the dashboard server (python -m server, /api/jobs); without it, the build's snapshot, marked not
   live. Every action is Steven's (his token, rule 10), asks first, and is logged by the server. Needs kmAct
   (kindling/lockview.py ACTIONS_JS) for the token, replies, playtest dialog and posting. */
var kmJobs = (function(){
  var el, base, snap, data = null, timer = null, title0 = document.title, live = false, drafts = {}, lastDec = null;
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]}); }
  function md(s){ return esc(s).replace(/`([^`]+)`/g,'<code>$1</code>'); }
  function usd(x){ return x==null ? '<span class="jna">not set</span>' : '$'+Number(x).toFixed(2); }
  function hm(iso){ if(!iso) return ''; var d=new Date(iso); return isNaN(d) ? esc(iso) : d.toLocaleString([], {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}); }
  function btn(label, act, attrs, cls){ return '<button type="button" class="jb'+(cls?' '+cls:'')+'" data-j="'+act+'" '+(attrs||'')+'>'+label+'</button>'; }
  function A(k,v){ return 'data-'+k+'="'+esc(v)+'"'; }

  function confirmAct(title, what, run){
    var d=document.createElement('dialog'); d.className='kmd jconfirm'; document.body.appendChild(d);
    d.innerHTML='<h3>'+esc(title)+'</h3><div class="ask">'+what+'</div><div class="foot"><span class="meta js"></span><button class="kbtn" data-x>Cancel</button><button class="kbtn go" data-y>Confirm</button></div>';
    d.showModal(); var close=function(){ d.close(); d.remove(); };
    d.querySelector('[data-x]').onclick=close;
    d.querySelector('[data-y]').onclick=function(){ var b=this; b.disabled=true; d.querySelector('.js').textContent='Working...';
      run().then(function(r){ d.querySelector('.js').innerHTML='<span class="ok">Done. Logged.</span>'; setTimeout(close, 900); refresh(); return r; })
        .catch(function(e){ d.querySelector('.js').innerHTML='<span class="bad">'+esc(e.message)+'</span>'; b.disabled=false; }); };
  }

  // Steven 2026-12-11: "on the dashboard, remove the "needs you" block, since it's repeated in the Open tasks block",
  // then "remove the "needs steven" block, instead add this to the Open tasks block, as an item if not already present".
  // A card for a task on the board is a "Needs you" marker on its row; every other card (Steven-only items, decisions,
  // watcher to-dos, blocked steps, spend approvals, held runs) and every blocked source is a board row of its own under
  // the "Decisions" epic. Sessions waiting on him stay in the strip. Jobs keeps one line of counts.
  function clip(x, k){ x=String(x||''); return x.length<=k ? x : x.slice(0,k).replace(/\s+\S*$/,'')+'…'; }
  function boardRows(){ var m={}; document.querySelectorAll('#tasks tr.trow[data-task]').forEach(function(r){ m[r.getAttribute('data-task')]=r; }); return m; }
  function onBoard(c, rows){ return c.task!=null && rows[String(c.task)]; }
  function others(n){ var rows=boardRows(); return n.cards.filter(function(c){ return !onBoard(c, rows) && c.kind!=='session'; }); }
  function slimHtml(n){
    var rows=boardRows(), nb=n.cards.filter(function(c){ return onBoard(c, rows); }).length, ns=n.cards.filter(function(c){ return c.kind==='session'; }).length;
    var no=others(n).length+(n.sources||[]).filter(function(s){return !s.ok}).length;
    return '<div class="jpart jslim" id="jneeds"><p class="jslimhead"><b>Needs you '+n.count+'</b>: '+
      '<a href="#alltasks" data-j="needs">'+(nb+no)+' items on the board</a> ('+nb+' tasks, '+no+' under Decisions)'+
      (ns?', '+ns+' session'+(ns>1?'s':'')+' in the strip below':'')+'.</p></div>';
  }
  var KIND={'stevo-only':'Steven only','watcher to-do':'To-do','blocked step':'Step','decision':'Decision','approve':'Spend','held run':'Held run','task':'Task','accept':'Accept'};
  function decRows(n){
    var rs=others(n).map(function(c){
      var b=(live&&c.kind==='approve')?btn('Approve '+esc((c.action.match(/\$[\d.]+/)||[''])[0]),'approve',A('est',c.estimate_id)+' '+A('what',c.action),'go'):'';
      var det=c.action+'\nWhy you: '+c.why+'\nWaiting costs: '+c.cost+'\nSource: '+c.source;
      return '<tr class="trow nrow needyou" data-epic="Decisions" data-k="steven" data-detail="'+esc(det)+'" aria-expanded="false"><td class="num">'+esc(KIND[c.kind]||(/^to-do/.test(c.kind)?'To-do':c.kind))+'</td>'+
        '<td><button type="button" class="xpand" aria-label="Expand">&#9656;</button><span title="'+esc(det)+'">'+md(c.action)+'</span> <span class="jneed">Needs you</span></td>'+
        '<td><span class="small">'+esc(n.group_titles[c.group])+'</span></td><td class="stl">Steven</td><td class="stl"><span title="'+esc(c.cost)+'">Waiting costs: '+esc(clip(c.cost,60))+'</span></td><td class="acts">'+b+'</td></tr>';
    });
    (n.sources||[]).filter(function(s){return !s.ok}).forEach(function(s){
      rs.push('<tr class="trow nrow needyou" data-epic="Decisions" data-k="blocked" data-detail="'+esc('Blocked source: '+s.name+'\n'+s.reason)+'" aria-expanded="false"><td class="num">Source</td>'+
        '<td><button type="button" class="xpand" aria-label="Expand">&#9656;</button><span title="'+esc(s.reason)+'">Blocked: '+esc(s.name)+'</span> <span class="jneed">Needs you</span></td>'+
        '<td><span class="small">Blocked source</span></td><td class="stl">Steven</td><td class="stl">'+esc(clip(s.reason,80))+'</td><td class="acts"></td></tr>');
    });
    return rs;
  }
  function markBoard(n){
    var rows=boardRows(), by={};
    n.cards.forEach(function(c){ if(onBoard(c, rows)) (by[String(c.task)]=by[String(c.task)]||[]).push(c); });
    Object.keys(rows).forEach(function(k){
      var r=rows[k], cs=by[k]; r.querySelectorAll('.jneed,.jneedacts').forEach(function(x){ x.remove(); });
      r.classList.toggle('needyou', !!cs); if(!cs) return;
      var t=r.cells[1] && r.cells[1].querySelector('span[title]'), s=document.createElement('span');
      s.className='jneed'; s.textContent='Needs you'; s.title=cs.map(function(c){ return c.action+' (why you: '+c.why+')'; }).join('\n');
      if(t) t.after(' ', s);
      var acc=cs.some(function(c){ return c.kind==='accept'; }), a=r.querySelector('td.acts');
      if(live&&acc&&a){ var w=document.createElement('span'); w.className='jneedacts';
        w.innerHTML=btn('Accept','accept',A('task',k))+btn('Send back','sendback',A('task',k)); a.prepend(w); }
    });
    var tb=document.querySelector('#tasks tbody');
    var h=decRows(n).join('');
    if(tb && h!==lastDec){ lastDec=h;   // unchanged rows stay, so an open row stays open across refreshes
      tb.querySelectorAll('tr.nrow').forEach(function(r){ var d=r.nextElementSibling; if(d&&d.classList.contains('detrow')) d.remove(); r.remove(); });
      tb.insertAdjacentHTML('afterbegin', h);
      var eb=document.querySelector('#alltasks ul.epics button[data-epic="Decisions"] .ec'); if(eb) eb.textContent=tb.querySelectorAll('tr.nrow').length; }
    if(window.kmBoard) window.kmBoard.draw();
  }

  function bld(b, why){
    return '<li><b>'+esc(b.exe.split(/[\\/]/).slice(-2).join('/'))+'</b>'+(why?' <span class="small">('+esc(why)+')</span>':'')+'<br><span class="small">'+(b.commit?'commit '+esc(b.commit)+', ':'')+'built '+esc(b.built)+', from '+esc(b.report)+'</span><br><span class="small">Smoke: '+esc(b.smoke)+'</span></li>';
  }

  function playHtml(d){
    var h='<div class="jpart" id="jplay"><h3>Playtests <span class="cnt">'+d.playtests.length+'</span></h3>';
    h+= d.gpu_busy ? '<div class="jblocked"><b>'+esc(d.gpu_busy)+'</b> Play is refused while another job holds the GPU. In the late-evening lane (17:45 to 22:00) you can choose to queue for it instead.</div>' : '<p class="small ok">GPU free.</p>';
    if(!d.playtests.length) h+='<p class="small">No task is asking you to playtest now. A card appears only when a task asks, with the build it asks about; Play never offers an older build, the editor or a main build.</p>';
    h+=d.playtests.map(function(p){
      var last=[]; if(p.played) last.push('played '+hm(p.played.ts)); if(p.score) last.push('fun '+p.score.fun+', look '+p.score.look+' ('+hm(p.score.ts)+')'); if(p.acceptance) last.push(p.acceptance.verdict.replace('_',' ')+' '+hm(p.acceptance.ts));
      var opts=''; for(var i=1;i<=10;i++) opts+='<option>'+i+'</option>';
      return '<div class="jcard jpt"><div><b>T'+p.task+' '+esc(p.title)+'</b>'+(last.length?'<p class="small">'+esc(last.join(' · '))+'</p>':'')+
        '<p class="small jask"><b>Asked:</b> '+esc(p.ask)+'</p>'+
        (p.look_for.length?'<div class="jlook"><b>Look for</b><ol>'+p.look_for.map(function(x){ return '<li>'+esc(x)+'</li>'; }).join('')+'</ol></div>':
          '<p class="jnolook"><b>'+esc(p.look_for_missing)+'</b>: this ask says nothing about what to check. Use Reply to ask for its Look for list before you play.</p>')+
        '<ul class="jbuilds">'+bld(p.build, p.picked)+'</ul>'+
        (p.older.length?'<details class="jolder"><summary class="small">Older builds ('+p.older.length+'), for reference; Play never launches these</summary><ul class="jbuilds">'+p.older.map(function(b){ return bld(b); }).join('')+'</ul></details>':'')+
        (live?'<div class="jbs">'+btn('Play','play',A('task',p.task)+' '+A('title',p.title)+' '+A('exe',p.build.exe),'go')+(p.k==='review'?btn('Accept','accept',A('task',p.task))+btn('Send back','sendback',A('task',p.task)):'')+btn('Reply','reply',A('target','task:'+p.task)+' '+A('label','T'+p.task))+'</div>'+
        '<form class="jscore" data-task="'+p.task+'"><label>Fun <select name="fun" aria-label="Fun 1 to 10">'+opts+'</select></label><label>Look <select name="look" aria-label="Look 1 to 10">'+opts+'</select></label>'+
        p.look_for.map(function(x,i){ return '<label class="jlfa"><span class="small">'+(i+1)+'. '+esc(x)+'</span><input name="lf" data-q="'+esc(x)+'" placeholder="What you saw" aria-label="Answer to look for '+(i+1)+'"></label>'; }).join('')+
        '<input name="note" placeholder="'+(p.look_for.length?'Anything else':'Note')+'" aria-label="Score note"><label class="small"><input type="checkbox" name="elsewhere"> I played it outside the dashboard</label>'+btn('Save score','score',A('task',p.task))+'</form>':'')+'</div></div>';
    }).join('');
    return h+'</div>';
  }

  function lanesHtml(d){
    var h='<div class="jpart" id="jlanes"><h3>Queued and running</h3>';
    h+=(d.lanes||[]).map(function(l){
      var a=l.active||[];
      return '<h4>'+esc(l.name)+' <span class="cnt">'+a.length+'</span></h4>'+(a.length?'<ul class="jruns">'+
        a.map(function(j){ return '<li class="jcard"><div><b>'+esc(j.step)+'</b> <span class="small">job '+esc((j.job_id||'').slice(0,8))+'</span>'+
          '<dl class="jdl"><dt>Version</dt><dd>'+esc(j.step_version||'not recorded')+'</dd><dt>Model</dt><dd>'+esc(j.model||'none')+'</dd><dt>State</dt><dd>'+esc(j.state)+'</dd><dt>ETA</dt><dd>'+(j.eta?hm(j.eta):'<span class="jna">not recorded</span>')+'</dd>'+
          (j.estimate_usd!=null?'<dt>Estimate</dt><dd>'+usd(j.estimate_usd)+'</dd>':'')+'</dl></div></li>'; }).join('')+'</ul>' : '<p class="small">Nothing queued or running.</p>');
    }).join('');
    var rs=(d.resources||[]);
    h+='<h4>Locks</h4><ul class="jlocks">'+rs.map(function(r){ var w=(r.queue||r.waiters||[]);
      return '<li><b>'+esc(r.name)+'</b> '+(r.held?'held by '+esc(r.by)+(r.est_min!=null?', expects '+r.est_min+' min':'')+(r.since?' since '+hm(r.since):''):'<span class="ok">free</span>')+(w.length?' · '+w.length+' waiting (next '+esc(w[0].by)+')':'')+'</li>'; }).join('')+'</ul>';
    h+=(d.blocked||[]).map(function(b){return '<div class="jblocked"><b>Blocked: '+esc(b.source)+'</b> '+esc(b.reason)+'</div>'}).join('');
    return h+'</div>';
  }

  function costHtml(d){
    var c=d.cost||{}, h='<div class="jpart" id="jcost"><h3>Cost per run</h3>';
    if(c.blocked) return h+'<div class="jblocked big"><b>Blocked: spend unreadable</b> '+esc(c.blocked)+'</div></div>';
    h+='<div class="jtiles">'+(c.games||[]).map(function(g){
      var pct = g.ceiling_usd ? Math.min(100, 100*g.spent_today_usd/g.ceiling_usd) : 0;
      var caps = Object.keys(g.per_run_cap_usd||{}).map(function(k){return k+' '+usd(g.per_run_cap_usd[k])}).join(', ');
      return '<div class="jtile"><b>'+esc(g.game)+'</b><p>Today '+usd(g.spent_today_usd)+' of ceiling '+usd(g.ceiling_usd)+(g.warn_usd?' (warn at '+usd(g.warn_usd)+')':'')+'</p>'+
        (g.ceiling_usd?'<div class="jbar"><i style="width:'+pct+'%"></i></div>':'<p class="small">No ceiling set: paid runs for '+esc(g.game)+' hold (rule 6).</p>')+
        '<p class="small">Spent to date '+usd(g.spent_total_usd)+'. Per-run caps: '+(caps||'none set')+'.</p></div>';
    }).join('')+'</div>';
    var es=c.estimates||[];
    var act0=es.filter(function(e){return /^(needs approval|approved)/.test(e.status)}), rest=es.filter(function(e){return act0.indexOf(e)<0});
    var nAll=es.length; es = act0.concat(rest.slice(0,5));
    h+='<h4>Runs <span class="cnt">'+nAll+'</span></h4>'+(nAll>es.length?'<p class="small">Showing every run awaiting approval or running and the latest '+Math.min(5,rest.length)+' others.</p>':'')+(es.length?'<ul class="jruns">'+es.map(function(e){
      var act = e.actual_usd!=null ? usd(e.actual_usd) : '<span class="jna">'+(e.status==='expired'||/^free/.test(e.status)?'not run':'after the run')+'</span>';
      return '<li class="jcard'+(e.status==='needs approval'?' g-spend':'')+'"><div><b>'+esc(e.what)+'</b><p class="small">'+esc(e.game)+', '+hm(e.created_at)+'</p>'+
        '<dl class="jdl"><dt>Estimate</dt><dd>'+usd(e.estimate_usd)+'</dd><dt>Cap</dt><dd>'+usd(e.per_run_cap_usd)+'</dd><dt>State</dt><dd>'+esc(e.status)+'</dd><dt>Actual</dt><dd>'+act+'</dd></dl>'+
        (live&&e.status==='needs approval'?'<div class="jbs">'+btn('Approve '+usd(e.estimate_usd),'approve',A('est',e.estimate_id)+' '+A('what',e.what+' '+usd(e.estimate_usd)),'go')+'</div>':'')+'</div></li>';
    }).join('')+'</ul>' : '<p class="small">No estimates in the ledger.</p>');
    return h+'<p class="small jsrc">From '+esc(c.source)+' and '+esc(c.limits)+', read '+hm(c.read_at)+'. No approval means no spend.</p></div>';
  }

  function render(){
    var d=data, n=d.needs;
    window.kmTitleOwner = true;
    document.title = (n.count ? '\u{1F7E0}'+n.count+' ' : '') + title0;
    var tok = d.steven_token||{};
    var head='<div class="jhead"><h2>Jobs</h2>'+(live?'<span class="jlive">Live, '+hm(d.at)+'</span>':'<span class="jsnap">Not live: '+esc(d.snapshot_of||'snapshot')+'. Start the dashboard server for live state and actions.</span>')+
      (live?(tok.on?(window.kmAct&&kmAct.hasToken()?'<span class="ok jtok">Steven token set</span>':btn('Set Steven token','token','','go')):'<span class="bad jtok">Actions off: '+esc(tok.reason)+'</span>'):'')+'</div>';
    var cs=(d.cost||{}), wait=((cs.estimates||[]).filter(function(e){return e.status==='needs approval'}).length);
    var ct=(snap&&snap.counts)||(d.counts)||null;   // the page's task counts (UX plan step 2: one row, in the Jobs header)
    head+='<nav class="jjump" aria-label="Jobs parts">'+(ct?'<a href="#alltasks" data-j="f-active">In progress <b>'+ct.active+'</b></a><a href="#alltasks" data-j="f-ready">Ready <b>'+ct.ready+'</b></a>':'')+
      '<a href="#alltasks" data-j="needs" class="jneedchip">Needs you <b>'+n.count+'</b></a>'+(live?'<a href="#jplay">Playtests <b>'+d.playtests.length+'</b></a>'+
      '<a href="#jlanes">Running <b>'+(d.lanes||[]).reduce(function(a,l){return a+(l.active||[]).length},0)+'</b></a><a href="#jcost">'+(cs.blocked?'Spend <b class="bad">blocked</b>':'Spend to approve <b>'+wait+'</b>')+'</a>':'')+(ct?'<span class="jdone">Done <b>'+ct.done+'</b> of '+ct.total+'</span>':'')+'</nav>';
    if(live) head+='<p class="small">'+esc(d.replies_note)+'</p>';
    var body = slimHtml(n) + (live ? playHtml(d) + lanesHtml(d) + costHtml(d) :
      ['Playtests','Queued and running','Cost per run'].map(function(t){return '<div class="jpart"><h3>'+t+'</h3><div class="jblocked"><b>Live only</b> needs the dashboard server: python -m server in KindlingDashboard.</div></div>'}).join(''));
    el.innerHTML = head + '<div class="jgrid">'+body+'</div>';
    el.querySelectorAll('form.jscore').forEach(function(f){ var d=drafts[f.getAttribute('data-task')]; if(!d) return;
      f.fun.value=d.fun; f.look.value=d.look; f.note.value=d.note; f.elsewhere.checked=d.elsewhere;
      f.querySelectorAll('input[name=lf]').forEach(function(x,i){ x.value=(d.lf||[])[i]||''; }); });
    markBoard(n);
    if(live){ var asked={}; d.playtests.forEach(function(p){ asked[String(p.task)]=1; });   // a board Playtest only where a task asks
      document.querySelectorAll('#tasks button[data-act="playtest"]').forEach(function(x){ x.hidden=!asked[x.getAttribute('data-task')]; }); }
    var tile=document.querySelector('.counts .steven b'); if(tile) tile.textContent=n.count;   // same list as the title
  }
  function keep(ev){ var f=ev.target.closest && ev.target.closest('form.jscore'); if(!f) return;
    drafts[f.getAttribute('data-task')]={fun:f.fun.value, look:f.look.value, note:f.note.value, elsewhere:f.elsewhere.checked,
      lf:[].map.call(f.querySelectorAll('input[name=lf]'),function(x){ return x.value; })}; }
  function busy(){ var a=document.activeElement; return a && el.contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName); }

  function refresh(){
    return fetch(base+'/api/jobs', {cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(function(j){ live=true; data=j; if(!busy()) render(); })
      .catch(function(){ live=false; if(snap){ data=snap; render(); } else el.innerHTML='<p class="jsnap">Not live, and this page has no snapshot.</p>'; });
  }

  function onClick(ev){
    var b=ev.target.closest('[data-j]'), tb=document.getElementById('tasks');
    if(!b || !(el.contains(b) || (tb && tb.contains(b)))) return; ev.preventDefault(); ev.stopPropagation();
    var j=b.getAttribute('data-j'), K=window.kmAct;
    if(j==='needs' || j.slice(0,2)==='f-'){ if(window.kmBoard) window.kmBoard.filter(j==='needs'?'needyou':j.slice(2)); var at=document.querySelector('#alltasks .filters')||document.getElementById('alltasks');   // past the epic list on phones
      if(at) window.scrollTo({top:at.getBoundingClientRect().top+window.scrollY-64, behavior:'instant'}); return; }
    if(!K){ return; }
    if(j==='token') return K.askToken(refresh);
    if(j!=='reply' && !K.hasToken()) return K.askToken();
    var task=b.getAttribute('data-task');
    if(j==='reply') return K.replyTo(b.getAttribute('data-target'), b.getAttribute('data-label'), b.getAttribute('data-ask'));
    if(j==='play') return K.playtest(task, b.getAttribute('data-title'), b.getAttribute('data-exe'));
    if(j==='accept') return confirmAct('Accept T'+task, 'Writes <code>Accepted: Steven, '+new Date().toISOString().slice(0,10)+' (dashboard)</code> at the end of <code>handover/queue/tasks/'+esc(task)+'.md</code>, regenerates the queue index and logs an acceptance event.', function(){ return K.post('/api/action/accept',{task:task}); });
    if(j==='sendback'){
      var why=window.prompt('Send T'+task+' back: what should change? (goes to its notes and to the session as a reply)'); if(!why||!why.trim()) return;
      return confirmAct('Send T'+task+' back', 'Adds a signed &ldquo;sent back&rdquo; line to the task\'s notes and a reply for its session:<br><i>'+esc(why)+'</i>', function(){ return K.post('/api/action/sendback',{task:task, reason:why}); });
    }
    if(j==='approve') return confirmAct('Approve spend', 'Writes the one-time approval for <b>'+esc(b.getAttribute('data-what'))+'</b> (<code>approvals/'+esc(b.getAttribute('data-est'))+'.json</code>, valid at most 2 hours, for this exact estimate) and logs an approval event. The run still goes through the budget client and its caps.', function(){ return K.post('/api/action/approve',{estimate_id:b.getAttribute('data-est')}); });
    if(j==='score'){
      var f=b.closest('form'); var fun=f.fun.value, look=f.look.value, el2=f.elsewhere.checked;
      var note=[].map.call(f.querySelectorAll('input[name=lf]'),function(x,i){ return x.value.trim()?('Look for '+(i+1)+' ('+x.getAttribute('data-q')+'): '+x.value.trim()):''; }).filter(Boolean).concat(f.note.value.trim()?[f.note.value.trim()]:[]).join(' | ');
      return confirmAct('Score T'+task, 'Saves a score event: fun <b>'+esc(fun)+'</b>, look <b>'+esc(look)+'</b>'+(note?', &ldquo;'+esc(note)+'&rdquo;':'')+(el2?' (played outside the dashboard)':'')+'.', function(){ return K.post('/api/action/score',{task:task, fun:+fun, look:+look, note:note, played_elsewhere:el2}).then(function(r){ delete drafts[task]; return r; }); });
    }
  }

  function init(target, b, snapshot){
    el=target; base=b||''; snap=snapshot; if(snap) snap.live=false;
    el.addEventListener('click', onClick); el.addEventListener('input', keep);
    var tb=document.getElementById('tasks'); if(tb) tb.addEventListener('click', onClick, true); el.addEventListener('change', keep);
    refresh(); timer=setInterval(refresh, 15000);
  }
  return {init:init, refresh:refresh};
})();
