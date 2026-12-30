/* The Asset generation page of dev-dashboard.html (Steven 2026-12-30: "we should make a node-graph for asset
   generation", "on the development dashboard", "create a section"). Read-only, from GET /api/assetgraph
   (server/assetgraph.py): one node graph per family, left to right, from the style pictures and prompt to the object
   placed in the world. Each box shows its step, state, a thumbnail and who has it; a click opens the side panel with
   the full pictures, every take, the exact prompt (with a copy button), the pictures to attach, the size and the
   verdict. Drag to pan, wheel or the buttons to zoom. No run buttons, no outside calls: nothing here makes anything.
   States come from files (a picture is "made", a pass needs a recorded verdict); refreshes every 60 s. */
window.kmAssets = (function(){
  var el=null, base='', D=null, fam=null, sel=null, view=null, busy=false, at=0;
  var NW=176, NH=78, CW=212, RH=96, PAD=24;
  var COL={style:0, lineup:1, pick:2, sheet:3, size:4, look:5, model:6, clean:7, placed:8};
  var INK={'not-started':['ink-slate',''], ready:['ink-steel','sh-ring'], making:['ink-amber','sh-dashed'], made:['ink-steel','sh-half'],
           waiting:['ink-ember','sh-half'], checking:['ink-amber','sh-ring'], passed:['ink-moss','sh-solid'], failed:['ink-rust','sh-cross'],
           unknown:['ink-slate','sh-dashed']};
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]}); }
  function when(iso){ if(!iso) return ''; var d=new Date(iso); return isNaN(d)?esc(iso):esc(d.toLocaleString([], {weekday:'short', month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'})); }
  function pic(p){ return base+'/api/assetpic?p='+encodeURIComponent(p); }
  function chip(n){ var k=INK[n.state]||INK.unknown; return '<span class="st '+k[0]+' '+k[1]+'">'+esc(n.state_label||n.state)+'</span>'; }
  function thumbOf(n){ var t=(n.takes||[]).filter(function(x){return x.exists&&x.image;}); if(n.kind==='style') t=(n.attach||[]).filter(function(x){return x.exists&&x.image;}); return t[t.length-1]; }
  function title(n){ return n.kind==='sheet'?n.label.replace(/^the /,''):n.step; }
  function layout(f){
    var rows=Math.max(1,f.objects), pos={}, mid=(rows-1)/2;
    f.nodes.forEach(function(n){
      var c=COL[n.kind]||0, r=n.object==null?mid:0;
      if(n.object!=null){ var objs=[]; f.nodes.forEach(function(m){ if(m.kind==='sheet') objs.push(m.object); }); r=objs.indexOf(n.object); }
      pos[n.id]={x:PAD+c*CW, y:PAD+r*RH};
    });
    return {pos:pos, w:PAD*2+8*CW+NW, h:PAD*2+(rows-1)*RH+NH};
  }
  function graphHtml(f){
    var L=layout(f), byId={};
    f.nodes.forEach(function(n){ byId[n.id]=n; });
    var lines=f.edges.map(function(e){
      var a=L.pos[e.from], b=L.pos[e.to]; if(!a||!b) return '';
      var x1=a.x+NW, y1=a.y+NH/2, x2=b.x, y2=b.y+NH/2, dx=Math.max(40,(x2-x1)/2), side=byId[e.from].kind==='style'&&byId[e.to].kind==='sheet';
      return '<path class="ag-e'+(side?' ag-side':'')+'" d="M'+x1+' '+y1+' C'+(x1+dx)+' '+y1+' '+(x2-dx)+' '+y2+' '+x2+' '+y2+'"/>';
    }).join('');
    var boxes=f.nodes.map(function(n){
      var p=L.pos[n.id], t=thumbOf(n), k=INK[n.state]||INK.unknown;
      return '<button type="button" class="ag-n ag-'+esc(n.state)+(sel===n.id?' ag-sel':'')+'" data-id="'+esc(n.id)+'" style="left:'+p.x+'px;top:'+p.y+'px" aria-label="'+esc(title(n)+(n.object_name&&n.kind!=='sheet'?', '+n.object_name:'')+': '+n.state_label)+'">'+
        (t?'<img class="ag-th" loading="lazy" alt="" src="'+pic(t.picture)+'">':'<span class="ag-th ag-none" aria-hidden="true"></span>')+
        '<span class="ag-tx"><b>'+esc(title(n))+'</b>'+(n.object_name&&n.kind!=='sheet'?'<span class="ag-ob">'+esc(n.object_name)+'</span>':'')+
        '<span class="st '+k[0]+' '+k[1]+'">'+esc(n.state_label)+'</span>'+(n.who?'<span class="ag-who">'+esc(n.who)+'</span>':'')+'</span></button>';
    }).join('');
    return {html:'<div class="ag-plane" style="width:'+L.w+'px;height:'+L.h+'px"><svg class="ag-lines" width="'+L.w+'" height="'+L.h+'" aria-hidden="true">'+lines+'</svg>'+boxes+'</div>', w:L.w, h:L.h};
  }
  function takeHtml(t, n){
    var pk=n.kind==='pick'?n.pick:null, cap='Take '+esc(t.take)+(t.by?' · '+esc(t.by):'')+(t.date?' · '+esc(t.date):'');
    if(!t.exists) return '<li class="ag-take ag-miss"><span class="ag-missbox">file missing</span><span class="small">'+cap+'<br><code>'+esc(t.picture)+'</code></span></li>';
    return '<li class="ag-take"><a href="'+pic(t.picture)+'" target="_blank" rel="noopener">'+(t.image?'<img loading="lazy" alt="'+esc(t.name)+'" src="'+pic(t.picture)+'">':esc(t.name))+'</a><span class="small">'+cap+'</span>'+
      (pk&&pk.take===t.take?'<span class="ag-pick">'+esc(pk.by.toLowerCase()==='steven'?"Steven's pick":pk.by+"'s pick")+'</span>':'')+'</li>';
  }
  function panelHtml(n){
    if(!n) return '<p class="small ag-hint">Click a box to see its pictures, prompt, size and verdict.</p>';
    var sub=[n.step!==title(n)?n.step:'', n.object_name&&n.kind!=='sheet'?n.object_name:''].filter(Boolean).join(' · ');
    var h='<div class="ag-ph">'+(sub?'<p class="small">'+esc(sub)+'</p>':'')+'<h3>'+esc(title(n))+'</h3>'+chip(n)+(n.who?' <span class="small">'+esc(n.who)+'</span>':'')+
      '<button type="button" class="ag-x" aria-label="Close">&times;</button></div>';
    if(n.notes&&n.notes.length) h+='<ul class="ag-notes">'+n.notes.map(function(x){return '<li>'+esc(x)+'</li>';}).join('')+'</ul>';
    if(n.kind==='pick'&&n.pick) h+='<p class="small">Take '+esc(n.pick.take)+' of the line-up, picked by '+esc(n.pick.by)+(n.pick.date?' on '+esc(n.pick.date):'')+'.</p>';
    var takes=n.kind==='style'?[]:(n.takes||[]);
    if(n.kind!=='style'&&n.kind!=='size'&&n.kind!=='look') h+='<h4>'+(n.kind==='pick'?'The picked take':'Takes <span class="cnt">'+takes.length+'</span>')+'</h4>'+(takes.length?'<ul class="ag-takes">'+takes.map(function(t){return takeHtml(t,n);}).join('')+'</ul>':'<p class="small jna">None yet.</p>');
    if(n.verdict) h+='<h4>Verdict</h4><p><b>'+esc(n.verdict.verdict)+'</b>'+(n.verdict.by?' by '+esc(n.verdict.by):'')+(n.verdict.date?', '+esc(n.verdict.date):'')+'</p>'+(n.verdict.note?'<p class="small">'+esc(n.verdict.note)+'</p>':'');
    else if(n.kind==='size'||n.kind==='look') h+='<h4>Verdict</h4><p class="small jna">No verdict recorded.</p>';
    if(n.card){
      var c=n.card;
      h+='<h4>Size</h4>'+(c.error?'<p class="small jna">Unknown: '+esc(c.error)+'</p>':
        '<p>'+(c.size_m?esc(c.size_m.x)+' m wide, '+esc(c.size_m.y)+' m high, '+esc(c.size_m.z)+' m deep':'<span class="jna">no size on the card</span>')+'</p>'+
        '<p class="small">Measured on the sheet: '+(c.measured_size_m?esc(JSON.stringify(c.measured_size_m)):'not yet')+'</p>'+
        (c.measured_from?'<p class="small">Where the size comes from: '+esc(c.measured_from)+'</p>':'')+'<p class="small">Card: <code>'+esc(c.source)+'</code></p>');
    }
    if(n.prompt) h+='<h4>Prompt</h4><div class="ag-prompt"><p>'+esc(n.prompt)+'</p><button type="button" class="kbtn ag-copy">Copy prompt</button><span class="small ag-copied" aria-live="polite"></span></div>';
    if(n.attach&&n.attach.length) h+='<h4>'+(n.kind==='style'?'Style pictures':'Pictures to attach')+' <span class="cnt">'+n.attach.length+'</span></h4><ul class="ag-takes">'+n.attach.map(function(a){
        var nm=a.node?'the picked line-up':(a.name||a.asked);
        if(!a.exists) return '<li class="ag-take ag-miss"><span class="ag-missbox">'+(a.node?'not picked yet':'not found')+'</span><span class="small">'+esc(nm)+(a.asked?'<br><code>'+esc(a.asked)+'</code>':'')+'</span></li>';
        return '<li class="ag-take"><a href="'+pic(a.picture)+'" target="_blank" rel="noopener"><img loading="lazy" alt="'+esc(nm)+'" src="'+pic(a.picture)+'"></a><span class="small">'+esc(nm)+'<br><code>'+esc(a.picture)+'</code></span></li>'; }).join('')+'</ul>';
    return h+'<div class="ag-later" data-later="make-takes"></div>';
  }
  function famBtn(f){
    var c=f.counts||{}, passed=c.passed||0, wait=c.waiting||0;
    return '<button type="button" data-fam="'+esc(f.id)+'" aria-pressed="'+(f.id===fam)+'">'+esc(f.name)+' <span class="cnt">'+f.nodes.length+'</span>'+(wait?' <span class="st ink-ember sh-half">'+wait+' waiting for Steven</span>':'')+'</button>';
  }
  function legend(){ return '<p class="ag-legend small">'+Object.keys(INK).map(function(s){ var k=INK[s]; return '<span class="st '+k[0]+' '+k[1]+'">'+esc((D.states||{})[s]||s)+'</span>'; }).join(' ')+'</p>'; }
  function cur(){ var f=null; (D.families||[]).forEach(function(x){ if(x.id===fam) f=x; }); return f; }
  function node(id){ var f=cur(), n=null; if(f) f.nodes.forEach(function(x){ if(x.id===id) n=x; }); return n; }
  function apply(){ var p=el.querySelector('.ag-plane'); if(p&&view) p.style.transform='translate('+view.x+'px,'+view.y+'px) scale('+view.k+')'; var z=el.querySelector('.ag-zoom'); if(z&&view) z.textContent=Math.round(view.k*100)+'%'; }
  // first view: readable (never below 65%), from the left, the viewport as tall as the graph needs; "Fit": all of it
  function start(){ var vp=el.querySelector('.ag-vp'), p=el.querySelector('.ag-plane'); if(!vp||!p) return; var w=vp.clientWidth, pw=p.offsetWidth, ph=p.offsetHeight;
    var k=Math.max(.65, Math.min(1, w/pw)); vp.style.height=Math.max(260, Math.min(innerHeight*.72, ph*k+56))+'px';
    var h=vp.clientHeight; view={k:k, x:pw*k<w?(w-pw*k)/2:4, y:Math.max(4,(h-ph*k)/2)}; apply(); }
  function fit(){ var vp=el.querySelector('.ag-vp'), p=el.querySelector('.ag-plane'); if(!vp||!p) return; var w=vp.clientWidth, h=vp.clientHeight, pw=p.offsetWidth, ph=p.offsetHeight;
    var k=Math.min(1, w/pw, h/ph); view={k:k, x:Math.max(0,(w-pw*k)/2), y:Math.max(0,(h-ph*k)/2)}; apply(); }
  function zoom(f, cx, cy){ var vp=el.querySelector('.ag-vp'); if(!vp||!view) return; var r=vp.getBoundingClientRect(); cx=cx==null?r.width/2:cx; cy=cy==null?r.height/2:cy;
    var k=Math.min(2, Math.max(.25, view.k*f)); view.x=cx-(cx-view.x)*k/view.k; view.y=cy-(cy-view.y)*k/view.k; view.k=k; apply(); }
  function render(keep){
    if(!el) return;
    if(!D){ el.innerHTML='<p class="small">Loading...</p>'; return; }
    if(D.error){ el.innerHTML='<div class="ms-err"><b>The asset graph cannot be shown.</b> '+esc(D.error)+'</div>'; return; }
    var fs=D.families||[];
    if(!fs.length){ el.innerHTML='<div class="ms-err"><b>No families to show.</b> Neither the prompts report nor the picture links list a line-up.</div>'+problems(); return; }
    if(!cur()) fam=fs[0].id;
    var f=cur(), g=graphHtml(f), s=D.sources||{};
    el.innerHTML='<div class="filters ag-fams" role="group" aria-label="Families">'+fs.map(famBtn).join('')+'</div>'+
      '<p class="small ag-src">From the prompts report (saved '+when(s.prompts&&s.prompts.saved)+') and '+(s.links&&s.links.missing?'<b>no picture links file yet</b>: takes, picks and verdicts are not recorded, so the steps show as not started':'the picture links (saved '+when(s.links&&s.links.saved)+')')+'. A picture is "made"; a pass needs a recorded verdict.</p>'+
      '<p class="small ag-how">Drag to move, Ctrl + wheel to zoom, click a box for its pictures and prompt.</p><div class="ag-wrap"><div class="ag-vp" tabindex="0" aria-label="'+esc(f.name)+' graph: drag or arrow keys to move, Ctrl and the wheel or + and - to zoom">'+g.html+
      '<div class="ag-tools"><button type="button" class="kbtn" data-z="out" aria-label="Zoom out">&minus;</button><span class="ag-zoom small"></span><button type="button" class="kbtn" data-z="in" aria-label="Zoom in">+</button><button type="button" class="kbtn" data-z="fit">Fit</button></div></div>'+
      '<aside class="ag-panel" aria-live="polite">'+panelHtml(sel&&node(sel))+'</aside></div>'+legend()+problems();
    if(keep&&view){ var vp=el.querySelector('.ag-vp'); if(vp&&view.h) vp.style.height=view.h; apply(); } else start();
    var v=el.querySelector('.ag-vp'); if(v&&view) view.h=v.style.height;
  }
  function problems(){ var p=(D&&D.problems)||[]; return p.length?'<div class="ms-prob small"><b>Doesn\'t fit:</b><ul>'+p.map(function(x){return '<li>'+esc(x)+'</li>';}).join('')+'</ul></div>':''; }
  function load(force){
    if(busy) return; if(!force&&Date.now()-at<55000) return; busy=true;
    fetch(base+'/api/assetgraph',{cache:'no-store'}).then(function(r){ return r.ok?r.json():r.text().then(function(t){ return {error:'the dashboard answered '+r.status+': '+t.slice(0,200)}; }); })
      .then(function(d){ var first=!D; D=d; at=Date.now(); busy=false; render(!first); })
      .catch(function(e){ busy=false; at=Date.now(); if(!D){ D={error:'the dashboard did not answer ('+e+')'}; render(); } });
  }
  function init(node_, base_){
    el=node_; base=base_||''; var drag=null;
    el.addEventListener('click', function(e){
      var b=e.target.closest('[data-fam]'); if(b){ fam=b.dataset.fam; sel=null; view=null; render(); return; }
      var z=e.target.closest('[data-z]'); if(z){ if(z.dataset.z==='fit') fit(); else zoom(z.dataset.z==='in'?1.25:0.8); return; }
      if(e.target.closest('.ag-x')){ sel=null; render(true); return; }
      var c=e.target.closest('.ag-copy'); if(c){ var t=c.parentNode.querySelector('p').textContent, m=c.parentNode.querySelector('.ag-copied');
        (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){ m.textContent='Copied.'; }, function(){ var r=document.createRange(); r.selectNodeContents(c.parentNode.querySelector('p')); var s=getSelection(); s.removeAllRanges(); s.addRange(r); m.textContent='Selected: press Ctrl+C.'; }); return; }
      var n=e.target.closest('.ag-n'); if(n&&!(drag&&drag.moved)){ sel=n.dataset.id; render(true); var p=el.querySelector('.ag-panel'); if(p&&p.getBoundingClientRect().top>innerHeight) p.scrollIntoView({block:'start'}); }
    });
    el.addEventListener('pointerdown', function(e){ var vp=e.target.closest('.ag-vp'); if(!vp||e.target.closest('.ag-tools')||e.button!==0) return; drag={x:e.clientX, y:e.clientY, vx:view.x, vy:view.y, moved:false}; });
    window.addEventListener('pointermove', function(e){ if(!drag) return; var dx=e.clientX-drag.x, dy=e.clientY-drag.y; if(Math.abs(dx)+Math.abs(dy)>4) drag.moved=true; if(drag.moved){ view.x=drag.vx+dx; view.y=drag.vy+dy; apply(); } });
    window.addEventListener('pointerup', function(){ if(drag) setTimeout(function(){ drag=null; },0); });
    el.addEventListener('wheel', function(e){ var vp=e.target.closest('.ag-vp'); if(!vp||!(e.ctrlKey||e.metaKey)) return; e.preventDefault(); var r=vp.getBoundingClientRect(); zoom(e.deltaY<0?1.1:0.9, e.clientX-r.left, e.clientY-r.top); }, {passive:false});
    el.addEventListener('keydown', function(e){ if(!e.target.classList.contains('ag-vp')||!view) return; var s=40;
      if(e.key==='ArrowLeft') view.x+=s; else if(e.key==='ArrowRight') view.x-=s; else if(e.key==='ArrowUp') view.y+=s; else if(e.key==='ArrowDown') view.y-=s;
      else if(e.key==='+'||e.key==='=') return zoom(1.25); else if(e.key==='-') return zoom(.8); else return; e.preventDefault(); apply(); });
    var go=function(){ if(document.body.getAttribute('data-page')==='assets'){ var was=!!D; load(!was); if(was&&!view) start(); } };
    window.addEventListener('hashchange', function(){ setTimeout(go, 0); }); go();
    setInterval(go, 60000);
  }
  return {init:init};
})();
