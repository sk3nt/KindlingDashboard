/* The Jobs section of dev-dashboard.html (task 108; Steven 2026-12-11: "make dev-dashboard.html interactive. 'Jobs'
   view that shows what needs Steven, runs playtests, takes replies to Claude Code, shows the queue and the cost of each
   run."). Live from the dashboard server (python -m server, /api/jobs); without it, the build's snapshot, marked not
   live. Every action is Steven's (his token, rule 10), asks first, and is logged by the server. Needs kmAct
   (kindling/lockview.py ACTIONS_JS) for the token, replies, playtest dialog and posting. */
var kmJobs = (function(){
  var el, elR = null, elT = null, range = '90d', base, snap, data = null, timer = null, title0 = document.title, live = false, drafts = {}, lastDec = null;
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
  function others(n){ var rows=boardRows(); return n.cards.filter(function(c){ return !onBoard(c, rows); }); }
  function slimHtml(n){
    var rows=boardRows(), nb=n.cards.filter(function(c){ return onBoard(c, rows); }).length, ns=n.cards.filter(function(c){ return c.kind==='session'; }).length;
    var no=others(n).length+(n.sources||[]).filter(function(s){return !s.ok}).length;
    return '<div class="jpart jslim" id="jneeds" data-pg="dashboard"><p class="jslimhead"><b>Needs you '+n.count+'</b>: '+
      '<a href="#/tasks" data-j="needs">'+(nb+no)+' items</a> ('+nb+' tasks on the board, <a href="#/decisions">'+no+' under Decisions</a>'+(ns?', '+ns+' of them session'+(ns>1?'s':'')+' waiting on you':'')+').</p></div>';
  }
  var KIND={'session':'Session','stevo-only':'Steven only','watcher to-do':'To-do','blocked step':'Step','decision':'Decision','approve':'Spend','held run':'Held run','task':'Task','accept':'Accept'};
  // Steven 2026-12-12: "I should be able to action each decision, so it unblocks and is removed from the decisions
  // queue". Each row offers the options its source offers (server: jobs._options), recommended first, then Other;
  // rows whose source offers none say so and keep Reply. Task rows also sit on the board, so outside the Decisions
  // page they stay hidden here.
  // Steven 2026-12-14: "I've already answered this, make sure we don't duplicate on questions like these". Every card
  // shows his last answer verbatim (and the coordinator's answer to a question he asked), so nothing is asked blind;
  // a card asked again says why. Server: kindling/askguard.py via jobs._drop_decided.
  function dayHm(iso){ var t=tOf(iso); if(!t) return ''; var d=new Date(t); return d.getDate()+' '+['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getMonth()]+' '+hmS(t); }
  function laHtml(la, re){
    var h='';
    if(re) h+='<div class="la-re"><b>Asked again because:</b> '+esc(re)+'</div>';
    if(la) h+='<div class="la"><b>You said on '+esc(dayHm(la.at))+':</b> “'+esc(la.text||la.choice)+'”'+(la.question?' <span class="small">(your question)</span>':'')+
      (la.reopen_at?' <span class="small">· back on '+esc(String(la.reopen_at).slice(0,10))+'</span>':'')+
      (la.coordinator?'<div class="la-co"><b>'+esc(la.answered_by||'Coordinator')+' answered:</b> '+esc(la.coordinator)+'</div>':'')+'</div>';
    return h;
  }
  function waitHtml(list, pg){ if(!list||!list.length) return '';
    return '<section class="wf-card" id="jwaiting'+(pg==='judge'?'j':'')+'" data-pg="'+pg+'"><h3>Waiting on coordinator <span class="cnt">'+list.length+'</span></h3><p class="small">You asked a question instead of answering. Each comes back to you with the coordinator\'s answer; none counts as waiting on you.</p><ul class="wf-dd">'+
      list.map(function(w){ return '<li><div class="dq">'+(w.task!=null?'T'+esc(w.task)+' · ':'')+esc(clip(w.ask,160))+'</div><div>You asked on '+esc(dayHm(w.at))+': “'+esc(clip(w.question,240))+'”</div><div>'+
        (w.status==='read'?'<span class="wf-pill wt">read by '+esc(w.read_by||'the coordinator')+', answer pending</span>':'<span class="wf-pill wt">not picked up yet</span>')+'</div></li>'; }).join('')+'</ul></section>'; }
  function decActs(c){
    if(!live) return '';
    var h=(c.options||[]).map(function(o){ return btn((o.rec?'<span class="rec">Recommended</span> ':'')+esc(o.label)+(o.note?'…':''),'dec',A('key',c.key)+' '+A('choice',o.label)+' '+A('mech',o.mech||'')+' '+A('note',o.note?1:'')+' '+A('ask',c.action),o.rec?'go':''); }).join('');
    if(c.kind==='play') h+='<a class="jb" href="#/playtests">Score it on Playtests</a>';
    h+=btn('Other…','dec-other',A('key',c.key)+' '+A('ask',c.action));
    h+=btn('Ask a question…','dec',A('key',c.key)+' '+A('choice','Question')+' '+A('note',1)+' '+A('ask',c.action));
    if(c.target && c.target!=='coordinator') h+=btn('Reply','reply',A('target',c.target)+' '+A('label',c.session||('T'+c.task))+' '+A('ask',c.action));
    return '<div class="jdec">'+h+'</div>'+(!(c.options||[]).length&&c.kind!=='play'?'<span class="wf-flag noopt" title="The ask names no options. The fix is upstream, in how the ask is written; nothing is guessed here.">no options written</span>':
      (c.kind==='play'?'':'<span class="small optsrc">Options from '+esc(c.options_from||'')+'</span>'));
  }
  function decidedHtml(n){
    var D=n.decided||[], h='<section class="wf-card" id="jdecided" data-pg="decisions"><h3>Decided today <span class="cnt">'+D.length+'</span></h3>';
    if(!live) return h+'<div class="jblocked"><b>Live only</b> needs the dashboard server.</div></section>';
    if(!D.length) return h+'<p class="small">Nothing decided from the page today. A decision you make leaves the list below at once and shows here.</p></section>';
    h+='<ul class="wf-dd">'+D.map(function(x){
      var st=x.status==='open'?'<span class="wf-pill wt">decided, waiting for pickup</span>':'<span class="wf-pill fr">picked up</span> <span class="small">by '+esc(x.read_by||'?')+(x.read_at?' at '+hmS(tOf(x.read_at)):'')+'</span>';
      var un=x.undo_left_s>0?btn('Undo ('+Math.ceil(x.undo_left_s/60)+' min left)','undo',A('id',x.id)+' '+A('ask',x.ask)):
        (x.status==='open'&&x.mechanical?'<span class="small">Undo: ask the coordinator (it already did: '+esc(x.mechanical)+')</span>':'');
      return '<li><div class="dq">'+esc(clip(x.ask,160))+'</div><div><b>'+esc(x.choice)+'</b>'+(x.text&&x.text!==x.choice?' <span class="small">“'+esc(clip(x.text,200))+'”</span>':'')+
        ' <span class="small">at '+hmS(tOf(x.ts))+' · to '+esc(x.target)+'</span></div><div>'+st+' '+un+'</div></li>'; }).join('')+'</ul>';
    return h+'<p class="small jsrc">From logs/steven-replies.jsonl. The coordinator\'s replies check relays each one to its session as your word; it shows picked up once read. Undo works for '+Math.round((n.undo_s||300)/60)+' min and only before pickup.</p></section>';
  }
  function decRows(n){
    var rows0=boardRows();
    var rs=n.cards.filter(function(c){ return c.kind!=='play'; }).map(function(c){
      var b=decActs(c), ontask=onBoard(c, rows0);
      var det=c.action+'\nWhy you: '+c.why+'\nWaiting costs: '+c.cost+'\nSource: '+c.source;
      return '<tr class="trow nrow needyou'+(ontask?' ontask':'')+'" data-epic="Decisions" data-k="steven" data-key="'+esc(c.key)+'" data-detail="'+esc(det)+'" aria-expanded="false"><td class="num">'+esc(KIND[c.kind]||(/^to-do/.test(c.kind)?'To-do':c.kind))+'</td>'+
        '<td><button type="button" class="xpand" aria-label="Expand">&#9656;</button><span title="'+esc(det)+'">'+md(c.action)+'</span> <span class="jneed">Needs you</span>'+laHtml(c.last_answer,c.re_ask)+ctxHtml(c.context)+'</td>'+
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
        var ac=cs.filter(function(c){ return c.kind==='accept'; })[0];
        w.innerHTML=btn('Accept','dec',A('key',ac.key)+' '+A('choice','Accept')+' '+A('mech','accept')+' '+A('ask',ac.action))+btn('Send back…','dec',A('key',ac.key)+' '+A('choice','Send back')+' '+A('mech','sendback')+' '+A('note',1)+' '+A('ask',ac.action)); a.prepend(w); }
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

  // To judge (Steven 2026-12-12: "on the dashboard, show me what I need to judge"). Only work a judge has passed for
  // his eye (his rule: nothing to Steven until the judge passed it); work still with a judge is a greyed line with no
  // buttons. Pass / Needs changes go to the coordinator as a decision reply, like the Decisions buttons, so the item
  // leaves the list. Judges add items with the engine's tools/judge.py (review.ready events). Server: jobs.to_judge.
  function jUrl(id, n){ return base+'/judgemedia/'+encodeURIComponent(id)+'/'+n; }
  function judgeTopHtml(d){
    var t=d.to_judge, h='<section class="wf-card jpart jjtop" id="jjudgetop" data-pg="dashboard"><h3><a href="#/judge">To judge</a> <span class="cnt">'+(t&&!t.error?t.count:'?')+'</span></h3>';
    if(!t) return h+'<p class="small">Loading…</p></section>';
    if(t.error) return h+'<div class="jblocked"><b>Blocked:</b> the To judge list is unreadable: '+esc(t.error)+'</div></section>';
    if(!t.items.length) h+='<p class="small">Nothing a judge has passed is waiting for you.</p>';
    else h+='<ul class="jj-mini">'+t.items.map(function(x){ return '<li><a href="#/judge" data-j="tojudge" data-id="'+esc(x.id)+'"><b>'+esc(x.title||x.what)+'</b></a> <span class="small">'+
      (x.task?'T'+esc(x.task)+' · ':'')+esc(x.judge)+' '+esc(x.verdict)+(x.score?' · '+esc(x.score):'')+'</span>'+(x.steven_said?' <span class="wf-pill wt">your notes owed</span>':'')+'</li>'; }).join('')+'</ul>';
    if(t.with_judge&&t.with_judge.length) h+='<p class="small jna">Still with the judge, not for you yet: '+t.with_judge.map(function(w){ return esc(w.what)+' ('+esc(w.judge)+')'; }).join(', ')+'.</p>';
    return h+'</section>';
  }
  function judgeItem(x){ return '<article class="jj-item" id="jj-'+esc(x.id)+'"><h4>'+esc(x.title||x.what)+'</h4>'+(x.title?'<p class="small">'+md(x.what)+'</p>':'')+reviewBody(x, true)+'</article>'; }
  function reviewBody(x, acts){
    var h='<p class="small">'+(x.task?'<a href="#T'+esc(x.task)+'">T'+esc(x.task)+'</a> '+esc(x.task_title||'')+' · ':'')+
      'Judge <b>'+esc(x.judge)+'</b>: <b>'+esc(x.verdict)+'</b>'+(x.score?' · '+esc(x.score):'')+(x.commit?' · verdict commit <span class="mono">'+esc(x.commit)+'</span>':'')+' · listed '+esc(hm(x.ts))+'</p>';
    if(x.note) h+='<p class="small">'+md(x.note)+'</p>';
    if(x.steven_said) h+='<div class="jj-said"><b>You already said “'+esc(x.steven_said)+'”</b> outside the dashboard, with no notes. Write what needs to change below and send it, or Pass if you have changed your mind.</div>';
    var vids=(x.media||[]).filter(function(m){ return m.kind==='video'; }), imgs=(x.media||[]).filter(function(m){ return m.kind!=='video'; });
    if(vids.length) h+='<div class="jj-vids">'+vids.map(function(m){ return '<figure>'+(m.ok?'<video controls preload="metadata" playsinline src="'+esc(jUrl(x.id,m.n))+'"></video>':'<div class="jblocked">missing</div>')+'<figcaption class="small mono">'+esc(m.name)+'</figcaption></figure>'; }).join('')+'</div>';
    if(imgs.length) h+='<div class="jj-imgs">'+imgs.map(function(m){ return '<figure>'+(m.ok?'<a href="'+esc(jUrl(x.id,m.n))+'" target="_blank" rel="noopener"><img loading="lazy" src="'+esc(jUrl(x.id,m.n))+'" alt="'+esc(m.name)+'"></a>':'<div class="jblocked">missing</div>')+'<figcaption class="small mono">'+esc(m.name)+(m.sheet?' (contact sheet; opens full size)':'')+'</figcaption></figure>'; }).join('')+'</div>';
    if(x.play){
      var pb=x.play_build;
      h+='<div class="jj-play">'+(pb?btn('Play '+esc(pb.folder),'play',A('task',pb.task)+' '+A('title',pb.title)+' '+A('exe',pb.exe)+' '+A('args',(pb.args||[]).join(' ')),'go')+((pb.args||[]).length?' <code class="small">'+pb.args.map(esc).join(' ')+'</code>':'')+' <span class="small">Through the usual Play: your token, the GPU lock, full screen.'+(x.play==='main'?' Score it under <a href="#/playtests">Play main</a>.':'')+'</span>':
        '<div class="jblocked"><b>No build to play:</b> '+esc(x.play_note||'the build is missing')+'</div>')+'</div>';
      if(x.play==='main') h+='<p class="small"><b>Latest playtest of main:</b> '+mainLatest(x.latest)+'</p>';
    }
    if(x.look_for&&x.look_for.length) h+='<div class="jj-look"><b>Look for</b><ul>'+x.look_for.map(function(l){ return '<li>'+md(l)+'</li>'; }).join('')+'</ul></div>';
    if(live&&acts) h+='<div class="jj-acts">'+btn('<span class="rec">Recommended</span> Pass','jpass',A('id',x.id),'go')+
      '<details class="jj-nc"'+(x.steven_said?' open':'')+'><summary class="jb">Needs changes…</summary><textarea class="jnote" data-id="'+esc(x.id)+'" rows="3" placeholder="What needs to change (goes to the coordinator, for the judge and the owner)" aria-label="Notes for '+esc(x.what)+'">'+esc(drafts['j:'+x.id]||'')+'</textarea>'+
      btn('Send: needs changes','jneedch',A('id',x.id))+'</details></div>';
    return h;
  }
  // Steven 2026-12-12, widening To judge: "to unblock progress" / "for all open tasks". One list of everything that
  // waits on him, grouped by task, tasks others wait on first; each item one question, lettered options with the
  // recommended one first, a notes box and what answering unblocks. Tasks with nothing waiting on him are one line each.
  // Server: jobs.unblock (Decisions cards, judge-passed reviews, steven.ask events from tools/judge.py ask).
  // Steven 2026-12-13: "I need more context here". Two lines on every card: the task and what was done, then what
  // answering unblocks (server: needs() card.context).
  function ctxHtml(c){ if(!c) return ''; var l1=(c.task!=null?'<a href="#T'+esc(c.task)+'">T'+esc(c.task)+'</a>'+(c.task_title?' '+esc(clip(c.task_title,90)):'')+(c.done?': ':''):'')+(c.done?esc(clip(c.done,220)):'');
    return '<div class="uq-ctx">'+(l1?'<div>'+l1+'</div>':'<div class="jna">No task or progress line is recorded for this.</div>')+'<div><b>Answering unblocks:</b> '+(c.unblocks?esc(clip(c.unblocks,200)):'<span class="jna">not written in the source</span>')+'</div></div>'; }
  function idleHtml(list){ if(!list||!list.length) return '';
    return '<details class="uq-idle"><summary class="small">'+list.length+' session'+(list.length>1?'s':'')+' waiting (shown here only: a session\u2019s status is never an ask to you)</summary><ul class="small">'+list.map(function(x){ return '<li><b>'+esc(x.name)+'</b>: “'+esc(clip(x.needs,80))+'”'+(x.summary?' · '+esc(clip(x.summary,140)):'')+'</li>'; }).join('')+'</ul><p class="small jna">The coordinator puts any real question to you as an ask on To judge.</p></details>'; }
  var LET='abcdefgh';
  function uqItem(it){
    var opts=(it.options||[]).slice().sort(function(a,b){ return (b.rec?1:0)-(a.rec?1:0); }), via=it.answer.via;
    var h='<article class="uq-item" id="uq-'+esc(it.id.replace(/[^\w-]/g,'_'))+'"><div class="uq-q"><span class="uq-k k-'+esc(it.kind.replace(/\W/g,''))+'">'+esc(it.label)+'</span> '+md(it.question)+'</div>';
    h+=laHtml(it.last_answer, it.re_ask);
    if(it.detail) h+='<p class="small">'+md(it.detail)+'</p>';
    if(it.review) h+=reviewBody(it.review, false);
    if(it.note) h+='<p class="small">'+md(it.note)+'</p>';
    h+=it.context?ctxHtml(it.context):'<p class="small uq-ub">'+(it.unblocks?'<b>Answering unblocks:</b> '+md(it.unblocks):'<span class="jna">What it unblocks is not written in the source.</span>')+'</p>';
    if(live){
      var bs=opts.map(function(o,i){ var lab='('+LET[i]+') '+esc(String(o.label).replace(/^\(\w\)\s*/,''))+(o.note?'…':'');
        if(via==='decide') return btn((o.rec?'<span class="rec">Recommended</span> ':'')+lab,'dec',A('key',it.answer.key)+' '+A('choice',o.label)+' '+A('mech',o.mech||'')+' '+A('note',o.note?1:'')+' '+A('ask',it.question),o.rec?'go':'');
        return btn((o.rec?'<span class="rec">Recommended</span> ':'')+lab,via==='ask'?'uask':'ujudge',A('id',it.answer.id)+' '+A('choice',o.label)+' '+A('note',o.note?1:''),o.rec?'go':''); }).join('');
      if(via!=='judge') bs+=btn('Other (use the notes)…',via==='ask'?'uask':'dec-other',(via==='ask'?A('id',it.answer.id)+' '+A('choice','Other'):A('key',it.answer.key)+' '+A('ask',it.question)));
      bs+=via==='decide'?btn('Ask a question (use the notes)…','dec',A('key',it.answer.key)+' '+A('choice','Question')+' '+A('note',1)+' '+A('ask',it.question)):
        btn('Ask a question (use the notes)…',via==='ask'?'uask':'ujudge',A('id',it.answer.id)+' '+A('choice','Question')+' '+A('note',1));
      if(it.target&&it.target!=='coordinator'&&via==='decide') bs+=btn('Reply','reply',A('target',it.target)+' '+A('label',it.session||it.target)+' '+A('ask',it.question));
      h+='<textarea class="jnote uq-note" data-id="'+esc(it.id)+'" rows="2" placeholder="Notes (sent with the button you press; needed for Other and Needs changes)" aria-label="Notes">'+esc(drafts['j:'+it.id]||'')+'</textarea><div class="jdec">'+bs+'</div>';
      if(!opts.length) h+='<span class="wf-flag noopt" title="The ask names no options; the fix is upstream, in how the ask is written.">no options written</span>';
    }
    return h+'<p class="small jsrc">'+esc(it.source||'')+(it.options_from?' · options from '+esc(it.options_from):'')+'</p></article>';
  }
  function ubTop(d){
    var u=d.unblock, h='<section class="wf-card jpart jjtop" id="jjudgetop" data-pg="dashboard"><h3><a href="#/judge">To judge: what unblocks progress</a> <span class="cnt">'+(u&&!u.error?u.count:'?')+'</span></h3>';
    if(!u) return h+'<p class="small">Loading…</p></section>';
    if(u.error) return h+'<div class="jblocked"><b>Blocked:</b> the list is unreadable: '+esc(u.error)+'</div></section>';
    h+='<ul class="jj-mini">'+u.groups.slice(0,6).map(function(g){ return '<li><a href="#/judge" data-j="tojudge" data-id="'+esc(g.task==null?'none':g.task)+'"><b>'+(g.task!=null?'T'+esc(g.task)+' ':'')+esc(clip(g.title,70))+'</b></a> <span class="small">'+g.items.length+' waiting on you'+(g.downstream.length?' · '+g.downstream.length+' task'+(g.downstream.length>1?'s':'')+' wait on it':'')+'</span></li>'; }).join('')+'</ul>';
    return h+'<p class="small">'+u.clear.length+' of '+u.open_tasks+' open tasks are not blocked on you. <a href="#/judge">See all</a></p></section>';
  }
  // To judge (clean-up 2026-12-15): one card per thing to judge or play, scannable: title, chips, one "asked again"
  // line, Play, the Look-for checklist (its only copy), details folded, then notes, Fun/Look and the verdict buttons
  // (Steven: Fun/Look on the To judge card). Task playtest asks with no review item are the same card shape. Questions
  // and decisions keep their option buttons. Answered today, with a judge and idle sessions fold; tasks not blocked on
  // him are one line. Server: jobs.unblock, jobs.to_judge, jobs.playtests.
  function judgeChips(x){
    return String(x.judge||'').split(/;\s*(?![^()]*\))/).filter(Boolean).map(function(c){
      var nm=(c.match(/^(.+?\))/)||c.match(/^(\S+(?:\s+judge)?)/)||[c,c])[1], v=/\bFAIL/i.test(c)?'FAIL':/\bPASS/i.test(c)?'PASS':'';
      return '<span class="chip '+(v==='PASS'?'ok':v?'bad':'')+'" title="'+esc(c)+'">'+esc(clip(nm,24))+(v?' '+v:'')+'</span>'; }).join('');
  }
  function selOpts(v){ return OPTS10.replace('<option>'+v+'</option>','<option selected>'+v+'</option>'); }
  var OPTS10=(function(){ var o='<option value="">–</option>'; for(var i=1;i<=10;i++) o+='<option>'+i+'</option>'; return o; })();
  function laLine(la, re){
    var h='';
    if(re) h+='<div class="jc-re"><b>Asked again:</b> '+esc(re)+'</div>';
    if(la) h+='<div class="jc-la" title="'+esc('You: '+(la.text||la.choice)+(la.coordinator?'\n'+(la.answered_by||'coordinator')+': '+la.coordinator:''))+'">Last answer '+esc(dayHm(la.at))+': <span class="chip">'+esc(clip(la.choice||la.text,40))+'</span>'+(la.coordinator?' <span class="chip ok">picked up · '+esc(la.answered_by||'coordinator')+'</span>':'')+' <a href="#/history">History</a></div>';
    return h;
  }
  // A list written as one "(a) ... (b) ..." line reads as one check per letter.
  function lookSplit(items){ var out=[]; (items||[]).forEach(function(l){ var p=String(l).split(/\s+(?=\([a-l]\)\s)/); out=out.concat(p.length>1?p.map(function(x){ return x.replace(/^\([a-l]\)\s*/,''); }):[l]); }); return out; }
  function lookList(items, inputs){
    items=lookSplit(items);
    if(!items.length) return '';
    return '<details class="jc-look" open><summary>Look for <span class="cnt">'+items.length+'</span></summary><ul>'+items.map(function(l,i){
      return '<li><span>'+md(l)+'</span>'+(inputs?'<input name="lf" data-q="'+esc(l)+'" placeholder="What you saw" aria-label="Answer to look for '+(i+1)+'">':'')+'</li>'; }).join('')+'</ul></details>';
  }
  // The controls table on every Play card (Steven 2026-12-22, playtesting with a controller): served read-only from git
  function ctrlLine(){
    var c=data&&data.controls;
    if(!c) return '';
    if(c.missing) return '<p class="small jctrl"><b>Controls:</b> '+(/^unreadable/.test(c.missing)?'unreadable just now <span class="small">('+esc(c.missing)+')</span>':'not written yet')+'</p>';
    // on the server's own base, as every other server URL here: the page may be opened from file:// or :8772
    return '<p class="small jctrl"><b>Controls:</b> <a href="'+esc(base)+'/doc/controls" target="_blank" rel="noopener">keyboard and gamepad table</a> (in game: H or D-pad down)'+
      (c.ref!=='main'?' <span class="chip wt" title="'+esc(c.path)+' from '+esc(c.ref)+' '+esc(c.commit)+'">not on main yet</span>':'')+'</p>';
  }
  function judgeCard(it, g){
    var x=it.review, pb=x.play_build, args=(pb&&pb.args)||[];
    var h='<article class="uq-item jcard2" id="jj-'+esc(x.id)+'"><h3>'+esc(x.title||x.what)+'</h3><div class="nc">'+
      (x.task?'<a class="chip" href="#T'+esc(x.task)+'">T'+esc(x.task)+'</a>':'')+judgeChips(x)+
      (args.indexOf('-kindlingGodMode')>=0?'<span class="chip info">god mode (F10)</span>':'')+(x.play==='main'?'<span class="chip info">game main</span>':'')+
      '<span class="chip">listed '+esc(hm(x.ts))+'</span></div>'+laLine(it.last_answer, it.re_ask);
    var vids=(x.media||[]).filter(function(m){ return m.kind==='video'; }), imgs=(x.media||[]).filter(function(m){ return m.kind!=='video'; });
    if(vids.length) h+='<div class="jj-vids">'+vids.map(function(m){ return '<figure>'+(m.ok?'<video controls preload="metadata" playsinline src="'+esc(jUrl(x.id,m.n))+'"></video>':'<div class="jblocked">missing</div>')+'<figcaption class="small mono">'+esc(m.name)+'</figcaption></figure>'; }).join('')+'</div>';
    if(imgs.length) h+='<div class="jj-imgs">'+imgs.map(function(m){ return '<figure>'+(m.ok?'<a href="'+esc(jUrl(x.id,m.n))+'" target="_blank" rel="noopener"><img loading="lazy" src="'+esc(jUrl(x.id,m.n))+'" alt="'+esc(m.name)+'"></a>':'<div class="jblocked">missing</div>')+'<figcaption class="small mono">'+esc(m.name)+'</figcaption></figure>'; }).join('')+'</div>';
    if(x.play) h+='<div class="jc-play">'+(pb?btn('Play '+esc(pb.folder),'play',A('task',pb.task)+' '+A('title',pb.title)+' '+A('exe',pb.exe)+' '+A('args',args.join(' ')),'go')+(args.length?' <code class="small">'+args.map(esc).join(' ')+'</code>':''):
      '<span class="chip bad">no build to play</span> <span class="small">'+esc(x.play_note||'the build is missing')+'</span>')+'</div>';
    h+=lookList(x.look_for, false);
    h+='<details class="jc-det"><summary>Details</summary>'+(x.title?'<p>'+md(x.what)+'</p>':'')+'<p class="small">'+esc(x.judge)+': <b>'+esc(x.verdict)+'</b>'+(x.commit?' · verdict commit <span class="mono">'+esc(x.commit)+'</span>':'')+'</p>'+
      (x.note?'<p class="small">'+md(x.note)+'</p>':'')+(x.play==='main'?'<p class="small"><b>Latest playtest of main:</b> '+mainLatest(x.latest)+'</p>':'')+
      (g&&g.downstream&&g.downstream.length?'<p class="small">Tasks waiting on it: '+g.downstream.map(function(n){ return 'T'+n; }).join(', ')+'</p>':'')+
      // One card per build (Steven 2026-12-22): this card also answers the task's playtest ask for the same build
      (x.playtest?'<p class="small"><b>Also answers the T'+esc(x.playtest.task)+' playtest</b> ('+esc(x.playtest.title)+'): your scored Pass or Needs changes closes it.'+(x.playtest.ask?' The ask: '+esc(clip(x.playtest.ask,240)):'')+'</p>':'')+
      // One ask per decision (Steven 2026-12-22 17:02): a session asking about this item says so here, not as a second card
      (x.sessions&&x.sessions.length?x.sessions.map(function(z){ return '<p class="small"><b>Also asked by the session '+esc(z.name)+'</b>'+(z.since?' (since '+esc(hm(z.since))+')':'')+': “'+esc(clip(z.needs,240))+'”. Your Pass or Needs changes here answers it.</p>'; }).join(''):'')+(pb?ctrlLine():'')+'</details>';
    if(x.steven_said) h+='<div class="jc-re">You already said “'+esc(x.steven_said)+'” outside the dashboard: write what needs to change, or Pass.</div>';
    if(live){
      var sd=drafts['s:'+it.id]||{};      // Fun / Look / elsewhere survive the 30 s refresh like the note does
      h+='<p class="jc-ub"><b>Your answer:</b> '+md(it.unblocks)+'</p><textarea class="jnote uq-note" data-id="'+esc(it.id)+'" rows="2" placeholder="Notes (needed for Needs changes and questions)" aria-label="Notes">'+esc(drafts['j:'+it.id]||'')+'</textarea>'+
        '<div class="jc-acts" data-sc="'+esc(it.id)+'">'+(x.play?'<label class="small">Fun <select name="fun" aria-label="Fun 1 to 10">'+selOpts(sd.fun)+'</select></label><label class="small">Look <select name="look" aria-label="Look 1 to 10">'+selOpts(sd.look)+'</select></label>'+
          '<label class="small"><input type="checkbox" name="elsewhere"'+(sd.elsewhere?' checked':'')+'> played outside the dashboard</label>':'')+'<span class="sp"></span>'+
        btn('Pass','ujudge',A('id',it.answer.id)+' '+A('choice','Pass')+' '+A('task',x.play==='main'?'main':(x.task||'')),'go')+
        btn('Needs changes…','ujudge',A('id',it.answer.id)+' '+A('choice','Needs changes')+' '+A('note',1)+' '+A('task',x.play==='main'?'main':(x.task||'')))+
        btn('Ask a question…','ujudge',A('id',it.answer.id)+' '+A('choice','Question')+' '+A('note',1))+'</div>';
    }
    return h+'</article>';
  }
  function playCard(p){
    var b=p.build, last=[];
    if(p.played) last.push('<span class="chip">played '+esc(hm(p.played.ts))+'</span>');
    if(p.score) last.push('<span class="chip">scored '+esc(p.score.fun)+' · '+esc(p.score.look)+'</span>');
    var h='<article class="jcard2 jpcard" id="jp-'+esc(p.task)+'"><h3>T'+esc(p.task)+' '+esc(p.title)+'</h3><div class="nc"><span class="chip acc">playtest</span><span class="chip info" title="'+esc(b.exe)+'">'+esc(b.exe.split(/[\\/]/).slice(-2)[0])+'</span>'+
      '<span class="chip '+(/no smoke/.test(b.smoke)?'wt':'ok')+'" title="'+esc(b.smoke)+'">'+(/no smoke/.test(b.smoke)?'no smoke result':'smoke ok')+'</span>'+last.join('')+'</div>'+laLine(p.last_answer, p.re_ask);
    if(live) h+='<div class="jc-play">'+btn('Play '+esc(b.exe.split(/[\\/]/).slice(-2)[0]),'play',A('task',p.task)+' '+A('title',p.title)+' '+A('exe',b.exe),'go')+'</div>';
    h+='<form class="jscore" data-task="'+esc(p.task)+'">'+(p.look_for.length?lookList(p.look_for, live):'<p class="jc-re"><b>'+esc(p.look_for_missing)+'</b>: this ask says nothing about what to check. Use Reply to ask for its Look for list.</p>');
    h+='<details class="jc-det"><summary>Details</summary><p class="small"><b>Asked:</b> '+esc(p.ask)+'</p><ul class="jbuilds">'+bld(b, p.picked)+'</ul>'+
      (p.older.length?'<p class="small">Older builds, never launched from here: '+esc(p.older.map(function(o){ return o.exe.split(/[\\/]/).slice(-2)[0]; }).join(', '))+'</p>':'')+ctrlLine()+'</details>';
    if(live) h+='<input name="note" placeholder="Anything else" aria-label="Score note"><div class="jc-acts"><label class="small">Fun <select name="fun" aria-label="Fun 1 to 10">'+OPTS10.replace('<option value="">–</option>','')+'</select></label><label class="small">Look <select name="look" aria-label="Look 1 to 10">'+OPTS10.replace('<option value="">–</option>','')+'</select></label>'+
      '<label class="small"><input type="checkbox" name="elsewhere"> played outside the dashboard</label><span class="sp"></span>'+btn('Save score','score',A('task',p.task),'go')+
      (p.k==='review'?btn('Accept','accept',A('task',p.task))+btn('Send back','sendback',A('task',p.task)):'')+btn('Reply','reply',A('target','task:'+p.task)+' '+A('label','T'+p.task))+'</div>';
    return h+'</form></article>';
  }
  function ubHtml(d){
    var u=d.unblock, h='<section class="wf-card jpart" id="jjudge" data-pg="judge">';
    if(!live) return h+'<div class="jblocked"><b>Live only</b> needs the dashboard server.</div></section>';
    if(!u) return h+'<p class="small">Loading…</p></section>';
    if(u.error) return h+'<div class="jblocked"><b>Blocked:</b> the list is unreadable: '+esc(u.error)+'</div></section>';
    if(d.gpu_busy) h+='<div class="jblocked"><b>'+esc(d.gpu_busy)+'</b> Your Play takes priority: the holder gets 20 s to yield.</div>';
    var cards=[];
    u.groups.forEach(function(g){ g.items.forEach(function(it){ cards.push(it.review?judgeCard(it, g):uqItem(it)); }); });
    (d.playtests||[]).forEach(function(p){ cards.push(playCard(p)); });
    h+=cards.length?cards.join(''):'<p class="ok">Nothing waits on you.</p>';
    h+='</section>';
    var t=d.to_judge||{}, F='<section class="wf-card jpart" id="jjfold" data-pg="judge">', nf=0;
    if(t.answered&&t.answered.length){ nf++; F+='<details><summary>Answered today <span class="cnt">'+t.answered.length+'</span></summary><ul class="nowmini">'+t.answered.map(function(a){
      return '<li>'+esc(clip(a.what,80))+' <span class="chip">'+esc(a.choice)+'</span>'+(a.status==='open'?'<span class="chip wt">waiting for pickup</span>':'<span class="chip ok" title="'+esc(a.read_by||'')+'">picked up</span>')+
        (a.undo_left_s>0?' '+btn('Undo ('+Math.ceil(a.undo_left_s/60)+' min left)','undo',A('id',a.id)):'')+'</li>'; }).join('')+'</ul><p class="small"><a href="#/history">All in History</a></p></details>'; }
    if(u.waiting&&u.waiting.length){ nf++; F+='<details><summary>Your questions, waiting on the coordinator <span class="cnt">'+u.waiting.length+'</span></summary><ul class="nowmini">'+u.waiting.map(function(w){ return '<li>'+esc(clip(w.ask,90))+': “'+esc(clip(w.question,120))+'” <span class="chip">'+(w.status==='read'?'read':'not picked up')+'</span></li>'; }).join('')+'</ul></details>'; }
    if(t.with_judge&&t.with_judge.length){ nf++; F+='<details><summary>With a judge, not for you yet <span class="cnt">'+t.with_judge.length+'</span></summary><ul class="nowmini">'+t.with_judge.map(function(w){ return '<li>'+esc(clip(w.what,80))+' <span class="chip">'+esc(w.judge)+'</span>'+(w.task?'<span class="chip">T'+esc(w.task)+'</span>':'')+(w.note?' <span class="small">'+esc(w.note)+'</span>':'')+'</li>'; }).join('')+'</ul></details>'; }
    if(u.idle_sessions&&u.idle_sessions.length){ nf++; F+=idleHtml(u.idle_sessions); }
    F+='<p class="small jsrc">From the Decisions cards, judge-passed reviews (the engine\'s <code>py -3 tools/judge.py ready</code>), questions (<code>tools/judge.py ask</code>) and task playtest asks. Pass, Needs changes and questions are decision replies in logs/steven-replies.jsonl for the coordinator; a Fun and Look chosen on a card is saved as a score first. Undo works for 5 min, only before pickup.</p>';
    return h+F+'</section><p class="small nowfoot" data-pg="judge">'+u.clear.length+' of '+u.open_tasks+' open tasks are not blocked on you: <a href="#/tasks">Open tasks</a>.</p>';
  }
  function judgeHtml(d){
    var t=d.to_judge, h='<section class="wf-card jpart" id="jjudge" data-pg="judge">';
    if(!live) return h+'<div class="jblocked"><b>Live only</b> needs the dashboard server.</div></section>';
    if(!t) return h+'<p class="small">Loading…</p></section>';
    if(t.error) return h+'<div class="jblocked"><b>Blocked:</b> the To judge list is unreadable: '+esc(t.error)+'</div></section>';
    h+=t.items.length?t.items.map(judgeItem).join(''):'<p>Nothing a judge has passed is waiting for you.</p>';
    if(t.with_judge&&t.with_judge.length) h+='<h3>Still with the judge</h3><ul class="jj-grey">'+t.with_judge.map(function(w){ return '<li><b>'+esc(w.what)+'</b> · with '+esc(w.judge)+(w.task?' · T'+esc(w.task):'')+(w.note?' · '+esc(w.note):'')+'</li>'; }).join('')+'</ul>';
    if(t.answered&&t.answered.length) h+='<h3>Answered today</h3><ul class="wf-dd">'+t.answered.map(function(a){
      var st=a.status==='open'?'<span class="wf-pill wt">waiting for pickup</span>':'<span class="wf-pill fr">picked up</span> <span class="small">by '+esc(a.read_by||'?')+'</span>';
      return '<li><div class="dq">'+esc(clip(a.what,160))+'</div><div><b>'+esc(a.choice)+'</b>'+(a.text&&a.text!==a.choice?' <span class="small">“'+esc(clip(a.text,200))+'”</span>':'')+' <span class="small">at '+esc(hm(a.ts))+'</span></div><div>'+st+' '+
        (a.undo_left_s>0?btn('Undo ('+Math.ceil(a.undo_left_s/60)+' min left)','undo',A('id',a.id)):'')+'</div></li>'; }).join('')+'</ul>';
    return h+'<p class="small jsrc">Judges add items with the engine\'s <code>py -3 tools/judge.py ready --id … --what … --judge … --verdict … --media … --look-for …</code> (review.ready in logs/events.jsonl; <code>with-judge</code> lists work still with them, greyed). Your answer is a decision in logs/steven-replies.jsonl for the coordinator, as on Decisions.</p></section>';
  }

  // Play main (Steven 2026-12-12: "playtests should have a section to play main, main should always have a latest
  // playtest"): main's exception to the asks-only rule. The newest Builds/main-<sha>-playtest player, Play any time
  // (token, gpu lock and full screen as every Play), and main's latest playtest. Server: jobs.main_play.
  function mainLatest(t){
    if(!t) return '<span class="small jna">main has not been played from the dashboard or scored yet</span>';
    var sc=t.score;
    return '<span class="small"><b>'+esc(hm(t.played))+'</b> · '+esc(t.how)+(t.build?' · <span class="mono">'+esc(t.build)+'</span>':'')+(t.click_to_launch_s!=null?' · <b>launched '+esc(t.click_to_launch_s)+' s after the click</b>':'')+'</span><br>'+
      (sc?'<span class="small">Fun <b>'+esc(sc.fun)+'</b> · Look <b>'+esc(sc.look)+'</b>'+(sc.note?' · “'+esc(clip(sc.note,160))+'”':'')+'</span>':'<span class="small jna">not scored</span>');
  }
  // Builds to play: a task's playtest ask that lives on its To judge card says so here, linked to that card (Tor on
  // 255969c: the page otherwise showed nothing for T110 while it asks)
  function foldedHtml(d){ var fa=foldedAsks(d); return fa.length?'<section class="wf-card jpart" id="jplayfold" data-pg="playtests"><ul class="nowmini">'+fa.map(function(x){ return '<li><b>T'+esc(x.playtest.task)+' asks:</b> <a href="#/judge" data-j="tojudge" data-id="'+esc(x.id)+'">play it on To judge</a> <span class="small">('+esc(clip(x.title||x.what,80))+': Play and your scored verdict are on that card)</span></li>'; }).join('')+'</ul></section>':''; }
  function mainPlayHtml(d){
    var m=d.main_play, h='<section class="wf-card jpart" id="jplaymain" data-pg="playtests"><h3>Current game main'+(m&&m.head?' ('+esc(String(m.head).slice(0,7))+')':'')+', what\'s merged today</h3>';
    if(!m) return h+'<p class="small">Loading…</p></section>';
    if(m.error) return h+'<div class="jblocked"><b>Blocked:</b> main\'s builds are unreadable: '+esc(m.error)+'</div></section>';
    var b=m.build, opts=''; for(var i=1;i<=10;i++) opts+='<option>'+i+'</option>';
    h+='<p class="small">Main <b class="mono">'+esc(m.head)+'</b> '+esc(clip(m.head_subject||'',70))+'</p>';
    var nim=m.not_in_main||[];
    if(nim.length) h+='<p class="jnim"><b>Not yet in main:</b> '+nim.map(function(x){ return (x.adds&&x.adds.length?esc(x.adds.join(', ')):'')+' (see <a href="#/judge" data-j="tojudge" data-id="'+esc(x.id)+'">'+esc(x.title)+'</a> on To judge)'; }).join('; ').replace(/^ /,'')+'</p>';
    if(m.missing) h+='<div class="jblocked"><b>'+esc(m.missing)+'</b>'+(m.building?' <span class="small">('+esc(m.building)+')</span>':'')+'<br>'+(b?'The newest main playtest build is '+esc(b.folder_name)+': '+esc(b.why)+'.':'There is no Builds\\main-&lt;sha&gt;-playtest folder.')+'</div>';
    if(b) h+='<ul class="jbuilds"><li><b class="mono">'+esc(b.folder_name)+'</b> '+(b.current?'<span class="wf-pill fr">current</span>':'<span class="wf-flag stop">stale</span>')+'<br><span class="small">'+esc(b.exe.split(/[\\/]/).pop())+' · built '+esc(hm(b.built))+' · from '+esc(b.commit)+' · '+esc(b.why)+'</span></li></ul>';
    h+='<p class="small"><b>Latest playtest of main:</b><br>'+mainLatest(m.latest)+'</p>';
    if(live && b){
      h+=(d.gpu_busy?'<div class="jblocked"><b>'+esc(d.gpu_busy)+'</b> Your Play takes priority: the holder gets 20 s to yield, then its player is stopped and it is told to re-run after you.</div>':'')+
        '<div class="jbs">'+btn('Play game main '+esc(b.commit),'play',A('task','main')+' '+A('title','game main '+b.commit)+' '+A('exe',b.exe),'go')+'</div>'+ctrlLine()+
        '<form class="jscore" data-task="main"><label>Fun <select name="fun" aria-label="Fun 1 to 10">'+opts+'</select></label><label>Look <select name="look" aria-label="Look 1 to 10">'+opts+'</select></label>'+
        '<input name="note" placeholder="Note" aria-label="Score note"><label class="small"><input type="checkbox" name="elsewhere"> I played it outside the dashboard</label>'+btn('Save score','score',A('task','main'))+'</form>';
    }
    if(m.older&&m.older.length) h+='<p class="small jsrc">Older main playtest builds, not offered: '+esc(m.older.map(function(o){ return o.folder_name; }).join(', '))+'.</p>';
    return h+'<p class="small jsrc">From '+esc(m.builds_dir)+' (folders main-&lt;sha&gt;-playtest; current when built from main\'s head) and Play launches and scores in logs/events.jsonl. A score here is saved against main and the commit of the build last played.</p></section>';
  }
  // Now (clean-up 2026-12-15; Steven: "it should be easier to scan"). What needs him, one line each with chips and its
  // buttons, at most five (the rest on To judge); game main as one always-playable line; the counts; the rest folded.
  // One count: every item that waits on him (To judge items, questions, decisions, playtest asks) is one row here,
  // and the same number is on the sidebar, the tab title and To judge.
  function nowItems(d){
    var out=[], u=d.unblock||{}, ids={};
    (u.groups||[]).forEach(function(g){ g.items.forEach(function(it){
      var r=it.review, T=g.task!=null?'<span class="chip">T'+esc(g.task)+'</span>':'';
      if(r){ var pb=r.play_build, own=pb&&r.play!=='main';
        out.push({kind:'Judge', title:r.title||r.what, id:'judge:'+r.id,
          chips:T+(own?'<span class="chip info">own build'+((pb.args||[]).indexOf('-kindlingGodMode')>=0?' · god mode':'')+'</span>':(r.play==='main'?'<span class="chip info">game main</span>':''))+
            '<span class="chip '+(/pass/i.test(r.verdict)?'ok':'wt')+'">judges '+esc(clip(r.verdict,20))+'</span>'+(r.re_ask?'<span class="chip wt" title="'+esc(r.re_ask)+'">asked again</span>':''),
          acts:(pb&&live?btn('Play','play',A('task',pb.task)+' '+A('title',pb.title)+' '+A('exe',pb.exe)+' '+A('args',(pb.args||[]).join(' ')),'go'):'')+'<a class="jb" href="#/judge" data-j="tojudge" data-id="'+esc(r.id)+'">Open</a>'});
      } else {
        var dec=it.answer&&it.answer.via==='decide';
        out.push({kind:it.label||'Decide', title:it.question, id:it.id,
          chips:T+(it.re_ask?'<span class="chip wt" title="'+esc(it.re_ask)+'">asked again</span>':'')+(it.cost?'<span class="chip">'+esc(clip(it.cost,30))+'</span>':''),
          acts:'<a class="jb" href="#/'+(dec?'decisions':'judge')+'">Open</a>'});
      } }); });
    (d.playtests||[]).forEach(function(p){
      out.push({kind:'Play', title:'T'+p.task+' '+p.title, id:'play:'+p.task,
        chips:'<span class="chip">T'+esc(p.task)+'</span><span class="chip info">'+esc(p.build.exe.split(/[\\/]/).slice(-2)[0])+'</span>'+(p.look_for.length?'<span class="chip">'+p.look_for.length+' to look for</span>':'<span class="chip wt">no look-for list</span>')+(p.re_ask?'<span class="chip wt" title="'+esc(p.re_ask)+'">asked again</span>':''),
        acts:(live?btn('Play','play',A('task',p.task)+' '+A('title',p.title)+' '+A('exe',p.build.exe),'go'):'')+'<a class="jb" href="#/judge" data-j="toask">Open</a>'});
    });
    return out;
  }
  function nowCount(d){ return live ? nowItems(d).length : (d.needs||{}).count||0; }
  function nowRow(x){ return '<li><span class="nk">'+esc(x.kind)+'</span><div class="nw"><b>'+esc(clip(x.title,110))+'</b><div class="nc">'+x.chips+'</div></div><div class="na">'+x.acts+'</div></li>'; }
  function nowHtml(d){
    var h='<section class="wf-card jpart" id="jnow" data-pg="dashboard"><h3>Needs you <span class="cnt">'+(live?nowCount(d):'?')+'</span></h3>';
    if(!live) h+='<div class="jblocked"><b>Live only</b> needs the dashboard server.</div>';
    else { var it=nowItems(d);
      h+=it.length?'<ul class="nowl">'+it.slice(0,5).map(nowRow).join('')+'</ul>'+(it.length>5?'<p class="small"><a href="#/judge">and '+(it.length-5)+' more on To judge</a></p>':''):'<p class="small ok">Nothing waits on you.</p>'; }
    h+='</section>';
    var m=d.main_play;
    if(live&&m&&!m.error){ var b=m.build, t=m.latest, nim=m.not_in_main||[];
      h+='<section class="wf-card jpart" id="jnowmain" data-pg="dashboard"><h3>Always playable</h3><ul class="nowl"><li><span class="nk play">Main</span><div class="nw"><b>Current game main '+esc(String(m.head||'').slice(0,7))+'</b> <span class="small">what\'s merged today</span><div class="nc">'+
        (b?(b.current?'<span class="chip ok">current build</span>':'<span class="chip wt" title="'+esc(b.why)+'">build is stale</span>'):'<span class="chip bad">no build</span>')+
        (m.missing?'<span class="chip wt" title="'+esc(m.building||'')+'">'+esc(clip(m.missing,40))+'</span>':'')+
        (t?'<span class="chip">last played '+esc(hm(t.played))+(t.score?', scored '+t.score.fun+' · '+t.score.look:', not scored')+'</span>':'')+
        (nim.length?'<span class="chip wt">not in main yet: '+esc(nim.map(function(x){ return x.adds&&x.adds.length?x.adds.join(', '):x.title; }).join('; '))+'</span>':'')+
        '</div></div><div class="na">'+(b?btn('Play main','play',A('task','main')+' '+A('title','game main '+b.commit)+' '+A('exe',b.exe)):'')+'<a class="jb" href="#/playtests">Builds</a></div></li></ul>'+ctrlLine()+'</section>';
    }
    return h;
  }
  function nowFoot(d){ var u=d.unblock||{}; return live&&u.open_tasks?'<p class="small nowfoot" data-pg="dashboard">'+(u.clear||[]).length+' of '+u.open_tasks+' open tasks are not blocked on you: <a href="#/tasks">Open tasks</a>. Your answers: <a href="#/history">History</a>.</p>':''; }
  function nowFolds(d){
    if(!live) return '';
    var t=d.to_judge||{}, n=d.needs||{}, u=d.unblock||{}, seen={}, ans=[];
    (t.answered||[]).concat(n.decided||[]).forEach(function(a){ var k=String(a.ts||'').slice(0,16)+'|'+a.choice; if(seen[k]) return; seen[k]=1; ans.push(a); });
    ans.sort(function(a,b){ return (tOf(b.ts)||0)-(tOf(a.ts)||0); });
    var wj=t.with_judge||[], wait=u.waiting||[], idle=u.idle_sessions||[];
    var h='<section class="wf-card jpart" id="jnowfold" data-pg="dashboard">';
    h+='<details><summary>Answered today <span class="cnt">'+ans.length+'</span>'+(ans.length&&ans.every(function(a){ return a.status!=='open'; })?' <span class="chip ok">all picked up</span>':'')+'</summary><ul class="nowmini">'+
      ans.map(function(a){ return '<li><span class="small">'+(tOf(a.ts)?esc(hmS(tOf(a.ts))):'')+'</span> '+esc(clip(a.what||a.ask||'',70))+' <span class="chip">'+esc(a.choice)+'</span>'+(a.status==='open'?'<span class="chip wt">waiting for pickup</span>':'')+'</li>'; }).join('')+'</ul><p class="small"><a href="#/history">All in History</a></p></details>';
    if(wait.length) h+='<details><summary>Your questions, waiting on the coordinator <span class="cnt">'+wait.length+'</span></summary><ul class="nowmini">'+wait.map(function(w){ return '<li>'+esc(clip(w.ask,90))+' <span class="chip">'+(w.status==='read'?'read':'not picked up')+'</span></li>'; }).join('')+'</ul></details>';
    if(wj.length) h+='<details><summary>With a judge, not for you yet <span class="cnt">'+wj.length+'</span></summary><ul class="nowmini">'+wj.map(function(w){ return '<li>'+esc(clip(w.what,80))+' <span class="chip">'+esc(w.judge)+'</span>'+(w.task?'<span class="chip">T'+esc(w.task)+'</span>':'')+'</li>'; }).join('')+'</ul></details>';
    if(idle.length) h+='<details><summary>Sessions waiting, nothing for you to do <span class="cnt">'+idle.length+'</span></summary><ul class="nowmini">'+idle.map(function(x){ return '<li><b>'+esc(x.name)+'</b> '+esc(clip(x.needs,80))+'</li>'; }).join('')+'</ul></details>';
    return h+'</section>'+(u.open_tasks?'<p class="small nowfoot" data-pg="dashboard">'+(u.clear||[]).length+' of '+u.open_tasks+' open tasks are not blocked on you: <a href="#/tasks">Open tasks</a>.</p>':'');
  }
  // History (clean-up 2026-12-15): the one home of his answers and scores, newest first, with who picked each up, the
  // coordinator's answer and Undo while it is open. A task box filters it. Server: jobs.history.
  var histTask='';
  function historyHtml(d){
    var H=d.history, h='<section class="wf-card jpart" id="jhistory" data-pg="history"><h3>History';
    if(!live) return h+'</h3><div class="jblocked"><b>Live only</b> needs the dashboard server.</div></section>';
    if(!H) return h+'</h3><p class="small">Loading…</p></section>';
    if(H.error) return h+'</h3><div class="jblocked"><b>Blocked:</b> answers unreadable: '+esc(H.error)+'</div></section>';
    var it=H.items.filter(function(x){ return !histTask||x.task===histTask; });
    h+=' <span class="cnt">'+it.length+'</span></h3><p class="small">Last '+H.days+' days. <label>Task <input id="jhtask" size="5" value="'+esc(histTask)+'" placeholder="all" aria-label="Filter by task"></label></p>';
    if(!it.length) return h+'<p class="small">Nothing yet.</p></section>';
    h+='<div class="wf-qt-wrap"><table class="wf-qt jhist"><tbody>'+it.map(function(x){
      var pu=x.status==='open'?'<span class="chip wt">waiting for pickup</span>':x.picked_up_by?'<span class="chip ok" title="'+esc(x.picked_up_at)+'">picked up · '+esc(x.picked_up_by)+'</span>':'<span class="chip">'+esc(x.status)+'</span>';
      return '<tr><td class="small nowrap">'+esc(dayHm(x.ts))+'</td><td>'+(x.task?'<span class="chip">'+(x.task==='main'?'main':'T'+esc(x.task))+'</span>':'')+'</td>'+
        '<td><b>'+esc(clip(x.what||x.decides||x.kind,80))+'</b>'+(x.text&&x.text!==x.choice?'<div class="small">“'+esc(clip(x.text,110))+'”</div>':'')+(x.answer?'<div class="small jna">'+esc(x.picked_up_by||'coordinator')+': '+esc(clip(x.answer,100))+'</div>':'')+'</td>'+
        '<td><span class="chip '+(/^(Pass|Accept|Yes)/.test(x.choice)?'ok':/^(Needs changes|Send back|Not yet)/.test(x.choice)?'bad':/^Scored/.test(x.choice)?'acc':'info')+'">'+esc(clip(x.choice,28))+'</span></td><td>'+pu+(x.undo_left_s>0?' '+btn('Undo ('+Math.ceil(x.undo_left_s/60)+' min left)','undo',A('id',x.id)):'')+'</td></tr>'; }).join('')+'</tbody></table></div>';
    return h+'<p class="small jsrc">From logs/steven-replies.jsonl (every reply with its pickup and the coordinator\'s answer) and score events of game main in logs/events.jsonl. Undo works for 5 min, only before pickup.</p></section>';
  }
  // A playtest ask folded into its To judge card (one card per build, Steven 2026-12-22): the To judge items carrying it
  function foldedAsks(d){ var t=(d||{}).to_judge; return t&&!t.error?(t.items||[]).filter(function(x){ return x.playtest; }):[]; }
  function foldedAsk(d, task){ return foldedAsks(d).filter(function(x){ return String(x.playtest.task)===String(task); })[0]; }
  function playHtml(d){
    var h='<section class="jpart wf-card'+(d.playtests.length?'':' noask')+'" id="jplay" data-pg="dashboard playtests"><h3>Playtests <span class="cnt">'+d.playtests.length+'</span></h3>';
    if(d.playtests.length) h+= d.gpu_busy ? '<div class="jblocked"><b>'+esc(d.gpu_busy)+'</b> Play is refused while another job holds the GPU. In the late-evening lane (17:45 to 22:00) you can choose to queue for it instead.</div>' : '<p class="small ok">GPU free.</p>';
    if(!d.playtests.length) h+='<p class="small">No task is asking you to playtest now. A card appears only when a task asks, with the build it names; Play never offers an older build.</p>';
    h+=d.playtests.map(function(p){
      var last=[]; if(p.played) last.push('played '+hm(p.played.ts)); if(p.score) last.push('fun '+p.score.fun+', look '+p.score.look+' ('+hm(p.score.ts)+')'); if(p.acceptance) last.push(p.acceptance.verdict.replace('_',' ')+' '+hm(p.acceptance.ts));
      var opts=''; for(var i=1;i<=10;i++) opts+='<option>'+i+'</option>';
      return '<div class="jcard jpt"><div><b>T'+p.task+' '+esc(p.title)+'</b>'+(last.length?'<p class="small">'+esc(last.join(' · '))+'</p>':'')+
        '<p class="small jask"><b>Asked:</b> '+esc(p.ask)+'</p>'+laHtml(p.last_answer,p.re_ask)+
        (p.look_for.length?'<div class="jlook"><b>Look for</b>'+(p.look_for_from&&p.look_for_from!=='the playtest ask'?' <span class="small">(from '+esc(p.look_for_from)+')</span>':'')+'<ol>'+p.look_for.map(function(x){ return '<li>'+esc(x)+'</li>'; }).join('')+'</ol></div>':
          '<p class="jnolook"><b>'+esc(p.look_for_missing)+'</b>: this ask says nothing about what to check. Use Reply to ask for its Look for list before you play.</p>')+
        '<ul class="jbuilds">'+bld(p.build, p.picked)+'</ul>'+
        (p.older.length?'<details class="jolder"><summary class="small">Older builds ('+p.older.length+'), for reference; Play never launches these</summary><ul class="jbuilds">'+p.older.map(function(b){ return bld(b); }).join('')+'</ul></details>':'')+
        (live?'<div class="jbs">'+btn('Play','play',A('task',p.task)+' '+A('title',p.title)+' '+A('exe',p.build.exe),'go')+(p.k==='review'?btn('Accept','accept',A('task',p.task))+btn('Send back','sendback',A('task',p.task)):'')+btn('Reply','reply',A('target','task:'+p.task)+' '+A('label','T'+p.task))+'</div>'+
        '<form class="jscore" data-task="'+p.task+'"><label>Fun <select name="fun" aria-label="Fun 1 to 10">'+opts+'</select></label><label>Look <select name="look" aria-label="Look 1 to 10">'+opts+'</select></label>'+
        p.look_for.map(function(x,i){ return '<label class="jlfa"><span class="small">'+(i+1)+'. '+esc(x)+'</span><input name="lf" data-q="'+esc(x)+'" placeholder="What you saw" aria-label="Answer to look for '+(i+1)+'"></label>'; }).join('')+
        '<input name="note" placeholder="'+(p.look_for.length?'Anything else':'Note')+'" aria-label="Score note"><label class="small"><input type="checkbox" name="elsewhere"> I played it outside the dashboard</label>'+btn('Save score','score',A('task',p.task))+'</form>':'')+'</div></div>';
    }).join('');
    return h+'</section>';
  }

  // Steven 2026-12-12 layout: the right column, "Queued and running". The bench card (kindling/lockview.py) shows the
  // lock holders, their waiters and the sessions waiting on him; this adds the runner's lanes, spend and a feed.
  function lanesCard(d){
    var ls=d.lanes||[], n=ls.reduce(function(a,l){return a+(l.active||[]).length},0);
    var h='<section class="wf-card" id="jlanes"><h3>Job runner <span class="cnt">'+n+'</span></h3><ul class="wf-lanes">';
    h+=ls.map(function(l){ var a=l.active||[];
      return '<li><span>'+esc(l.name)+'</span><span class="n'+(a.length?' on':'')+'">'+(a.length?a.length+' running or queued':'idle')+'</span>'+
        a.map(function(j){ return '<span class="wf-job"><b>'+esc(j.step)+'</b>, '+esc(j.state)+(j.eta?', ETA '+hm(j.eta):'')+(j.model?', '+esc(j.model):'')+(j.estimate_usd!=null?', est. '+usd(j.estimate_usd):'')+'</span>'; }).join('')+'</li>';
    }).join('')+'</ul>';
    h+=(d.blocked||[]).map(function(b){return '<div class="jblocked"><b>Blocked: '+esc(b.source)+'</b> '+esc(b.reason)+'</div>'}).join('');
    return h+'</section>';
  }
  var FI={action:'D', accept:'\u2713', play:'P', job:'J', spend:'$', todo:'T', gate:'G', step:'S', build:'B', check:'C', event:'E'};
  function ago(iso){ var d=new Date(iso), m=Math.round((Date.now()-d)/60000); if(isNaN(d)) return ''; if(m<1) return 'just now'; if(m<60) return m+' min ago';
    var hh=Math.round(m/60); if(hh<24) return hh+' h ago'; return d.toLocaleDateString([], {day:'numeric', month:'short'}); }
  function feedCard(d){
    var f=d.feed||{}, it=f.items||[];
    var h='<section class="wf-card" id="jfeed"><h3>Recent activity</h3>';
    if(f.blocked) return h+'<div class="jblocked"><b>Blocked: events unreadable</b> '+esc(f.blocked)+'</div></section>';
    if(!it.length) return h+'<p class="small">No events logged yet.</p></section>';
    h+='<ul class="wf-feed">'+it.map(function(e){ return '<li><span class="fi k-'+esc(e.kind)+'" aria-hidden="true">'+(FI[e.kind]||'E')+'</span>'+
      '<span class="fl" title="'+esc(e.type)+'">'+esc(e.line)+'</span><span class="ft" title="'+esc(e.ts)+'">'+ago(e.ts)+'</span></li>'; }).join('')+'</ul>';
    return h+'<p class="small jsrc">From logs/events.jsonl, newest first.</p></section>';
  }

  function costHtml(d){
    var c=d.cost||{}, h='<section class="jpart wf-card" id="jcost"><h3>Spend</h3>';
    if(c.blocked) return h+'<div class="jblocked big"><b>Blocked: spend unreadable</b> '+esc(c.blocked)+'</div></section>';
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
    return h+'<p class="small jsrc">From '+esc(c.source)+' and '+esc(c.limits)+', read '+hm(c.read_at)+'. No approval means no spend.</p></section>';
  }

  // Summary cards (Steven 2026-12-12 style reference: big numbers with a small line under each). The line is a bar of
  // real counts (Needs you by group, a share of all tasks), not a trend: there is no history series to draw one from.
  function bar(parts){ var t=parts.reduce(function(a,p){return a+p[1]},0)||1;
    return '<span class="sb">'+parts.filter(function(p){return p[1]>0}).map(function(p){ return '<i class="'+p[0]+'" style="width:'+(100*p[1]/t)+'%" title="'+esc(p[2]||'')+'"></i>'; }).join('')+'</span>'; }
  function statsHtml(n, ct, NC){
    var g=n.groups||{}, T=n.group_titles||{}, gs=['blocking','spend','accept','decide'];
    var h='<div class="wf-stats" data-pg="dashboard">';
    if(ct){ var open=ct.total-ct.done;
      h+='<a class="wf-stat" href="#/tasks" data-j="f-active"><span class="l">In progress</span><span class="v">'+ct.active+'</span>'+bar([['k-active',ct.active,'in progress'],['k-rest',open-ct.active,'other open tasks']])+'<span class="c">of '+open+' open tasks</span></a>'+
         '<a class="wf-stat" href="#/tasks" data-j="f-ready"><span class="l">Ready</span><span class="v">'+ct.ready+'</span>'+bar([['k-ready',ct.ready,'ready'],['k-rest',open-ct.ready,'other open tasks']])+'<span class="c">ready to start, of '+open+' open</span></a>'+
         '<div class="wf-stat"><span class="l">Done</span><span class="v">'+ct.done+'<small>of '+ct.total+'</small></span>'+bar([['k-done',ct.done,'done or to accept'],['k-rest',open,'open']])+'<span class="c">'+Math.round(100*ct.done/Math.max(1,ct.total))+'% of all tasks, done or to accept</span></div>'; }
    return h+'</div>';
  }
  // Clean-up 2026-12-15: the bench in five chips in the top bar, on every page; the detail is Queued and running.
  function healthHtml(d){
    if(!live) return '<span class="chip wt">not live</span>';
    var R=d.resources||[], nh=R.filter(function(r){ return r.held; }).length, nl=(d.lanes||[]).reduce(function(a,l){ return a+(l.active||[]).length; },0);
    var P=d.pending, nq=P&&!P.error?P.items.filter(function(x){ return x.state!=='parked'; }).length:null;
    var G=((d.cost||{}).games||[]), sp=G.reduce(function(a,g){ return a+(+g.spent_today_usd||0); },0);
    function c(cls, t, tip){ return '<a href="#/queue" class="chip '+cls+'" title="'+esc(tip||'')+'">'+t+'</a>'; }
    return '<div class="wf-health">'+(d.gpu_busy?c('bad','GPU busy',d.gpu_busy):c('ok','GPU free'))+c(nh?'wt':'ok',nh+' of '+R.length+' locks','locks held now')+
      c(nl?'info':'',nl?'runner: '+nl+' job'+(nl>1?'s':''):'runner idle')+(nq!=null?c('',nq+' queued','open queue items'):'')+
      c(G.some(function(g){ return g.ceiling_usd&&g.spent_today_usd>=(g.warn_usd||g.ceiling_usd); })?'wt':'','$'+sp.toFixed(2)+' today','spend today, all games')+'</div>';
  }
  // Clean-up 2026-12-15: every page's footnotes (.jsrc: where it comes from, how it works) are hidden where they sat
  // and collected here, on How this works, under their card's heading. One home for explanation.
  function howtoLive(){
    var box=document.getElementById('howtolive'); if(!box) return;
    var seen={}, h='<h3>Each card</h3>';
    document.querySelectorAll('main section>.jsrc').forEach(function(x){
      var sec=x.closest('section,article'), hd=sec&&sec.querySelector('h2,h3'), t=hd?hd.childNodes[0].textContent.trim():'';
      var k=t+'|'+x.textContent; if(seen[k]||!x.textContent.trim()) return; seen[k]=1;
      h+='<div class="hw"><b>'+esc(t||'Card')+'</b>'+x.innerHTML+'</div>'; });
    box.innerHTML=h;
  }
  function statusHtml(d){
    var tok=d.steven_token||{};
    return (live?'<span class="wf-live" title="Live from the dashboard server">Live, '+hm(d.at)+'</span>':'<span class="wf-snap">Not live: '+esc(d.snapshot_of||'snapshot')+'. Start the dashboard server for live state and actions.</span>')+
      (live?(tok.on?(window.kmAct&&kmAct.hasToken()?'<span class="ok jtok">Steven token set</span>':btn('Set Steven token','token','','go')):'<span class="bad jtok">Actions off: '+esc(tok.reason)+'</span>'):'');
  }

  // --- Widgets (Steven 2026-12-12, "more ideas for widgets on the dashboard:") -----------------------------------
  // Real sources only (server/jobs.py metrics): the live locks, and the job runner's events. No lock history log
  // exists, so lock wait and hold durations over time are left out; the timings are the runner's jobs.
  function dur(s){ if(s==null) return '<span class="jna">none</span>'; if(s<1) return Math.round(s*1000)+' ms'; if(s<90) return (Math.round(s*10)/10)+' s';
    if(s<5400) return Math.round(s/60)+' min'; return (Math.round(s/360)/10)+' h'; }
  function tilesHtml(m, need){
    var t=m.tiles, T=[['waiting','Waiting',t.waiting,'lock waiters and queued runner jobs'],['running','Running',t.running,'locks held and runner jobs running'],
      ['done','Done today',t.done_today,'runner jobs finished ok and tasks accepted today'],['failed','Failed or refused today',t.failed_today,'runner jobs that failed and Play requests refused today'],
      ['sent','Sent back',t.sent_back,'open tasks Steven sent back'],['need','Needs you',need,'the list on Now']];
    return '<div class="wf-tiles">'+T.map(function(x){ return '<div class="wf-tile t-'+x[0]+'" title="'+esc(x[3])+'"><span class="l"><i aria-hidden="true"></i>'+x[1]+'</span><b>'+x[2]+'</b></div>'; }).join('')+'</div>';
  }
  // The bench (Steven 2026-12-12: "combine locks and bench into one. Show which bench is locked and why, and for how
  // long estimate."): per lock, locked or free, who holds it, why in plain words, held for how long against its
  // estimate (lock.py --est-min), then who waits and their estimates. No session states here.
  function plain(x){ return String(x||'').replace(/(?:[A-Za-z]:)?[\\\/](?:[^\s\\\/]+[\\\/])+([^\s\\\/]+)/g,'$1').replace(/\s--?[a-z][\w-]*(?:\s+(?!--)\S+)?/gi,'').trim(); }
  function mins(a,b){ return Math.max(0, Math.round((b-a)/60000)); }
  function hmS(d){ return d.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'}); }
  // Queued runs, at the top of the right column (Steven 2026-12-12): every run waiting for a lock (lock.py run in a
  // lock's queue) and every job the runner has queued, in plain words, who asked, its estimate, its place in line.
  // All pending work as one queue (Steven 2026-12-12: "I should see tonnes of stuff in the queue, even it's
  // blocked/waiting"): server jobs.pending. States from records only; "state not recorded" where none says.
  var pendF=null;
  var ST_CLS={running:'run',ready:'rdy',scheduled:'sch',waiting_steven:'wst',waiting_other:'wot',blocked:'blk',unknown:'unk',parked:'prk'};
  // Task 128: a job on the board carries its lane ("Task name (Agent)"); a queue task shows its owner as a name.
  function pOwner(x){ return x.lane_agent||x.owner||'owner not recorded'; }
  function pItem(x, L, compact){
    var tl=x.task?'<a href="#T'+esc(x.task)+'" class="small">Task '+esc(x.task)+'</a>':'<span class="small jna">no task</span>';
    var st='<span class="wf-st '+ST_CLS[x.state]+'">'+esc(L[x.state]||x.state)+'</span>';
    var det=x.detail?(x.link&&x.state==='waiting_steven'?'<a href="'+esc(x.link)+'">'+esc(x.detail)+'</a>':esc(x.detail)):'';
    var est=x.est_min!=null?'about '+esc(dur(x.est_min*60)):x.estimate?esc(clip(x.estimate,compact?60:160)):'';
    return '<li class="st-'+ST_CLS[x.state]+'"><span class="wh">'+esc(compact?clip(x.what,90):x.what)+'</span>'+
      '<span class="mt">'+st+(det?' <span class="small">'+det+'</span>':'')+'</span>'+
      '<span class="mt">'+(x.lane?'<span class="small">'+esc(x.lane)+'</span>':tl+' · <span class="small">'+esc(compact?clip(pOwner(x),40):pOwner(x))+'</span>')+(est?' · <span class="small">Estimate: '+est+'</span>':'')+
      (compact?'':' · <span class="small jsrc">'+esc(x.source||'')+((x.also&&x.also.length)?' (also '+esc(x.also.join(', '))+')':'')+'</span>')+'</span></li>';
  }
  // Kanban (Steven 2026-12-12: "Queue: all pending work: convert to kanban board, remove "waiting on steven" items"):
  // columns by state, left to right, one card per item; Done today from Recent activity; parked folded at the far right.
  var KB_COLS=['ready','scheduled','running','waiting_other','blocked','unknown'];
  function kbCard(x, L){
    var tl=x.task?'<a href="#T'+esc(x.task)+'" class="small">Task '+esc(x.task)+'</a>':'<span class="small jna">no task</span>';
    var est=x.est_min!=null?'about '+esc(dur(x.est_min*60)):x.estimate?esc(clip(x.estimate,110)):'';
    return '<li class="kb-c st-'+ST_CLS[x.state]+'"><b class="wh">'+esc(clip(x.what,140))+'</b>'+(x.detail?'<span class="small">'+esc(clip(x.detail,140))+'</span>':'')+
      '<span class="small">'+(x.lane?esc(x.lane):tl+' · '+esc(clip(pOwner(x),40)))+'</span>'+(est?'<span class="small">Estimate: '+est+'</span>':'')+
      '<span class="small jsrc">'+esc(clip(x.source||'',80))+'</span></li>';
  }
  function kbDone(x){
    var st=x.status==='ok'?'<span class="wf-pill fr">ok</span>':'<span class="wf-pill '+(x.status==='cancelled'||x.status==='released'?'':'bad')+'">'+esc(x.status)+'</span>';
    return '<li class="kb-c st-done"><b class="wh">'+esc(clip(x.what,140))+'</b><span class="small">'+st+' '+esc(x.lane||x.by)+(x.task&&!x.lane?' · task '+esc(x.task):'')+' · ended '+esc(hmS(tOf(x.ended)))+'</span>'+
      '<span class="small">Next: '+esc(clip(x.next.text,120))+'</span><span class="small jsrc">'+esc(x.resource)+'</span></li>';
  }
  function pendingHtml(P, C){
    var h='<section class="wf-card" id="jpending" data-pg="queue"><h3>Queue: all pending work';
    if(!P) return h+'</h3><p class="small">Loading…</p></section>';
    if(P.error) return h+'</h3><div class="jblocked"><b>Blocked:</b> the queue is unreadable: '+esc(P.error)+'</div></section>';
    C=C||(data&&data.completed);
    var L=P.labels, live=P.items.filter(function(x){ return x.state!=='parked'; });
    var sod=new Date(); sod.setHours(0,0,0,0);
    var done=((C&&C.items)||[]).filter(function(x){ var t=tOf(x.ended); return t && t>=sod; });
    h+=' <span class="cnt">'+live.length+' open</span></h3>';
    if(P.on_decisions) h+='<p class="small">'+P.on_decisions+' item'+(P.on_decisions===1?'':'s')+' waiting on Steven '+(P.on_decisions===1?'is':'are')+' on <a href="#/decisions" data-j="todec">Decisions</a>, not here.</p>';
    var cols=KB_COLS.filter(function(s){ return s!=='unknown' || P.counts.unknown; });
    h+='<div class="wf-kb-wrap"><div class="wf-kb">';
    cols.forEach(function(s){ var g=P.items.filter(function(x){ return x.state===s; });
      h+='<div class="kb-col st-'+ST_CLS[s]+'"><h4>'+esc(L[s])+' <span class="cnt">'+g.length+'</span></h4><ul>'+(g.length?g.map(function(x){ return kbCard(x,L); }).join(''):'<li class="kb-none small">none</li>')+'</ul></div>'; });
    h+='<div class="kb-col st-done"><h4>Done today <span class="cnt">'+done.length+'</span></h4><ul>'+(done.length?done.map(kbDone).join(''):'<li class="kb-none small">'+(C?'nothing finished today':'Recent activity is live only')+'</li>')+'</ul></div>';
    var pk=P.items.filter(function(x){ return x.state==='parked'; });
    if(pk.length) h+='<details class="kb-col kb-park st-prk"><summary><h4>Parked <span class="cnt">'+pk.length+'</span></h4></summary><ul>'+pk.map(function(x){ return kbCard(x,L); }).join('')+'</ul></details>';
    h+='</div></div>';
    return h+'<p class="small jsrc">From the queue\'s task files (status line, "Waits on", "Depends on", the coordinator\'s Estimate line), the shared locks, the job runner and tools/job.py session jobs, game main\'s playtest builds, and planned runs written as "tonight" or "late-evening lane" lines in open task files, today\'s reports'+(P.notes_dir?' and the shared notes':' (the shared notes folder is not configured: KINDLING_SHARED_NOTES)')+'. Done today is Recent activity since midnight. Where a record does not give the state, it reads "state not recorded".</p></section>';
  }
  function queuedCard(d){
    var P=d.pending;
    if(P && !P.error){
      var L=P.labels, C=P.counts, live=P.items.filter(function(x){ return x.state!=='parked'; });
      var h='<section class="wf-card" id="jqueued"><h3>Queue <span class="cnt">'+live.length+' open</span></h3>';
      h+='<p class="wf-qc">'+P.order.filter(function(s){ return s!=='parked' && C[s]; }).map(function(s){ return '<span class="wf-st '+ST_CLS[s]+'">'+esc(L[s])+' '+C[s]+'</span>'; }).join(' ')+'</p>';
      var top=live.filter(function(x){ return x.state==='running'||x.state==='ready'||x.state==='scheduled'; }).slice(0,8);
      h+='<ul class="wf-q wf-pend">'+top.map(function(x){ return pItem(x,L,true); }).join('')+'</ul>';
      return h+'<p class="small"><a href="#/queue"><b>All '+live.length+' open items</b></a>'+(C.parked?' · '+C.parked+' parked':'')+(P.on_decisions?' · '+P.on_decisions+' on <a href="#/decisions">Decisions</a>':'')+'</p></section>';
    }
    return queuedCardLocks(d);
  }
  function queuedCardLocks(d){
    var now=new Date(), it=[];
    (d.resources||[]).forEach(function(r){ (r.queue||r.waiters||[]).forEach(function(w,i){
      it.push({pl:'#'+(i+1), what:plain(w.why)||'no reason given', by:(w.lane||w.by)+(w.job?' (runner job)':''),
        est:(w.est_min!=null?'about '+w.est_min+' min':'no estimate'), line:(i+1)+' of '+(r.queue||r.waiters).length+' for '+r.name+(r.held?', after '+(r.lane||r.by):', free: it takes the lock at its next poll'),
        waited:'waiting '+mins(new Date(w.enqueued),now)+' min'+(w.priority?', priority':'')}); }); });
    (d.lanes||[]).forEach(function(l){ (l.active||[]).filter(function(j){ return j.state==='queued'; }).forEach(function(j,i,a){
      it.push({pl:'#'+(i+1), what:j.step+(j.reason?': '+plain(j.reason):''), by:'job runner, '+l.name+' lane',
        est:(j.eta?'ETA '+hm(j.eta):'no estimate')+(j.estimate_usd!=null?', '+usd(j.estimate_usd):''), line:(i+1)+' of '+a.length+' in the '+l.name+' lane', waited:''}); }); });
    var h='<section class="wf-card" id="jqueued"><h3>Queued runs <span class="cnt">'+it.length+'</span></h3>';
    if(!it.length) return h+'<p class="small">Nothing queued: no run is waiting for a lock and the job runner has nothing queued.</p></section>';
    return h+'<ul class="wf-q">'+it.map(function(x){ return '<li><span class="pl" title="Place in line">'+x.pl+'</span><span class="wh">'+esc(x.what)+'</span>'+
      '<span class="mt">Asked by <b>'+esc(x.lane||x.by)+'</b> · '+esc(x.est)+'</span><span class="mt">'+esc(x.line)+(x.waited?' · '+esc(x.waited):'')+'</span></li>'; }).join('')+'</ul></section>';
  }
  function benchCard(d, M){
    var now=new Date(), L=(M&&M.long_min)||30, R=d.resources||[], nh=R.filter(function(r){return r.held}).length;
    var h='<section class="wf-card" id="jbench"><h3>Bench <span class="cnt">'+nh+' of '+R.length+' locked</span></h3>';
    if(!R.length) h+='<p class="small">No locks to show.</p>';
    h+='<ul class="wf-bench">'+R.map(function(r){
      var Q=r.queue||r.waiters||[], body='';
      if(r.held){
        var since=new Date(r.since), ran=mins(since,now), est=r.est_min, end=est!=null?new Date(since.getTime()+est*60000):null;
        var why = r.job ? (r.job.step+(r.why?': '+plain(r.why):'')) : plain(r.why);
        var time = est==null ? 'Held '+ran+' min; no estimate given' :
          end>now ? 'Held '+ran+' min of about '+est+' min; about '+mins(now,end)+' min left (ends about '+hmS(end)+')' :
          'Held '+ran+' min; '+mins(end,now)+' min over its '+est+' min estimate';
        body='<p class="who"><b>'+esc(r.lane||r.by)+'</b>'+(r.kind==='job'?' <span class="small">(runner job)</span>':'')+(r.stale?' <span class="wf-flag bad">stale</span>':'')+'</p>'+
          '<p class="why">'+(why?esc(why):'<span class="jna">no reason given</span>')+'</p>'+
          '<p class="tm'+(end&&end<now?' over':'')+'">'+time+(r.pid?'':(r.until?'; manual lock, expires '+hmS(new Date(r.until)):''))+'</p>'+
          (est!=null?'<span class="pb"><i'+(end<now?' class="over"':'')+' style="width:'+Math.min(100, 100*ran/Math.max(1,est))+'%"></i></span>':'');
      } else body='<p class="small">'+(Q.length?'Free; the next waiter takes it at its next poll.':'Free.')+'</p>';
      if(Q.length) body+='<p class="wq">'+Q.length+' waiting (in Queued runs above), next: '+esc(Q[0].lane||Q[0].by)+(Q[0].est_min!=null?', about '+Q[0].est_min+' min':'')+'</p>';
      return '<li class="'+(r.held?'held':'free')+'"><div class="bh"><span class="nm">'+esc(r.name)+'</span><span class="wf-pill '+(r.held?'lk':'fr')+'">'+(r.held?'Locked':'Free')+'</span></div>'+body+'</li>';
    }).join('')+'</ul>';
    return h+'<p class="small jsrc">From the shared locks (tools/lock.py); estimates are the holder\'s and waiters\' own --est-min.</p></section>';
  }
  var KN={active:'In progress',steven:'Waiting on Steven',review:'To accept',ready:'Ready',blocked:'Waiting on work',parked:'Parked',done:'Done'};
  var RANGES=[['24h','24 h',24*3600e3,3600e3],['7d','7 days',7*864e5,864e5],['30d','30 days',30*864e5,864e5],['90d','90 days',90*864e5,7*864e5],['all','All',0,7*864e5]];
  function runsHtml(m){
    var b=m.board||{}, ks=['active','steven','review','ready','blocked','parked','done'], tot=ks.reduce(function(a,k){return a+(b[k]||0)},0)||1;
    var h='<section class="wf-card" id="jruns" data-pg="queue"><h3>Tasks and runs</h3><div class="wf-runs">';
    h+='<div class="wf-sbar"><p class="wf-mh">Tasks by state <span class="small">'+tot+' in the queue</span></p><div class="seg">'+ks.filter(function(k){return b[k]}).map(function(k){
      return '<i class="k-'+k+'" style="flex:'+b[k]+'" title="'+esc(KN[k]+': '+b[k])+'"></i>'; }).join('')+'</div><p class="wf-lgd">'+
      ks.filter(function(k){return b[k]}).map(function(k){ return '<span><i class="k-'+k+'"></i>'+KN[k]+' <b>'+b[k]+'</b></span>'; }).join('')+'</p></div>';
    var R=RANGES.filter(function(r){return r[0]===range})[0]||RANGES[3], now=Date.now(), runs=(m.runs||[]).map(function(r){ return {t:new Date(r.ts).getTime(), ok:r.ok, st:r.status, step:r.step}; }).filter(function(r){return !isNaN(r.t)});
    var t0 = R[2] ? now-R[2] : (runs.length ? Math.min.apply(null, runs.map(function(r){return r.t})) : now-R[3]);
    var inR=runs.filter(function(r){return r.t>=t0}), ok=inR.filter(function(r){return r.ok}).length, bad=inR.length-ok;
    h+='<div class="wf-meter"><p class="wf-mh">Runner jobs ok <span class="small">'+R[1]+'</span></p>'+(inR.length?
      '<p class="big">'+Math.round(100*ok/inR.length)+'%<small>'+ok+' of '+inR.length+'</small></p><div class="trk"><i style="width:'+(100*ok/inR.length)+'%"></i></div><p class="small">'+bad+' failed or blocked</p>':
      '<p class="big none">No runs</p><p class="small">The runner finished no job in this range'+(runs.length?'; the last one was '+new Date(Math.max.apply(null,runs.map(function(r){return r.t}))).toLocaleDateString([], {day:'numeric',month:'short'}):'')+'.</p>')+'</div>';
    // throughput: stacked columns per bucket (ok, failed), counts from job.finished
    var step=R[3], nb=Math.max(1, Math.min(60, Math.ceil((now-t0)/step))), start=now-nb*step, B=[];
    for(var i=0;i<nb;i++) B.push({ok:0,bad:0,t:start+i*step});
    inR.forEach(function(r){ var i=Math.min(nb-1, Math.max(0, Math.floor((r.t-start)/step))); if(r.ok) B[i].ok++; else B[i].bad++; });
    var mx=Math.max(1, B.reduce(function(a,x){return Math.max(a,x.ok+x.bad)},0)), W=600, H=120, bw=W/nb, gap=Math.min(4, bw*0.25);
    var svg='<div class="wf-tpw"><span class="tk top">'+mx+'</span><svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" class="wf-tp" role="img" aria-label="Runner jobs per '+(step>=7*864e5?'week':step>=864e5?'day':'hour')+', ok and failed">'+
      '<line x1="0" y1="'+H+'" x2="'+W+'" y2="'+H+'" class="ax" vector-effect="non-scaling-stroke"/><line x1="0" y1="0.5" x2="'+W+'" y2="0.5" class="gr" vector-effect="non-scaling-stroke"/>';
    B.forEach(function(x,i){ var x0=i*bw+gap/2, w=Math.max(1,bw-gap), ho=H*x.ok/mx, hb=H*x.bad/mx;
      var lab=new Date(x.t).toLocaleString([], step>=864e5?{day:'numeric',month:'short'}:{hour:'2-digit',minute:'2-digit'});
      svg+='<g class="col" data-tip="'+esc(lab+(step>=7*864e5?' (week)':'')+': '+x.ok+' ok, '+x.bad+' failed')+'"><rect x="'+(i*bw)+'" y="0" width="'+bw+'" height="'+H+'" class="hit"/>'+
        (ho?'<rect x="'+x0+'" y="'+(H-ho)+'" width="'+w+'" height="'+ho+'" class="ok"/>':'')+(hb?'<rect x="'+x0+'" y="'+(H-ho-hb-(ho?2:0))+'" width="'+w+'" height="'+hb+'" class="bad"/>':'')+'</g>'; });
    svg+='</svg><div class="tkrow"><span class="tk">'+new Date(start).toLocaleDateString([], {day:'numeric',month:'short'})+'</span><span class="tk">now</span></div></div>';
    h+='<div class="wf-thru"><div class="wf-thh"><p class="wf-mh">Job throughput</p><div class="wf-rng" role="group" aria-label="Range">'+RANGES.map(function(r){
      return '<button type="button" data-j="range" data-r="'+r[0]+'" aria-pressed="'+(r[0]===range)+'">'+r[1]+'</button>'; }).join('')+'</div></div>'+svg+
      '<p class="wf-lgd"><span><i class="tp-ok"></i>ok</span><span><i class="tp-bad"></i>failed or blocked</span><span class="small">from job.finished in logs/events.jsonl</span></p><div class="wf-tip" hidden></div></div>';
    return h+'</div></section>';
  }
  function timesHtml(m){
    var t=m.times||{}, P=[['Time in queue','queued to started',t.queue_wait_s],['Time running','started to finished',t.run_s]];
    if(!t.queue_wait_s && !t.run_s) return '';
    var span=t.first?new Date(t.first).toLocaleDateString([], {day:'numeric',month:'short'})+' to '+new Date(t.last).toLocaleDateString([], {day:'numeric',month:'short'}):'';
    return '<section class="wf-card" id="jtimes"><h3>Runner job times</h3><div class="wf-tm">'+P.map(function(x){ var v=x[2];
      return '<div><p class="wf-mh">'+x[0]+' <span class="small">'+x[1]+(v?', '+v.n+' jobs':'')+'</span></p>'+(v?'<dl><dt>Min</dt><dd>'+dur(v.min)+'</dd><dt>Median</dt><dd>'+dur(v.median)+'</dd><dt>Max</dt><dd>'+dur(v.max)+'</dd></dl>':'<p class="small">No pairs of events to time.</p>')+'</div>'; }).join('')+
      '</div><p class="small jsrc">Runner jobs '+esc(span)+', from logs/events.jsonl. No lock history is logged, so lock waits and holds are not timed.</p></section>';
  }
  // Queued and running page (Steven 2026-12-12): "above the swimlanes the queue", then "show timeline and forecast of
  // when which job will be done next, make swimlanes for each agent". The forecast is the server's (jobs.forecast):
  // lock queue order replayed with lock.py's own rules and each run's --est-min; no estimate means unknown, never a guess.
  var RES_C={'no lock':'#c27c0e','gpu':'#257de0','unity-work':'#00b894','gaea':'#6a4ce2','main-merge':'#ee7fac','generators':'#008a17'};
  function resC(n){ return RES_C[n]||'#8a8f98'; }
  function tOf(iso){ var d=iso?new Date(iso):null; return d&&!isNaN(d)?d:null; }
  function qTableHtml(F, d){
    var Q=F.items.filter(function(x){ return x.state==='queued'; }).sort(function(a,b){ var A=tOf(a.start),B=tOf(b.start); return (A?A:9e15)-(B?B:9e15); });
    var nx=F.next!=null?F.items[F.next]:null, h='<section class="wf-card" id="jqtable" data-pg="queue"><h3>Queue <span class="cnt">'+Q.length+'</span></h3>';
    h+='<p class="small">'+(nx?'Finishes next: <b>'+esc(nx.lane||nx.agent)+'</b> on '+esc(nx.resource)+', '+esc(plain(nx.what)||'no reason given')+', done about <b>'+hmS(tOf(nx.end))+'</b>.':'No run has a known end time, so nothing can be named as finishing next.')+'</p>';
    var jq=[]; (d.lanes||[]).forEach(function(l){ (l.active||[]).filter(function(j){ return j.state==='queued'; }).forEach(function(j,i,a){ jq.push([l,j,i+1,a.length]); }); });
    if(!Q.length && !jq.length) return h+'<p class="small">Nothing queued: no run is waiting for a lock and the job runner has nothing queued.</p></section>';
    h+='<div class="wf-qt-wrap"><table class="wf-qt"><thead><tr><th>Place</th><th>Run</th><th>Asked by</th><th>Resource</th><th>Estimate</th><th>Predicted start</th><th>Predicted done</th></tr></thead><tbody>';
    Q.forEach(function(x){ var s=tOf(x.start), e=tOf(x.end);
      h+='<tr'+(x===nx?' class="nx"':'')+'><td><span class="pl">#'+x.place+'</span></td><td>'+esc(plain(x.what)||'no reason given')+(x.priority?' <span class="wf-flag">priority</span>':'')+(x===nx?' <span class="wf-pill lk">finishes next</span>':'')+'</td><td>'+esc(x.lane||x.agent)+(x.job?' (runner job)':'')+'</td>'+
        '<td><i class="dot" style="background:'+resC(x.resource)+'"></i>'+esc(x.resource)+'</td><td>'+(x.est_min!=null?x.est_min+' min':'<span class="jna">unknown</span>')+'</td>'+
        '<td>'+(s?(x.earliest?'from ':'')+hmS(s):'<span class="jna">unknown</span>')+'</td><td>'+(e?(x.earliest?'from ':'')+hmS(e)+(x.past_stop?' <span class="wf-flag stop">past 22:00</span>':''):'<span class="jna">unknown</span>')+'</td></tr>'; });
    jq.forEach(function(q){ var l=q[0], j=q[1];
      h+='<tr><td><span class="pl">#'+q[2]+'</span></td><td>'+esc(j.step+(j.reason?': '+plain(j.reason):''))+'</td><td>job runner</td><td>'+esc(l.name)+' lane</td><td>'+(j.estimate_usd!=null?usd(j.estimate_usd):'<span class="jna">unknown</span>')+'</td><td><span class="jna">unknown</span></td><td>'+(j.eta?hm(j.eta):'<span class="jna">unknown</span>')+'</td></tr>'; });
    return h+'</tbody></table></div><p class="small jsrc">Place is the run\'s place in its lock\'s line. Predicted times follow the lock queue order (starve cap, priority, join order) and each run\'s --est-min; a run with no estimate makes everything after it on that lock unknown.</p></section>';
  }
  // History stays on the timeline (Steven 2026-12-12: "timeline and forecast should keep history of past events"):
  // range buttons (today, 3 days, 7 days) set how far back; the track is wider than the card and scrolls sideways,
  // opening with the now line in view and the forecast to its right.
  var tlRange='today', fcData=null, TL_PPH={today:110, '3d':36, '7d':16};
  function tlScroll(){ var sc=document.querySelector('#jtl .wf-tl-scroll'), nw=document.querySelector('#jtl .mk.now'); if(!sc||!nw) return;
    var x=nw.getBoundingClientRect().left-sc.getBoundingClientRect().left+sc.scrollLeft; sc.scrollLeft=Math.max(0, x-sc.clientWidth*0.62); }
  // Task 128 (Steven 2026-12-31): a lane is a task, "Task name (Agent)"; the agents are shown lighter, and a long
  // name wraps in full (the title shows it on hover too).
  function lnHtml(n){ var m=/^(.*) (\([^()]*\))$/.exec(n); return m?esc(m[1])+' <span class="ag">'+esc(m[2])+'</span>':esc(n); }
  function timelineHtml(F, P){
    var now=tOf(F.at)||new Date(), M=60000, H=3600000, it=F.items, pts=F.points||[];
    var sch=((P&&P.items)||[]).filter(function(x){ return x.state==='scheduled' && x.start && x.est_min!=null; });
    var sod=new Date(now); sod.setHours(0,0,0,0);
    var t0=tlRange==='7d'?now-168*H:tlRange==='3d'?now-72*H:Math.min(sod.getTime(), now-2*H), t1=now.getTime()+60*M;
    it.forEach(function(x){ var s=tOf(x.start), q=tOf(x.enqueued), e=tOf(x.end); if(s&&x.state==='running') t0=Math.min(t0,s); if(q) t0=Math.min(t0,q); if(e) t1=Math.max(t1,e.getTime()+10*M); if(s) t1=Math.max(t1,s.getTime()+10*M); });
    sch.forEach(function(x){ var s=tOf(x.start); if(s) t1=Math.max(t1, s.getTime()+x.est_min*M+10*M); });
    var past=(F.past||[]).filter(function(p){ var e=tOf(p.end); return e && e>=t0; });
    pts=pts.filter(function(p){ var t=tOf(p.at); return t && t>=t0 && t<=t1; });
    var de=tOf(F.day_end), hs=tOf(F.hard_stop);
    [de,hs].forEach(function(b){ if(b && b>now && b.getTime()-t1<20*M && b.getTime()-t1>0) t1=b.getTime()+15*M; });   // a boundary just past the forecast is brought in
    var span=t1-t0, X=function(t){ return Math.max(0,Math.min(100,(t-t0)/span*100)); };
    var LN=F.lane_nums||{}, tnum=function(x){ return x.lane_num?'\nTask '+x.lane_num:''; };
    var lanes={}, order=[]; function lane(n){ if(!lanes[n]){ lanes[n]=[]; order.push(n); } return lanes[n]; }
    it.filter(function(x){ return x.state==='running'; }).forEach(function(x){ lane(x.lane||x.agent); });
    it.forEach(function(x){ var e=tOf(x.end), s=tOf(x.start), q=tOf(x.enqueued);
      lane(x.lane||x.agent).push({x:x, a:(x.state==='queued'?(q||s||now):s).getTime(), z:(e?e.getTime():t1)}); });
    past.forEach(function(p){ var s=tOf(p.start), e=tOf(p.end); if(s&&e) lane(p.lane||p.agent||'job runner').push({p:p, a:Math.max(s.getTime(),t0), z:e.getTime()}); });
    var PTL={'Steven':'Steven\'s decisions, playtests and scores', 'game main':'Merges into the main game'}, ptn=function(p){ return PTL[p.lane]||p.lane; };
    var ptl={}; pts.forEach(function(p){ var n=ptn(p); lane(n); (ptl[n]=ptl[n]||[]).push(p); });
    sch.forEach(function(x){ var s=tOf(x.start).getTime(); lane(x.lane||x.owner||'owner not recorded').push({s:x, a:s, z:s+x.est_min*M}); });
    function tip(x){ var s=tOf(x.start), e=tOf(x.end);
      return (plain(x.what)||'no reason given')+'\n'+x.resource+' · '+(x.state==='running'?'running':'queued, #'+x.place+' in line')+'\nEstimate: '+(x.est_min!=null?x.est_min+' min':'unknown')+
        tnum(x)+'\nStart: '+(s?(x.earliest?'no earlier than ':'')+hmS(s)+(x.state==='running'?'':' (predicted)'):'unknown')+'\nDone: '+(x.over_min?'unknown, '+x.over_min+' min past its estimate':e?(x.earliest?'no earlier than ':'')+hmS(e)+' (predicted)':'unknown')+(x.earliest?'\nThe run ahead is over its estimate, so these times are the earliest possible':'')+(x.past_stop?'\nCrosses the 22:00 hard stop':''); }
    var RL={today:'Today', '3d':'3 days', '7d':'7 days'};
    var h='<section class="wf-card" id="jtl" data-pg="queue"><h3>Timeline and forecast</h3><div class="wf-chips wf-tlr">'+['today','3d','7d'].map(function(r){ return '<button class="wf-chip'+(tlRange===r?' on':'')+'" data-j="tlr" data-r="'+r+'">'+RL[r]+'</button>'; }).join('')+'<span class="small">back in time; the forecast stays to the right of now</span></div>';
    h+='<div class="wf-tl-scroll"><div class="wf-tl" style="min-width:'+Math.round(270+span/H*TL_PPH[tlRange])+'px">';
    var step=span>4*86400000?12*H:span>36*H?6*H:span>8*H?H:1800000, ax='';
    var tk=new Date(t0); tk.setMinutes(0,0,0); tk=tk.getTime(); while(tk<t0 || (step>=6*H && new Date(tk).getHours()%(step/H))) tk+=H;
    for(;tk<t1;tk+=step){ var dt=new Date(tk); ax+='<span class="tk'+(dt.getHours()===0?' day':'')+'" style="left:'+X(tk)+'%">'+(step>=6*H||dt.getHours()===0?dt.toLocaleDateString([], {weekday:'short', day:'numeric'})+(dt.getHours()?' '+hmS(dt):''):hmS(dt))+'</span>'; }
    h+='<div class="wf-tl-row ax"><div class="ln"></div><div class="tr">'+ax+'</div></div>';
    var marks='', off=[], fl=function(b){ return X(b)>78?' fl':''; };
    function inH(b){ var m=Math.round((b-now)/M); return (m>=60?Math.floor(m/60)+' h ':'')+(m%60)+' min'; }
    if(de&&de>t0&&de<t1) marks+='<i class="mk day'+fl(de)+'" style="left:'+X(de)+'%"><b>18:00 day lane ends</b></i>'; else if(de&&de>now) off.push('18:00 day lane ends in '+inH(de));
    if(hs&&hs>t0&&hs<t1) marks+='<i class="mk stop'+fl(hs)+'" style="left:'+X(hs)+'%"><b>22:00 hard stop</b></i>'; else if(hs&&hs>now) off.push('22:00 hard stop in '+inH(hs));
    marks+='<i class="mk now'+fl(now)+'" style="left:'+X(now)+'%"><b>now '+hmS(now)+'</b></i>';
    if(!order.length) h+='<div class="wf-tl-row"><div class="ln"></div><div class="tr"><span class="small">Nothing in this range: no lock held or queued, and no finished run, merge or decision recorded.</span></div></div>';
    order.forEach(function(n){
      var rows=[]; lanes[n].sort(function(a,b){ return a.a-b.a; }).forEach(function(b){ for(var i=0;i<rows.length;i++){ if(rows[i]<=b.a){ rows[i]=b.z; b.r=i; return; } } b.r=rows.length; rows.push(b.z); });
      var bars='';
      lanes[n].forEach(function(b){ var top='top:'+(6+b.r*30)+'px';
        if(b.s){ var q=b.s; bars+='<span class="bar fc sch" style="'+top+';left:'+X(b.a)+'%;width:'+Math.max(.6,X(b.z)-X(b.a))+'%;--c:#7a5bc7" data-tip="'+esc('Scheduled: '+q.what+'\n'+(q.task?'Task '+q.task+' · ':'')+q.detail+'\nEstimate: about '+q.est_min+' min (from: '+q.source+')\nStart: no earlier than '+hmS(new Date(b.a))+'; the order within the lane is not recorded')+'"><em'+((X(b.z)-X(b.a))*7<14?' class="out"':'')+'>scheduled · ~'+Math.round(q.est_min)+' min</em></span>'; return; }
        if(b.p){ var p=b.p; bars+='<span class="bar pastrun'+(p.ok?'':' fail')+'" style="'+top+';left:'+X(b.a)+'%;width:'+Math.max(.4,X(b.z)-X(b.a))+'%" data-tip="'+esc(p.what+tnum(p)+'\n'+p.resource+' · '+(p.outcome||(p.ok?'finished ok':'failed'))+'\n'+hmS(tOf(p.start))+' to '+hmS(tOf(p.end)))+'"></span>'; return; }
        var x=b.x, c=resC(x.resource), s=tOf(x.start), e=tOf(x.end), ee=tOf(x.est_end), q=tOf(x.enqueued), T=esc(tip(x)), nx=(F.next!=null&&F.items[F.next]===x);
        if(x.state==='queued'){ var ws=(q||now).getTime(), we=s?s.getTime():t1;
          bars+='<span class="bar wait" style="'+top+';left:'+X(ws)+'%;width:'+Math.max(.3,X(we)-X(ws))+'%;--c:'+c+'" data-tip="'+esc('Waiting for '+x.resource+(s?' until about '+hmS(s):', start unknown')+'\n'+(plain(x.what)||''))+'">'+(s?'':'<em>start unknown</em>')+'</span>'; }
        if(s){ var a=s.getTime(), z=e?e.getTime():t1, nw=now.getTime(), lab=(x.over_min?'over '+x.over_min+' min, end unknown':e?'done '+(x.earliest?'≥ ':'')+hmS(e):'end unknown')+(x.past_stop?' ⚠ past 22:00':'');
          if(x.state==='running' && a<nw){ var ez=ee?Math.min(ee.getTime(),nw):nw;
            bars+='<span class="bar act" style="'+top+';left:'+X(a)+'%;width:'+Math.max(.3,X(ez)-X(a))+'%;--c:'+c+'" data-tip="'+T+'"></span>';
            if(ee&&ee.getTime()<nw) bars+='<span class="bar over" style="'+top+';left:'+X(ee)+'%;width:'+Math.max(.3,X(nw)-X(ee))+'%" data-tip="'+T+'"><em class="out">'+esc(lab)+'</em></span>';
            a=Math.max(a,nw); }
          if(z>a || !e) bars+='<span class="bar fc'+(e?'':' open')+(nx?' nx':'')+(x.past_stop?' late':'')+'" style="'+top+';left:'+X(a)+'%;width:'+Math.max(.6,X(z)-X(a))+'%;--c:'+c+'" data-tip="'+T+'"><em'+((X(z)-X(a))*7<lab.length+(nx?7:0)?' class="out"':'')+'>'+(nx?'next · ':'')+esc(lab)+'</em></span>';
          else if(x.state==='running' && !x.over_min) bars+='<span class="bar fc nx-end'+(nx?' nx':'')+'" style="'+top+';left:'+X(z)+'%;width:.6%;--c:'+c+'" data-tip="'+T+'"><em>'+(nx?'next · ':'')+esc(lab)+'</em></span>'; }
      });
      (ptl[n]||[]).forEach(function(p){ var t=tOf(p.at); bars+='<i class="pt k-'+esc(p.kind)+'" style="top:'+(rows.length?6+rows.length*30:8)+'px;left:'+X(t)+'%" data-tip="'+esc(p.what+'\n'+hm(p.at))+'"></i>'; });
      var ph=(ptl[n]&&ptl[n].length)?22:0;
      h+='<div class="wf-tl-row" style="min-height:'+(rows.length*30+10+ph)+'px"><div class="ln'+(/^No task yet /.test(n)?' none':'')+'" title="'+esc(n+(LN[n]?' · task '+LN[n]:''))+'">'+lnHtml(n)+'</div><div class="tr">'+bars+'</div></div>';
    });
    h+='<div class="wf-tl-marks"><div class="ln"></div><div class="tr">'+marks+'</div></div></div></div>';
    var used={}; it.forEach(function(x){ used[x.resource]=1; });
    h+='<div class="wf-tl-key">'+Object.keys(used).map(function(r){ return '<span><i class="dot" style="background:'+resC(r)+'"></i>'+esc(r)+'</span>'; }).join('')+
      (off.length?'<span class="tl-off">'+esc(off.join(' · '))+'</span>':'')+'<span><i class="sw act"></i>ran so far</span><span><i class="sw fc"></i>forecast</span><span><i class="sw wait"></i>waiting</span><span><i class="sw over"></i>over estimate</span>'+(past.length?'<span><i class="sw pastrun"></i>finished (actual)</span>':'')+(pts.length?'<span><i class="pt k-merge sw0"></i>merge to main</span><span><i class="pt k-decision sw0"></i>decision</span><span><i class="pt k-playtest sw0"></i>playtest</span><span><i class="pt k-score sw0"></i>score</span>':'')+'</div>';
    var up=(F.unplaced||[]).filter(function(u){ var t=tOf(u.end||u.start); return !t || t.getTime()>=t0; });
    if(F.lanes_error) h+='<p class="small wf-tl-unpl"><b>Lanes are the raw --by names:</b> the task table could not be built ('+esc(F.lanes_error)+').</p>';
    if(up.length) h+='<div class="wf-tl-unpl"><b>No task yet: '+up.length+' job'+(up.length>1?'s':'')+' in this range</b> <span class="small">(no rule in the task table places them; the coordinator names their task)</span><ul>'+up.map(function(u){ return '<li>'+esc(u.agent)+': '+esc(plain(u.what)||'no reason given')+(u.start?' <span class="small">'+esc(hmS(tOf(u.start)))+'</span>':'')+'</li>'; }).join('')+'</ul></div>';
    return h+'<p class="small jsrc">One lane per task, named "Task name (Agent)" from one table (server/lanes.py): the task from the job\'s own task, else the coordinator\'s rules on its holder and reason, else a "task N" in its reason; names from the milestones, then the queue. A job none of these places shows as "No task yet (Agent)" and is listed above. Past bars are finished lock runs (lock history, task 116), session jobs and the job runner\'s jobs, from logs/events.jsonl, kept for 7 days; red is a failed exit or an abandoned hold. Points: game main\'s commits (git, first parent) and Steven\'s decisions, acceptances, send-backs, playtests and scores (events). Until lock history is merged, a lock run shows only while it is held. Hover a bar or point for its details.</p></section>';
  }
  // Branches and where their builds are, below the playtest asks (Steven 2026-12-12). From /api/branches: git for the
  // branch, head and ahead/behind game main; the checkout's Builds folder for the newest build. Information only:
  // Play stays on the ask card above, and only a current ask has one.
  var BR=null, brAt=0, brBusy=false;
  function loadBranches(force){
    if(brBusy || (!force && BR && Date.now()-brAt<120000) || !live) return;
    brBusy=true; fetch(base+'/api/branches',{cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(function(j){ BR=j; brAt=Date.now(); }).catch(function(e){ BR={error:String(e.message||e)}; brAt=Date.now(); })
      .then(function(){ brBusy=false; var x=document.getElementById('jbranches'); if(x) x.outerHTML=branchesHtml(); var y=document.getElementById('jbrshort'); if(y) y.outerHTML=brShortHtml(); });
  }
  function brWatch(){ var p=document.body.dataset.page; if(p==='branches'||p==='playtests') loadBranches(false); }
  // Branches page (Steven 2026-12-12: "Branches should be moved to dedicated sidebar item, with its own main section"):
  // every branch with work not in game main, latest commit first; merged ones with nothing ahead fold into a count;
  // checkouts outside game main's history listed last. Playtests keeps a short card that links here.
  function brName(r){ return r.branch||('detached at '+r.head); }
  // Steven 2026-12-14: "this feels ambiguous": each count says what it counts (was "262 behind · 20 ahead").
  function cmts(n){ return n+' commit'+(n===1?'':'s'); }
  function brBehind(r){ var c=r.behind>=100?' far':r.behind>=20?' warn':'';
    return r.behind?'<span class="bh'+c+'">game main has '+r.behind+' newer commit'+(r.behind===1?'':'s')+'</span>':'<span class="bh">up to date with game main</span>'; }
  function brRow(r){
    var b=r.build, rel;
    if(r.is_main) rel=(r.origin_ahead==null?'<span class="jna">origin/main not found</span>':
      (r.origin_ahead?'<span class="bh warn">'+r.origin_ahead+' commit'+(r.origin_ahead===1?'':'s')+' not on GitHub yet</span>':'<span class="bh">pushed: all on GitHub</span>')+
      (r.origin_behind?' <span class="small">· '+r.origin_behind+' commit'+(r.origin_behind===1?'':'s')+' on GitHub not pulled here yet</span>':''));
    else if(r.ahead==null) rel='<span class="jna">not from game main\'s history</span>';
    else rel=(r.merged?'<span class="small">merged into game main</span>':'<span class="small"><b>'+cmts(r.ahead)+' not in game main yet</b></span>')+'<br>'+brBehind(r)+(r.merged?'':' <span class="small">· not merged</span>');
    var h='<tr data-repo="'+esc(r.repo)+(r.is_main?'" class="wf-main"':'"'+(b?'':' class="nob"'))+'><td>'+(r.is_main?'<span class="wf-mainb">main</span> ':'')+'<b class="mono">'+esc(brName(r))+'</b><br><span class="small">'+esc(r.repo)+(r.is_main&&!r.same_as_checkout?' · the checkout is on '+esc(r.checkout_on||'another branch'):'')+'</span>'+
      (r.is_main?'<br><span class="small">game main</span>':r.task?'<br><a href="#T'+esc(r.task)+'" class="small">Task '+esc(r.task)+'</a>':'<br><span class="small jna">task not named in the queue</span>')+'</td>'+
      '<td class="wf-brrel">'+rel+'</td>'+
      '<td><span class="mono" title="'+esc(r.head_subject)+'">'+esc(r.head)+'</span><br><span class="small">'+esc(ago(r.head_time))+'</span><br><span class="small">'+esc(clip(r.head_subject||'',90))+'</span></td>';
    var mp=r.is_main&&r.main_play&&!r.main_play.error?r.main_play:null;
    if(mp){ var mb=mp.build;
      h+='<td>'+(mb?'<span class="mono path" title="'+esc(mb.folder)+'">Builds\\'+esc(mb.folder_name)+'</span><br><span class="small">'+esc(mb.exe.split(/[\\/]/).pop())+' · built '+esc(hm(mb.built))+' · from '+esc(mb.commit)+'</span><br>'+
        (mb.current?'<span class="wf-pill fr">current</span> ':'<span class="wf-flag stop">stale</span> ')+'<span class="small">'+esc(mb.why)+'</span>'+(live?'<br>'+btn('Play main','play',A('task','main')+' '+A('title','game main '+mb.commit)+' '+A('exe',mb.exe),'go'):''):'<span class="wf-flag stop">'+esc(mp.missing)+'</span>')+'</td>';
      return h+'<td>'+mainLatest(mp.latest)+'</td></tr>'; }
    if(!b) h+='<td><span class="jna">no build</span></td>';
    else h+='<td><span class="mono path" title="'+esc(b.folder)+'">'+esc(b.where)+(r.repo==='game'?' <span class="small">(game)</span>':'')+'</span><br><span class="small">'+esc(b.exe)+' · built '+esc(hm(b.built))+' · '+(b.commit?'from '+esc(b.commit):'commit not recorded')+(r.builds>1?' · '+r.builds+' builds in this checkout':'')+'</span><br>'+
      (b.stale?'<span class="wf-flag stop">stale</span> ':'<span class="wf-pill fr">current</span> ')+'<span class="small">'+esc(b.why)+'</span></td>';
    var fj=r.ask_task?foldedAsk(data, r.ask_task):null;     // its ask is on a To judge card: link to that card
    var fo=r.ask_task_other_build?foldedAsk(data, r.ask_task_other_build):null;
    return h+'<td>'+(fj?'<a class="wf-ask" href="#/judge" data-j="tojudge" data-id="'+esc(fj.id)+'" title="Task '+esc(r.ask_task)+' asks you to play this build: Play is on its To judge card">Ask · task '+esc(r.ask_task)+'</a><br>':
      r.ask_task?'<a class="wf-ask" href="#/playtests" data-j="toask" title="Task '+esc(r.ask_task)+' asks you to play this build: Play is on its ask card">Ask · task '+esc(r.ask_task)+'</a><br>':
      r.ask_task_other_build?'<span class="small">Task '+esc(r.ask_task_other_build)+' asks for another build'+(fo?': <a href="#/judge" data-j="tojudge" data-id="'+esc(fo.id)+'">play it on To judge</a>':'')+'</span><br>':'')+ptHtml(r.playtest)+'</td></tr>';
  }
  // Latest playtest of a checkout (Steven 2026-12-12: "list latest playtests, even if there's no ask"), from Play
  // launches and scores in logs/events.jsonl (server: _latest_playtest).
  function ptHtml(t){
    if(!t) return '<span class="small jna">never playtested</span>';
    var sc=t.score, h='<span class="small"><b>'+esc(hm(t.played))+'</b> · '+esc(t.how)+(t.task?' · task '+esc(t.task):'')+'</span>';
    if(t.build) h+='<br><span class="small mono">'+esc(t.build)+'</span>'+(t.newest===false?' <span class="small jna">(not the newest build)</span>':'');
    h+='<br>'+(sc?'<span class="small">Fun <b>'+esc(sc.fun)+'</b> · Look <b>'+esc(sc.look)+'</b>'+(sc.note?' · “'+esc(clip(sc.note,120))+'”':'')+'</span>':'<span class="small jna">not scored</span>');
    return h;
  }
  function brSplit(){
    var R=(BR&&BR.rows)||[], work=R.filter(function(r){ return r.ahead>0; });
    work.sort(function(a,b){ return (tOf(b.head_time)||0)-(tOf(a.head_time)||0); });
    return {work:work, done:R.filter(function(r){ return r.ahead===0; }), other:R.filter(function(r){ return r.ahead==null; })};
  }
  function branchesHtml(){
    var h='<section class="wf-card" id="jbranches" data-pg="branches"><h3>Work not in main';
    if(!live) return h+'</h3><div class="jblocked"><b>Live only</b> needs the dashboard server: python -m server in KindlingDashboard.</div></section>';
    if(!BR) return h+'</h3><p class="small">Reading git and the Builds folders…</p></section>';
    if(BR.error) return h+'</h3><div class="jblocked"><b>Blocked:</b> branches unreadable: '+esc(BR.error)+'</div></section>';
    var S=brSplit();
    h+=' <span class="cnt">'+S.work.length+' with work</span></h3><p class="small">Every game checkout on this PC: the game itself and each Kindling copy, latest commit first. Commits are counted against game main '+esc(BR.game_main)+': the branch\'s commits not in game main yet, and game main\'s newer commits the branch lacks (amber from 20, red from 100). A build is the newest player in the checkout\'s Builds folder. Latest playtest: the newest Play of a build in that checkout, with its Fun and Look if scored afterwards, from logs/events.jsonl. <b>Ask</b> marks a build a task asks you to play now; Play is only on its ask card on Playtests.</p>';
    var head='<div class="wf-qt-wrap"><table class="wf-qt wf-br"><thead><tr><th>Branch</th><th>Against main</th><th>Head</th><th>Newest build</th><th>Latest playtest</th></tr></thead><tbody>';
    h+=head+(BR.main?brRow(BR.main):'')+S.work.map(brRow).join('')+'</tbody></table></div>';
    if(S.done.length) h+='<details class="wf-bm"><summary class="small">'+S.done.length+' merged into game main, no commits of their own left</summary>'+head+S.done.map(brRow).join('')+'</tbody></table></div></details>';
    if(S.other.length) h+='<details class="wf-bm"><summary class="small">'+S.other.length+' not from game main\'s history ('+esc(S.other.map(function(r){ return r.repo; }).join(', '))+')</summary>'+head+S.other.map(brRow).join('')+'</tbody></table></div></details>';
    if(BR.not_git&&BR.not_git.length) h+='<p class="small jsrc">Not git checkouts, so not listed: '+esc(BR.not_git.join(', '))+'.</p>';
    return h+'<p class="small jsrc">From git and the Builds folders, read '+esc(hm(BR.at))+' (refreshed every 2 min while this page or Playtests is open). Builds carry no commit stamp: a folder named for a commit (main-d5b4fc1) counts as one; otherwise a build is stale when the branch head was committed after it was built.</p></section>';
  }
  // Playtests: a short version, the branches a playtest asks for, and a link to the Branches page.
  function brAll(){ return (BR&&BR.main?[BR.main]:[]).concat((BR&&BR.rows)||[]); }
  function brShortHtml(){
    var h='<section class="wf-card" id="jbrshort" data-pg="playtests"><h3>Branches and builds</h3>';
    if(!live) return h+'<div class="jblocked"><b>Live only</b> needs the dashboard server.</div></section>';
    if(!BR||BR.error) return h+'<p class="small">'+(BR?'Blocked: '+esc(BR.error):'Reading git…')+' <a href="#/branches">Branches</a></p></section>';
    var S=brSplit(), asked=brAll().filter(function(r){ return r.ask_task; }), stale=S.work.filter(function(r){ return r.build&&r.build.stale; }).length;
    var played=brAll().filter(function(r){ return r.playtest; }).sort(function(a,b){ return (tOf(b.playtest.played)||0)-(tOf(a.playtest.played)||0); });
    h+='<p class="small"><span class="chip">'+S.work.length+' branches not in main</span> <span class="chip'+(stale?' wt':'')+'">'+stale+' stale builds</span> <span class="chip">'+played.length+' of '+brAll().length+' playtested</span> <a href="#/branches"><b>All branches and their builds</b></a></p>';
    if(played.length) h+='<p class="small">Latest playtests:</p><ul class="wf-bl">'+played.slice(0,3).map(function(r){ var t=r.playtest;
      return '<li><a href="#/branches" data-j="tobr" data-repo="'+esc(r.repo)+'"><span class="bn mono">'+esc(brName(r))+'</span>'+(r.ask_task?'<span class="wf-ask">Ask</span>':'<span></span>')+'<span class="small">'+esc(r.repo)+' · '+esc(hm(t.played))+(t.task?' · task '+esc(t.task):'')+' · '+(t.score?'Fun '+esc(t.score.fun)+', Look '+esc(t.score.look):'not scored')+'</span></a></li>'; }).join('')+'</ul>';
    if(asked.length) h+='<p class="small">Asked now:</p><ul class="wf-bl">'+asked.map(function(r){ return '<li><a href="#/branches" data-j="tobr" data-repo="'+esc(r.repo)+'"><span class="bn mono">'+esc(brName(r))+'</span><span class="wf-ask">Ask · task '+esc(r.ask_task)+'</span><span class="small">'+esc(r.repo)+(r.build?' · build '+(r.build.stale?'stale':'current'):' · no build')+' · '+(r.playtest?'last played '+esc(hm(r.playtest.played)):'never playtested')+'</span></a></li>'; }).join('')+'</ul>';
    else h+='<p class="small">No playtest ask points at a branch build right now.</p>';
    return h+'</section>';
  }
  // Completed jobs on Queued and running, under the timeline (Steven 2026-12-12): newest first, with the outcome and
  // the next step a record gives (server: jobs.completed). Lock runs are not logged yet (task 116), and the card says so.
  function dur(s){ if(s==null) return 'duration not recorded'; return s<90?s+' s':s<5400?Math.round(s/60)+' min':(s/3600).toFixed(1)+' h'; }
  function completedHtml(C){
    var h='<section class="wf-card" id="jdone" data-pg="queue"><h3>Recent activity <span class="cnt">'+C.items.length+'</span></h3>';
    h+='<p class="small">Completed lock runs, session jobs (tools/job.py) and runner jobs, newest first, with their outcome and next step. '+esc(C.lock_note)+(C.history&&C.history.since?' It began '+esc(hm(C.history.since))+'.':'')+'</p>';
    if(!C.items.length) return h+'<p class="small">No job has finished yet.</p></section>';
    var last=tOf(C.items[0].ended); if(last && Date.now()-last>7*864e5) h+='<p class="small"><b>The newest finished job is from '+esc(hm(C.items[0].ended))+'</b>: the job runner has not run anything since.</p>';
    h+='<ul class="wf-done">'+C.items.map(function(x){
      var st=x.status==='ok'?'<span class="wf-pill fr">ok</span>':'<span class="wf-pill '+(x.status==='cancelled'||x.status==='released'?'':'bad')+'">'+esc(x.status)+'</span>';
      var nx=x.next.link?'<a class="nx t-'+esc(x.next.tag)+'" href="'+esc(x.next.link)+'">'+esc(x.next.text)+'</a>':'<span class="nx t-'+esc(x.next.tag)+'">'+esc(x.next.text)+'</span>';
      return '<li><div class="w"><b>'+esc(x.what)+'</b> <span class="small mono">'+esc(x.job)+'</span></div>'+
        '<div class="small">'+esc(x.lane||x.by)+(x.task&&!x.lane?' · task '+esc(x.task):'')+' · '+esc(x.resource)+' · ended '+esc(hm(x.ended))+' · '+(x.kind==='lock'?'held ':'took ')+esc(dur(x.took_s))+(x.kind==='lock'&&x.waited_s!=null?' after waiting '+esc(dur(x.waited_s)):'')+(x.reason?' · '+esc(x.reason):'')+'</div>'+
        '<div>'+st+' <span class="small">Next:</span> '+nx+'</div></li>'; }).join('')+'</ul>';
    return h+'<p class="small jsrc">From logs/events.jsonl: lock.released, lock.reaped and lock.release_failed (task 116), and job.finished and job.cancelled with job.started for the duration. Next steps: for a lock run naming a task, that task\'s queue record (awaiting acceptance, Steven\'s decision, sent back, done); for jobs, re-queues (retry_of), watcher to-dos and the job\'s status; exit 0 with no task reads done. Where none of those says, it reads "next step not recorded".</p></section>';
  }
  // Lock wait and hold history (task 116): per lock, the last 7 days of lock history events.
  function histHtml(H){
    var h='<section class="wf-card" id="jhist" data-pg="queue"><h3>Lock wait and hold history <span class="cnt">last '+H.days+' days</span></h3>';
    if(!H.since) return h+'<p class="small">No lock history yet: lock history logging (task 116) is on branch coord/116-lock-log and logs nothing until it is merged. Each take, wait, give-up, release and reap will show here.</p></section>';
    h+='<p class="small">From lock history events since '+esc(hm(H.since))+'. Medians and longest; waits are how long a run queued before it got the lock (or gave up).</p>';
    if(!H.rows.length) return h+'<p class="small">No lock was taken in the last '+H.days+' days.</p></section>';
    function d(v){ return v==null?'<span class="jna">none</span>':esc(dur(v)); }
    h+='<div class="wf-qt-wrap"><table class="wf-qt wf-hist"><thead><tr><th>Lock</th><th>Runs</th><th>Hold, median</th><th>Hold, longest</th><th>Held in all</th><th>Wait, median</th><th>Wait, longest</th><th>Gave up</th><th>Reaped</th><th>Release failed</th></tr></thead><tbody>';
    h+=H.rows.map(function(r){ return '<tr><td><b>'+esc(r.lock)+'</b></td><td>'+r.runs+'</td><td>'+d(r.held_med_s)+'</td><td>'+d(r.held_max_s)+'</td><td>'+d(r.held_total_s)+'</td><td>'+d(r.wait_med_s)+'</td><td>'+d(r.wait_max_s)+'</td><td>'+r.gave_up+'</td><td>'+r.reaped+'</td><td>'+(r.release_failed?'<span class="wf-flag stop">'+r.release_failed+'</span>':'0')+'</td></tr>'; }).join('');
    return h+'</tbody></table></div><p class="small jsrc">From logs/events.jsonl: lock.taken, lock.waiting, lock.gave_up, lock.released, lock.reaped, lock.release_failed.</p></section>';
  }
  function liveOnly(t, id){ return '<section class="jpart wf-card"'+(id?' id="'+id+'"':'')+(id==='jplay'?' data-pg="dashboard playtests"':'')+'><h3>'+t+'</h3><div class="jblocked"><b>Live only</b> needs the dashboard server: python -m server in KindlingDashboard.</div></section>'; }

  function render(){
    var d=data, n=d.needs;
    window.kmTitleOwner = true;
    var NC=nowCount(d); document.title = (NC ? '\u{1F7E0}'+NC+' ' : '') + title0;
    var ct=(snap&&snap.counts)||(d.counts)||null;
    var st=document.getElementById('wfstatus'); if(st) st.innerHTML=statusHtml(d);
    var wt=document.getElementById('wftop'); if(wt) wt.innerHTML=healthHtml(d);
    var M=live&&d.metrics;
    var F=live&&d.forecast; fcData=F;
    var centre = nowHtml(d) + statsHtml(n, ct, nowCount(d)) + nowFoot(d) + ubHtml(d) + (live ? waitHtml(n.waiting,'decisions') : '') + historyHtml(d) + '<section class="wf-card" id="jnodec" data-pg="decisions"><p class="ok">No decisions wait on you. Reviews and playtests are on <a href="#/judge">To judge</a>.</p></section>' + (live&&n.idle_sessions&&n.idle_sessions.length?'<section class="wf-card" data-pg="decisions">'+idleHtml(n.idle_sessions)+'</section>':'') + (F ? pendingHtml(d.pending, d.completed) + qTableHtml(F, d) + timelineHtml(F, d.pending) : '') + (live && d.completed ? completedHtml(d.completed) + histHtml(d.completed.history) : '') + (live ? foldedHtml(d) + mainPlayHtml(d) : '') + brShortHtml() + branchesHtml() + (M ? runsHtml(M) : '');
    var top = live ? queuedCard(d) + benchCard(d, M) + (M ? tilesHtml(M, nowCount(d)) : '') : liveOnly('Queued runs','jqueued') + liveOnly('Bench','jbench');
    var side = live ? lanesCard(d) + (M ? timesHtml(M) : '') + costHtml(d) : liveOnly('Job runner','jlanes') + liveOnly('Spend','jcost');
    var fd=document.getElementById('kmfeed'), at=document.getElementById('alltasks');   // Steven 2026-12-12: the activity feed sits under the Open tasks list
    if(!fd && at){ fd=document.createElement('div'); fd.id='kmfeed'; fd.setAttribute('data-pg','tasks'); at.after(fd); }
    if(fd) fd.innerHTML = live ? feedCard(d) : liveOnly('Recent activity','jfeed');
    if(elT) elT.innerHTML = top; else side = top + side;
    var osc=document.querySelector('#jtl .wf-tl-scroll'), oscL=osc&&osc.__user?osc.scrollLeft:null, kbo=document.querySelector('#jpending .wf-kb-wrap'), kbL=kbo?kbo.scrollLeft:0;
    var vids=oldVids();   // Steven 2026-12-18: "the videos panel on the dashboard keep loosing focus, every 10seconds or so"
    if(elR){ el.innerHTML = centre; elR.innerHTML = side; }
    else el.innerHTML = '<div class="wf-status">'+statusHtml(d)+'</div>' + centre + side;
    putVids(vids);
    var nsc=document.querySelector('#jtl .wf-tl-scroll'); if(nsc){ if(oscL!=null){ nsc.scrollLeft=oscL; nsc.__user=true; } else tlScroll();
      nsc.addEventListener('pointerdown', function(){ nsc.__user=true; }); nsc.addEventListener('wheel', function(){ nsc.__user=true; }, {passive:true}); }
    var kbn=document.querySelector('#jpending .wf-kb-wrap'); if(kbn) kbn.scrollLeft=kbL;
    var sl=el.querySelector('.jslim'); if(live&&d.replies_note&&sl) sl.insertAdjacentHTML('beforeend','<p class="small">'+esc(d.replies_note)+'</p>');
    el.querySelectorAll('form.jscore').forEach(function(f){ var d=drafts[f.getAttribute('data-task')]; if(!d) return;
      f.fun.value=d.fun; f.look.value=d.look; f.note.value=d.note; f.elsewhere.checked=d.elsewhere;
      f.querySelectorAll('input[name=lf]').forEach(function(x,i){ x.value=(d.lf||[])[i]||''; }); });
    markBoard(n);
    howtoLive();
    if(live){ var asked={}; d.playtests.forEach(function(p){ asked[String(p.task)]=1; });   // a board Playtest only where a task asks
      ((d.to_judge||{}).items||[]).forEach(function(x){ if(x.play_build&&x.task) asked[String(x.task)]=1; });   // or a To judge card names a build
      document.querySelectorAll('#tasks button[data-act="playtest"]').forEach(function(x){ x.hidden=!asked[x.getAttribute('data-task')]; }); }
    var nj=document.querySelector('.wf-side [data-n="judge"]'); if(nj) nj.textContent=live&&NC?NC:'';
    var nn=document.querySelector('.wf-side [data-n="dashboard"]'); if(nn) nn.textContent=live&&NC?NC:'';
    var nd=document.querySelector('.wf-side [data-n="decisions"]'); if(nd){ var c=document.querySelectorAll('#tasks tr.nrow').length; nd.textContent=c||''; }
    var ndec=document.querySelectorAll('#tasks tr.nrow').length; document.body.classList.toggle('nodec', !ndec);
  }
  function keepHist(ev){ if(ev.target&&ev.target.id==='jhtask'){ histTask=ev.target.value.trim().replace(/^T/i,''); var s=document.getElementById('jhistory'); if(s){ s.outerHTML=historyHtml(data); var i=document.getElementById('jhtask'); if(i){ i.focus(); i.setSelectionRange(i.value.length,i.value.length); } } return true; } }
  function keep(ev){ if(keepHist(ev)) return;
    var sc=ev.target.closest && ev.target.closest('.jc-acts[data-sc]'); if(sc && ev.target.name){ drafts['s:'+sc.getAttribute('data-sc')]={fun:sc.querySelector('[name=fun]').value, look:sc.querySelector('[name=look]').value, elsewhere:sc.querySelector('[name=elsewhere]').checked}; return; }
    var jn=ev.target.closest && ev.target.closest('textarea.jnote'); if(jn){ drafts['j:'+jn.getAttribute('data-id')]=jn.value; return; }
    var f=ev.target.closest && ev.target.closest('form.jscore'); if(!f) return;
    drafts[f.getAttribute('data-task')]={fun:f.fun.value, look:f.look.value, note:f.note.value, elsewhere:f.elsewhere.checked,
      lf:[].map.call(f.querySelectorAll('input[name=lf]'),function(x){ return x.value; })}; }
  function busy(){ var a=document.activeElement;
    var fs=document.fullscreenElement||document.webkitFullscreenElement;   // never redraw under a video he is watching full screen
    if(fs && (el.contains(fs) || (elR && elR.contains(fs)))) return true;
    return a && el.contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName); }
  // The 15 s redraw rebuilt every <video>, so a playing judge video stopped, lost its place and its focus. Keep each
  // player element (same src) across the redraw: moved back in the same task it keeps playing, its time and its focus.
  // The same video can sit in two sections (Now's To judge summary and the To judge page), so key it by section and src.
  function vidKey(v){ var s=v.closest('[id]'); while(s && !/^(jjudge|jjudgetop)$/.test(s.id) && s.parentElement) s=s.parentElement.closest('[id]');
    return (s?s.id:'')+'|'+v.getAttribute('src'); }
  function oldVids(){ var m={}, a=document.activeElement;
    [el, elR].forEach(function(c){ if(c) c.querySelectorAll('video[src]').forEach(function(v){ m[vidKey(v)]={v:v, f:v===a}; }); });
    return m; }
  function putVids(m){
    [el, elR].forEach(function(c){ if(c) c.querySelectorAll('video[src]').forEach(function(v){ var k=vidKey(v), o=m[k]; if(!o) return;
      delete m[k]; v.replaceWith(o.v); if(o.f) o.v.focus({preventScroll:true}); }); }); }

  function refresh(){
    return fetch(base+'/api/jobs', {cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(function(j){ live=true; data=j; if(!busy()) render(); brWatch(); })
      .catch(function(){ live=false; if(snap){ data=snap; render(); } else el.innerHTML='<p class="jsnap">Not live, and this page has no snapshot.</p>'; });
  }

  function onClick(ev){
    var b=ev.target.closest('[data-j]'), tb=document.getElementById('tasks');
    var st=document.getElementById('wfstatus');
    if(!b || !(el.contains(b) || (tb && tb.contains(b)) || (elR && elR.contains(b)) || (elT && elT.contains(b)) || (st && st.contains(b)))) return; ev.preventDefault(); ev.stopPropagation();
    var j=b.getAttribute('data-j'), K=window.kmAct;
    if(j==='tlr'){ tlRange=b.getAttribute('data-r'); var tc=document.getElementById('jtl'); if(tc){ tc.outerHTML=timelineHtml(fcData, data.pending); tlScroll(); } return; }
    if(j==='tojudge'){ var jid=b.getAttribute('data-id'); if(window.kmGo) window.kmGo('judge'); else location.hash='#/judge';
      setTimeout(function(){ var a=document.getElementById('uqg-'+jid)||document.getElementById('jj-'+jid); if(a) a.scrollIntoView({block:'start', behavior:'instant'}); }, 350); return; }
    if(j==='todec'){ if(window.kmGo) window.kmGo('decisions'); else location.hash='#/decisions'; return; }
    if(j==='tobr'){ var rp=b.getAttribute('data-repo'); if(window.kmGo) window.kmGo('branches'); else location.hash='#/branches';
      [350, 800].forEach(function(ms){ setTimeout(function(){ var tr=document.querySelector('#jbranches tr[data-repo="'+rp.replace(/"/g,'')+'"]'); if(!tr) return;   // after the page switch has scrolled
        tr.scrollIntoView({block:'center', behavior:'instant'}); tr.classList.add('flash'); clearTimeout(tr.__fl); tr.__fl=setTimeout(function(){ tr.classList.remove('flash'); },1800); }, ms); }); return; }
    if(j==='range'){ range=b.getAttribute('data-r'); render(); return; }
    if((j==='needs' || j.slice(0,2)==='f-') && window.kmGo){ window.kmGo('tasks', j==='needs'?'needyou':j.slice(2)); return; }
    if(j==='needs' || j.slice(0,2)==='f-'){ if(window.kmBoard) window.kmBoard.filter(j==='needs'?'needyou':j.slice(2)); var at=document.querySelector('#alltasks .filters')||document.getElementById('alltasks');   // past the epic list on phones
      if(at) window.scrollTo({top:at.getBoundingClientRect().top+window.scrollY-64, behavior:'instant'}); return; }
    if(!K){ return; }
    if(j==='token') return K.askToken(refresh);
    if(j!=='reply' && !K.hasToken()) return K.askToken();
    var task=b.getAttribute('data-task');
    if(j==='reply') return K.replyTo(b.getAttribute('data-target'), b.getAttribute('data-label'), b.getAttribute('data-ask'));
    if(j==='dec' || j==='dec-other'){
      var key=b.getAttribute('data-key'), ask=b.getAttribute('data-ask')||'', ch=j==='dec'?b.getAttribute('data-choice'):'Other', mech=b.getAttribute('data-mech'), note='';
      var uta=b.closest('.uq-item'); uta=uta&&uta.querySelector('textarea.uq-note');
      if(uta){ note=uta.value.trim(); if((j==='dec-other'||b.getAttribute('data-note'))&&!note){ uta.focus(); window.alert('Write it in the notes box first.'); return; } }
      else if(j==='dec-other'){ note=window.prompt('Your decision on:\n'+ask+'\n\nIt goes to the owner verbatim.'); if(!note||!note.trim()) return; }
      else if(!uta&&ch==='Question'){ note=window.prompt('Your question on:\n'+ask+'\n\nIt goes to the coordinator; the card waits under "Waiting on coordinator" until they answer.'); if(!note||!note.trim()) return; }
      else if(!uta&&b.getAttribute('data-note')){ note=window.prompt(ch+': what should change? (goes to the session)\n'+ask); if(!note||!note.trim()) return; }
      var go=function(){ return K.post('/api/action/decide',{key:key, choice:ch, note:note}); };
      if(mech==='accept') return confirmAct('Accept', esc(ask)+'<br>Writes <code>Accepted: Steven</code> to the task file and logs it, then records your decision. The page cannot undo this.', go);
      if(mech==='approve') return confirmAct('Approve spend', esc(ask)+'<br>Writes the one-time approval file, then records your decision. The page cannot undo this.', go);
      if(mech==='sendback') return confirmAct('Send back', esc(ask)+'<br><i>'+esc(note)+'</i><br>Adds a signed line to the task\'s notes and a reply for its session.', go);
      b.disabled=true; var row=b.closest('tr'); if(row) row.classList.add('deciding');   // one click: Undo covers a mis-click
      return go().then(function(){ refresh(); }).catch(function(e){ b.disabled=false; if(row) row.classList.remove('deciding'); window.alert('Not recorded: '+e.message); });
    }
    if(j==='uask' || j==='ujudge'){
      var qid=b.getAttribute('data-id'), ch2=b.getAttribute('data-choice'), it2=b.closest('.uq-item'), ta2=it2&&it2.querySelector('textarea.uq-note'), nt2=ta2?ta2.value.trim():'';
      if((ch2==='Other'||ch2==='Question'||b.getAttribute('data-note'))&&!nt2){ if(ta2) ta2.focus(); window.alert('Write it in the notes box first.'); return; }
      var sf=it2&&it2.querySelector('select[name=fun]'), sl=it2&&it2.querySelector('select[name=look]'), se=it2&&it2.querySelector('input[name=elsewhere]');
      var body={id:qid, choice:ch2, note:nt2};
      if(j==='ujudge'&&ch2!=='Question'&&sf&&(sf.value||sl.value)){   // one action: the server checks the score, saves the verdict, then the score
        if(!(sf.value&&sl.value)){ window.alert('Choose both Fun and Look, or neither.'); return; }
        body.fun=+sf.value; body.look=+sl.value; body.played_elsewhere=!!(se&&se.checked);
      }
      b.disabled=true; if(it2) it2.classList.add('deciding');
      return K.post(j==='uask'?'/api/action/ask':'/api/action/judge', body).then(function(){ if(ta2) delete drafts['j:'+ta2.getAttribute('data-id')]; delete drafts['s:'+qid]; refresh(); })
        .catch(function(e){ b.disabled=false; if(it2) it2.classList.remove('deciding'); window.alert('Not recorded: '+e.message); });
    }
    if(j==='jpass' || j==='jneedch'){
      var iid=b.getAttribute('data-id'), ta=j==='jneedch'?b.closest('.jj-nc').querySelector('textarea'):null, nt=ta?ta.value.trim():'';
      if(j==='jneedch' && !nt){ ta.focus(); window.alert('Write what needs to change first.'); return; }
      b.disabled=true; var art=b.closest('.jj-item'); if(art) art.classList.add('deciding');   // one click: Undo covers a mis-click
      return K.post('/api/action/judge',{id:iid, choice:j==='jpass'?'Pass':'Needs changes', note:nt}).then(function(){ delete drafts['j:'+iid]; refresh(); })
        .catch(function(e){ b.disabled=false; if(art) art.classList.remove('deciding'); window.alert('Not recorded: '+e.message); });
    }
    if(j==='undo'){ b.disabled=true; return K.post('/api/action/undo',{reply_id:b.getAttribute('data-id')}).then(function(){ refresh(); }).catch(function(e){ b.disabled=false; window.alert('Not undone: '+e.message); }); }
    if(j==='play') return K.playtest(task, b.getAttribute('data-title'), b.getAttribute('data-exe'), (b.getAttribute('data-args')||'').split(' ').filter(Boolean));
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

  function init(target, b, snapshot, right, rightTop){
    el=target; elR=right||null; elT=rightTop||null; base=b||''; snap=snapshot; if(snap) snap.live=false;
    el.addEventListener('click', onClick); el.addEventListener('input', keep);
    if(elR) elR.addEventListener('click', onClick);
    if(elT) elT.addEventListener('click', onClick);
    var tlt=document.createElement('div'); tlt.className='wf-tltip'; tlt.hidden=true; document.body.appendChild(tlt);
    el.addEventListener('mousemove', function(ev){ var b=ev.target.closest&&ev.target.closest('.wf-tl .bar'); if(!b){ tlt.hidden=true; return; }
      tlt.textContent=b.getAttribute('data-tip'); tlt.hidden=false; var w=tlt.offsetWidth;
      tlt.style.left=Math.min(innerWidth-w-8, ev.clientX+14)+'px'; tlt.style.top=(ev.clientY+16)+'px'; });
    el.addEventListener('mouseleave', function(){ tlt.hidden=true; });
    el.addEventListener('mousemove', function(ev){ var g=ev.target.closest&&ev.target.closest('.wf-tp .col'), tip=el.querySelector('.wf-tip'); if(!tip) return;
      if(!g){ tip.hidden=true; return; } var box=tip.parentNode.getBoundingClientRect(); tip.textContent=g.getAttribute('data-tip'); tip.hidden=false;
      tip.style.left=Math.min(box.width-tip.offsetWidth, Math.max(0, ev.clientX-box.left+10))+'px'; tip.style.top=(ev.clientY-box.top-34)+'px'; });
    el.addEventListener('mouseleave', function(){ var tip=el.querySelector('.wf-tip'); if(tip) tip.hidden=true; });
    var st=document.getElementById('wfstatus'); if(st) st.addEventListener('click', onClick);
    var tb=document.getElementById('tasks'); if(tb) tb.addEventListener('click', onClick, true); el.addEventListener('change', keep);
    refresh(); timer=setInterval(refresh, 15000);
    addEventListener('hashchange', function(){ setTimeout(brWatch, 0); }); setInterval(brWatch, 15000); setTimeout(brWatch, 1500);
    el.addEventListener('click', function(ev){ var a=ev.target.closest&&ev.target.closest('[data-j=toask]'); if(!a) return; ev.preventDefault(); if(document.body.dataset.page!=='judge'){ if(window.kmGo) window.kmGo('judge'); else location.hash='#/judge'; } setTimeout(function(){ var c=document.querySelector('.jpcard'); if(c) c.scrollIntoView({block:'start', behavior:'instant'}); }, 350); });
  }
  return {init:init, refresh:refresh};
})();
