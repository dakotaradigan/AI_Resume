/* The 3D page: one sheet of paper with the headline as thin letters that lie on it.
   Fine lines are engraved across the sheet, as on a banknote. A wave runs through the sheet where you point, tap, type or scroll:
   the lines bend and crowd as it passes, and the letters float on it.
   One world unit is one CSS pixel on the sheet, so the letters sit where the page puts them.
   The page loads the three.js library (version 0.170.0, this site's own copy in /vendor/three/) and hands it to start() as THREE. */

/* outlines of the headline letters, from the Instrument Serif font (open source) */
const FONT={"upm":1000,"cap":720,"g":{"A":{"d":"M-3 0Q-18 0 -18 10Q-18 20 -4 23L11 26Q31 30 41 46Q51 61 58 89L213 714Q215 724 220 727Q224 730 228 730Q233 730 238 727Q242 724 244 714L402 80Q409 52 418 41Q427 30 446 26L461 23Q475 20 475 10Q475 0 460 0H289Q275 0 275 11Q275 22 292 23L311 25Q328 27 332 36Q337 45 332 67L294 222Q288 248 261 248H156Q130 248 123 222L89 88Q74 31 119 25L134 23Q151 20 151 11Q151 0 137 0ZM153 278H263Q279 278 276 295L212 563H207L140 295Q137 278 153 278Z","w":457},"s":{"d":"M131 -9Q108 -9 82 -4Q56 2 40 10Q31 15 31 27L28 139Q28 156 41 156Q52 156 56 140Q73 69 98 43Q122 17 157 17Q186 17 205 40Q224 62 224 102Q224 142 202 173Q180 204 128 241Q76 276 52 312Q28 347 28 389Q28 446 68 481Q108 516 174 516Q194 516 213 512Q232 507 247 497Q256 491 256 481L258 371Q258 356 246 356Q239 356 236 360Q233 365 231 372Q211 437 191 462Q171 488 142 488Q116 488 99 470Q82 452 82 425Q82 390 103 364Q124 338 179 300Q229 264 254 222Q280 181 280 132Q280 68 239 30Q198 -9 131 -9Z","w":308},"k":{"d":"M27 0Q15 0 15 11Q15 21 26 23L40 25Q61 28 68 37Q74 46 74 67V640Q74 658 68 664Q63 671 49 673L28 676Q17 678 17 688Q17 698 28 700Q56 706 75 714Q94 722 107 730Q123 740 131 740Q142 740 142 724V305Q142 295 150 292Q159 290 167 299L284 425Q305 448 302 464Q298 479 278 483L255 487Q242 490 242 500Q242 510 256 510H428Q442 510 442 499Q442 488 429 487L420 486Q397 484 374 468Q351 453 319 420L257 354Q236 331 247 309L373 67Q384 47 397 38Q410 29 429 25L439 23Q451 20 451 11Q451 0 437 0H263Q249 0 249 11Q249 21 262 23L279 25Q317 30 295 74L200 259Q195 269 186 270Q176 271 168 263L157 252Q148 243 145 234Q142 225 142 214V67Q142 46 148 37Q155 28 176 26L203 23Q214 21 214 11Q214 0 202 0Z","w":451},"m":{"d":"M30 0Q15 0 15 11Q15 20 28 23L40 25Q61 29 68 38Q74 46 74 67V403Q74 421 68 428Q63 434 49 436L28 439Q15 440 15 450Q15 458 31 461Q62 466 78 477Q95 488 113 504Q122 513 128 513Q137 513 137 501V456Q137 449 143 446Q149 442 156 449Q197 488 228 502Q258 516 289 516Q318 516 340 500Q363 485 374 454Q377 446 384 444Q392 443 399 450Q440 488 470 502Q500 516 531 516Q573 516 600 484Q626 453 626 392V67Q626 46 632 38Q639 29 660 26L682 23Q693 21 693 11Q693 0 681 0H510Q496 0 496 11Q496 21 507 23L521 25Q544 28 551 37Q558 46 558 67V381Q558 430 540 450Q523 470 493 470Q463 470 438 452Q414 433 399 402Q384 372 384 335V67Q384 46 391 38Q398 29 420 26L442 23Q453 21 453 11Q453 0 441 0H271Q257 0 257 11Q257 21 268 23L282 25Q303 28 310 37Q316 46 316 67V381Q316 430 298 450Q281 470 251 470Q221 470 196 452Q172 433 157 402Q142 372 142 335V67Q142 46 148 37Q155 28 176 26L203 23Q214 21 214 12Q214 0 199 0Z","w":704},"e":{"d":"M192 -9Q144 -9 106 23Q68 55 46 114Q23 172 23 249Q23 328 46 388Q69 448 109 482Q149 516 198 516Q257 516 294 468Q330 419 330 310Q330 277 305 277H115Q95 277 95 254Q95 148 126 95Q157 42 205 42Q243 42 267 69Q291 96 306 160Q309 171 319 171Q331 171 328 151Q312 62 277 26Q242 -9 192 -9ZM112 302H213Q261 302 261 352Q261 417 245 454Q229 491 197 491Q158 491 132 446Q105 401 97 318Q95 302 112 302Z","w":355},"a":{"d":"M120 -9Q78 -9 51 18Q24 44 24 88Q24 131 51 170Q78 208 125 239Q172 270 232 289Q245 293 245 306V397Q245 445 230 466Q215 486 189 486Q164 486 144 464Q123 441 114 388Q109 356 92 342Q76 327 59 327Q31 327 31 355Q31 384 48 412Q64 441 91 464Q118 488 150 502Q182 516 214 516Q313 516 313 401V95Q313 53 334 53Q347 53 358 70Q369 88 369 130Q369 146 382 146Q394 146 394 129Q394 56 368 24Q343 -9 311 -9Q287 -9 273 10Q259 30 254 57Q253 67 246 68Q238 68 231 58Q207 25 182 8Q157 -9 120 -9ZM147 37Q173 37 195 56Q217 74 231 105Q245 136 245 175V248Q245 267 224 259Q163 237 130 198Q96 160 96 106Q96 37 147 37Z","w":399},"n":{"d":"M30 0Q15 0 15 11Q15 20 28 23L40 25Q61 29 68 38Q74 46 74 67V403Q74 421 68 428Q63 434 49 436L28 439Q15 440 15 450Q15 458 31 461Q62 466 78 477Q95 488 113 504Q122 513 128 513Q137 513 137 501V456Q137 447 144 444Q150 442 158 450Q198 488 228 502Q259 516 293 516Q338 516 365 484Q392 453 392 392V67Q392 46 398 38Q405 29 426 26L448 23Q459 21 459 11Q459 0 447 0H279Q265 0 265 11Q265 21 276 23L290 25Q311 28 318 37Q324 46 324 67V381Q324 430 306 450Q288 470 255 470Q223 470 198 452Q172 433 157 402Q142 372 142 335V67Q142 46 148 37Q155 28 176 26L203 23Q214 21 214 12Q214 0 199 0Z","w":470},"y":{"d":"M83 -205Q56 -205 40 -186Q24 -168 24 -144Q24 -125 35 -112Q46 -99 65 -99Q81 -99 88 -106Q95 -113 98 -122Q101 -131 104 -138Q107 -145 116 -145Q127 -145 136 -130Q145 -114 161 -64Q171 -34 174 -12Q176 10 172 35Q169 60 157 96L48 443Q41 467 34 474Q28 481 14 484L-1 487Q-14 490 -14 500Q-14 510 0 510H165Q179 510 179 500Q179 489 166 487L150 485Q126 482 120 474Q113 465 120 443L208 150Q211 140 218 140Q224 140 227 150L312 425Q320 452 316 466Q313 479 288 483L267 487Q254 490 254 500Q254 510 268 510H395Q409 510 409 499Q409 489 397 485L388 482Q373 477 363 464Q353 451 342 419L193 -46Q171 -116 154 -150Q136 -184 120 -194Q104 -205 83 -205Z","w":401},"t":{"d":"M147 -9Q112 -9 90 16Q67 40 67 96V470Q67 482 55 482H26Q10 482 10 494Q10 502 19 508Q52 531 72 558Q92 584 107 630Q114 651 124 651Q135 651 135 635V524Q135 510 149 510H214Q230 510 230 496Q230 482 214 482H149Q135 482 135 468V95Q135 73 142 60Q149 48 168 48Q189 48 202 69Q216 90 220 137Q222 151 233 151Q245 151 245 136Q242 59 214 25Q185 -9 147 -9Z","w":259},"h":{"d":"M27 0Q15 0 15 11Q15 21 26 23L40 25Q61 28 68 37Q74 46 74 67V640Q74 658 68 664Q63 671 49 673L28 676Q17 678 17 688Q17 698 28 700Q56 706 75 714Q94 722 107 730Q123 740 131 740Q142 740 142 724V459Q142 450 148 448Q154 447 163 455Q201 490 230 503Q259 516 291 516Q338 516 365 484Q392 453 392 392V67Q392 46 398 38Q405 29 426 26L448 23Q459 21 459 11Q459 0 447 0H279Q265 0 265 11Q265 21 276 23L290 25Q311 28 318 37Q324 46 324 67V381Q324 430 306 450Q288 470 255 470Q223 470 198 452Q172 433 157 402Q142 372 142 335V67Q142 46 148 37Q155 28 176 26L203 23Q214 21 214 11Q214 0 202 0Z","w":470},"i":{"d":"M114 605Q93 605 78 620Q64 635 64 658Q64 681 78 696Q93 710 114 710Q135 710 149 696Q163 681 163 658Q163 635 149 620Q135 605 114 605ZM30 0Q15 0 15 11Q15 20 28 23L40 25Q65 29 72 38Q79 46 79 67V403Q79 421 74 428Q68 434 54 436L33 439Q20 440 20 450Q20 458 36 461Q67 466 86 477Q105 488 123 504Q132 513 138 513Q147 513 147 501V67Q147 46 153 37Q159 28 176 26L201 23Q212 21 212 12Q212 0 197 0Z","w":223},"g":{"d":"M178 -215Q102 -215 58 -184Q14 -154 14 -111Q14 -93 19 -78Q24 -64 40 -45Q57 -26 91 4Q103 15 103 24Q103 34 91 39Q55 54 48 78Q41 101 65 121L137 183Q149 193 136 200Q95 220 71 262Q47 304 47 352Q47 398 67 435Q87 472 121 494Q155 516 197 516Q221 516 243 508Q257 503 260 517Q269 555 294 576Q318 598 342 598Q365 598 380 584Q394 571 394 551Q394 534 384 524Q374 514 359 514Q346 514 340 519Q334 524 329 529Q324 534 313 534Q289 534 283 508Q280 498 284 491Q287 484 294 477Q318 454 332 421Q345 388 345 348Q345 300 326 262Q306 224 272 202Q239 180 197 180Q179 180 166 172Q153 165 140 151L123 132Q110 116 116 102Q121 87 143 87H229Q301 87 343 52Q385 16 385 -46Q385 -95 357 -133Q329 -171 282 -193Q236 -215 178 -215ZM196 205Q232 205 253 244Q274 283 274 350Q274 415 252 454Q231 494 196 494Q161 494 140 454Q118 415 118 350Q118 283 139 244Q160 205 196 205ZM190 -193Q226 -193 256 -177Q286 -161 304 -132Q321 -104 321 -68Q321 -23 294 2Q268 26 220 26H197Q166 26 150 20Q135 14 121 -1Q90 -34 82 -54Q74 -74 74 -95Q74 -139 104 -166Q135 -193 190 -193Z","w":402}}};

const shapesOf=(THREE,d)=>{const sp=new THREE.ShapePath(),t=d.match(/[A-Za-z]|-?\d+(?:\.\d+)?/g);let i=0,c='',x=0,y=0;const n=()=>+t[i++];
 while(i<t.length){if(/[A-Za-z]/.test(t[i]))c=t[i++];
  if(c==='M'){x=n();y=n();sp.moveTo(x,y);c='L'}else if(c==='L'){x=n();y=n();sp.lineTo(x,y)}else if(c==='H'){x=n();sp.lineTo(x,y)}else if(c==='V'){y=n();sp.lineTo(x,y)}
  else if(c==='Q'){const a=n(),b=n();x=n();y=n();sp.quadraticCurveTo(a,b,x,y)}else if(c==='C'){const a=n(),b=n(),e=n(),f=n();x=n();y=n();sp.bezierCurveTo(a,b,e,f,x,y)}else if(c==='Z'){}else i++}
 return sp.toShapes()};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

export function start(THREE,{canvas,letters,lines,paper,ink,accent}){
 const renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance'});
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
 const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(34,1,10,9000),stage=new THREE.Group();scene.add(stage);
 const cPaper=new THREE.Color(paper),cInk=new THREE.Color(ink);scene.background=cPaper.clone();

 /* Light. Flat paper must come out in exactly the page colour, so that the sheet joins the rest of the page:
    cool light from everywhere plus the light of one lamp add up to 1 on a surface that faces you.
    The lamp is part of the stage, so this stays true when the stage turns. */
 const COS=.88,SIN=.475,AMB=[.46,.5,.63],PI=Math.PI;
 const amb=new THREE.AmbientLight(new THREE.Color().setRGB(AMB[0],AMB[1],AMB[2]),PI);
 const sun=new THREE.DirectionalLight(new THREE.Color().setRGB((1-AMB[0])/COS,(1-AMB[1])/COS,(1-AMB[2])/COS),PI);
 sun.castShadow=true;sun.shadow.bias=-.0005;sun.shadow.normalBias=1.5;sun.shadow.mapSize.set(2048,2048);sun.shadow.intensity=.45;scene.add(amb);stage.add(sun,sun.target);

 const mPaper=new THREE.MeshLambertMaterial({color:cPaper}),
  mFace=new THREE.MeshStandardMaterial({color:cInk,roughness:.62,metalness:0}),mSide=new THREE.MeshStandardMaterial({color:cInk.clone().multiplyScalar(.8),roughness:.7,metalness:0});

 /* the engraving. Each line is pushed up by the height of the sheet under it, so a wave shows as lines that bend and crowd.
    A still relief gives the lines their shape at rest. A line that carries a wave grows a little heavier and turns to the accent colour. */
 const U={uInk:{value:cInk.clone()},uAcc:{value:new THREE.Color(accent||'#0c3a9e')},uPitch:{value:7},uLine:{value:.8},uK:{value:2},uL:{value:400},uAmp:{value:40},uTop:{value:300},uA:{value:.36},uFlow:{value:new THREE.Vector2()}};
 mPaper.onBeforeCompile=s=>{Object.assign(s.uniforms,U);
  s.vertexShader=s.vertexShader.replace('#include <common>',`#include <common>
varying vec3 vP;`).replace('#include <begin_vertex>',`#include <begin_vertex>
vP=position;`);
  s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
varying vec3 vP;uniform vec3 uInk,uAcc;uniform float uPitch,uLine,uK,uL,uAmp,uTop,uA;uniform vec2 uFlow;
float relief(vec2 p){vec2 q=p/uL;float a=sin(q.x*1.6+.9*sin(q.y*1.2+.7+uFlow.y*.6)+.3+uFlow.x),b=sin(q.y*3.4+1.7*sin(q.x*1.3+1.1+uFlow.x*.8)+.8*a+uFlow.y*1.5),c=sin(q.x*2.7-q.y*2.1+4.2+uFlow.x-uFlow.y);return uAmp*uL*(.14*a+.12*b+.03*c);}`)
   .replace('#include <color_fragment>',`#include <color_fragment>
{float d=vP.z,v=(vP.y-uK*d-relief(vP.xy))/uPitch,g=max(length(vec2(dFdx(v),dFdy(v))),1e-5),e=clamp(abs(d)*.085,0.,1.);
 /* every line keeps one width, however the lines crowd; lines too close to draw one by one become an even tone */
 float hw=uLine*(1.+e*.6)*.5,cov=clamp(hw-abs(fract(v)-.5)/g+.5,0.,1.);
 cov=mix(cov,min(1.,2.*hw*g),smoothstep(.3,.55,g));
 float a=cov*uA*(1.+e*1.25)*smoothstep(0.,14.,uTop-vP.y);
 diffuseColor.rgb=mix(diffuseColor.rgb,mix(uInk,uAcc,e),clamp(a,0.,1.));}`)};

 /* the letters: thin, like card cut to shape. Thick enough to throw a soft shadow, and no more. Each turns about its own middle. */
 const DEPTH=.03,up=FONT.upm,geo={};
 for(const ch in FONT.g){const g=new THREE.ExtrudeGeometry(shapesOf(THREE,FONT.g[ch].d),{depth:DEPTH*up,bevelEnabled:false,curveSegments:9});
  g.translate(-FONT.g[ch].w/2,-FONT.cap/2,0);geo[ch]=g}
 const L=letters.map((el,i)=>{const m=new THREE.Mesh(geo[el.textContent],[mFace,mSide]);m.castShadow=m.receiveShadow=true;stage.add(m);return{el,m,i,x:0,y:0,z:0,vz:0,rx:0,vrx:0,ry:0,vry:0}});

 /* the sheet: a grid of points, and a height for each one */
 let W=1,H=1,cell=18,cols=0,rows=0,x0=0,y0=0,h=null,hp=null,T=null,sheet=null,pos=null,nor=null,F=100,reach=1,busy=0,born=0;
 const grid=()=>{const c=Math.ceil(W*1.3/cell)+2,r=Math.ceil(H*1.3/cell)+2;x0=-(c-1)*cell/2;y0=(r-1)*cell/2;
  if(c===cols&&r===rows&&sheet&&sheet.userData.cell===cell)return;
  cols=c;rows=r;h=new Float32Array(c*r);hp=new Float32Array(c*r);T=new Float32Array(c*r);
  if(sheet){stage.remove(sheet);sheet.geometry.dispose()}
  const g=new THREE.PlaneGeometry((c-1)*cell,(r-1)*cell,c-1,r-1);pos=g.attributes.position;nor=g.attributes.normal;pos.setUsage(THREE.DynamicDrawUsage);nor.setUsage(THREE.DynamicDrawUsage);
  sheet=new THREE.Mesh(g,mPaper);sheet.userData.cell=cell;sheet.receiveShadow=true;sheet.frustumCulled=false;stage.add(sheet)};
 const at=(x,y)=>{const i=Math.round((x-x0)/cell),j=Math.round((y0-y)/cell);return i<1||j<1||i>cols-2||j>rows-2?-1:j*cols+i};
 const HT=(x,y)=>{const k=at(x,y);return k<0?0:T[k]};
 /* put a round dent or bump into the sheet. The size is in pixels. */
 const drop=(x,y,a,rad=40)=>{if(!h)return;const rc=rad/cell,ci=(x-x0)/cell,cj=(y0-y)/cell,R=Math.ceil(rc*2.5);
  for(let j=Math.max(1,Math.floor(cj-R));j<=Math.min(rows-2,Math.ceil(cj+R));j++)for(let i=Math.max(1,Math.floor(ci-R));i<=Math.min(cols-2,Math.ceil(ci+R));i++){
   const d=((i-ci)*(i-ci)+(j-cj)*(j-cj))/(rc*rc);h[j*cols+i]+=a*Math.exp(-d)}busy=performance.now()+6000};

 /* the place on the sheet under the pointer, and a soft bulge that follows it */
 let px=0,py=0,bx=0,by=0,pull=0,pullTo=0,until=Infinity,nx=0,ny=0,lastScroll=scrollY,active=false,lx=-.5,ly=.6,yaw=0,pit=0,t0=0,idleAt=0;
 const sheetXY=e=>{const r=canvas.getBoundingClientRect();return[e.clientX-r.left-W/2,H/2-(e.clientY-r.top)]};
 const aim=(x,y,mouse)=>{px=x;py=y;pullTo=1;until=mouse?Infinity:performance.now()+1100;nx=clamp(x/(W/2),-1,1);ny=clamp(y/(H/2),-1,1);busy=performance.now()+6000};
 const onMove=e=>{if(!active)return;const[x,y]=sheetXY(e);
  if(pull>.05||pullTo){const sp=Math.min(50,Math.hypot(x-px,y-py));if(sp>1.5)drop(x,y,sp*.07*reach,12+20*reach)}else{bx=x;by=y}
  aim(x,y,e.pointerType==='mouse')};
 const onDown=e=>{if(!active)return;const[x,y]=sheetXY(e);if(y<-H/2-40)return;drop(x,y,-26*reach,14+26*reach);if(e.pointerType!=='mouse'){bx=x;by=y;aim(x,y,false)}};
 const onLeave=e=>{if(e.pointerType==='mouse'){pullTo=0;nx=ny=0;busy=performance.now()+3000}};
 const onScroll=()=>{const d=scrollY-lastScroll;lastScroll=scrollY;if(!active||!h||Math.abs(d)<2)return;
  /* scrolling sends a line of waves up the sheet from its lower edge */
  const a=clamp(d*.1,-6,6)*reach,j0=Math.min(rows-3,Math.round((y0+H/2-40)/cell));
  for(let i=1;i<cols-1;i++){const v=a*(.65+.35*Math.sin(i*cell*.021+scrollY*.01));h[j0*cols+i]+=v;h[(j0-1)*cols+i]+=v*.6}busy=performance.now()+6000};
 addEventListener('pointermove',onMove,{passive:true});addEventListener('pointerdown',onDown,{passive:true});
 document.documentElement.addEventListener('pointerleave',onLeave);addEventListener('scroll',onScroll,{passive:true});

 /* size and place everything from the page: the canvas box, and the box of each letter */
 const layout=()=>{const r=canvas.getBoundingClientRect();if(!r.width||!r.height)return;
  W=r.width;H=r.height;renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));renderer.setSize(W,H,false);
  camera.aspect=W/H;const dist=(H/2)/Math.tan(camera.fov*PI/360);camera.position.set(0,0,dist);camera.near=dist*.2;camera.far=dist*3;camera.updateProjectionMatrix();
  cell=clamp(Math.round(W/80),9,16);grid();
  F=parseFloat(getComputedStyle(lines[0]).fontSize)||100;reach=clamp(F/120,.62,1);
  /* the lines: finer on a phone, and never thinner than the screen can draw */
  U.uPitch.value=clamp(W/190,5.2,7);U.uL.value=clamp(Math.max(W,H)*.5,330,760);U.uAmp.value=1;U.uTop.value=H/2;U.uLine.value=Math.max(.72*renderer.getPixelRatio(),1.05);
  /* where each line of type stands: an empty box at the end of the line sits on its baseline */
  const base=new Map();for(const l of lines){const p=document.createElement('i');p.style.cssText='display:inline-block;width:0;height:0';l.lastElementChild.append(p);base.set(l,p.getBoundingClientRect().bottom);p.remove()}
  let ax=1e9,bx2=-1e9,ay=1e9,by2=-1e9;
  for(const o of L){const b=o.el.getBoundingClientRect();o.x=b.left+b.width/2-r.left-W/2;o.y=H/2-(base.get(o.el.parentNode)-r.top)+FONT.cap/2*F/up;ax=Math.min(ax,o.x);bx2=Math.max(bx2,o.x);ay=Math.min(ay,o.y);by2=Math.max(by2,o.y)}
  /* the shadow map only has to hold the words */
  sun.target.position.set((ax+bx2)/2,(ay+by2)/2,0);const s=Math.hypot(bx2-ax,by2-ay)/2+F*1.4,c=sun.shadow.camera;c.left=-s;c.right=s;c.top=s;c.bottom=-s;c.near=100;c.far=6000;c.updateProjectionMatrix();
  busy=performance.now()+3000};

 let acc=0;const GAIN=1.15;
 /* the wave: each point is pulled toward the mean of its four neighbours, and loses a little each step */
 const sim=n=>{while(n-->0){for(let j=1;j<rows-1;j++)for(let i=1,k=j*cols+1;i<cols-1;i++,k++){hp[k]=(2*h[k]-hp[k]+.27*(h[k-1]+h[k+1]+h[k-cols]+h[k+cols]-4*h[k]))*.989}
  const s=h;h=hp;hp=s}};
 const yawTo=()=>nx*.085+(pullTo?0:Math.sin(t0*.00042)*.035);
 const frame=(t,warp)=>{if(!active||!sheet)return false;const dt=Math.min(.05,(t-t0)/1000||0);t0=t;
  if(t>until)pullTo=0;pull+=(pullTo-pull)*Math.min(1,dt*5);bx+=(px-bx)*Math.min(1,dt*11);by+=(py-by)*Math.min(1,dt*11);
  /* with nothing to point with, a small drop falls now and then, so the sheet is never dead */
  if(t>idleAt){idleAt=t+3400+Math.random()*2600;if(!pullTo)drop((Math.random()-.5)*W*.8,(Math.random()-.35)*H*.6,(Math.random()<.5?-1:1)*7*reach,16+26*reach)}
  const now=performance.now(),grown=now-born>2200;
  if(!warp&&grown&&now>busy&&Math.abs(pull-pullTo)<.004&&Math.abs(yaw-yawTo())<.0005)return false;
  if(warp)sim(warp);else{acc=Math.min(acc+dt,.05);while(acc>=1/60){acc-=1/60;sim(1)}}
  /* the height of each point: the waves plus the bulge under the pointer. A wave too small to see is no wave, so the calm sheet lies perfectly flat. */
  const B=21*reach*pull,r2=Math.pow(Math.max(84,F*.9),2),P=pos.array,N=nor.array;let e=0;
  for(let j=0,k=0;j<rows;j++){const y=y0-j*cell;for(let i=0;i<cols;i++,k++){let z=h[k];e+=z<0?-z:z;if(B>.05){const dx=x0+i*cell-bx,dy=y-by;z+=B*Math.exp(-(dx*dx+dy*dy)/r2)}
   const a=z<0?-z:z;T[k]=a<.3?0:z*(a-.3)/a}}
  /* the slope of each point tells the light which way it faces */
  for(let j=0,k=0;j<rows;j++)for(let i=0;i<cols;i++,k++){const gx=(T[i<cols-1?k+1:k]-T[i>0?k-1:k])/(2*cell),gy=(T[j>0?k-cols:k]-T[j<rows-1?k+cols:k])/(2*cell),q=1/Math.sqrt(gx*gx+gy*gy+1/(GAIN*GAIN));
   P[k*3+2]=T[k];N[k*3]=-gx*q;N[k*3+1]=-gy*q;N[k*3+2]=q/GAIN}
  pos.needsUpdate=nor.needsUpdate=true;if(e/(cols*rows)>.03)busy=Math.max(busy,now+500);
  /* each letter lies on the sheet under it and rides it, never below it. It has a little weight: it lags, then settles. */
  const sc=F/up;
  for(const o of L){const w=FONT.g[o.el.textContent].w*sc*.4,hh=FONT.cap*sc*.4,a=HT(o.x-w,o.y),b=HT(o.x+w,o.y),c=HT(o.x,o.y-hh),d=HT(o.x,o.y+hh);
   const sp=(p,v,to)=>{o[v]+=((to-o[p])*110-o[v]*10)*dt;o[p]+=o[v]*dt};sp('z','vz',(a+b+c+d)/4);sp('rx','vrx',Math.atan((d-c)/(2*hh))*1.4);sp('ry','vry',-Math.atan((b-a)/(2*w))*1.4);
   const g=clamp((now-born-150-o.i*55)/900,0,1),grow=1-Math.pow(1-g,3);
   o.m.scale.set(sc,sc,sc*Math.max(.02,grow));o.m.position.set(o.x,o.y,Math.max(o.z,a,b,c,d)+F*.014*grow+.4);o.m.rotation.set(o.rx*grow,o.ry*grow,0)}
  /* the whole stage turns a little toward where you point and leans back as you scroll away. The lamp moves with you, so the shadows swing. */
  const away=clamp(scrollY/H,0,1);
  yaw+=(yawTo()-yaw)*Math.min(1,dt*3.5);pit+=(-ny*.05-.012-away*.16-pit)*Math.min(1,dt*3.5);stage.rotation.set(pit,yaw,0);
  /* the resting shape of the lines shifts with the pointer and flows as you scroll, so the whole sheet answers you */
  U.uFlow.value.set(yaw*4.5,away*1.4-pit*4);
  lx+=(-.5+1.1*nx-lx)*Math.min(1,dt*3);ly+=(.6+.5*ny-ly)*Math.min(1,dt*3);const n=Math.hypot(lx,ly)||1,tp=sun.target.position;
  sun.position.set(tp.x+lx/n*SIN*2400,tp.y+ly/n*SIN*2400,COS*2400);
  renderer.render(scene,camera);return true};

 return{layout,frame,drop,
  setActive(on){active=on;if(on){t0=performance.now();busy=t0+5000;idleAt=t0+2600}},
  setInk(c){cInk.set(c);U.uInk.value.copy(cInk);mFace.color.copy(cInk);mSide.color.copy(cInk).multiplyScalar(.8);busy=performance.now()+800},
  /* when the page opens: the letters grow, and a ring starts under the words */
  hello(){born=performance.now();const o=L[Math.floor(L.length*.62)];setTimeout(()=>drop(o.x,o.y+F*.3,-18*reach,20+34*reach),700);
   /* and a breath of wind crosses the sheet from the left */
   setTimeout(()=>{if(!h)return;const i0=Math.max(1,Math.round((-W/2-x0)/cell));for(let j=1;j<rows-1;j++){const v=9*reach*(.6+.4*Math.sin(j*cell*.017));h[j*cols+i0]+=v;h[j*cols+i0+1]+=v*.6}busy=performance.now()+7000},250)},
  /* for tests: run the wave ahead by n steps, then draw once; and read one pixel of the sheet */
  warp(n){born=-1e6;return frame(performance.now(),n)},
  pixel(){const gl=renderer.getContext(),b=new Uint8Array(4);renderer.render(scene,camera);gl.readPixels(4,gl.drawingBufferHeight-4,1,1,gl.RGBA,gl.UNSIGNED_BYTE,b);return[...b]}}}
