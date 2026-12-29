/** @type {any} */
let pack;
{
const S='dhaar',U='/themes/dhaar/';
const TEA='#7a3414',FOAM='#e6b27c';
// ---- small painted things (svg) ----
const svg=(vb,x,c='')=>`<svg class="${c}" viewBox="${vb}" fill="none" aria-hidden="true">${x}</svg>`;
let uid=0;
/* cutting glass, 44 x 60, standing at 0,0. The tea is a rect that rides inside a clip. */
const cup=(k='')=>{const i=`${S}-c${uid++}`;return`<clipPath id="${i}"><path d="M5 7 40 6.500 35.500 56 10 56.500Z"/></clipPath><g clip-path="url(#${i})"><g class="dh-lvl ${k}"><path fill="${TEA}" d="M-2 12.500C10 11 30 14 47 12V72H-2Z"/><path fill="${FOAM}" d="M-2 9.500C12 8 30 11 47 8.800V13C32 14.500 14 12 -2 13.500Z"/></g></g><path class="dh-ink" d="M1 4.500C8 2 34 1.500 43.500 4.200 44.300 6 43 7.500 41.500 7.800 41 25 38.500 43 37 57.500 33 60.500 13 61 8.500 58 6 41 4 25 3 8 1.500 7.500.5 6 1 4.500ZM5.600 8.300C7 25 9 42 11 55.600 17 57.200 29 57 34.800 55.300 36.500 40 38.500 24 39.300 8.100 28 9.400 15 9.300 5.600 8.300ZM13.200 12.500C14.200 27 15.600 40 17.400 52L20 51.800C18.400 40 17.400 26 16.600 12.700Z" fill-rule="evenodd"/>`};
/* steel tumbler, same footprint */
const steel=()=>`<path fill="#c9ccd5" d="M2.500 6C14 8 31 8 42 6 41 24 38.500 42 36.500 58 28 60.500 16 60.500 8.500 58 6 41 3.600 24 2.500 6Z"/><path fill="#767e92" d="M27 8.500 35 8 31 58.500 25 59.200Z"/><path fill="#2b2838" d="M11.500 9 15.500 9.300 18 59.200 14.600 59Z"/><path fill="#fffdf6" d="M19 9.500 25 9.500 23.800 59 20.500 59ZM.5 4C10 .8 34 .8 44 3.800 44.600 6 43.400 7.300 41.500 7.700 30 9.600 14 9.600 3 7.800 1 7.300 0 6 .5 4Z"/><path fill="#4b4a5c" d="M5 4.900C15 3 30 3 39.500 4.900 30 6.800 14 6.800 5 4.900Z"/>`;
/* tea handed from one vessel to the other and back */
const juggle=k=>`<g class="dh-j ${k}"><path class="dh-s1" fill="${TEA}" d="M-2.600 0C2 0 2.400 2 2.200 10 1.600 40 2.600 70 1.600 100L-1.400 100C-2.400 70-.8 40-2.600 0Z"/><path class="dh-s2" fill="${TEA}" d="M2.600 0C-2 0-2.400 2-2.200 10-1.600 40-2.600 70-1.600 100L1.400 100C2.400 70 .8 40 2.600 0Z"/><g class="dh-a"><g class="dh-at"><g transform="translate(-22 -30)">${steel()}</g></g></g><g class="dh-b"><g class="dh-bt"><g transform="translate(-22 -30)">${cup('dh-jl')}</g></g></g></g>`;
const small=()=>svg('-46 -78 92 112',juggle('dh-near'));
const chai=()=>svg('0 0 44 60',cup());
// ---- the arc ----
const VS=`attribute vec2 p;attribute vec3 q;varying vec3 z;uniform vec2 r;void main(){z=vec3(q.x,q.y*q.z,q.z);gl_Position=vec4(p.x/r.x*2.-1.,1.-p.y/r.y*2.,0.,1.);}`;
const FS=`precision highp float;varying vec3 z;uniform sampler2D m;uniform float h,l,f,n;
float N(float x){float i=floor(x),k=fract(x);k=k*k*(3.-2.*k);return mix(fract(sin(i*91.7)*437.5),fract(sin((i+1.)*91.7)*437.5),k);}
void main(){vec2 t=vec2(z.x,z.y/z.z);float rag=N(t.y*34.)*.55+N(t.y*110.)*.3+abs(t.y-.5)*.5;
 float H=h*1.3-rag*.24,T=l*1.34-.3+rag*.26;
 vec4 c=texture2D(m,vec2(clamp(t.x+f,.004,.996),t.y));
 float o=abs(t.y-.5)*2.;float a=c.a*smoothstep(0.,.004,t.x-.004-.075*o*o-.006*N(t.y*60.))*smoothstep(H,H-.006,t.x)*smoothstep(T,T+.02,t.x);
 vec3 A=mix(vec3(.90,.65,.37),vec3(.98,.75,.48),n),B=mix(vec3(.62,.29,.10),vec3(.80,.42,.17),n),C=mix(vec3(.42,.16,.05),vec3(.60,.27,.09),n),D=mix(vec3(.22,.07,.03),vec3(.33,.11,.05),n);
 float g=c.r;vec3 k=g<.33?mix(A,B,g/.33):g<.66?mix(B,C,(g-.33)/.33):mix(C,D,(g-.66)/.34);
 gl_FragColor=vec4(k*a,a);}`;
const N=180;
function ribbon(cv){
 const o={premultipliedAlpha:true,antialias:true,alpha:true},g2=cv.getContext('webgl2',o),gl=g2||cv.getContext('webgl',o);if(!gl)return null;
 const sh=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);return o},pr=gl.createProgram();
 gl.attachShader(pr,sh(gl.VERTEX_SHADER,VS));gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,FS));gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))return null;gl.useProgram(pr);
 const u=k=>gl.getUniformLocation(pr,k),b=gl.createBuffer(),D=new Float32Array((N+1)*10);gl.bindBuffer(gl.ARRAY_BUFFER,b);
 [['p',0,2],['q',8,3]].forEach(([k,o,n])=>{const a=gl.getAttribLocation(pr,k);gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,n,gl.FLOAT,false,20,o)});
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);let ready=false;
 const L={h:u('h'),l:u('l'),f:u('f'),n:u('n'),r:u('r')};
 return{get ready(){return ready},
  load(img){gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);for(const[a,v]of[[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR]])gl.texParameteri(gl.TEXTURE_2D,a,v);if(g2){gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);const x=gl.getExtension('EXT_texture_filter_anisotropic');x&&gl.texParameteri(gl.TEXTURE_2D,x.TEXTURE_MAX_ANISOTROPY_EXT,4)}ready=true},
  shape(P,hw,W,H){ // P: three points of the throw; a thrown thing falls on a parabola, which is one quadratic curve
   const B=(t,k)=>(1-t)**2*P[0][k]+2*t*(1-t)*P[1][k]+t*t*P[2][k],pt=[],len=[0];for(let i=0;i<=600;i++){pt.push([B(i/600,0),B(i/600,1)]);if(i)len.push(len[i-1]+Math.hypot(pt[i][0]-pt[i-1][0],pt[i][1]-pt[i-1][1]))}
   let j=0;for(let i=0;i<=N;i++){const s=i/N*len[600];while(j<599&&len[j+1]<s)j++;const t=(j+(s-len[j])/(len[j+1]-len[j]))/600,x=B(t,0),y=B(t,1);let dx=2*(1-t)*(P[1][0]-P[0][0])+2*t*(P[2][0]-P[1][0]),dy=2*(1-t)*(P[1][1]-P[0][1])+2*t*(P[2][1]-P[1][1]);const m=Math.hypot(dx,dy);dx/=m;dy/=m;
    const q=Math.min(1,i/N/.2),z=hw*(.7+.3*q*q*(3-2*q));D.set([x+dy*z,y-dx*z,i/N,0,z/hw,x-dy*z,y+dx*z,i/N,1,z/hw],i*10)}
   gl.bufferData(gl.ARRAY_BUFFER,D,gl.DYNAMIC_DRAW);const d=Math.min(devicePixelRatio||1,2),w=Math.round(W*d),h=Math.round(H*d);if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}gl.viewport(0,0,w,h);gl.uniform2f(L.r,W,H)},
  draw(list,n){gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);if(!ready)return;gl.uniform1f(L.n,n);for(const p of list){gl.uniform1f(L.h,p.h);gl.uniform1f(L.l,p.t);gl.uniform1f(L.f,(1-p.h)*.22-p.t*.3);gl.drawArrays(gl.TRIANGLE_STRIP,0,(N+1)*2)}},
  free(){gl.getExtension('WEBGL_lose_context')?.loseContext()}}}
const stage=()=>`<div class="dh-ground"><i></i></div><div class="dh-bulb"><div><i></i><img src="${U}bulb.webp" alt=""></div></div>
 <img class="dh-high" src="${U}high.webp" alt=""><canvas class="dh-arc"></canvas><img class="dh-low" src="${U}low.webp" alt="">
 <div class="dh-foot"><i class="dh-line">${svg('0 0 10 1000',`<path fill="${TEA}" d="M2 0 8 0C7 140 8.500 300 6.600 480 5.800 640 7.400 820 6.200 1000L3.400 1000C4.200 800 2.600 640 3.300 470 3.600 300 1.500 150 2 0Z"/>`).replace('<svg','<svg preserveAspectRatio="none"')}</i><div class="dh-still">${chai()}</div><div class="dh-play">${svg('-60 -170 120 200',juggle('dh-far'))}</div></div>`;
pack=({mark:()=>svg('0 0 30 30',`<path fill="#7a2a1c" d="M15.600 5.500C17 5.200 18 6 18.700 7.300L27.600 23.500C28.600 25.600 27.500 27.200 25.200 27.300 18.500 27.900 11 27.900 4.900 27.300 2.500 27.100 1.600 25.400 2.700 23.400L12.600 7.400C13.400 6.200 14.300 5.700 15.600 5.500Z"/><path fill="#f0b27a" d="M14.200 1.200C22.500 2.200 21 11.500 18.200 16 16 19.600 13 21.300 11.600 24.600L8.800 24.300C9.500 20.200 13 17.600 14.800 14.200 16.800 10.300 17.300 5.200 13.600 4.200Z"/>`),
 think:small,
 tool:n=>n==='search'?svg('0 0 28 28',`<path fill="${TEA}" d="M14 3.200C21 3 25.200 8 24.900 14.200 24.600 20.600 20 25 13.700 24.800 7.400 24.600 3 20 3.200 13.700 3.400 7.600 8 3.400 14 3.200Z"/><g class="dh-rip" stroke="${FOAM}" stroke-width="1.700" stroke-linecap="round"><path pathLength="1" d="M14 11.600C16.600 11.500 16.700 16 13.900 16.100 11.200 16 11.400 11.700 14 11.600Z"/><path pathLength="1" d="M14.200 7.400C22.500 7.500 22.300 20.700 13.800 20.600 5.500 20.400 5.800 7.500 14.200 7.400Z"/></g>`):chai().replace('</svg>',`<path fill="${FOAM}" d="M24 22 33 21.600 33 24 24 24.400ZM27.500 32 32.300 31.800 32.200 34 27.500 34.300ZM23 42 31.500 41.600 31.300 44 23 44.400Z"/></svg>`),
 icons:[chai(),
  svg('0 0 28 28',`<path class="dh-ink2" d="M8.500 2 12 2.600C10.800 8 9.200 13 7 18.200L4.400 17.300C6.400 12 7.700 7 8.500 2ZM16 1.500 19.400 2.200C18.100 9 16.300 14.600 13.800 20.400L11.200 19.400C13.500 13.500 15 8 16 1.500ZM23 4 26 4.700C25 9 23.500 13 21.600 17L19.200 16C21 12 22.200 8.200 23 4Z"/><path fill="${TEA}" class="dh-t" d="M2 24.300C7 21.800 20 21.600 26 23.600 27 25 25.500 26 24 26.200 17 27.300 9 27.300 3.500 26.300 1.500 26 1 25 2 24.300Z"/>`),
  svg('0 0 28 28',`<path class="dh-ink2" d="M9.800 6 12 8.300C9.500 10 7.600 11.800 5.900 14 8 16 10 17.900 12.300 19.500L10.300 22C7 19.800 4.200 17.200 2 14.300 4 11 6.600 8.300 9.800 6ZM18.200 6C21.500 8 24.200 10.800 26.200 13.800 24 17 21.400 19.900 18 22L16 19.600C18.400 18 20.400 16 22.200 13.900 20.500 11.800 18.500 9.900 16.200 8.400Z"/>`)],
 stage,
 side:()=>'',
 mount({app,stage,reduced}){
  const $=s=>stage.querySelector(s),cv=$('.dh-arc'),R=ribbon(cv),hi=$('.dh-high'),lo=$('.dh-low'),bulb=$('.dh-bulb');
  let list=[],raf=0,night=app.dataset.mode==='night'?1:0,last=0,dead=false,poll=0,view=app.dataset.view;
  const im=new Image();
  function layout(){const W=stage.clientWidth,H=stage.clientHeight;if(!W||!H)return;const ph=W<760;
// T: where the greeting begins. The high hand and the arc keep above it.
   const vw=innerWidth,fs=vw>760&&innerHeight<=760?44:Math.max(43,Math.min(88,vw*.06)),T=Math.max(150,H-(vw>760?284:270)-2*fs);
   const s1=ph?Math.min(W*1.12,T*1.09):Math.min(H*.86,W*.66),s2=ph?s1*.86:Math.min(H*.80,W*.60);
   const M=ph?[W*.41,T*.30]:[Math.max(s1*.52,W*.27),Math.min(H*.235,T*.58)],G=ph?[W*.735,T*.60]:[Math.min(W*.785,W-s2*.36),H*.60];
   hi.style.cssText=`width:${s1}px;height:${s1}px;left:${M[0]-s1*.812}px;top:${M[1]-s1*.775}px`;lo.style.cssText=`width:${s2}px;height:${s2}px;left:${G[0]-s2*.314}px;top:${G[1]-s2*.163}px`;
   if(M[1]-s1*.775>0)hi.style.top=0;
   const a=[M[0]-s1*.035,M[1]+s1*.036],b=[G[0]-s2*.004,G[1]+s2*.12],dx=b[0]-a[0];
   R?.shape([a,[a[0]+dx*.92,a[1]-(b[1]-a[1])*(ph?.12:.16)],b],ph?Math.min(W*.215,T*.2):Math.min(H*.205,W*.15),W,H);
   const m=W>=1040;stage.dataset.foot=m?'margin':'strip';stage.style.setProperty('--foot-x',(W-816)/4+'px');paint()}
  const paint=()=>R?.draw(list,night);
  const out=x=>1-(1-x)**2.2,io=x=>x<.5?2*x*x:1-(2-2*x)**2/2;
  function tick(now){raf=0;const dt=Math.min(50,now-last||16);last=now;let busy=false;
   for(const p of list){if(p.wait>0){p.wait-=dt;busy=true;continue}
    if(p.a<1){p.a=Math.min(1,p.a+dt/950);p.h=out(p.a);busy=true}
    if(p.go&&p.t<1){p.b=Math.min(1,p.b+dt/1000);p.t=io(p.b);busy=true}}
   list=list.filter(p=>p.t<1);const to=app.dataset.mode==='night'?1:0;if(night!==to){night+=Math.sign(to-night)*Math.min(Math.abs(to-night),dt/700);busy=true}
   paint();if(busy&&!dead)raf=requestAnimationFrame(tick)}
  const wake=()=>{if(!raf&&!dead){last=performance.now();raf=requestAnimationFrame(tick)}};
  const pour=w=>{if(reduced()||!R){list=[{a:1,h:1,b:0,t:0}];paint();return}list.push({a:0,h:0,b:0,t:0,wait:w});wake()};
  const drain=()=>{if(reduced()){list=[];paint();return}list=list.filter(p=>!(p.wait>0));list.forEach(p=>p.go=true);wake()};
  im.onload=()=>{if(dead)return;R?.load(im);layout();if(view==='home'&&!list.length)pour(250)};im.src=U+'pour.webp';
  const ro=new ResizeObserver(layout);ro.observe(stage);layout();
  // the small glass fills as the answer is written
  const level=v=>stage.style.setProperty('--lvl',(1-v)*46+'px');
  function follow(now){clearInterval(poll);if(now.view!=='chat')return level(.1);
   if(now.phase==='write'){const t0=performance.now(),f=()=>level(.92*(1-Math.exp((t0-performance.now())/5000)));f();poll=setInterval(f,500)}
   else level(now.phase==='idle'?1:.12)}
  follow({view,phase:app.dataset.phase});
  return{change(now,prev){if(now.view!==view){view=now.view;view==='home'?(im.complete&&pour(520)):drain()}
    if(now.mode!==prev.mode)reduced()?(night=now.mode==='night'?1:0,paint()):wake();follow(now)},
   destroy(){dead=true;cancelAnimationFrame(raf);clearInterval(poll);ro.disconnect();R?.free();delete stage.dataset.foot;stage.style.removeProperty('--foot-x');stage.style.removeProperty('--lvl')}}}
});
}
export default pack;
