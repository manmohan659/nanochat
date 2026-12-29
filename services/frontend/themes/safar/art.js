/** @type {any} */
let pack;
{
const BASE='/themes/safar/',U=n=>BASE+n+'.webp';
const PLACES=['Jaisalmer','Alappuzha','Kolaghat','Ghum'],KEYS=['thar','south','east','north'];
const SKY={day:['#F6CC5E','#C2E6D3','#56639A','#F3D0D2'],night:['#3A2350','#0F3A42','#1C2246','#1B2A5C']};
const RW={far:1200,mid:1600,near:2000,fg:2700};
/* name: [x, y, width, height] of the painted sheet, in world units, rail at 0 */
const SHEET={far:[-1010,-430,1560,446],mid:[-1320,-275,2080,300],near:[-1450,-14,8000,214],fort:[-272,-272,584,232],boat:[-246,-126,476,196],egret:[-108,-256,252,264],dune:[-900,-60,1500,290],palm:[-70,-575,500,790],tea:[-1000,40,1600,170],cloud:[-1500,-760,2200,752],train:[-3,-43,280,44]};
const IMG={};
const load=n=>IMG[n]||(IMG[n]=new Promise(ok=>{const i=new Image;i.onload=()=>{i.decode?.().catch(()=>{}).then(()=>{IMG[n].im=i;ok(i)})};i.onerror=()=>ok(null);i.src=U(n)}));
const mem={r:null};
const readR=()=>{if(mem.r==null){try{mem.r=+(localStorage.getItem('safar-region')||0)%4||0}catch{mem.r=0}}return mem.r};
const saveR=r=>{mem.r=((r%4)+4)%4;try{localStorage.setItem('safar-region',mem.r)}catch{}};
const mix=(a,b,t)=>a+(b-a)*t,cl=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)),smooth=t=>{t=cl(t);return t*t*(3-2*t)};

/* a value that eases to rest from whatever speed it already has, so any move can be interrupted */
class Ease{constructor(x){this.x=x;this.v=0;this.on=false}
 set(x){this.x=x;this.v=0;this.on=false}
 go(to,T,now){this.a=this.x;this.b=to;this.T=T;this.u=this.v*T;this.t0=now;this.on=true}
 step(now){if(!this.on)return;const t=(now-this.t0)/this.T;if(t>=1){this.set(this.b);return}if(t<=0)return;const D=this.b-this.a,u=this.u,t2=t*t,t3=t2*t;
  this.x=this.a+u*t+(10*D-6*u)*t3+(8*u-15*D)*t3*t+(6*D-3*u)*t3*t2;this.v=(u+3*(10*D-6*u)*t2+4*(8*u-15*D)*t3+5*(6*D-3*u)*t2*t2)/this.T}}

function mount({app,stage,side,reduced}){
 const cv=stage.querySelector('canvas'),g=cv.getContext('2d'),st={view:'home',phase:'idle',mode:app.dataset.mode};
 let W=0,H=0,dpr=1,raf=0,dead=false,last=0,vel=0,want=0,strip={},signal=null,halt=null,tr=null,skyT={};
 const cam=new Ease(readR()),z=new Ease(0),night=new Ease(st.mode==='night'?1:0),tx=new Ease(0),lamps=new Ease(night.x);
 const names=Object.keys(SHEET),need=m=>Promise.all([...names.map(n=>load(n+'-'+m)),load('seam'),load('wash')]);
 const im=n=>IMG[n]?.im;
 const region=()=>((Math.round(cam.x)%4)+4)%4;
 const mark=()=>{const k=KEYS[region()];if(app.dataset.region!==k)app.dataset.region=k;const i=k==='east'&&z.x<.42?'pale':'dark';if(app.dataset.ink!==i)app.dataset.ink=i};
 function size(){const r=stage.getBoundingClientRect();if(!r.width)return;W=r.width;H=r.height;dpr=Math.min(devicePixelRatio||1,2);cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);strip={};if(!tx.on)tx.set(noseHome());draw()}
 const phone=()=>W<620;
 const homeS=()=>phone()?cl(H/1270,.5,.72):cl(Math.max(Math.min(H/850,(H-330)/430),W/1960),.5,1.4);
 const noseHome=()=>phone()?W*.5:W*.74-300*homeS();
 const noseAt=f=>phone()?W*(.2+f*.72):W*(.16+f*.74);
 const stripS=()=>phone()?.14:.17,trainStrip=()=>phone()?.3:.36,railH=()=>phone()?H-22:H-25;
 const geo=()=>{const e=z.x,S=homeS(),s1=Math.exp(mix(Math.log(S),Math.log(stripS()),e));return{s:Math.exp(mix(Math.log(S),Math.log(stripS()),e)),t:Math.exp(mix(Math.log(S),Math.log(trainStrip()),e)),ax:W*mix(phone()?.56:.74,.56,e),ty:H-s1*mix(170,(H-railH())/stripS(),e),e}};
 /* at a stop the neighbours wait just outside the frame, whatever its shape; pulled back, all stand at one spacing */
 const gap=(n,G)=>{const v=W/homeS(),l=phone()?v*.56:v*.74,q=v-l,h=n==='far'?Math.max(1200,l+480,q+1020):n==='mid'?Math.max(1600,l+770,q+1330):RW[n];return mix(h,n==='fg'?h:RW.near,G.e)};
 const both=(fn)=>{const n=night.x;if(n<1){fn('day'[0]);}if(n>0){const a=g.globalAlpha;g.globalAlpha=a*n;fn('n');g.globalAlpha=a}};
 /* one endless sheet; as the view pulls back, every sheet is let out to the same length so regions stay together */
 function sheet(c,n,m,G,camx){const i=im(n+'-'+m);if(!i)return;const[x,y,w,h]=SHEET[n],k=G.s*mix(1,RW.near/RW[n],G.e),per=w*k;let X=G.ax+x*k-camx*RW[n]*k;X-=Math.ceil(X/per)*per;const Y=G.ty+y*G.s,HH=h*G.s;
  for(;X<G.w;X+=per){const a=Math.max(0,-X)/per*i.width,b=Math.min(per,G.w-X)/per*i.width;if(b-a>1)c.drawImage(i,a,0,b-a,i.height,X+a/i.width*per,Y,(b-a)/i.width*per+.5,HH)}}
 function slots(c,n,m,order,G,camx){const i=im(n+'-'+m);if(!i)return;const[x,y,w,h]=SHEET[n],k=G.s*mix(1,RW.near/RW[n],G.e),sp=gap(n,G)*G.s,sw=i.width/4;
  for(const r of order){let d=((r-camx)%4+4)%4;if(d>2)d-=4;for(const q of[-4,0,4]){const X=G.ax+(d+q)*sp+x*k;if(X<G.w&&X+w*k>0)c.drawImage(i,r*sw,0,sw,i.height,X,G.ty+y*G.s,w*k,h*G.s)}}}
 function piece(c,n,m,r,layer,G,camx,dx=0,dy=0,k=1){const i=im(n+'-'+m);if(!i)return;const[x,y,w,h]=SHEET[n],rk=gap(layer,G)*G.s;
  let d=((r-camx)%4+4)%4;if(d>2)d-=4;for(const q of G.e>.2?[-4,0,4]:[0]){const X=G.ax+(d+q)*rk+dx*G.s+x*G.s*k,Y=G.ty+dy*G.s+y*G.s*k,w2=w*G.s*k;if(X<G.w&&X+w2>0)c.drawImage(i,X,Y,w2,h*G.s*k)}}
 function tinted(color){if(skyT[color])return skyT[color];const s=im('seam');if(!s)return null;const c=document.createElement('canvas');c.width=s.width;c.height=s.height;const x=c.getContext('2d');x.drawImage(s,0,0);x.globalCompositeOperation='source-in';x.fillStyle=color;x.fillRect(0,0,c.width,c.height);return skyT[color]=c}
 function sky(G){const a=1-smooth(G.e*1.5);if(a<=0)return;const f=((cam.x%4)+4)%4,r=Math.floor(f+1e-6)%4,t=cl(f-Math.floor(f+1e-6)),h=G.ty+30,mw=Math.max(430,W*.42);g.globalAlpha=a;
  const sx=mix(W+20,-mw-20,smooth((t-.08)/.84));
  for(const[m,al]of[['day',night.x<1?1:0],['night',night.x]]){if(!al)continue;g.globalAlpha=a*al;g.fillStyle=SKY[m][r];g.fillRect(0,0,W,H);if(t>.001){const c=SKY[m][(r+1)%4],k=tinted(c);if(k){g.drawImage(k,sx,0,mw,H);g.fillStyle=c;if(sx+mw<W)g.fillRect(sx+mw-1,0,W,H)}}}
  if(night.x>0){const y=mix(H*.62,H*(phone()?.036:.15),smooth(night.x)),R=phone()?15:30*homeS();g.globalAlpha=a*smooth(night.x*1.4);g.fillStyle='#EADFCB';g.beginPath();const X=W*(phone()?.62:.905);for(let i=0;i<=40;i++){const q=i/40*6.2832,rr=R*(1+.006*Math.sin(q*3+1)+.006*Math.sin(q*5));g.lineTo(X+rr*Math.cos(q),y+rr*Math.sin(q))}g.fill();g.globalAlpha*=.16;g.fillStyle='#7C6E8E';for(const[a1,b1,c1,d1]of[[-.3,-.2,.34,.2],[.25,.3,.28,.16],[.2,-.42,.16,.1]]){g.beginPath();g.ellipse(X+a1*R,y+b1*R,c1*R,d1*R,.4,0,7);g.fill()}}
  const w=im('wash');if(w){g.globalAlpha=a*(1-.55*night.x);const ww=Math.max(1900,W*1.05);let X=-((cam.x*620)%ww+ww)%ww;for(;X<W;X+=ww)g.drawImage(w,X,0,ww,H)}
  /* the monsoon cloud belongs to the sky */
  let d=((2-cam.x)%4+4)%4;if(d>2)d-=4;const ca=1-smooth((Math.abs(d)-.4)/.45);if(ca>0){const S=G.s,[x,y,cw,ch]=SHEET.cloud,X=G.ax+d*1900*homeS()+(x-20)*S*1.02;g.globalAlpha=a*ca;both(m=>{const i=im('cloud-'+m);if(i)g.drawImage(i,X,G.ty+(y+8)*S*1.02,cw*S*1.02,ch*S*1.02)})}
  g.globalAlpha=1}
 function board(G,x,name,al){const S=G.s,px=x;if(al<=0)return;g.globalAlpha=al;const n=night.x,w=108*S,h=31*S,y=G.ty-50*S;g.fillStyle=n>.5?'#2B2740':'#4A3A4A';g.fillRect(px-w*.36,y+h-1,4*S,G.ty-y-h+3*S);g.fillRect(px+w*.36-4*S,y+h-1,4*S,G.ty-y-h+3*S);g.fillStyle=n>.5?'#C79A3E':'#FFD43B';g.beginPath();g.moveTo(px-w/2,y+.6*S);g.lineTo(px+w/2+.6*S,y);g.lineTo(px+w/2,y+h);g.lineTo(px-w/2-.5*S,y+h-.7*S);g.fill();g.fillStyle='#1E1B2E';g.font=`700 ${16*S}px Laila,serif`;g.textAlign='center';g.textBaseline='middle';g.fillText(name,px,y+h*.54,w*.9);g.globalAlpha=1}
 function trainAt(nose,G,cars){const k=G.t;both(m=>{const i=im('train-'+m);if(!i)return;const u=i.width/280,L=(sx,sw,X,w)=>g.drawImage(i,sx*u,0,sw*u,i.height,X,G.ty-43*k,w,44*k);
   L(139,140,nose-138*k,140*k);for(let c=0;c<cars;c++){const X=nose-(138+(c+1)*134)*k;if(X<W&&X+140*k>0)L(0,136.5,X-2*k,136.5*k)}});
  if(lamps.x>0){const al=g.globalAlpha,lit=lamps.x*(cars+1.6);g.fillStyle='#FFD27A';for(let c=0;c<cars;c++){const X=nose-(138+(c+1)*134)*k;for(let w=0;w<9;w++){const o=cl(lit-c-(8-w)*.09-.3,0,1);if(o<=0)continue;if((c*5+w*3)%11===4)continue;g.globalAlpha=al*o;g.fillRect(X+(19+w*11)*k,G.ty-27*k,8*k,8.2*k)}}
   g.globalAlpha=al*cl(lit*2);g.fillRect(nose-9.5*k,G.ty-20.5*k,5*k,3.6*k);
   /* light on the ground, one flat pale stroke for each coach */
   const f4=((cam.x%4)+4)%4,wet=cl(1.6-Math.abs(f4-1.5)*1.2);g.globalAlpha=al*.4*lamps.x*(1-G.e)*wet;for(let c=0;c<cars;c++){const X=nose-(138+(c+1)*134)*k;for(let q=0;q<4;q++)g.fillRect(X+(22+q*5)*k,G.ty+(13+q*6.5)*k,(92-q*13)*k,1.5*k)}g.globalAlpha=al}}
 /* chat: the whole country drawn once, small, then slid along under the train */
 function stripFor(m){const key=m;if(strip[key])return strip[key];if(!names.every(n=>im(n+'-'+m)))return null;const G={s:stripS(),e:1,ax:0,ty:92},P=4*RW.near*G.s,c=document.createElement('canvas');G.w=P;c.width=Math.round(P*dpr);c.height=Math.round(120*dpr);const x=c.getContext('2d');x.scale(dpr,dpr);x.imageSmoothingQuality='high';land(x,m,G,0);return strip[key]={c,P}}
 function land(c,m,G,camx){slots(c,'far',m,[2,1,3,0],G,camx);slots(c,'mid',m,[2,3,1,0],G,camx);piece(c,'fort',m,0,'mid',G,camx);sheet(c,'near',m,G,camx)}
 function near2(c,m,G,camx,a){const o=c.globalAlpha;c.globalAlpha=o*(a??1);piece(c,'boat',m,1,'near',G,camx,-70,112,.95);c.globalAlpha=o*cl(1-G.e*2.2);if(c.globalAlpha>0){const p=phone();piece(c,'dune',m,0,'fg',G,camx);piece(c,'palm',m,1,'fg',G,camx,p?110:0,p?150:0);piece(c,'egret',m,2,'fg',G,camx,20,150,1.12);piece(c,'tea',m,3,'fg',G,camx)}c.globalAlpha=o}
 const wx=(x,G)=>G.ax+(x-cam.x)*RW.near*G.s;
 function lamp(G){if(!signal||signal.a.x<=0)return;const x=wx(signal.at,G),k=G.t*1.15,y=G.ty;g.globalAlpha=signal.a.x*cl(G.e*3-2);g.fillStyle=night.x>.5?'#6C6A86':'#33304A';g.fillRect(x-1,y-44*k,Math.max(1.6,3*k),44*k);g.beginPath();g.roundRect(x-5*k,y-62*k,13*k,25*k,3*k);g.fill();const go=signal.go;g.fillStyle=go?'#3FBF7F':'#F0443E';g.beginPath();g.arc(x+1.5*k,y-(go?43.5:55.5)*k,4.6*k,0,7);g.fill();g.globalAlpha=1}
 function station(G){if(!halt)return;const x=wx(halt.at,G),k=G.t,a=halt.a.x*cl(G.e*3-2);if(a<=0||x<-300||x>W+300)return;g.globalAlpha=a;const n=night.x>.5;g.fillStyle=n?'#6A6890':'#CFC4C6';g.fillRect(x-40*k,G.ty-4*k,150*k,5*k);g.fillStyle=n?'#2B2740':'#4A3A4A';g.fillRect(x+30*k,G.ty-30*k,3*k,28*k);g.fillRect(x+76*k,G.ty-30*k,3*k,28*k);g.fillStyle=n?'#E0AE48':'#FFCB2E';g.fillRect(x+22*k,G.ty-52*k,66*k,25*k);g.fillStyle='#1E1B2E';g.fillRect(x+31*k,G.ty-42.500*k,48*k,5*k);g.globalAlpha=1}
 function draw(){if(!W||dead)return;const G=geo();G.w=W;g.setTransform(dpr,0,0,dpr,0,0);g.globalAlpha=1;g.imageSmoothingQuality='medium';
  const flat=z.x>=1;g.clearRect(0,0,W,H);
  if(flat){const d=stripFor('d'),n=night.x>0?stripFor('n'):null,P=(d||n)?.P;if(P){both(m=>{const s=m==='d'?d:n;if(!s)return;let X=(G.ax-cam.x*RW.near*G.s)%P;if(X>0)X-=P;for(;X<W;X+=P)g.drawImage(s.c,X,G.ty-92,P,120)})}}
  else{sky(G);both(m=>land(g,m,G,cam.x));if(G.e<.5&&!phone())for(let r=0;r<4;r++){let d=((r-cam.x)%4+4)%4;if(d>2)d-=4;const x=G.ax+d*RW.near*G.s-232*G.s;if(x>-200&&x<W+200)board(G,x,PLACES[r],1-smooth(G.e*2.2))}}
  station(G);lamp(G);trainAt(tx.x,G,phone()?3:6);
  if(flat)both(m=>piece(g,'boat',m,1,'near',G,cam.x,-70,112,.95));else both(m=>near2(g,m,G,cam.x));
 }
 function tick(now){raf=0;if(dead||document.hidden)return;const dt=Math.min(.05,(now-last)/1000||0);last=now;
  for(const e of[cam,z,night,tx,lamps,signal?.a,halt?.a])e?.step(now);
  if(!cam.on){vel+=(want-vel)*(1-Math.exp(-dt*2.6));if(!want&&Math.abs(vel)<.0015)vel=0;cam.x+=vel*dt;cam.v=vel/1000}else vel=cam.v*1000;
  mark();draw();
  if(cam.on||z.on||night.on||tx.on||lamps.on||signal?.a.on||halt?.a.on||vel||want)kick()}
 function kick(){if(!raf&&!dead&&!document.hidden){raf=requestAnimationFrame(tick)}}
 const start=()=>{if(!raf)last=performance.now();kick()};
 const vis=()=>{if(!document.hidden){last=performance.now();kick()}};document.addEventListener('visibilitychange',vis);
 const ro=new ResizeObserver(size);ro.observe(stage);
 const toStation=(T,dist,f,now)=>{const G={ax:W*.56,s:stripS()},c=cam.x+dist;cam.go(c,T,now);tx.go(noseAt(f),T,now);vel=want=0;halt={at:c+(noseAt(f)-G.ax-75*trainStrip())/(RW.near*G.s),a:halt?.a||new Ease(0)};halt.a.go(1,500,now)};
 function change(now,prev){Object.assign(st,now);const t=performance.now(),still=reduced();
  const dn=now.mode==='night'?1:0;if(now.mode!==prev.mode){if(dn&&!im('train-n'))need('n').then(()=>{strip={};draw()});if(still){night.set(dn);lamps.set(dn)}else{night.go(dn,1300,t);lamps.go(dn,dn?2100:900,t)}}
  const S={ax:W*.56,s:stripS()};
  if(now.view==='home'&&prev.view==='chat'){const to=Math.max(Math.ceil(cam.x+.4),Math.floor(cam.x)+1);saveR(to);want=0;signal&&signal.a.go(0,200,t);
   if(still){cam.set(to);z.set(0);tx.set(noseHome());vel=0;halt=null}else{cam.go(to,2050,t);z.go(0,1500,t);tx.go(noseHome(),1900,t)}}
  else if(now.view==='chat'&&(prev.view!=='chat'||now.chat!==prev.chat||(now.phase==='idle'&&prev.phase!=='idle'&&!document.querySelector('.reply')?.children.length))){want=0;if(signal)signal.a.go(0,200,t);
   if(still){z.set(1);tx.set(noseAt(.5));vel=0;halt={at:cam.x+(noseAt(.5)-S.ax-75*trainStrip())/(RW.near*S.s),a:new Ease(1)}}
   else{if(prev.view!=='chat')z.go(1,1400,t);toStation(prev.view!=='chat'?1500:1700,prev.view!=='chat'?.06:.5,.3,t)}}
  else if(now.view==='chat'&&now.phase!==prev.phase&&!still){
   if(now.phase==='think'){cam.on=false;want=.17;tx.go(noseAt(.5),4200,t)}
   if(now.phase==='tool'){const c=cam.x+.10;cam.go(c,1000,t);tx.go(noseAt(.56),1000,t);want=0;signal={at:c+(noseAt(.56)+13-S.ax)/(RW.near*S.s),go:false,a:new Ease(0)};signal.a.go(1,350,t)}
   if(now.phase==='write'){if(signal)signal.go=true;cam.on=false;want=.045;tx.go(noseAt(.82),16000,t)}
   if(now.phase==='idle')toStation(2000,.13,.9,t)}
  if(still){mark();draw()}else start()}
 mark();need(st.mode==='night'?'n':'d').then(()=>{if(dead)return;size();
  if(!reduced()&&z.x===0&&!cam.on){const to=cam.x;cam.set(to-.16);cam.go(to,1300,performance.now());start()}
  const later=()=>{if(!dead)need(st.mode==='night'?'d':'n').then(()=>!dead&&draw())};window.requestIdleCallback?requestIdleCallback(later,{timeout:3000}):setTimeout(later,900)});
 document.fonts?.load?.('700 16px Laila').then(()=>!dead&&draw()).catch(()=>{});
 return{change,destroy(){dead=true;cancelAnimationFrame(raf);ro.disconnect();document.removeEventListener('visibilitychange',vis);delete app.dataset.region;delete app.dataset.ink}}}

const V=(b,p='')=>`<svg viewBox="0 0 28 28" fill="none" stroke-linecap="round" stroke-linejoin="round" ${p}>${b}</svg>`;
const ink='var(--sf-ink)',blue='var(--sf-blue)',sun='var(--sf-sun)',rose='var(--sf-rose)',leaf='var(--sf-leaf)';
pack=({
 /* a samosa that is also a hill the line runs past: lit face, shaded face, crimped edge */
 mark:()=>`<svg viewBox="0 0 30 30"><path d="M14.700 2.600C15.700 2.200 16.600 2.700 17.300 3.900 20.700 9.700 24.300 15.600 27.800 21.600 28.300 22.600 27.900 23.300 26.800 23.300 18.700 23.500 10.800 23.500 3 23.200 1.900 23.100 1.600 22.400 2.200 21.500 6.300 15.300 10 9.200 13.500 3.700 13.900 3.100 14.200 2.800 14.700 2.600Z" fill="var(--sf-sun)"/><path d="M14.700 2.600C15.700 2.200 16.600 2.700 17.300 3.900 20.700 9.700 24.300 15.600 27.800 21.600 28.300 22.600 27.900 23.300 26.800 23.300 23.900 23.400 21 23.400 18.100 23.400 18.900 19.500 16.300 17.700 17 14.300 17.500 11.400 15.200 9.900 15.400 7.200 15.500 5.400 14.900 4 14.700 2.600Z" fill="var(--sf-rose)"/><path d="M5.300 21.300C6 19.900 7.500 19.900 7.700 21.400M8.700 21.400C9.300 20 10.800 20 11.100 21.500M12.100 21.500C12.700 20.100 14.200 20.100 14.500 21.500" fill="none" stroke="var(--sf-ink)" stroke-width="1.300" stroke-linecap="round"/><path d="M1.500 26.300C10.500 25.800 19.600 26 28.600 26.200L28.500 28.100C19.500 28 10.500 27.900 1.600 28.200Z" fill="var(--sf-blue)"/></svg>`,
 think:()=>V(`<g class="sf-run"><path d="M2.500 8.600C2.600 7.500 3.200 7 4.300 7 9.200 6.800 14 6.800 18.300 7 21.900 7.300 24.200 11.300 25.300 16.900 25.400 17.800 25 18.300 24.100 18.300 17 18.500 10 18.500 3.500 18.300 2.700 18.200 2.300 17.800 2.300 17 2.200 14.200 2.300 11.400 2.500 8.600Z" fill="${blue}"/><path d="M2.300 13.600 24.300 13.500 24.900 15.600 2.300 15.700Z" fill="${sun}"/><path d="M18 8.900C20 9.100 21.300 10.300 22.200 12L18 12.100Z" fill="var(--sf-pane)"/><path d="M5 9.200H8V11.800H5ZM10 9.200H13V11.800H10Z" fill="var(--sf-pane)"/><circle cx="7.500" cy="19.200" r="2.100" fill="${ink}"/><circle cx="13" cy="19.200" r="2.100" fill="${ink}"/><circle cx="19.500" cy="19.200" r="2.100" fill="${ink}"/></g><path d="M1 22.300H27" stroke="${ink}" stroke-width="1.200"/><path class="sf-ties" d="M-6 25H34" stroke="${ink}" stroke-width="2" stroke-dasharray="3 5" stroke-linecap="butt"/>`,'overflow="hidden"'),
 tool:n=>n==='search'?V(`<g class="sf-swing"><path d="M10 7.500C10 2.200 18 2.200 18 7.500" stroke="${ink}" stroke-width="1.600"/><path d="M9.300 7.300 18.800 7.200 17.700 10.200 10.400 10.300Z" fill="${blue}"/><path d="M10 10.300 18 10.200 19.300 19.200 8.800 19.300Z" fill="${sun}"/><path d="M14 11.800C16.700 14.200 16.200 17.600 14 17.700 11.800 17.600 11.300 14.200 14 11.800Z" fill="${rose}"/><path d="M8 19.200 20 19.100 20.600 22.600 7.400 22.700Z" fill="${blue}"/></g>`):V(`<path d="M7 3.500 9.700 3.400 10 25.500 6.700 25.600Z" fill="${ink}"/><path d="M4 25 13 24.900" stroke="${ink}" stroke-width="1.800"/><g class="sf-arm"><path d="M8 5.400 24.600 4.800 23.300 7.500 24.700 10.300 8.100 10.200Z" fill="${rose}"/><path d="M18.600 5 21 4.900 21.100 10.200 18.700 10.200Z" fill="var(--sf-pane)"/></g><circle cx="8.300" cy="7.800" r="2.100" fill="${sun}"/>`),
 icons:[V(`<path d="M6.200 11.200C11.300 10.600 16.600 10.600 21.800 11.100 21.300 15.900 20.300 20.300 18.900 24.600 15.600 25.300 12.300 25.300 9.200 24.700 7.700 20.500 6.700 16 6.200 11.200Z" fill="${rose}"/><path d="M6.200 11.200C11.300 9.300 16.700 9.300 21.800 11.100 16.900 13.200 11.100 13.200 6.200 11.200Z" fill="${sun}"/><path d="M7.700 18.300C11.800 19.100 16 19.100 20.500 18.200" stroke="${ink}" stroke-width="1.200"/><path d="M11.500 7.500C9.800 5.800 13 4.600 11.600 2.500M16.300 7.500C14.600 5.800 17.800 4.600 16.400 2.500" stroke="${ink}" stroke-width="1.500"/>`),
  V(`<path d="M3 14.600C2.600 11.600 5 9.800 7.400 10.300 8 6.200 12.900 4.100 16.200 7.300 19.700 5.700 22.600 8.200 22.200 11 24.900 11 25.900 13 25.200 14.800 17.800 15.300 10.300 15.200 3 14.600Z" fill="${blue}"/><path d="M8 18.200 6.500 23.500M13 18.200 11 25.200M18 18.200 16.500 23.500M22.500 18.200 21 22.500" stroke="${leaf}" stroke-width="2"/>`),
  V(`<path d="M3.200 7.500C10.300 7 17.600 7 24.800 7.400L24.900 11.700C22.600 12.100 22.600 15.700 24.900 16.100L24.800 20.600C17.600 21 10.300 21 3.200 20.500L3.100 16.100C5.400 15.700 5.400 12.100 3.100 11.700Z" fill="${sun}"/><path d="M11 10.800 8 14 11 17.200M17 10.800 20 14 17 17.200M15 10 13 18" stroke="var(--sf-dark)" stroke-width="1.700"/>`)],
 stage:()=>'<canvas class="sf-cv"></canvas>',
 side:()=>`<div class="sf-route"><svg viewBox="0 0 24 150" class="sf-line"><path d="M8 6C8.600 50 7.600 98 8.200 145M15 6C14.500 50 15.500 98 14.900 145" fill="none" stroke="currentColor" stroke-width="1.300"/><path d="M4.500 ${Array.from({length:18},(_,i)=>`${9+i*8}H18.500`).join('M4.500 ')}" stroke="currentColor" stroke-width="2" opacity=".55"/></svg><i class="sf-pos"></i>${PLACES.map((p,i)=>`<b data-r="${KEYS[i]}">${p}</b>`).join('')}</div>`,

 mount});
}
export default pack;
