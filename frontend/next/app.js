/* The new design: the landing sheet, the pages, the guide, and the live chat. Plain script, no build step.
   live.js is loaded first and holds every call to the server. */
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)],root=document.documentElement;
const calm=matchMedia('(prefers-reduced-motion: reduce)'),touchy=matchMedia('(hover: none)'),fine=matchMedia('(hover: hover) and (pointer: fine)');
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

/* ---- icons ---- */
const IC={right:'M5 12h14M13 6l6 6-6 6',left:'M19 12H5M11 6l-6 6 6 6',up:'M12 19V5M6 11l6-6 6 6',down:'M12 5v14M6 13l6 6 6-6',x:'M5 5l14 14M19 5L5 19',stop:'M7.5 7.5h9v9h-9z',play:'M8 5l11 7-11 7z',pause:'M9 5v14M15 5v14'};
const icon=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${IC[n]}"/></svg>`;
for(const n of $$('[data-ic]'))n.innerHTML=icon(n.dataset.ic);

/* ---- content: the same facts as the live resume ---- */
const YEARS=[
 {y:'2026',w:'Applied AI strategy',r:'Vice President, Senior Product Manager, Applied AI Strategy',d:'Sep 2026 to present',big:'2 agents',l:'in production: one for benchmark research, one for RFPs.',a:'Owns the Product AI roadmap.'},
 {y:'2025',w:'Senior product manager',r:'Vice President, Senior Product Manager',d:'Jan 2025 to Sep 2026',big:'$2B+',l:'pipeline from one integration. $56M in AUM at launch, $110M now.',a:'Took a new solution from 0 to about $100M AUM in 12 months.'},
 {y:'2023',w:'Product manager',r:'Vice President, Product Manager',d:'Jan 2023 to Jan 2025',big:'2,500+',l:'operational hours saved a year. Won the firm-wide Commitment to Excellence award.',a:'Technical expert on $200M+ in enterprise deals.'},
 {y:'2020',w:'The move into product',r:'Product Management Associate',d:'Dec 2020 to Jan 2023',big:'$100M+',l:'in new AUM, from 18 benchmark strategies launched in 9 months.',a:'The turning point. Built a first product end to end during the MBA.'},
 {y:'2019',w:'Account onboarding manager',r:'Manager, Account Onboarding',d:'Jul 2019 to Dec 2020',big:'$493M',l:'in assets onboarded across 1,200 accounts, leading a team of 11.',a:'Helped design and test two internal workflow tools.'},
 {y:'2018',w:'First role at Parametric',r:'Associate, Oversight Management, then Account Onboarding',d:'Jan 2018 to Jul 2019',big:'',l:'The first role at Parametric: oversight management, then account onboarding.',a:''},
 {y:'2016',w:'Merrill Lynch',r:'Summer intern, then Client Associate',d:'Jun 2016 to Jun 2017',c:'Merrill Lynch',big:'',l:'Client service at Merrill Lynch, while finishing a finance degree at Seattle University.',a:''}];
const PROJ=[
 {n:'OfferBirds',d:'Gives every candidate a hosted AI agent that recruiters, and their own AI tools, can question.',f:[['Status','Live in prelaunch'],['Tests','500+ automated'],['Isolation','Proven by cross-tenant leak tests']],q:'What is OfferBirds?',l:['offerbirds.com','https://offerbirds.com']},
 {n:'This resume',d:'A resume that answers questions, checks a role for fit, and serves the same data to your own agent.',f:[['Models','Claude, routed by Jev'],['Search','Keywords and meaning together'],['For agents','An MCP server with three tools']],q:'How was this site built?',l:['How it works','/how-it-works.html']},
 {n:'Nearby3D',d:'Turns map outlines into small clay-style 3D models that you can spin and download.',f:[['Licence','MIT, open source'],['Runtime dependencies','None'],['Exports','GLB files']],q:'What is Nearby3D?',m:['Make your building','https://dakotaradigan.github.io/Nearby3D/'],l:['GitHub','https://github.com/dakotaradigan/Nearby3D']}];
const LAY=[['Question','A team asks which benchmark fits a client.'],['Plan','The agent plans its own research.'],['Tools','It calls its own tools to do that research.'],['RAG','It retrieves what it needs before it answers.'],['Evals','Evals check the quality of its answers.'],['Answer','An answer in seconds, not hours or days.']];

/* ================= Landing: the poster ================= */
const poster=$('#poster'),words=$('#words'),desk=$('#desk'),probe=$('#probe'),q=$('#q'),hero=$('#hero'),mid=$('#hero .mid'),hdr=$('#top');
/* The headline is one line of the serif. LH is its line height and DROP the gap down to the chat box (a negative drop is a gap); the stylesheet uses the same numbers. */
const W0=62,W1=125,AX=[62,74.6,87.2,99.8,112.4,125],LH=1.2,DROP=-.2,SP=.17;
/* each line becomes a row of letters, one box each */
let li=0;
const LINES=$$('.ln',words).map(el=>{const L=[];let gap=0;
 for(const ch of el.dataset.t){if(ch===' '){const s=document.createElement('i');s.className='sp';el.append(s);gap=SP;continue}
  const b=document.createElement('b');b.textContent=ch;b.style.setProperty('--i',li);el.append(b);L.push({el:b,ch,n:li++,a:[],w:0,cur:0,want:0,gap});gap=0}
 return{el,L,sum:0,total:0}});
const ALL=LINES.flatMap(l=>l.L);
/* how wide a letter is (in em) at a point on the width axis: measured at six points, straight lines between them */
const adv=(L,w)=>{let k=1;while(k<AX.length-1&&w>AX[k])k++;return L.a[k-1]+(L.a[k]-L.a[k-1])*(w-AX[k-1])/(AX[k]-AX[k-1])};
const measure=()=>{AX.forEach((w,k)=>{probe.style.fontVariationSettings=`"wdth" ${w}`;for(const L of ALL){probe.textContent=L.ch;L.a[k]=probe.getBoundingClientRect().width/100}});probe.textContent=''};
const setW=(L,w)=>{L.w=adv(L,w);if(w!==L.cur){L.cur=w;L.el.style.fontVariationSettings=`"wdth" ${w}`}};

/* three ways for the words to move. The switch for them (#wsw) is hidden: it is a design control, not for visitors. */
const REST={depth:62,wave:72,roll:62,still:62};let mode='depth',F=100,scene=null,sceneWait=null;
try{const m=localStorage.getItem('guide-motion');if(REST[m])mode=m}catch{}
if(calm.matches){mode='still';for(const b of $$('#wsw [data-w],#wsw .sep'))b.hidden=true}
/* 3D: the scene is a module of its own, loaded only when it is wanted. If this browser cannot draw it, the page goes back to the flat words. */
const tok=(n,d)=>getComputedStyle(root).getPropertyValue(n).trim()||d;
const wallEl=$('#wall'),want3d=()=>mode==='depth'&&view==='home'&&!calm.matches;
const sizeWall=()=>{wallEl.style.height=hdr.offsetHeight+hero.offsetHeight+'px'};
/* each key you type sends a small ring out from the ask box */
q.addEventListener('input',()=>{if(!scene||!root.hasAttribute('data-3d'))return;const r=wallEl.getBoundingClientRect(),b=desk.getBoundingClientRect(),x=b.left+Math.min(b.width-70,34+q.value.length*9);
 scene.drop(x-r.left-r.width/2,r.height/2-(b.top+b.height/2-r.top),4,22)});
const sync3d=()=>{const on=want3d()&&!!scene;root.toggleAttribute('data-3d',on);if(scene){if(on){sizeWall();scene.layout()}scene.setActive(on)}
 if(want3d()&&!scene&&!sceneWait){if(!canGL())no3d();else sceneWait=Promise.all([lib3d(),import('./scene.js')]).then(([T,m])=>{scene=m.start(T,{canvas:wallEl,letters:ALL.map(L=>L.el),lines:LINES.map(l=>l.el),paper:tok('--paper','#f2f0eb'),ink:tok('--ink','#17233f'),accent:tok('--blue','#0c3a9e')});sync3d();fitPoster();scene.hello()}).catch(no3d)}};
/* the three.js library, version 0.170.0 (MIT licence), from a public CDN. If one address does not answer, the next one is tried. */

const lib3d=()=>import('/vendor/three/three.module.min.js');
/* ask the browser first, so that one without 3D never fetches the big file */
const canGL=()=>{try{const g=document.createElement('canvas').getContext('webgl2');if(!g)return false;const x=g.getExtension('WEBGL_lose_context');if(x)x.loseContext();return true}catch{return false}};
const no3d=e=>{if(e)console.warn('3D is not available here',e);scene=null;sceneWait=Promise.resolve();root.removeAttribute('data-3d');$('#wsw [data-w=depth]').hidden=true;if(mode==='depth'){mode='wave';fitPoster()}};
/* which blue: part of the same hidden design control */
const INK=()=>getComputedStyle(root).getPropertyValue('--blue').trim()||'#0c3a9e';
const setInk=(c,save)=>{root.style.setProperty('--blue',c);if(save)try{localStorage.setItem('guide-ink',c)}catch{}for(const b of $$('#wsw [data-ink]'))b.setAttribute('aria-pressed',b.dataset.ink===c)};
{let c='';try{c=localStorage.getItem('guide-ink')||''}catch{}setInk(/^#[0-9a-f]{6}$/i.test(c)?c:'#0c3a9e',false)}
const fitPoster=()=>{const cw=poster.clientWidth;if(!cw)return;
 root.style.setProperty('--hh',hdr.offsetHeight+'px');measure();
 const rw=REST[mode],phone=cw<600,deskH=phone?52:58;
 for(const ln of LINES){ln.sum=ln.L.reduce((s,L)=>s+adv(L,rw),0);ln.total=ln.sum+ln.L.reduce((s,L)=>s+L.gap,0)}
 const wide=Math.max(...LINES.map(l=>l.total));
 /* the height left for the words: the first screen, less the lines above and below */
 const cs=getComputedStyle(hero),ms=getComputedStyle(mid),rest=[...hero.children].reduce((s,n)=>s+(n===mid?0:n.offsetHeight+parseFloat(getComputedStyle(n).marginTop)),0);
 const free=parseFloat(cs.minHeight)-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom)-rest-parseFloat(ms.paddingTop)-parseFloat(ms.paddingBottom);
 F=clamp(Math.min(cw*(phone?.97:.62)/wide,(free-deskH)/(LINES.length*LH-DROP)),36,150);
 poster.style.setProperty('--f',F.toFixed(2)+'px');desk.style.setProperty('--h',deskH+'px');
 desk.style.width=clamp(wide*F*.72,Math.min(cw,330),Math.min(cw,620)).toFixed(1)+'px';
 for(const L of ALL)setW(L,rw);
 for(const b of $$('#wsw [data-w]'))b.setAttribute('aria-pressed',b.dataset.w===mode);
 if(scene&&root.hasAttribute('data-3d')){sizeWall();scene.layout()}};

/* Wave: a slow wave runs through the letters, and the letters near your pointer or finger get wider.
   One shift for the whole line keeps its length the same, so wide letters take their room from the others. */
let ptx=0,pty=0,sx=0,sy=0,pull=0,pullTo=0,until=Infinity,ph=0,lastT=0;
const stepWords=t=>{const dt=Math.min(.05,(t-lastT)/1000||0);lastT=t;
 if(mode!=='wave'||calm.matches||document.hidden||$('dialog[open]'))return;
 const r=words.getBoundingClientRect();if(r.bottom<0||r.top>innerHeight)return;
 ph+=dt*1.15;if(t>until)pullTo=0;pull+=(pullTo-pull)*Math.min(1,dt*6);sx+=(ptx-sx)*Math.min(1,dt*13);sy+=(pty-sy)*Math.min(1,dt*13);
 LINES.forEach((ln,k)=>{const cy=r.top+(k+.5)*LH*F;let x=r.left+(r.width-ln.total*F)/2;
  for(const L of ln.L){x+=L.gap*F;const cx=x+L.w*F/2,dx=(cx-sx)/(F*.95),dy=(cy-sy)/(F*.9);
   L.want=REST.wave+9*Math.sin(ph-(cx-r.left)/(F*1.5))+54*pull*Math.exp(-dx*dx-dy*dy);x+=L.w*F}
  let lo=-70,hi=70;for(let i=0;i<16;i++){const m=(lo+hi)/2;let s=0;for(const L of ln.L)s+=adv(L,clamp(L.want+m,W0,W1));s<ln.sum?lo=m:hi=m}
  const m=(lo+hi)/2;for(const L of ln.L)setW(L,Math.round(clamp(L.want+m,W0,W1)*4)/4)})};
const feel=(x,y,ms)=>{if(!pull&&!pullTo){sx=x;sy=y}ptx=x;pty=y;pullTo=1;until=ms?performance.now()+ms:Infinity};
addEventListener('pointermove',e=>{if(view!=='home'||mode!=='wave')return;const mouse=e.pointerType==='mouse';if(mouse&&!fine.matches)return;feel(e.clientX,e.clientY,mouse?0:900)},{passive:true});
addEventListener('pointerup',e=>{if(e.pointerType!=='mouse')until=performance.now()+700},{passive:true});
root.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')pullTo=0});

/* Roll: the letters flip over one after the other, like the cards of the Rolodex. It starts at the letter you touch. */
const roll=(from=0)=>{if(calm.matches)return;words.classList.add('done');for(const L of ALL){L.el.classList.remove('flip');L.el.style.animationDelay=Math.abs(L.n-from)*55+'ms'}void words.offsetWidth;for(const L of ALL)L.el.classList.add('flip')};
const calmWords=()=>{for(const L of ALL){L.el.classList.remove('flip');L.el.style.animationDelay=''}};
setTimeout(()=>words.classList.add('done'),1600);
setInterval(()=>{if(mode==='roll'&&view==='home'&&!document.hidden&&!$('dialog[open]')&&!root.hasAttribute('data-past'))roll(0)},5200);
words.addEventListener('pointerover',e=>{const b=e.target.closest('b');if(mode==='roll'&&b&&e.pointerType==='mouse'&&!b.classList.contains('flip'))roll(ALL.find(L=>L.el===b).n)});
addEventListener('pointerdown',e=>{if(view!=='home')return;const b=e.target.closest&&e.target.closest('#words b');
 if(mode==='roll'&&b)roll(ALL.find(L=>L.el===b).n);else if(mode==='wave'&&e.pointerType!=='mouse')feel(e.clientX,e.clientY,900)},{passive:true});
words.addEventListener('animationend',e=>{if(e.animationName==='flip')e.target.classList.remove('flip')});
$('#wsw').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.ink){setInk(b.dataset.ink,true);return}
 mode=b.dataset.w;try{localStorage.setItem('guide-motion',mode)}catch{}
 calmWords();pull=pullTo=0;fitPoster();sync3d();if(mode==='roll')roll(0)});

/* The portrait is a small picture in the corner. It has nine poses in a 3 x 3 sheet (rows: up, level, down. columns: left, centre, right).
   It does not follow the pointer and it never looks down at the chat box. Now and then it looks up or to the side, as a person does when they think. */
const faceEl=$('#av i');let prow=1,pcol=1,glT=0;
const pose=(r,c)=>{if(r===prow&&c===pcol)return;prow=r;pcol=c;faceEl.style.backgroundPosition=`${c*50}% ${r*50}%`};
const glance=(p,ms)=>{pose(p[0],p[1]);clearTimeout(glT);glT=setTimeout(()=>pose(1,1),ms)};
const GL=[[1,2],[0,1],[0,2],[1,0]];let gl=0;
setInterval(()=>{if(view!=='home'||calm.matches||document.hidden||$('dialog[open]')||root.hasAttribute('data-past'))return;glance(GL[gl++%GL.length],1200)},6400);
$('.brand').addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'&&!calm.matches)glance([0,2],900)});
$('.brand').addEventListener('click',()=>{if(view==='home'&&!calm.matches)glance([0,1],800)});

const EX=['Ask my AI anything',"What's Dakota's background?",'How does the agent work?','Is Dakota a fit for my role?'];let ex=0;
setInterval(()=>{if(calm.matches||view!=='home'||document.activeElement===q||q.value||$('dialog[open]'))return;ex=(ex+1)%EX.length;q.placeholder=EX[ex]},3400);

/* the chat box follows you down the landing page once the poster is out of view */
if('IntersectionObserver' in self)new IntersectionObserver(([e])=>root.toggleAttribute('data-past',!e.isIntersecting&&e.boundingClientRect.top<0)).observe(desk);
$('#cue').addEventListener('click',()=>scrollTo({top:$('#explore').getBoundingClientRect().top+scrollY,behavior:calm.matches?'auto':'smooth'}));

/* ================= Career: the Rolodex ================= */
const N=YEARS.length,TH=38,car=$('#s-career'),pin=$('#pin'),drum=$('#drum'),cyl=$('#cyl');
let sel=0,dpos=0,dshown=NaN,pinned=false,stepPx=300,R=200,topH=60,DOCK=86;
$('#yrs').innerHTML=YEARS.map((p,i)=>`<button type="button" data-y="${i}">${p.y}</button>`).join('');
$('#tys').innerHTML=YEARS.map(p=>`<b>${p.y}</b>`).join('');
const two=n=>String(n).padStart(2,'0');
cyl.innerHTML=[-2,-1,...YEARS.keys(),N,N+1].map(k=>{const p=YEARS[k];
 return p?`<div class="face" data-k="${k}" style="--fb:var(${k%2?'--card':'--card2'})"><b>${p.y}</b><span><i>${two(k+1)} / ${two(N)}</i><em>${p.w}</em></span></div>`:`<div class="face blank" data-k="${k}"></div>`}).join('');
const faces=$$('.face',cyl);
let cnt=0,quiet=0;
const count=(n,s)=>{cancelAnimationFrame(cnt);const m=/[\d,]+/.exec(s||'');if(!m||quiet||calm.matches)return;const to=+m[0].replace(/,/g,''),t0=performance.now(),
 step=t=>{const k=Math.min(1,(t-t0)/520),v=Math.round(to*(1-(1-k)**3));n.textContent=s.replace(m[0],m[0].includes(',')?v.toLocaleString('en-US'):v);if(k<1)cnt=requestAnimationFrame(step)};step(t0)};
const fill=i=>{const p=YEARS[i],put=(id,v)=>{const n=$(id);n.textContent=v;n.hidden=!v};
 put('#pk',p.d);put('#pn',p.r);put('#pc',p.c||'Parametric (Morgan Stanley)');put('#pb',p.big);count($('#pb'),p.big);put('#pd',p.l);put('#pa',p.a);
 $$('#yrs button').forEach((b,k)=>b.setAttribute('aria-current',k===i));$('#pup').disabled=i===0;$('#pdn').disabled=i===N-1};
const stacked=matchMedia('(max-width:900px)');
const buildDrum=()=>{topH=$('#top').offsetHeight;car.classList.add('pinned');car.style.height='';drum.style.height='';
 const cd=$('#card');cd.style.minHeight='';let mxh=0;quiet=1;for(let i=0;i<N;i++){fill(i);mxh=Math.max(mxh,cd.offsetHeight)}cd.style.minHeight=mxh+'px';fill(sel);quiet=0;
 /* hold the section still only when all of it fits on the screen and motion is welcome */
 const pinH=pin.offsetHeight,room=pin.getBoundingClientRect().bottom-(DOCK-4)-cd.getBoundingClientRect().bottom;pinned=!calm.matches&&pinH>=430;
 if(pinned&&room<0){const h=drum.offsetHeight+room;if(stacked.matches&&h>=120)drum.style.height=h+'px';else pinned=false}
 car.classList.toggle('pinned',pinned);stepPx=clamp(pinH*.42,220,360);car.style.height=pinned?pinH+(N-1)*stepPx+'px':'';
 const DH=drum.clientHeight,DW=drum.clientWidth;if(!DH)return;R=Math.min(DH/2.12,DW*.62);const Hb=2*R*Math.tan(TH/2*Math.PI/180);
 drum.style.setProperty('--hb',Hb.toFixed(1)+'px');for(const f of faces)f.style.transform=`rotateX(${-f.dataset.k*TH}deg) translateZ(${R.toFixed(1)}px)`;
 dshown=NaN;stepDrum()};
const stepDrum=()=>{let to=sel;
 if(pinned){to=clamp((topH-car.getBoundingClientRect().top)/stepPx,0,N-1);const k=Math.round(to);if(k!==sel){sel=k;fill(k)}}
 dpos=Math.abs(to-dpos)<.002||calm.matches?to:dpos+(to-dpos)*(pinned?.3:.14);if(dpos===dshown)return;dshown=dpos;
 cyl.style.transform=`translateZ(${(-R).toFixed(1)}px) rotateX(${(dpos*TH).toFixed(2)}deg)`;
 for(const f of faces){const a=(dpos-f.dataset.k)*TH*Math.PI/180;f.style.setProperty('--s',Math.min(.72,(1-Math.cos(a))*1.2).toFixed(3));f.style.visibility=Math.abs(a)>1.66?'hidden':''}};
const goYear=k=>{k=clamp(k,0,N-1);if(pinned)scrollTo({top:scrollY+car.getBoundingClientRect().top-topH+k*stepPx+1,behavior:calm.matches?'auto':'smooth'});else{sel=k;fill(k)}};
$('#yrs').addEventListener('click',e=>{const b=e.target.closest('button');if(b)goYear(+b.dataset.y)});
cyl.addEventListener('click',e=>{const f=e.target.closest('.face:not(.blank)');if(f)goYear(+f.dataset.k)});
$('#pup').addEventListener('click',()=>goYear(sel-1));$('#pdn').addEventListener('click',()=>goYear(sel+1));

/* ================= Work ================= */
$('#flow').innerHTML=LAY.map((l,k)=>`<button type="button" aria-pressed="${!k}" data-k="${k}">${two(k+1)} ${l[0]}</button>`).join('');
const flow=k=>{$$('#flow button').forEach((b,i)=>b.setAttribute('aria-pressed',i===k));$('#flowp').textContent=LAY[k][1]};flow(0);
$('#flow').addEventListener('click',e=>{const b=e.target.closest('button');if(b)flow(+b.dataset.k)});
for(const b of $$('.rm'))b.addEventListener('click',()=>{const r=$('.rest',b.closest('article')),open=r.hidden;r.hidden=!open;b.textContent=open?'Read less':'Read more';b.setAttribute('aria-expanded',open)});
/* line diagrams for the three project cards */
const iso=(x,y,z,S=23,X=150,Y=196)=>[X+(x-y)*S,Y+(x+y)*S/2-z*S],pts=p=>p.map(a=>a.map(n=>n.toFixed(1)).join(' ')).join('L');
const pill=(x,y,w,t,solid)=>`<rect x="${x-w/2}" y="${y-19}" width="${w}" height="38" rx="19" ${solid?'fill="currentColor" stroke="none"':'fill="var(--paper)"'}/><text x="${x}" y="${y+5.5}" fill="var(--${solid?'cbg':'ink'})">${t}</text>`;
const G0='<g fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" font-weight="500" text-anchor="middle" font-size="';
const DIAGRAM=[
 /* a resume goes in, an agent comes out, three ways to question it */
 ['0 0 380 300',G0+'17"><path d="M34 98h52l22 22v86H34z" fill="var(--paper)"/><path d="M86 98v22h22"/><path d="M48 142h46M48 158h46M48 174h46M48 190h26" stroke="var(--ink)"/><text x="71" y="238" fill="currentColor" stroke="none">Resume</text><path d="M120 152h38m-12-10 12 10-12 10"/><circle cx="206" cy="152" r="40" fill="currentColor" stroke="none"/><text x="206" y="158" fill="var(--cbg)" stroke="none">Agent</text><path d="M238 128C258 104 262 64 286 64M246 152h40M238 176c20 24 24 64 48 64"/>'+pill(329,64,86,'Chat')+pill(329,152,86,'Job fit')+pill(329,240,86,'MCP')+'</g>'],
 /* a question is routed to one of two models, then streamed back */
 ['0 0 300 296',G0+'16"><path d="M150 55v30M150 124v18M80 162v-20h140v20M80 200v22h140v-22M150 222v18m-10-10 10 10 10-10"/>'+pill(150,36,124,'Question')+pill(150,105,136,'Jev router',1)+pill(80,181,108,'Sonnet')+pill(220,181,108,'Opus')+pill(150,261,178,'Answer, streamed')+'</g>'],
 /* a flat map outline below, the model lifted out of it above */
 ['0 0 300 296',(()=>{const S=20,Y=186,P=[[0,0],[4,0],[4,2],[2,2],[2,4],[0,4]],at=(p,z)=>iso(p[0],p[1],z,S,150,Y),face=(a,b,z0,z1)=>`<path d="M${pts([at(a,z0),at(b,z0),at(b,z1),at(a,z1)])}Z" fill="var(--cbg)"/>`,z0=2.3,z1=5.3;
  return G0+'16"><path d="M'+pts(P.map(p=>at(p,0)))+'Z" stroke-dasharray="2 8"/>'+[P[1],P[2],P[3],P[4],P[5]].map(p=>`<path d="M${pts([at(p,0),at(p,z0)])}" stroke-dasharray="2 8"/>`).join('')
   +face(P[1],P[2],z0,z1)+face(P[2],P[3],z0,z1)+face(P[3],P[4],z0,z1)+face(P[4],P[5],z0,z1)
   +'<path d="M'+pts(P.map(p=>at(p,z1)))+'Z" fill="var(--paper)"/><text x="150" y="40" fill="currentColor" stroke="none">3D model</text><text x="150" y="290" fill="currentColor" stroke="none">Map outline</text></g>'})()]];
$('#tpl').innerHTML=PROJ.map(p=>`<li><b>${p.n}</b></li>`).join('');
const cards=$('#cards');
cards.innerHTML=PROJ.map((p,i)=>`<article class="proj"><svg viewBox="${DIAGRAM[i][0]}" aria-hidden="true">${DIAGRAM[i][1]}</svg><h3>${p.n}</h3><p>${p.d}</p><dl>${p.f.map(f=>`<div><dt>${f[0]}</dt><dd>${f[1]}</dd></div>`).join('')}</dl><div class="after"><button class="lnk" type="button" data-q="${p.q}">Ask about it</button>${[p.m,p.l].filter(Boolean).map(l=>`<a class="lnk" href="${l[1]}"${/^https:/.test(l[1])?' target="_blank" rel="noopener"':''}>${l[0]}</a>`).join('')}</div></article>`).join('');
const cardW=()=>cards.children[0].offsetWidth+16,cardI=()=>clamp(Math.round(cards.scrollLeft/cardW()),0,PROJ.length-1);
const cardGo=i=>cards.scrollTo({left:clamp(i,0,PROJ.length-1)*cardW(),behavior:calm.matches?'auto':'smooth'});
const cardUI=()=>{const i=cardI();$('#cnum').textContent=`${i+1} / ${PROJ.length}`;$('#cprev').disabled=i===0;$('#cnext').disabled=i===PROJ.length-1};
cards.addEventListener('scroll',cardUI,{passive:true});cardUI();
$('#cprev').addEventListener('click',()=>cardGo(cardI()-1));$('#cnext').addEventListener('click',()=>cardGo(cardI()+1));
cards.addEventListener('keydown',e=>{if(e.key==='ArrowRight'){e.preventDefault();cardGo(cardI()+1)}else if(e.key==='ArrowLeft'){e.preventDefault();cardGo(cardI()-1)}});

/* ================= Fit: a role, tied to the work behind it =================
   The chart opens on a sample role. After a job-fit analysis it shows the visitor's own role (showRole, with the job description code). */
const ASK=['Own the AI platform roadmap','RAG, vector databases, evals','Model risk and AI governance','MCP or agent frameworks','Launches to institutional clients','An MBA or CFA'],
WORK=['Product AI roadmap','Governance and controls','Benchmark research agent','OfferBirds','This resume','Institutional integration','MBA in finance'],
SAMPLE=[[0,0],[0,1],[1,2],[1,3],[1,4],[2,1],[2,2],[3,3],[3,4],[4,5],[5,6]];
/* LINK: the ties on show, [row of asks, row of works]. own: the visitor's own role, once one is mapped: {map, turn} */
let LINK=SAMPLE,pickd=0,own=null;
/* the left column is headed by the job title of the visitor's posting. Under the chart: one link for the sample; for the visitor's role, the ways to the analysis, the full graph and the sample */
const mapUI=()=>{const role=LINK!==SAMPLE;$('#mapl').textContent=role?(own&&own.map.title)||'Your role':'A sample role';$('#jdgo').textContent=own?'Map another role':'Map your own role';
 $('#mapread').hidden=!role;$('#mapmore').hidden=!own;$('#mapfull').hidden=!role;$('#mapswap').textContent=role?'See the sample':'Back to your role'};
const sampleMap=()=>{LINK=SAMPLE;pickd=0;$('#asks').innerHTML=ASK.map((t,i)=>`<li><button type="button" aria-pressed="false" data-a="${i}">${t}</button></li>`).join('');$('#works').innerHTML=WORK.map(t=>`<li><span>${t}</span></li>`).join('');mapUI()};sampleMap();
const weave=()=>{
 $$('#asks button').forEach((n,i)=>{n.classList.toggle('off',pickd>=0&&pickd!==i);n.setAttribute('aria-pressed',pickd===i)});$$('#works span').forEach((n,i)=>n.classList.toggle('off',pickd>=0&&!LINK.some(l=>l[0]===pickd&&l[1]===i)));
 const s=$('#weave svg'),b=s.getBoundingClientRect();if(!b.width)return;const box=n=>{const r=n.getBoundingClientRect();return[r.top+r.height/2-b.top,r.height]},L=$$('#asks li').map(box),Rr=$$('#works li').map(box);
 /* the ties of one row leave it 7px apart, or closer when the row is too low for them all */
 const at=([y,h],k,n)=>y+(k-(n-1)/2)*Math.min(7,(h-14)/Math.max(1,n-1));
 const no=LINK.map(([a,c])=>[LINK.filter(l=>l[0]===a),LINK.filter(l=>l[1]===c)]);
 s.innerHTML=LINK.map(([a,c],i)=>{const y0=at(L[a],no[i][0].findIndex(l=>l[1]===c),no[i][0].length),y1=at(Rr[c],no[i][1].findIndex(l=>l[0]===a),no[i][1].length),x=b.width;
  return`<path class="${pickd<0?'':pickd===a?'on':'off'}" d="M0 ${y0.toFixed(1)}C${x*.5} ${y0.toFixed(1)} ${x*.5} ${y1.toFixed(1)} ${x} ${y1.toFixed(1)}"/>`}).join('')};
$('#asks').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const i=+b.dataset.a;pickd=pickd===i?-1:i;weave()});
$('#bring').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const a=b.closest('article'),open=!a.classList.contains('open');
 for(const x of $$('#bring article')){x.classList.remove('open');$('button',x).setAttribute('aria-expanded',false)}if(open){a.classList.add('open');b.setAttribute('aria-expanded',true)}});

/* the small picture of the fit map on its landing card */
{const L=[13,35,57],Rr=[8,26,44,62];$('#tfit').innerHTML=[[0,0],[0,1],[1,1],[1,2],[2,2],[2,3]].map(([a,b])=>`<path d="M44 ${L[a]}C150 ${L[a]} 150 ${Rr[b]} 256 ${Rr[b]}"/>`).join('')+L.map(y=>`<rect x="1" y="${y-6}" width="43" height="12" rx="2"/>`).join('')+Rr.map(y=>`<rect class="r" x="256" y="${y-5}" width="44" height="10" rx="2"/>`).join('')}

/* ================= Agents, contact ================= */
$('#copyurl').addEventListener('click',async e=>{try{await navigator.clipboard.writeText('https://www.dakotaradigan.io/mcp');e.target.textContent='Copied'}catch{e.target.textContent='Select it'}setTimeout(()=>e.target.textContent='Copy',2000)});
const fitTalk=()=>{};

/* ================= Resume sheet, from /api/resume =================
   Filled the first time the sheet opens, so the page always shows the same resume as the chat and the PDF. */
const cv=$('#cv'),sheet=$('#sheet');let sheetReady=false;
const mk=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n};
const dots=a=>a.filter(Boolean).join(' · ');
const fillSheet=d=>{const p=d.personal||{},out=[mk('h3',p.name||'Dakota Radigan'),mk('p',dots([p.title,p.location]),'meta')];
 /* the resume is the site's own file, but a link is still made only from an https address or a plain mail address */
 const safe=u=>/^https:\/\//.test(u||''),link=(t,h)=>{const a=mk('a',t);a.href=h;if(safe(h)){a.target='_blank';a.rel='noopener'}return a};
 const ways=[/^[^\s@<>"']+@[^\s@<>"']+$/.test(p.email||'')&&link(p.email,'mailto:'+p.email),safe(p.linkedin)&&link('LinkedIn',p.linkedin),safe(p.github)&&link('GitHub',p.github)].filter(Boolean);
 if(ways.length){const w=mk('p','','meta');ways.forEach((a,i)=>w.append(i?' · ':'',a));out.push(w)}
 const ul=items=>{const u=mk('ul');u.append(...items.filter(Boolean).map(t=>mk('li',t)));return u};
 const sec=(title,nodes)=>{if(nodes.length)out.push(mk('h4',title),...nodes)};
 if(p.summary)out.push(mk('p',p.summary,'sum'));
 sec('Experience',(d.experience||[]).flatMap(e=>{const a=e.achievements||[];
  return[mk('h5',e.role),mk('p',dots([e.company,e.location,e.duration]),'meta'),...(e.description?[mk('p',e.description)]:[]),...(a.length?[ul(a)]:[])]}));
 sec('Projects',(d.projects||[]).flatMap(x=>[mk('h5',x.name),mk('p',dots([x.tagline,x.timeframe]),'meta'),mk('p',x.impact||x.description||x.problem_solved||'')]));
 const edu=(d.education||[]).map(e=>[e.degree,e.school,e.graduation].filter(Boolean).join(', '));if(edu.length)sec('Education',[ul(edu)]);
 const certs=(d.certifications||[]).filter(c=>c.name).map(c=>{const st=String(c.status||'').trim().toLowerCase(),by=[c.issuer,c.date].filter(Boolean).join(', '),li=mk('li');
  li.append(safe(c.credential_url)?link(c.name,c.credential_url):c.name,(by?' ('+by+')':'')+(st&&st!=='completed'?', '+st:''));return li});
 if(certs.length){const u=mk('ul');u.append(...certs);sec('Certifications',[u])}
 sec('Skills',Object.entries(d.skills||{}).map(([k,v])=>{const row=mk('p'),name=k.replace(/_/g,' ');
  row.append(mk('strong',name[0].toUpperCase()+name.slice(1)+': '),(Array.isArray(v)?v:[]).join(', '));return row}));
 sheet.replaceChildren(...out)};
const loadSheet=()=>{if(sheetReady)return;sheet.replaceChildren(mk('p','Loading the resume…','meta'));
 loadResume().then(d=>{fillSheet(d);sheetReady=true},()=>sheet.replaceChildren(mk('p','The resume did not load. Download the PDF above, or close this and try again.','meta')))};
new MutationObserver(()=>{if(cv.open)loadSheet()}).observe(cv,{attributes:true,attributeFilter:['open']});
/* ask for the resume as the page opens: the sheet is then ready when it is wanted, and the server takes this call as its cue to get the search ready for the first question */
loadResume().catch(()=>{});

/* ================= Chat: the live assistant =================
   One request at a time. A question streams from /api/chat/stream and a job description from /api/jd-match.
   The reply is drawn by parseMarkdown, which escapes every line before it adds markup. live.js holds the calls. */
const dlg=$('#chat'),log=$('#log'),more=$('#more'),sayBtn=$('#say button'),heard=$('#heard');
const SORRY='Sorry, something went wrong. Please try again.';
/* Each question is a turn of its own. The newest turn is as tall as the log, so its first line can sit at the top while the answer grows under it. */
let cur=log,card=null;
const add=(tag,text,cls)=>{const n=mk(tag,text,cls);cur.append(n);return n};
/* A turn shows who said what. said: the visitor's own words, or a short name for what they sent, in a bubble on the right;
   after it comes the card that holds the assistant's side. put adds to that card. */
const said=(text,tag='p')=>{const n=add(tag,'','me');n.append(mk('span','You: ','vh'),text);card=add('div','','ai');card.setAttribute('role','group');card.setAttribute('aria-label',"Dakota's AI");
 n.scrollIntoView({block:'start'});return n};
const put=(tag,text,cls)=>{const n=mk(tag,text,cls);card.append(n);return n};
const short=s=>{const l=(String(s).split('\n').find(x=>x.trim())||'').trim();return l.length>90?l.slice(0,88).trimEnd()+'…':l};
/* a chip asks its own text again as a question, or runs a function */
const chip=(label,act)=>{const b=mk('button',label);b.type='button';if(typeof act==='string')b.dataset.q=act;else b.addEventListener('click',act);return b};
/* acts: what can be done with an analysis or a brief. Those stay, and so does the feedback row; suggested questions go when the next turn starts */
const chips=(list,acts)=>{if(!list.length)return;const c=add('div','',acts?'chips acts':'chips');c.append(...list.map(x=>x instanceof Node?x:chip(...x)))};
const clearChips=()=>{for(const n of $$('.chips:not(.acts)',log))n.remove()};
const copyChip=(label,text)=>[label,async e=>{const b=e.currentTarget;try{await navigator.clipboard.writeText(text);b.textContent='Copied'}catch{b.textContent='Copy did not work'}setTimeout(()=>{b.textContent=label},2000)}];
/* while an answer grows, the send button is a stop button, and a screen reader hears the status line, not each redraw */
let turn=null,rated=false;
const newTurn=quiet=>{if(!quiet&&!dlg.open)dlg.showModal();clearChips();heard.textContent='';for(const b of $$('.back'))b.hidden=false;for(const n of $$('.turn',log))n.style.minHeight='';
 /* from the second turn on, the chat keeps its full height: the log must not change size while a turn is measured against it */
 if(log.children.length)dlg.setAttribute('data-full','');cur=mk('section','','turn');log.append(cur);
 const cs=getComputedStyle(log);cur.style.minHeight=Math.max(0,log.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom))+'px'};
const setBusy=t=>{turn=t;dlg.toggleAttribute('data-busy',!!t);sayBtn.innerHTML=icon(t?'stop':'up');sayBtn.setAttribute('aria-label',t?'Stop':'Ask');log.setAttribute('aria-live',t?'off':'polite')};

/* Run one request and draw it: the heading, a status line, the growing answer, then what comes after it.
   kind is what the server counts when a visitor presses Stop: chat, fit_analysis or brief.
   quiet: the turn is drawn in the chat without opening it. Resolves to how it ended: {fail, stopped, turn}. */
const runTurn=async({me,title,url,body,kind,status,on={},after,quiet})=>{
 while(turn){turn.stop();await turn.end}
 newTurn(quiet);const el=cur;
 /* a question is the heading of its turn; a job description gets a short name, and the heading is the title of what comes back */
 const h=title?(said(me),put('h3',title)):said(me,'h3'),st=put('p',status,'note st'),ctl=new AbortController(),t0=Date.now();st.setAttribute('role','status');
 let ans=null,got='',fin=null,fail='',free;
 const box=()=>ans||(ans=put('div','','ans'));
 /* However fast the text arrives, it comes into view a word at a time at a calm pace, each word from soft to sharp
    (createPacedReveal in live.js, .reveal-fresh in styles.css). Stop ends the reveal where it is. */
 const reveal=createPacedReveal(vis=>{box().innerHTML=parseMarkdown(streamingText(vis))},()=>ans);
 ctl.signal.addEventListener('abort',()=>reveal.cancel(),{once:true});
 setBusy({stop:()=>ctl.abort(),end:new Promise(r=>{free=r})});
 try{
  const r=await streamChat(url,body,{
   onStatus:d=>{const s=on.status&&on.status(d);if(s)st.textContent=s},
   onFitMap:d=>on.fitMap&&on.fitMap(d),
   onFitGraph:d=>on.fitGraph&&on.fitGraph(d,h,el),
   onDelta:d=>{got+=d.text||'';reveal.update(got)},
   onDone:d=>{fin=d},
   onError:d=>{fail=(d&&typeof d.detail==='string'&&d.detail)||SORRY}},{signal:ctl.signal});
  if(!r.ok)fail=await failureDetail(r.res);else if(!fin&&!fail)fail='The answer stopped early. Please try again.';
 }catch(e){if(!ctl.signal.aborted){console.error(e);fail=SORRY}}
 /* a cached answer can arrive whole, in done only */
 if(!fail&&!ctl.signal.aborted)await reveal.finish(got||String(fin.reply??''));
 if(ctl.signal.aborted){st.textContent='Stopped';reportStop({kind,shown:ans?ans.textContent.length:0,received:got.length,finished:!!fin,startedAt:t0})}
 else if(fail){reveal.cancel();if(ans)ans.remove();st.remove();put('p',fail,'err').setAttribute('role','alert')}
 else{box().innerHTML=parseMarkdown(String(fin.reply??''));st.textContent=after(fin,st)||'';if(!st.textContent)st.remove()}
 /* the log is silent while it is redrawn, so the end of a turn is said in a line of its own */
 heard.textContent=ctl.signal.aborted?'Stopped.':fail?'':kind==='brief'?'Screening brief ready.':kind==='fit_analysis'?'Fit analysis ready.':'Answer ready.';
 setBusy(null);free();return{fail,stopped:ctl.signal.aborted,turn:el}};

const chatStatus=d=>d.stage==='cached'?'Answered from cache':d.stage==='blocked'?'Stopped by the safety check'
 :d.stage==='rag_search'&&d.state==='done'?(d.used_rag&&d.sources&&d.sources.length?`Found ${d.sources.length} relevant section${d.sources.length>1?'s':''}`:'Using the full resume')
 :d.stage==='routing'?(d.router?`Routed to ${d.model} via ${d.router}`:`Routed to ${d.model}`)
 :d.stage==='generation'&&d.state==='start'?'Writing the answer…':'';
/* shown once, after the first answer of a visit */
const rate=()=>{const f=add('div','','fb'),thanks=()=>{f.replaceChildren(mk('span','Thank you.'))};
 f.append(mk('span','Was this helpful?'),chip('Yes',()=>{sendFeedback('up').catch(()=>{});thanks()}),
  chip('No',()=>{const i=mk('input');i.maxLength=200;i.placeholder='What was missing? (optional)';i.setAttribute('aria-label','What was missing?');
   f.replaceChildren(i,chip('Send',()=>{sendFeedback('down',i.value.trim()).catch(()=>{});thanks()}));i.focus()}))};
/* place: a function that takes the visitor to the part of the site that answers the question, if the guide knows one */
const ask=(s,place)=>{let cached=false;return runTurn({me:s,url:'/api/chat/stream',body:{message:s,session_id:sessionId},kind:'chat',status:"Searching Dakota's experience…",on:{status:d=>{if(d.stage==='cached')cached=true;return chatStatus(d)}},
 after:fin=>{const list=(Array.isArray(fin.followups)?fin.followups:[]).slice(0,3).map(f=>[f,f]);if(place)list.push(['Show me on the site',()=>{dlg.close();place()}]);
  chips(list);if(!rated&&!fin.blocked){rated=true;rate()}
  const by=fin.router==='Jev'?'Jev':/^(Haiku|Sonnet|Opus)$/.test(fin.router||'')&&fin.router!==fin.model?'Claude '+fin.router:'';
  /* a starter question that the server has answered before comes from its cache, with no model and no follow-ups */
  return fin.blocked?'':cached?'Answered from cache.':!fin.model?'':'Answered by Claude '+fin.model+(by?', routed by '+by:'')+'.'}})};
const talk=(s,place)=>{s=(s||'').trim();if(!s)return;
 /* an answer is still being written with the chat shut, as when a role is mapped from the Fit view. A new question does not cut it off: the chat opens on it, and the question waits in the box */
 if(turn&&!dlg.open){toTurn(cur);more.value=s.slice(0,CHAT_MAX_CHARS);return}
 if(!looksLikeJD(s)&&s.length<=CHAT_MAX_CHARS)return ask(s,place);
 /* a long paste in the ask box is most often a job post */
 newTurn();const long=s.length>CHAT_MAX_CHARS;
 said(short(s));put('h3','That looks like a job description.');
 put('p',long?'It is too long for a question. I can check it for fit.':'I can check it for fit, or answer it as a question.');
 chips([['Analyze fit',()=>openJD(s)],...(long?[]:[['Just chat',()=>ask(s)]])])};

/* ================= Fit: a visitor's own job description =================
   Paste it, or choose a file. A file is read here in the browser; only its text goes to the server. */
const jd=$('#jd'),jdx=$('#jdx'),jds=$('#jds'),jdFile=$('#jdfile');
const jdSay=(t,bad)=>{jds.textContent=t;jds.classList.toggle('bad',!!bad)};
/* asked from the Fit view, the answer is the chart there; asked from the chat or another view, it is the chat */
let jdQuiet=false;
const openJD=text=>{jdQuiet=view==='fit'&&!dlg.open;if(dlg.open)dlg.close();if(typeof text==='string')jdx.value=text;jdSay('');if(!jd.open)jd.showModal();jdx.focus()};
$('#jdgo').addEventListener('click',()=>openJD());
$('#jdpick').addEventListener('click',()=>jdFile.click());
const takeFile=async f=>{jdSay('Reading '+String(f.name||'the file').slice(0,60)+'…');
 try{const r=await readJDFile(f),p=jdProblem(r.text);jdx.value=r.text;jdSay(p||`Loaded ${r.name} (${r.text.length.toLocaleString('en-US')} characters). Review the text, then choose Analyze fit.`,!!p)}
 catch(e){jdSay(e.message,true)}};
jdFile.addEventListener('change',()=>{const f=jdFile.files&&jdFile.files[0];if(f)takeFile(f).finally(()=>{jdFile.value=''})});
/* a file dropped anywhere on the page is read as a job description. Left alone, the browser would open the file and leave the site */
addEventListener('dragover',e=>{if(e.dataTransfer&&[...e.dataTransfer.types].includes('Files'))e.preventDefault()});
addEventListener('drop',e=>{const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0];if(!f)return;e.preventDefault();openJD();takeFile(f)});
jdx.addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.metaKey||e.ctrlKey)){e.preventDefault();$('#jdf').requestSubmit()}});
$('#jdf').addEventListener('submit',e=>{e.preventDefault();const t=jdx.value.trim(),p=jdProblem(t);if(p)return jdSay(p,true);jd.close();fit(t,'analysis',jdQuiet)});
/* a pasted job post goes to the job description box: a one-line input would join its lines, and the analysis scores them one by one.
   Other text that is too long for a question is not cut short in silence: the chat says so */
for(const i of [q,$('#q2'),more])i.addEventListener('paste',e=>{const t=(e.clipboardData?e.clipboardData.getData('text'):'').trim();
 if(looksLikeJD(t)){e.preventDefault();openJD(t)}else if(t.length>CHAT_MAX_CHARS){e.preventDefault();talk(t)}});
/* The visitor's own role on the Fit view's chart, from the graph the server saved (loadRoleMap in live.js).
   A requirement is the visitor's text, so it is written as text. A ring says how strong the evidence is; the picked row says it in words. */
/* the visitor's role, drawn as the sample is: a few requirements, the work behind each. A dashed box has no work behind it. The full graph has every requirement */
const showRole=m=>{LINK=m.links;pickd=0;const w=$('#weave');
 $('#asks').replaceChildren(...m.asks.map((t,i)=>{const li=mk('li'),b=mk('button',t);b.type='button';b.dataset.a=i;if(!m.links.some(l=>l[0]===i))b.className='gap';li.append(b);return li}));
 $('#works').replaceChildren(...m.works.map(t=>{const li=mk('li');li.append(mk('span',t));return li}));
 $('#mapfull').textContent=m.total>m.asks.length?`See all ${m.total} on the full graph`:'Open the full graph';
 mapUI();w.classList.remove('drawn');void w.offsetWidth;w.classList.add('drawn');weave()};
/* to the chart, from wherever the visitor is */
const toMap=async()=>{if(dlg.open)dlg.close();await show('fit');try{location.hash='fit'}catch{}requestAnimationFrame(()=>{weave();into($('#s-fit .wk'),14)})};
const toTurn=t=>{if(!dlg.open)dlg.showModal();if(t&&t.isConnected)t.scrollIntoView({block:'start'})};
const mapSay=(t,bad)=>{const n=$('#maps');n.textContent=t;n.hidden=!t;n.classList.toggle('bad',!!bad)};
$('#mapread').addEventListener('click',()=>toTurn(own&&own.turn));
$('#mapswap').addEventListener('click',()=>{if(LINK===SAMPLE)showRole(own.map);else{sampleMap();weave()}});
/* quiet: the chat stays shut and the Fit view says that the role is being mapped. The written analysis grows in the chat all the same, one tap away. */
/* the mail link under a fit analysis. Its subject names the job title once the server has read one from the posting */
const mailTo=(a,title)=>{let subject=encodeURIComponent('Fit analysis from your site');
 try{subject=encodeURIComponent(`Re: ${title&&title!=='Your role'?title:'your role'} — fit analysis from your site`)}catch{/* half a character in the title: the plain subject stays */}
 a.href=$('nav.big a[href^="mailto:"]').href+'?subject='+subject};
/* what a visitor pastes elsewhere: the text without the marks of its headings and bold words */
const plain=s=>s.replace(/^#{1,6}\s+/gm,'').replace(/\*\*([^*\n]+)\*\*/g,'$1');
const fit=async(text,mode='analysis',quiet=false)=>{const brief=mode==='brief';let scored=0,drawn=null;const mail=mk('a','Email Dakota about this role');mailTo(mail);
 /* the brief is written for the role analysed last, so the actions under an earlier analysis go */
 if(!brief)for(const n of $$('.chips.acts',log))n.remove();
 if(quiet)mapSay('Mapping your role…');
 const end=await runTurn({quiet,me:brief?'Write a screening brief':'Job description: '+short(text),title:brief?'Screening brief':'How I fit this role',url:'/api/jd-match',body:{jd_text:text,mode,session_id:sessionId},kind:brief?'brief':'fit_analysis',status:'Reading the job description…',
  on:{status:d=>d.stage==='context_load'&&d.state==='done'?'Reviewing the job description…':d.stage==='generation'&&d.state==='start'?(brief?'Writing the screening brief…':'Writing the fit analysis…'):'',
   fitMap:d=>{scored=d&&Array.isArray(d.requirements)?d.requirements.length:0},
   /* the server saves a graph of this analysis and sends its address. The chart on the Fit view shows it, and it has a page of its own, which the visitor can share */
   fitGraph:(d,h,t)=>{if(!d||!/^\/fit\/[\w-]+$/.test(d.path||''))return;const p=mk('p','','gl'),a=mk('a','Open the full graph','lnk');a.href=d.path;a.target='_blank';a.rel='noopener';
    const cp=mk('button','Copy the link','lnk');cp.type='button';cp.addEventListener('click',copyChip('Copy the link',location.origin+d.path)[1]);
    const day=new Date(d.expires+'T12:00:00'),note=mk('span','Anyone with the link can open the full graph'+(isNaN(day)?' for 30 days':' until '+day.toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric'}))+'. It keeps the role, the requirements and the scores, not the job description. ','note');
    note.append(cp);p.append(a,note);h.after(p);
    drawn=loadRoleMap(d.path).then(m=>{if(!m)return false;own={map:m,turn:t};mailTo(mail,m.title);$('#mapfull').href=d.path;showRole(m);
     const see=mk('button','See it on the map','lnk');see.type='button';see.addEventListener('click',toMap);p.prepend(see);
     /* the chart is ready before the written analysis is. The Fit view says that it is still being written, and takes the visitor to the chart only if they are still there */
     if(quiet){mapSay('Writing the analysis…');if(!dlg.open&&view==='fit')toMap()}return true}).catch(e=>{console.error(e);return false})}},
  after:fin=>{const reply=String(fin.reply??'');
   chips(brief?[copyChip('Copy the brief',plain(reply))]:[['Write a screening brief',()=>fit('Generate a screening brief','brief')],copyChip('Copy the analysis',plain(reply)),mail],true);
   return brief?'':scored?`Jev scored ${scored} requirement${scored===1?'':'s'} against the resume.`:''}});
 if(!quiet)return;const mapped=drawn?await drawn:false;
 /* no chart to show: say why, or open the analysis itself */
 if(end.fail)mapSay(end.fail,true);else{mapSay(end.stopped&&mapped?'The written analysis was stopped.':'');if(!mapped&&!end.stopped)toTurn(end.turn)}};

/* ================= The ask boxes ================= */
const HINT={home:['Ask my AI anything',"What's Dakota's background?"],career:['Ask about my background',"What's Dakota's background?"],work:['Ask how the agent works','How does the benchmark agent work?'],fit:['Ask if I fit your role','Does Dakota fit an AI platform role?'],agents:['Ask how to connect your AI','How do I connect my own agent?'],contact:['Ask how to reach me','How can I reach Dakota?']};
desk.addEventListener('submit',e=>{e.preventDefault();const v=q.value.trim();q.value='';q.blur();steer(v||(ex?EX[ex]:"What's Dakota's background?"))});
$('#ask form').addEventListener('submit',e=>{e.preventDefault();const i=$('#q2'),v=i.value.trim();i.value='';i.blur();steer(v||HINT[view][1])});
$('#say').addEventListener('submit',e=>{e.preventDefault();if(turn)return turn.stop();const v=more.value.trim();more.value='';talk(v)});
/* while an answer is being written, the button stops it. Enter in the box does not: what was typed waits there */
more.addEventListener('keydown',e=>{if(e.key==='Enter'&&turn)e.preventDefault()});
for(const b of $$('.back'))b.addEventListener('click',()=>toTurn(cur));
/* a dialog closes on its x, or on a press that starts and ends on the backdrop. A drag that selects text and ends outside it does not */
for(const d of $$('dialog')){let down=null;d.addEventListener('pointerdown',e=>{down=e.target});
 d.addEventListener('click',e=>{if(e.target===d&&down===d||e.target.closest('.x'))d.close()})}

/* ================= Guide: a navigation agent =================
   It does not describe the site. It moves the site, then it says one line.
   It acts only on what the visitor asks or taps. It never reads where they point or how they scroll.
   Its router is a list of keyword rules, and each of its lines is written by hand from the resume.
   The answers are not: a question goes to the live assistant (see ASK_FIRST). */
const gEl=$('#guide'),gK=$('#gk'),gS=$('#gs'),gC=$('#gchips'),gSeg=$('#gseg'),gHold=$('#ghold'),gNext=$('#gnext'),gAsk=$('#gask'),halo=$('#halo'),tapEl=$('#tap');
const wait=ms=>new Promise(r=>setTimeout(r,calm.matches?0:ms)),list=x=>[].concat(x).filter(Boolean);
const centre=n=>{const r=n.getBoundingClientRect();return{x:r.left+r.width/2,y:r.top+r.height/2}},seen=n=>{const r=n.getBoundingClientRect();return r.width>0&&r.bottom>0&&r.top<innerHeight};

/* The tap: two rings where the agent presses something. On the 3D landing page, the paper takes the tap as well. */
const tapAt=(x,y)=>{tapEl.style.transform=`translate(${x}px,${y}px)`;tapEl.classList.remove('go');void tapEl.offsetWidth;tapEl.classList.add('go');
 if(scene&&root.hasAttribute('data-3d')&&!root.hasAttribute('data-past')){const r=wallEl.getBoundingClientRect(),k=clamp(F/170,.5,1);scene.drop(x-r.left-r.width/2,r.height/2-(y-r.top),-34*k,14+26*k)}};
const press=n=>{if(n&&seen(n)){const c=centre(n);tapAt(c.x,c.y)}};

/* The halo: a frame round the thing the agent points at. It is placed again each frame, so it stays on its target while the page scrolls. */
let haloOn=[],hb=null,haloEase=0;
const point=els=>{const was=haloOn.length;haloOn=list(els);if(!haloOn.length||!was)hb=null;haloEase=performance.now()+700;halo.classList.toggle('on',haloOn.length>0)};
const haloStep=()=>{if(!haloOn.length)return;let l=1e9,t=1e9,r=-1e9,b=-1e9;
 for(const n of haloOn){const q=n.getBoundingClientRect();l=Math.min(l,q.left);t=Math.min(t,q.top);r=Math.max(r,q.right);b=Math.max(b,q.bottom)}
 const to=[Math.max(5,l-10),t-10,Math.min(root.clientWidth-5,r+10),b+10],k=hb&&!calm.matches&&performance.now()<haloEase?.2:1;hb=hb?hb.map((v,i)=>v+(to[i]-v)*k):to;
 halo.style.transform=`translate(${hb[0].toFixed(1)}px,${hb[1].toFixed(1)}px)`;halo.style.width=(hb[2]-hb[0]).toFixed(1)+'px';halo.style.height=(hb[3]-hb[1]).toFixed(1)+'px'};

/* ---- places: where the agent can take you. Each one knows its page, how to bring itself into view, and one line about itself. ---- */
const into=(n,pad=18)=>{const r=list(n)[0].getBoundingClientRect();scrollTo({top:Math.max(0,r.top+scrollY-hdr.offsetHeight-pad),behavior:calm.matches?'auto':'smooth'})};
/* show all of a thing in the room between the header and the dock, and keep as much of the page above it as fits */
const above=n=>{const r=n.getBoundingClientRect(),room=gEl.hidden?innerHeight-90:gEl.getBoundingClientRect().top;scrollTo({top:Math.max(0,scrollY+Math.min(r.top-hdr.offsetHeight-12,r.bottom-room+18)),behavior:calm.matches?'auto':'smooth'})};
let walkT=0,hold=false;
/* the agent presses the parts of the work agent one after the other */
const walk=()=>{clearInterval(walkT);let k=0;const b=()=>$$('#flow button')[k];flow(0);press(b());walkT=setInterval(()=>{if(hold||document.hidden||$('dialog[open]'))return;if(++k>=LAY.length){clearInterval(walkT);return}flow(k);press(b())},1250)};
const feat=k=>$$('#feat .cardx')[k];
/* one line for each step of the career. It gives the role and the dates, and leaves the big number to the card. */
const YL=['Senior Product Manager, Applied AI Strategy. Owns the Product AI roadmap.','Senior Product Manager. One integration brought a $2B+ pipeline.','Product Manager. Won the firm-wide Commitment to Excellence award.',
 'The move into product. 18 benchmark strategies launched in 9 months.','Led the account onboarding team of 11.','The first role at Parametric: oversight, then onboarding.','Merrill Lynch: summer intern, then Client Associate.'];
const P={
 year:k=>({v:'career',name:'Career · '+YEARS[k].y,line:YL[k],go(){press($$('#yrs button')[k]);goYear(k);if(!pinned)above($('#card'));return $('#card')},
  next:()=>k<N-1?['Roll back to '+YEARS[k+1].y,P.year(k+1)]:['See the work',P.agent]}),
 agent:{v:'work',name:'Work · Benchmark agent',line:'The benchmark research agent, in production.',
  go(){const a=feat(0);into(a,10);return[$('h3',a),$('.num',a)]},next:()=>['How it works',P.flow]},
 flow:{v:'work',name:'Work · How the agent works',line:'It plans, calls its tools, retrieves, and evals check the answer.',
  go(){const f=$('#flow');into(f,120);return[f,$('#flowp')]},after:walk,next:()=>['Side projects',P.proj(0)]},
 rfp:{v:'work',name:'Work · RFP agent',line:'It completes RFPs and due diligence questionnaires. An expert reviews the result.',
  go(){const a=feat(1);into(a,10);return a},next:()=>['Side projects',P.proj(0)]},
 proj:k=>({v:'work',name:'Work · '+PROJ[k].n,line:['Every candidate gets a hosted AI agent. Live in prelaunch.','Claude answers, and Jev routes. Your own agent can use it over MCP.','Map outlines become small clay-style 3D models. Open source.'][k],
  go(){into($('#p-projects'),6);return cards.children[k]},after(){cardGo(k)},next:()=>k<PROJ.length-1?[PROJ[k+1].n,P.proj(k+1)]:['Check a role fit',P.fit(0)]}),
 fit:k=>({v:'fit',name:'Fit · A sample role',line:'A sample role. Below it, you can map your own job post.',
  go(){if(LINK!==SAMPLE)sampleMap();pickd=-1;weave();const w=$('#weave');into(w,70);return w},after(){press($$('#asks button')[k]);pickd=k;weave()},next:()=>['Get in touch',P.mail]}),
 bring:k=>({v:'fit',name:'Fit · What I bring',line:'Four strengths, with the detail behind each.',
  go(){const b=$('#bring');into(b,80);return b},after(){const a=$$('#bring article')[k],b=$('button',a);press(b);if(!a.classList.contains('open'))b.click()},next:()=>['Get in touch',P.mail]}),
 mcp:{v:'agents',name:'Agents · Your own AI',line:'Add this address as a custom connector. Read-only, no sign-in.',
  go(){const m=$('#mcp');into(m,20);return $('.row',m)},next:()=>['Get in touch',P.mail]},
 mail:{v:'contact',name:'Contact',line:'Email is the fastest way. LinkedIn and GitHub are below it.',go(){const a=$('nav.big a');into(a,150);return a}}};

/* ---- travel: the agent presses the same link a visitor would, and the page opens from that point ---- */
let run=0,T=null;
const control=v=>{const c=v==='home'?$('.brand'):view==='home'?$(`#doors a[data-tab=${v}]`):$(`#tabs a[data-tab=${v}]`);return c&&seen(c)?c:null};
const arrive=async(p,my)=>{
 if(p.v!==view){point(null);const c=control(p.v),at=c?centre(c):{x:innerWidth/2,y:innerHeight/2};
  if(c){tapAt(at.x,at.y);await wait(430);if(my!==run)return false}
  lastPt=at;await show(p.v);try{location.hash=p.v}catch{}
  await wait(560);if(my!==run)return false}
 point(p.go());await wait(620);if(my!==run)return false;if(p.after)p.after();return true};

/* ---- the dock: where the guide speaks ---- */
let gLabel='';
const setHold=v=>{hold=v;gHold.innerHTML=icon(v?'play':'pause');gHold.classList.toggle('fill',v);gHold.setAttribute('aria-label',v?'Play the tour':'Pause the tour');gK.textContent=gLabel+(v?' · Paused':'')};
/* the pinned Rolodex must know how much of the screen the dock takes */
const dockFit=()=>{const want=gEl.hidden?86:gEl.offsetHeight+34;if(Math.abs(want-DOCK)<4)return;DOCK=want;root.style.setProperty('--dockpad',want+'px');
 if(view==='career'){const k=sel;buildDrum();if(pinned)scrollTo({top:scrollY+car.getBoundingClientRect().top-topH+k*stepPx+1,behavior:'instant'});else if(sel!==k){sel=k;fill(k)}}};
const say=(k,s,chips)=>{gEl.hidden=false;gEl.setAttribute('aria-label',T?`Guide: stop ${T.i+1} of ${T.stops.length}`:'Guide');root.setAttribute('data-guide','');gLabel=k;gK.textContent=k;gS.textContent=s;gC.textContent='';gC.hidden=!(chips&&chips.length);
 for(const[t,fn]of chips||[]){const b=document.createElement('button');b.type='button';b.textContent=t;b.addEventListener('click',fn);gC.append(b)}
 const last=T&&T.i===T.stops.length-1;gSeg.hidden=!T;gHold.hidden=!T||last||calm.matches;gNext.hidden=!T||last;gAsk.hidden=!!T&&!last;dockFit()};
const hush=()=>{run++;T=null;clearInterval(walkT);setHold(false)};
const shut=()=>{hush();point(null);gEl.hidden=true;root.removeAttribute('data-guide');dockFit()};

/* ---- the 60-second tour: six stops, picked for the role, played like an audio guide ---- */
const DUR=8500,END='That is the minute. Email is the fastest way to reach Dakota.',NOW='Start with today.';
const TOURS={
 any:[[P.year(0),NOW],
  [P.year(1),'A year earlier: the growth numbers.'],
  [P.year(2),'Before that: the award year.'],
  [P.agent,'The AI work, in production.'],
  [P.fit(0),'A sample role, matched to that work.'],
  [P.mail,END]],
 ai:[[P.year(0),NOW],
  [P.agent,'The first agent in production.'],
  [P.flow,'Watch it work, step by step.',10500],
  [P.proj(1),'The same skills after hours: this site.'],
  [P.fit(1),'A sample AI role. The RAG line leads to three pieces of work.'],
  [P.mail,END]],
 fin:[[P.year(1),'For a finance role, start with the largest number.'],
  [P.year(3),'Go back to where product started.'],
  [P.year(4),'Before product: leading an onboarding team.'],
  [P.agent,'Now AI, in production.'],
  [P.fit(2),'AI in a regulated industry: follow the governance line.'],
  [P.mail,END]]};
const segStep=()=>{if(T)[...gSeg.children].forEach((n,k)=>{n.firstChild.style.width=(k<T.i?100:k>T.i?0:100*(1-T.left/T.dur)).toFixed(1)+'%'})};
const stopAt=async i=>{const t=T,my=++run;clearInterval(walkT);t.i=i;const[p,line,ms]=t.stops[i],last=i===t.stops.length-1;t.dur=t.left=ms||DUR;t.live=false;setHold(false);
 say(p.name,line,last?[['See it again',()=>tour(t.key)],['Open the resume',()=>$('#cv').showModal()]]:null);segStep();
 const ok=await arrive(p,my);if(!ok||T!==t)return;if(last){t.left=0;segStep()}else t.live=!calm.matches};
const tour=key=>{hush();T={key,stops:TOURS[key],i:0,live:false,dur:DUR,left:DUR};gSeg.textContent='';for(const _ of T.stops)gSeg.insertAdjacentHTML('beforeend','<i><b></b></i>');stopAt(0)};
const chooser=()=>{hush();point(null);say('60-second tour','What role are you hiring for?',[['AI product',()=>tour('ai')],['Finance',()=>tour('fin')],['Any role',()=>tour('any')]])};
/* the clock of a stop runs only while the page is in front and nothing covers it */
let gT=0;
const guideStep=t=>{const dt=Math.min(500,t-gT||0);gT=t;haloStep();if(!T||!T.live||hold||document.hidden||$('dialog[open]'))return;T.left-=dt;segStep();if(T.left<=0)stopAt(T.i+1)};

/* ---- ask, and the site moves ---- */
const lead=(p,line,q)=>{hush();const my=run,nx=p.next&&p.next(),chips=[];if(nx)chips.push([nx[0],()=>lead(nx[1])]);if(q)chips.push(['Full answer',()=>talk(q)]);
 say(p.name,line||p.line,chips);return arrive(p,my)};
/* The first rule that fits wins. A rule gives a place and, sometimes, its own line. A rule can also ask a question back in place of a move. */
const RULES=[
 [/\btour\b|show me around|guide me|one minute|\b60[- ]?sec(?:ond)?s?\b/i,()=>chooser(),true],
 [/\b(20(?:26|25|23|20|19|18|16))\b/,m=>[P.year(YEARS.findIndex(y=>y.y===m[1]))]],
 [/award|hours|excellence/i,()=>[P.year(2)]],
 [/pipeline|\baum\b|integration|impact|results?|numbers?|revenue/i,()=>[P.year(1)]],
 [/rfp|questionnaire|due diligence/i,()=>[P.rfp]],
 [/benchmark|how does (it|the agent|this agent)|agent work|in production|tool call/i,()=>[P.flow]],
 [/offerbirds/i,()=>[P.proj(0)]],
 [/nearby|3d model|open.?source|clay/i,()=>[P.proj(2)]],
 [/this (site|resume|page)|how (was|is) (this|it) built|\bstack\b|router|\bjev\b|fastapi|qdrant/i,()=>[P.proj(1)]],
 [/\bmcp\b|connect|my (own )?(ai|agent|assistant|claude)/i,()=>[P.mcp]],
 [/\brag\b|\bevals?\b|vector|retriev/i,()=>[P.fit(1),'The RAG and evals line ties to three pieces of real work.']],
 [/governance|\brisk\b|compliance|regulat/i,()=>[P.fit(2),'The governance line ties to the controls work and to the agent.']],
 [/\bmba\b|degree|education|school|universit|\bcfa\b|stud(y|ied)/i,()=>[P.fit(5),'An MBA in finance, 2021. An M.S. in Computer Science is in progress.']],
 [/\bteam\b|direct reports|\bled\b|leadership|manage people|people manager/i,()=>[P.year(4),'Led a team of 11. Later, as firm-wide AI Champion, an 8-person task force.']],
 [/strength|\bbring\b|good at|skills?|best at/i,()=>[P.bring(0)]],
 [/job description|\bjd\b|my role|own role|upload|\bfit\b|match|qualif|platform role/i,()=>[P.fit(0)]],
 [/reach|contact|e-?mail|\bhire\b|interview|linkedin|github|talk to/i,()=>[P.mail]],
 [/resume|\bcv\b|\bpdf\b/i,()=>{shut();$('#cv').showModal()},true],
 [/background|career|experience|who is|about (dakota|you|him|her|them)|story|history|timeline|senior/i,()=>[P.year(3),'The turning point: a first product, built end to end during the MBA.']],
 /* not sure enough to move: ask, and let the visitor decide */
 [/projects?|\bwork\b|\bai\b|\bbuil[dt]\b|agents?/i,(m,q)=>{hush();point(null);say('Guide','That could be two places. Which one?',[['AI at work',()=>lead(P.agent)],['Side projects',()=>lead(P.proj(0))],['Full answer',()=>talk(q)]])}]];
/* What a typed question does first.
   'answer': the assistant answers. If the guide knows the place, the answer ends with "Show me on the site".
   'guide':  the site moves to the place and says one line, with "Full answer" one tap away.
   A question the guide has no place for always goes to the assistant. */
const ASK_FIRST='answer';
/* A rule marked true acts at once, but only on a bare command ("resume", "show me the tour"). A real question that holds the word goes to the assistant */
const FILL=new Set("please can could may i you we show see open view get give take start download read me us the a your his her their dakota dakota's full quick on to of".split(' '));
const bare=(q,re)=>!q.replace(new RegExp(re.source,'gi'),' ').toLowerCase().split(/[^a-z']+/).some(w=>w&&!FILL.has(w));
const steer=q=>{const hit=RULES.find(a=>a[0].test(q)),go=()=>{const r=hit[1](q.match(hit[0]),q);if(r)lead(r[0],r[1],q)};
 if(!hit)return talk(q);if(hit[2]&&bare(q,hit[0])||ASK_FIRST==='guide')return go();talk(q,go)};

$('#tourgo').addEventListener('click',chooser);$('#gx').addEventListener('click',shut);
gHold.addEventListener('click',()=>setHold(!hold));
gNext.addEventListener('click',()=>{if(T&&T.i<T.stops.length-1)stopAt(T.i+1)});
gAsk.addEventListener('click',()=>{const top=view==='home'&&!root.hasAttribute('data-past');shut();(top?q:$('#q2')).focus()});
/* when the visitor takes the wheel, the tour waits */
const mine=e=>{if(T&&T.live&&!hold&&!gEl.contains(e.target))setHold(true)};
for(const ev of['wheel','touchmove','pointerdown'])addEventListener(ev,mine,{passive:true});
addEventListener('keydown',e=>{if(e.key==='Escape'&&!gEl.hidden&&!$('dialog[open]'))shut();else if(/^(Arrow|Page|Home|End)| /.test(e.key)&&!e.target.closest('input,button'))mine(e)});
setHold(false);

/* ================= Pages ================= */
const VIEWS=['home','career','work','fit','agents','contact'];let view='',lastPt=null;
const layout=()=>{if(view==='home')fitPoster();else if(view==='career')buildDrum();else if(view==='fit')weave();else if(view==='contact')fitTalk();else if(view==='work')cardUI()};
const apply=(v,to)=>{view=v;root.dataset.view=v;const from=document.activeElement&&document.activeElement.closest('[data-v]');for(const s of $$('[data-v]'))s.hidden=s.dataset.v!==v;
 /* the link that was pressed is in a page that is now hidden: the focus moves to the heading of the new page */
 if(from&&from.hidden){const h=$('[data-v="'+v+'"] :is(h1,h2)');if(h){h.tabIndex=-1;h.focus({preventScroll:true})}}
 for(const a of $$('#tabs a'))a.dataset.tab===v?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current');
 if(HINT[v])$('#q2').placeholder=HINT[v][0];scrollTo(0,0);if(v==='career'){sel=0;dpos=0}layout();if(v==='career')count($('#pb'),YEARS[sel].big);
 sync3d();
 const n=to&&$('#'+to);if(n)scrollTo(0,n.getBoundingClientRect().top+scrollY-$('#top').offsetHeight-14)};
const show=(v,to)=>{if(!VIEWS.includes(v))v='home';if(v===view)return Promise.resolve();let done=Promise.resolve();
 /* a page opens as a circle from the place you tapped */
 if(view&&lastPt&&document.startViewTransition&&!calm.matches){root.style.setProperty('--vx',lastPt.x+'px');root.style.setProperty('--vy',lastPt.y+'px');done=document.startViewTransition(()=>apply(v,to)).updateCallbackDone.catch(()=>{})}else apply(v,to);lastPt=null;return done};
document.addEventListener('click',e=>{const b=e.target.closest('[data-q],[data-open],[data-tab]');if(!b||b.closest('form'))return;
 if(b.dataset.tab){if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();if(!gEl.hidden)shut();lastPt={x:e.clientX,y:e.clientY};show(b.dataset.tab,b.dataset.to);try{location.hash=b.dataset.tab}catch{}}
 else if(b.dataset.open){e.preventDefault();$('#'+b.dataset.open).showModal()}
 else talk(b.dataset.q)});
addEventListener('hashchange',()=>{const v=location.hash.slice(1);if(VIEWS.includes(v)&&v!==view&&!gEl.hidden)shut();show(v);if(v==='chat')toAsk()});
let rz=0;addEventListener('resize',()=>{cancelAnimationFrame(rz);rz=requestAnimationFrame(layout)});
const tick=t=>{requestAnimationFrame(tick);guideStep(t);if(view==='career')stepDrum();else if(view==='home'){if(root.hasAttribute('data-3d')){if(!root.hasAttribute('data-past')&&!$('dialog[open]'))scene.frame(t)}else stepWords(t)}};
/* A link to #chat from another page lands on the ask box. The browser clears the focus when it goes to a #name, so the focus is set a moment later. */
const toAsk=()=>setTimeout(()=>q.focus({preventScroll:true}),120);
$('#skip').addEventListener('click',e=>{e.preventDefault();(view==='home'&&!root.hasAttribute('data-past')?q:$('#q2')).focus()});
let start='';try{start=location.hash.slice(1)}catch{}
apply(VIEWS.includes(start)?start:'home');requestAnimationFrame(tick);if(start==='chat')addEventListener('load',toAsk);
/* lay out again when the typefaces arrive, because the poster is sized from the real letter widths */
if(document.fonts){document.fonts.ready.then(layout);for(const f of['900 100px Archivo','400 30px "Instrument Serif"'])document.fonts.load(f).then(layout,()=>{})}
