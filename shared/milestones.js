/* The Milestones page of dev-dashboard.html (Steven 2026-12-30: "the workflow engine dashboard should have a milestones
   section, so it's clear what the milestones are, and what tasks are prioritized to complete the vertical slice").
   Read-only, from GET /api/milestones (server/milestones.py), which reads the engine's handover/milestones.json, kept
   by the coordinator. Shows which milestone we are on, what "done" means for each ("3 of 7 done", counted from
   done_when only, never a guessed percentage), and the stack-ranked tasks, number 1 first, with who is on what.
   Nothing here asks Steven anything or makes a To judge card. Refreshes every 60 s while the page is open. */
window.kmMilestones = (function(){
  var el=null, base='', D=null, at=0, busy=false;
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]}); }
  function when(iso){ if(!iso) return ''; var d=new Date(iso); return isNaN(d)?esc(iso):esc(d.toLocaleString([], {weekday:'short', month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'})); }
  var MS={done:['Done','fr'], active:['We are here','ms-on'], next:['Next','wt'], later:['Later','fr']};
  var TS={now:['Working on it','ms-on'], next:['Up next','fr'], blocked:['Blocked','bad'], done:['Done','fr']};
  var EF={S:'small job', M:'medium job', L:'large job'};
  function pill(map, s){ var p=map[s]||[s,'fr']; return '<span class="wf-pill '+p[1]+'">'+esc(p[0])+'</span>'; }
  function pips(m){ if(!m.total) return ''; return '<span class="ms-pips" aria-hidden="true">'+m.done_when.map(function(x){ return '<i class="'+(x.done?'on':'')+'"></i>'; }).join('')+'</span>'; }
  function count(m){ return m.total?'<b>'+m.done+' of '+m.total+' done</b>':'<span class="jna">no done-when list yet</span>'; }
  function msHtml(m, active){
    var open=m.id===active;
    var h='<details class="ms-m'+(open?' ms-cur':'')+'"'+(open?' open':'')+'><summary><span class="ms-mn">'+esc(m.name)+'</span> '+pill(MS, m.id===active&&m.status!=='active'?'active':m.status)+
      ' <span class="ms-mc">'+count(m)+' '+pips(m)+'</span>'+(m.tasks_total?' <span class="small">· '+m.tasks_done+' of '+m.tasks_total+' tasks done</span>':'')+'</summary>';
    h+=m.total?'<p class="small ms-dwh">Done when:</p><ul class="ms-dw">'+m.done_when.map(function(x){
        return '<li class="'+(x.done?'y':'n')+'"><span class="ms-ck" aria-hidden="true">'+(x.done?'&#10003;':'')+'</span><span class="sr">'+(x.done?'done: ':'not yet: ')+'</span>'+esc(x.text)+'</li>'; }).join('')+'</ul>'
      :'<p class="small jna">What "done" means for this milestone is not written yet.</p>';
    return h+'</details>';
  }
  function taskHtml(t){
    var h='<li class="ms-t ms-'+esc(t.status)+'"><span class="ms-rk">'+(t.rank!=null?esc(t.rank):'?')+'</span><div class="ms-tb">';
    h+='<div class="ms-tt"><b>'+esc(t.title)+'</b> '+pill(TS, t.status)+'</div>';
    if(t.why) h+='<p class="ms-why">'+esc(t.why)+'</p>';
    var bits=[];
    bits.push(t.owner?'<b>'+esc(t.owner)+'</b>':'<span class="jna">nobody yet</span>');
    if(t.milestone_name) bits.push(esc(t.milestone_name));
    if(t.effort) bits.push(esc(EF[t.effort]||t.effort));
    if(t.depends_on.length) bits.push('after '+t.depends_on.map(function(x, i){ var open=t.depends_open.indexOf(x)>=0;
      return esc(t.depends_on_titles[i])+(open?' <span class="wf-flag">not done</span>':''); }).join(', '));
    h+='<p class="small ms-meta">'+bits.join(' · ')+'</p>';
    if(t.evidence) h+='<details class="ms-ev"><summary class="small">Evidence</summary><p class="small">'+esc(t.evidence)+'</p></details>';
    return h+'</div></li>';
  }
  function html(){
    if(!D) return '<p class="small">Reading the milestones…</p>';
    if(D.error) return '<div class="ms-err"><b>Milestones can\'t be shown:</b> '+esc(D.error)+'.'+
      (D.saved?' The file was last saved '+when(D.saved)+'.':'')+'<br><span class="small">'+(D.path?'Source: '+esc(D.path)+'. ':'')+'Nothing is guessed in its place.</span></div>';
    var ms=D.milestones||[], ts=D.tasks||[], act=ms.filter(function(m){ return m.id===D.active; })[0];
    var h='';
    if(D.sample) h+='<div class="ms-sample"><b>Sample data</b>: made up to show the layout. The real list comes from the coordinator.</div>';
    h+='<div class="ms-top">'+(D.goal?'<p class="ms-goal">'+esc(D.goal)+'</p>':'')+
      '<p class="ms-here">'+(act?'We are on <b>'+esc(act.name)+'</b>: '+count(act)+'.':'Every milestone is done.')+'</p>'+
      '<p class="small">Updated '+(D.updated?when(D.updated):'<span class="jna">(no date in the file)</span>')+(D.saved?' · file saved '+when(D.saved):'')+'</p></div>';
    if(D.problems&&D.problems.length) h+='<details class="ms-prob"><summary class="small"><span class="wf-flag">'+D.problems.length+' note'+(D.problems.length>1?'s':'')+' on the file</span> some entries don\'t fit; the rest shows as written</summary><ul class="small">'+
      D.problems.map(function(p){ return '<li>'+esc(p)+'</li>'; }).join('')+'</ul></details>';
    var now=ts.filter(function(t){ return t.status==='now'; });
    if(now.length) h+='<div class="ms-who"><b>On it now</b><ul>'+now.map(function(t){ return '<li><b>'+(t.owner?esc(t.owner):'<span class="jna">nobody yet</span>')+'</b> '+esc(t.title)+'</li>'; }).join('')+'</ul></div>';
    h+='<h3>Milestones <span class="cnt">'+ms.length+'</span></h3><div class="ms-ml">'+ms.map(function(m){ return msHtml(m, D.active); }).join('')+'</div>';
    var open=ts.filter(function(t){ return t.status!=='done'; }), done=ts.filter(function(t){ return t.status==='done'; });
    h+='<h3>To finish the vertical slice, in order <span class="cnt">'+open.length+' open</span></h3>';
    h+=open.length?'<ol class="ms-tl">'+open.map(taskHtml).join('')+'</ol>':'<p class="small">'+(ts.length?'Every ranked task is done.':'No tasks are ranked yet.')+'</p>';
    if(done.length) h+='<details class="ms-done"><summary class="small">'+done.length+' done</summary><ol class="ms-tl">'+done.map(taskHtml).join('')+'</ol></details>';
    return h+'<p class="small ms-src">From '+esc(D.path||'handover/milestones.json')+', kept by the coordinator; read '+when(D.at||new Date().toISOString())+', refreshed every minute while this page is open. Read-only: nothing here is a question for you.</p>';
  }
  function draw(){ if(el) el.innerHTML=html(); }
  function load(force){
    if(busy || (!force && D && Date.now()-at<60000)) return;
    busy=true; fetch(base+'/api/milestones',{cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('the dashboard server answered HTTP '+r.status); return r.json(); })
      .then(function(j){ D=j; D.at=new Date().toISOString(); })
      .catch(function(e){ D={error:'the dashboard server did not answer ('+String(e.message||e)+'); this page needs it running (python -m server in KindlingDashboard)'}; })
      .then(function(){ busy=false; at=Date.now(); draw(); });
  }
  function watch(){ if(document.body.dataset.page==='milestones') load(false); }
  return {init:function(node, b){ el=node; base=b||''; draw(); watch(); window.addEventListener('hashchange', function(){ setTimeout(watch, 0); }); setInterval(watch, 15000); },
          _html:function(d){ D=d; return html(); }};
})();
