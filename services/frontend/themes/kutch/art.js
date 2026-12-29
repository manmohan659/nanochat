/** @type {any} */
let pack;
/* Kutch. A feeding flamingo of the Rann, sewn stitch by stitch. Every strand is one GPU instance: shaded as twisted
   thread by night, stamped as block print by day, unpicked along its own path when a conversation opens. */
(()=>{
const BASE='/themes/kutch/';
/* ---------- needlework: builds the list of stitches in scene units (1168 x 850) ---------- */
let R=7;const rnd=()=>((R=Math.imul(R^R>>>15,2246822519)+0x9e3779b9|0)>>>0)/4294967296,jit=a=>(rnd()-.5)*2*a;
const mixc=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t),hex=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16));
const N={shell:hex('#f6e9df'),blush:hex('#f3b6a2'),coral:hex('#ec7f66'),rose:hex('#d8485a'),madder:hex('#a8253a'),wine:hex('#64172f'),must:hex('#e3a63a'),teal:hex('#2f8f8a'),ink:hex('#33407c'),night:hex('#1b2248')};
const D={white:hex('#f4f5f1'),pale:hex('#b9c6d6'),mad:hex('#b23a30'),ind:hex('#1c2f63'),mid:hex('#5a77a6')};
function curve(p,n=60){const o=[];for(let i=0;i<p.length-1;i++){const a=p[i-1]||p[i],b=p[i],c=p[i+1],d=p[i+2]||c;for(let k=0;k<n;k++){const t=k/n,q=j=>.5*(2*b[j]+(c[j]-a[j])*t+(2*a[j]-5*b[j]+4*c[j]-d[j])*t*t+(3*b[j]-a[j]-3*c[j]+d[j])*t*t*t);o.push([q(0),q(1)])}}o.push(p[p.length-1]);return o}
function path(p){const c=curve(p),L=[0];for(let i=1;i<c.length;i++)L.push(L[i-1]+Math.hypot(c[i][0]-c[i-1][0],c[i][1]-c[i-1][1]));const T=L[L.length-1];
 const at=u=>{const s=Math.min(1,Math.max(0,u))*T;let a=0,b=L.length-1;while(b-a>1){const m=a+b>>1;L[m]>s?b=m:a=m}const f=(s-L[a])/(L[b]-L[a]||1);return[c[a][0]+(c[b][0]-c[a][0])*f,c[a][1]+(c[b][1]-c[a][1])*f]};
 return{len:T,at,dir:u=>{const a=at(u-.004),b=at(u+.004),d=Math.hypot(b[0]-a[0],b[1]-a[1])||1;return[(b[0]-a[0])/d,(b[1]-a[1])/d]}}}
const inside=(P,x,y)=>{let r=false;for(let i=0,j=P.length-1;i<P.length;j=i++){const a=P[i],b=P[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])r=!r}return r};
function sew(){R=7;const S=[],occ=[],polys=[];let g=0,cut=[],O=0;
 const hid=(x,y)=>{for(const o of cut)if(x>o.x0&&x<o.x1&&y>o.y0&&y<o.y1&&inside(o.p,x,y))return true;return false};
 const cover=p=>{const X=p.map(a=>a[0]),Y=p.map(a=>a[1]);occ.push({p,x0:Math.min(...X),x1:Math.max(...X),y0:Math.min(...Y),y1:Math.max(...Y)});polys.push(p)};
 /* one strand, trimmed where an earlier shape already lies on top */
 const st=(a,b,r,n,d,type=0)=>{if(type<2){let i0=-1,i1=-1;const k=7;for(let i=0;i<=k;i++){const f=i/k,h=hid(a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f);if(!h){if(i0<0)i0=i;i1=i}else if(i0>=0)break}if(i0<0||i1-i0<2)return;const A=a;if(i0)a=[A[0]+(b[0]-A[0])*i0/k,A[1]+(b[1]-A[1])*i0/k];if(i1<k)b=[A[0]+(b[0]-A[0])*i1/k,A[1]+(b[1]-A[1])*i1/k]}
  else if(hid(a[0],a[1]))return;S.push({a,b,r,n,d,type,g,o:O})};
 const chain=(P,n,d,o={})=>{const O0=O;const w=o.w||3.1,st0=o.step||8.4,k=Math.max(1,Math.round(P.len*((o.to??1)-(o.from??0))/st0));for(let i=0;i<k;i++){const u=(o.from??0)+((o.to??1)-(o.from??0))*i/k,v=(o.from??0)+((o.to??1)-(o.from??0))*(i+1.22)/k,a=P.at(u),b=P.at(v);if(o.ord)O=o.ord(u);st([a[0]+jit(.35),a[1]+jit(.35)],[b[0]+jit(.35),b[1]+jit(.35)],w*(1+jit(.09)),typeof n==='function'?n(u):n,typeof d==='function'?d(u):d,1)}O=O0};
 const mirror=(x,y,r,n,d,t=2,ang=0)=>{if(hid(x,y))return;const k=Math.round(r*2.5);for(let i=0;i<k;i++){const a=i/k*6.283+jit(.05),e=r*.88,f=r*1.62+1+jit(.5);S.push({a:[x+Math.cos(a)*f,y+Math.sin(a)*f],b:[x+Math.cos(a+.16)*e,y+Math.sin(a+.16)*e],r:1.25,n,d,type:0,g,o:O})}
  S.push({a:[x-Math.cos(ang)*r,y-Math.sin(ang)*r],b:[x+Math.cos(ang)*r,y+Math.sin(ang)*r],r,n:[205,214,224],d:D.white,type:t,g,o:O});
  if(!g)return;const c=Math.round((r*1.78+1.5)*6.283/6.2);for(let i=0;i<c;i++){const a=i/c*6.283,b=(i+1.2)/c*6.283,f=r*1.78+1.5;S.push({a:[x+Math.cos(a)*f,y+Math.sin(a)*f],b:[x+Math.cos(b)*f,y+Math.sin(b)*f],r:2.2,n:N.madder,d:D.mad,type:1,g,o:O})}};

 /* head: hangs at the end of the neck, crown to the left, bill curling back toward the breast */
 const skull=curve([[340,192],[327,214],[322,238],[328,262],[340,281],[356,287],[372,280],[381,262],[383,240],[380,214],[375,192],[357,180],[340,192]],12);
 const billO=path([[331,268],[332,292],[336,320],[348,347],[372,365],[403,369]]),billI=path([[381,270],[380,288],[380,304],[386,321],[396,340],[407,365]]);
 const ribPoly=(A,B,a=0,b=1)=>{const p=[];for(let i=0;i<=40;i++)p.push(A.at(a+(b-a)*i/40));for(let i=40;i>=0;i--)p.push(B.at(a+(b-a)*i/40));return p};
 const lerp=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
 g=0;O=.2;mirror(347,238,5.6,N.must,D.mad);
 { // skull: long and short stitches running down the head
  const A=path([[343,178],[325,214],[320,240],[328,266],[338,284]]),B=path([[371,178],[381,214],[385,242],[381,264],[373,284]]);
  cut=[{p:Array.from({length:14},(_,i)=>[347+13*Math.cos(i*.449),238+13*Math.sin(i*.449)]),x0:334,x1:360,y0:225,y1:251}];
  for(let v=0;v<=23;v++)for(let i=0;i<7;i++){const f=v/23,u=(i+(v%3)/3)/6.6+jit(.02),w=u+.2;if(u>.98)continue;O=.3*u;st(lerp(A.at(u),B.at(u),f),lerp(A.at(Math.min(1,w)),B.at(Math.min(1,w)),f),1.25,mixc(N.shell,N.blush,Math.min(1,Math.max(0,f*.9+jit(.25)))),D.white)}
  cut=[];for(const l of[[[339,196],[327,214],[321,238],[326,260],[332,272]],[[378,196],[383,214],[386,240],[383,260],[380,272]]])chain(path(l),N.coral,D.mad,{w:2.6,step:7});const base=[billO,billI];
  for(let v=0;v<=20;v++)for(let i=0;i<8;i++){const f=v/20,u=(i+(v%2)/2)/7.6,w=Math.min(1,u+.165);if(u>.97)continue;const dark=u>.52+jit(.03);O=.3+u*.7;st(lerp(base[0].at(u),base[1].at(u),f),lerp(base[0].at(w),base[1].at(w),f),1.2,dark?mixc(N.ink,N.night,rnd()*.35):mixc(N.blush,N.coral,u*1.4+jit(.2)),dark?D.mad:D.pale)}
  cut=[];chain(path([[333,272],[342,284],[358,288],[378,276]]),N.rose,D.mad,{w:2.4,step:6.4});
  const mouth=path([[356,290],[357,312],[366,335],[384,353],[404,367]]);chain(mouth,N.shell,D.white,{w:1.9,step:6});
  chain(path([[331,268],[332,292],[336,320],[348,347],[372,365],[405,370]]),N.shell,D.ind,{w:2,step:6.2,from:.45});
 }
 cover(skull);cover(ribPoly(billO,billI));
 /* neck: one sweep from crown to breast; two chain borders, a satin herringbone and small mirrors in between */
 g=1;const nk=path([[358,206],[362,160],[384,98],[430,48],[492,36],[546,72],[574,140],[600,214],[650,268],[716,288]]),wd=u=>19+9*u+30*Math.max(0,u-.62)**1.35*3.2+(u<.06?(.06-u)*60:0);
 const off=(k)=>({len:nk.len,at:u=>{const p=nk.at(u),d=nk.dir(u),w=k*wd(u);return[p[0]-d[1]*w,p[1]+d[0]*w]}});
 const neckP=[];for(let i=0;i<=80;i++)neckP.push(off(1).at(i/100));for(let i=80;i>=0;i--)neckP.push(off(-1).at(i/100));
 cut=occ.slice();
 const ramp=(u,j=0)=>{const t=Math.min(1,Math.max(.3,u+jit(j)))*3;return t<1?mixc(N.shell,N.blush,t):t<2?mixc(N.blush,N.coral,t-1):mixc(N.coral,N.rose,t-2)};
 const nm=[.13,.25,.37,.49,.61,.73];
 for(const u of nm){O=u;const p=nk.at(u);mirror(p[0],p[1],5.2+u*4.2,N.must,D.white)}
 for(const u of nm){const p=nk.at(u),r=(5.2+u*4.2)*1.95+2;const q=Array.from({length:18},(_,i)=>[p[0]+r*Math.cos(i*.349),p[1]+r*Math.sin(i*.349)]);cut.push({p:q,x0:p[0]-r,x1:p[0]+r,y0:p[1]-r,y1:p[1]+r})}
 {const n=Math.round(nk.len/2.75);for(let i=0;i<n;i++){const u=i/n,s=7/nk.len;O=u;for(const sd of[1,-1]){if(u>.78&&rnd()<(u-.78)/.2)continue;const a=nk.at(u+s*1.3),b=off(sd*.66).at(u+jit(.0008)),m=lerp(a,b,.47+jit(.09));st(a,m,1.35,ramp(u*1.05-.12,.12),D.ind);st(m,b,1.35,ramp(u*1.05+.12,.12),D.white)}}}
 chain(off(.75),N.shell,D.white,{w:2.7,step:7.6,to:.8,ord:u=>u});chain(off(-.75),N.shell,D.white,{w:2.7,step:7.6,to:.8,ord:u=>u});
 chain(off(.98),u=>u<.5?N.coral:N.madder,D.mad,{w:3.1,to:.84,ord:u=>u});chain(off(-.98),u=>u<.5?N.coral:N.madder,D.mad,{w:3.1,to:.84,ord:u=>u});
 cover(neckP);
 /* wing: rows of feathers laid like roof tiles from the shoulder; each is a fishbone of satin with a chain edge */
 g=2;const T=path([[772,196],[840,132],[930,112],[1030,136],[1150,196],[1300,282]]),B=path([[776,238],[806,316],[884,352],[985,356],[1110,346],[1260,344]]);
 const rows=[[.06,4,70],[.15,5,76],[.235,5,88],[.33,5,104],[.44,5,128],[.565,5,152],[.69,4,170]];
 rows.forEach(([u,n,len],r0)=>{const ri=r0+1;for(let k=0;k<n;k++){const v=.1+.8*(k+(ri%2?.5:.05))/(n-(ri%2?0:.9)),b0=lerp(T.at(u),B.at(u),v),b1=lerp(T.at(Math.min(1,u+.1)),B.at(Math.min(1,u+.1)),v),dl=Math.hypot(b1[0]-b0[0],b1[1]-b0[1]);
   let dx=(b1[0]-b0[0])/dl,dy=(b1[1]-b0[1])/dl+.1;const h=Math.hypot(T.at(u)[0]-B.at(u)[0],T.at(u)[1]-B.at(u)[1]),w=Math.max(22,h/n*.72)*(1+jit(.05)),L=len*(1+jit(.05)),bend=.1*L*(v-.4);
   const rib=path([[b0[0],b0[1]],[b0[0]+dx*L*.5-dy*bend,b0[1]+dy*L*.5+dx*bend],[b0[0]+dx*L,b0[1]+dy*L]]),hw=t=>w*Math.pow(Math.sin(Math.PI*Math.min(1,.12+t*.88)),.62)*(t>.9?Math.sqrt((1-t)/.1):1);
   const edge=(t,s,m=1)=>{const p=rib.at(t),d=rib.dir(t),q=hw(t)*s*m;return[p[0]-d[1]*q,p[1]+d[0]*q]};
   cut=occ.slice();O=(ri+k/n)/8;const P=[],i00=ri>1?3:10;for(let i=i00;i<=26;i++)P.push(edge(i/26,1,1.02));for(let i=26;i>=i00;i--)P.push(edge(i/26,-1,1.02));
   const z=ri/7,mir=ri>0&&ri<7&&(k*2+ri)%3===0,mp=rib.at(.6),mr=ri<3?6.6+ri*.8:9.5+(ri-3)*1.6;
   const c1=ri<2?N.blush:ri<4?N.blush:ri<6?N.coral:N.rose,c2=ri<2?N.coral:ri<4?N.coral:ri<6?N.rose:N.madder,c3=ri<2?N.rose:ri<4?N.rose:ri<6?N.madder:N.wine;
   if(mir){mirror(mp[0],mp[1],mr,ri%2?N.must:N.shell,ri%2?D.mad:D.white,ri>3?3:2,Math.atan2(rib.dir(.6)[1],rib.dir(.6)[0]));const r=mr*1.95+2;cut.push({p:Array.from({length:18},(_,i)=>[mp[0]+r*Math.cos(i*.349),mp[1]+r*Math.sin(i*.349)]),x0:mp[0]-r,x1:mp[0]+r,y0:mp[1]-r,y1:mp[1]+r})}
   const m=Math.round(L/2.7);for(let i=0;i<m;i++){const t=i/m,q=Math.min(.995,t+.13*(1-t)+.02);for(const s of[1,-1]){const a=rib.at(t),b=edge(q,s,.93),f=.5+jit(.1);const x=lerp(a,b,f);st(a,x,1.38,mixc(c3,c2,Math.max(0,t*.9+jit(.15))),D.ind);st(x,b,1.38,mixc(c2,c1,Math.min(1,Math.max(0,.25+t*.75+jit(.16)))),i%3?D.white:D.ind)}}
   const e1=path(Array.from({length:9},(_,i)=>edge(.12+i*.11,1,.98))),e2=path(Array.from({length:9},(_,i)=>edge(.12+i*.11,-1,.98))),ec=ri>5?N.teal:ri%2?N.madder:N.shell,ed=ri%2?D.mad:D.white;
   chain(e1,ec,ed,{w:2.6,step:7.4});chain(e2,ec,ed,{w:2.6,step:7.4});
   cover(P)}});
 /* breast and belly: rows of long and short stitches following the round of the body */
 g=3;const bt=path([off(-.98).at(.8),[700,216],[772,168],[850,126],[940,110],[1050,134],[1180,200],[1310,290]]),bb=path([off(.98).at(.8),[680,346],[760,388],[880,406],[1010,400],[1130,372],[1290,350]]);
 cut=occ.slice();
 for(let v=0;v<=86;v++){const f=v/86,n=30;for(let i=0;i<n;i++){const u=(i+(v%4)/4+jit(.12))/n,w=Math.min(1,u+.044+jit(.004));if(u<0||u>.985)continue;const k=u*3.2+jit(.35)+f*.5,t=k<1?1-k*.62:.38+(1-f)*.3-Math.max(0,f-.55)*.6;O=u;st(lerp(bt.at(u),bb.at(u),f),lerp(bt.at(w),bb.at(w),f),1.45,f>.93?N.rose:ramp(t,.1),v%9===4?D.mad:v%3===1?D.white:D.ind)}}
 chain(bb,N.madder,D.mad,{w:3.1,ord:u=>u});chain(bt,N.madder,D.mad,{w:3.1,ord:u=>u});
 polys.push(ribPoly(bt,bb));
 /* legs: stem stitch, with a mirror bound at each heel joint */
 g=4;const legs=[[[1022,398],[1026,480],[1033,560],[1034,660],[1036,780],[1040,930]],[[1068,388],[1090,470],[1106,548],[1098,650],[1088,770],[1078,930]]];
 legs.forEach((l,j)=>{const P=path(l),jo=j?.3:.315,p=P.at(jo);cut=[];O=jo;mirror(p[0],p[1],7.2,N.must,D.mad);cut=[{p:Array.from({length:14},(_,i)=>[p[0]+12*Math.cos(i*.449),p[1]+12*Math.sin(i*.449)]),x0:p[0]-12,x1:p[0]+12,y0:p[1]-12,y1:p[1]+12}];
  for(let r=-2;r<=2;r++){const n=Math.round(P.len/15);for(let i=0;i<n;i++){const u=(i+(r+2)*.4)/n,w=u+20/P.len,q=(1.75+1.6*Math.exp(-(((u-jo)/.035)**2)))*1.15,a=P.at(u),b=P.at(w),d=P.dir(u);O=u;st([a[0]-d[1]*(r-.5)*q,a[1]+d[0]*(r-.5)*q],[b[0]-d[1]*(r+.5)*q,b[1]+d[0]*(r+.5)*q],1.45,mixc(r<0?N.blush:N.coral,N.rose,Math.min(1,u*.8+rnd()*.3)),r%2?D.ind:D.mad)}}});
 cut=[];g=5;/* still water at the feet: a few rows of running stitch */
 [[812,60],[822,110],[833,170],[845,240]].forEach(([y,w],i)=>{for(let x=-w;x<w;x+=19+i*2){if(rnd()<.12)continue;const X=1050+x+jit(2),e=1-Math.abs(x)/w*.4,yy=y+Math.sin(x*.02+i)*1.5;O=(x+w)/w/2;st([X,yy+jit(.6)],[X+(11+i)*e,yy+jit(.6)],1.35,mixc(N.shell,N.ink,.25+rnd()*.5),D.mid)}});
 return{S,polys}}
let GEO;const geo=()=>GEO||=sew();

/* ---------- loom: draws it ---------- */
const VS=`#version 300 es
precision highp float;layout(location=0)in vec2 q;layout(location=1)in vec4 A;layout(location=2)in vec4 B;layout(location=3)in vec4 C;layout(location=4)in vec4 cn;layout(location=5)in vec4 cd;layout(location=6)in vec2 E;
uniform vec2 res;uniform vec3 home;uniform vec2 lite;uniform float T,M,cut,drift;out vec2 p;out vec2 mid;flat out float L,rr,ty,sd,bow,m;flat out vec2 dir;flat out vec3 col;flat out float al,tn;
float ez(float x){x=clamp(x,0.,1.);return x*x*x*(x*(x*6.-15.)+10.);}
void main(){ty=C.y;sd=C.w;bool dyn=E.y>1.5;bool fly=cn.a>.5&&cd.a>.5;float t;vec2 a,b;float r;al=1.;bow=(sd-.5)*.09;
 vec2 h0=A.xy*home.x+home.yz,h1=A.zw*home.x+home.yz;float hr=C.x*home.x;tn=0.;
 if(dyn){a=B.xy;b=B.zw;r=C.x;bow=E.x;al=C.z;}
 else if(fly){t=ez((T-C.z*.42)/.56);vec2 c0=(h0+h1)*.5,c1=(B.xy+B.zw)*.5,d=c1-c0;vec2 c=mix(c0,c1,t)+vec2(-d.y,d.x)*sin(t*3.14159)*(sd-.35)*.34;r=mix(hr,E.x,t);float an=atan(h1.y-h0.y,h1.x-h0.x)+t*(sd-.5)*9.;a=c-vec2(cos(an),sin(an))*r;b=2.*c-a;tn=sin(t*3.14159)*(sd*2.-1.)*1.6;if(ty>2.5){ty=mix(3.,2.,step(.5,t));}}
 else if(cn.a>.5){t=clamp((T-C.z*.8)/.13,0.,1.);a=mix(h0,h1,t*t);b=h1;r=hr;bow+=sin(t*3.14)*.5*(sd>.5?1.:-1.);al=1.-smoothstep(.8,1.,t);}
 else{t=ez((T-.62-C.z*.24)/.14);a=B.xy;b=mix(B.xy,B.zw,t);r=E.x;al=step(.02,t);}
 vec2 c=(a+b)*.5;if(!dyn&&cn.a>.5&&c.y>cut&&T<.999&&!(fly&&t>.0))al*=1.-smoothstep(0.,30.,c.y-cut);
 float w=clamp((c.x/res.x)*.8+sd*.2,0.,1.);m=clamp((M*1.5-w*.5),0.,1.);m=m*m*(3.-2.*m);
 L=length(b-a);dir=L>.01?(b-a)/L:vec2(1.,0.);if(ty>1.5&&ty<3.5){L=0.;}
 float turn=max(.12,abs(cos(m*3.14159)));if(ty>1.5&&ty<3.5)turn=1.;
 float pad=(ty<.5||ty>3.5)?4.5:(ty<1.5?4.:4.);rr=r;float half_=r+pad+abs(bow)*L*.8;vec2 e=vec2(-r-pad+(L+2.*(r+pad))*q.x,(q.y*2.-1.)*half_);p=vec2(e.x,e.y/turn);
 if(ty>1.5&&ty<3.5){p=e;c=(a+b)*.5;a=c;}
 vec2 P=a+dir*e.x+vec2(-dir.y,dir.x)*e.y;if(ty>1.5&&ty<3.5){p=P-c;}
 mid=P;col=mix(cn.rgb,cd.rgb,step(.5,m));if(al<.01)P=vec2(-9999.);gl_Position=vec4(P/res*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);}`;
const FS=`#version 300 es
precision highp float;in vec2 p;in vec2 mid;flat in float L,rr,ty,sd,bow,m;flat in vec2 dir;flat in vec3 col;flat in float al,tn;uniform vec2 lite;uniform float px,spark;out vec4 o;
float h2(vec2 a){return fract(sin(dot(a,vec2(41.3,289.1)))*43758.5);}
float ns(vec2 a){vec2 i=floor(a),f=fract(a);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+1.),f.x),f.y);}
float cap(vec2 q,float r){float s=clamp(q.x/max(L,.01),0.,1.);q.y-=bow*L*4.*s*(1.-s);float dx=q.x-clamp(q.x,0.,L);return length(vec2(dx,q.y))-r*(1.-.28*pow(abs(2.*s-1.),3.));}
float ring(vec2 q){ // one chain link: a drop shaped loop
 float s=clamp(q.x/L,0.,1.);float w=rr*(.35+1.05*sin(min(1.,s*1.02)*3.14159*.86))*1.02;float d=abs(abs(q.y)-w*.92);if(q.x<0.||q.x>L){float ex=q.x<0.?q.x:q.x-L;d=length(vec2(ex,max(0.,abs(q.y)-w*.6)));}return d-rr*.42;}
vec3 strand(vec2 T2,float v,float s,vec3 c,float along){v=clamp(v,-1.,1.);vec3 n=vec3(vec2(-dir.y,dir.x)*v,sqrt(1.-v*v));vec3 l=normalize(vec3(lite-mid,430.));vec3 T3=normalize(vec3(T2,.62*(1.-2.*s)));vec3 H=normalize(l+vec3(0,0,1.));float th=dot(T3,H);float k=sqrt(max(0.,1.-th*th));
 float tw=sin(along*2.1/max(rr,.6)*1.05+v*2.3);float f=.86+.14*tw;float df=.38+.62*max(0.,dot(n,normalize(vec3(-.35,-.5,.85))));
 float sp=pow(k,34.)*(1.-.55*v*v)*(.75+.25*tw);float fall=.55+.45/(1.+dot(lite-mid,lite-mid)/640000.);
 return c*df*f*(.76+.36*pow(k,5.))*(.8+.35*fall)+mix(c,vec3(1.),.35)*sp*.42*fall;}
void main(){float day=step(.5,m);vec4 r=vec4(0.);float aa=px*.75;
 if(ty<.5||ty>4.5&&ty<5.5||ty>.5&&ty<1.5){bool ch=ty>.5&&ty<1.5;float d=ch?ring(p):cap(p,rr);
  if(day>.5){float n=(ns(mid*.55+sd*3.)-.5)*1.1+(ns(mid*.13)-.5)*.8;float a=1.-smoothstep(-aa,aa,d-rr*.12+n*.75);r=vec4(col*(.95+.1*ns(mid*.3)),1.)*a*(.86+.14*ns(mid*.9));}
  else if(ty>4.5){float s=clamp(p.x/L,0.,1.);float w=rr*(.25+.75*pow(sin(3.14159*pow(s,.35)),.6));w=max(.35,w*(1.-s*.75));float dd=max(abs(p.y)-w,max(-p.x,p.x-L));float a=1.-smoothstep(-aa,aa,dd);float eye=length((p-vec2(L*.075,0.))*vec2(.3,1.))-rr*.28;a*=smoothstep(-aa,aa,eye);vec3 c=mix(vec3(.42,.45,.52),vec3(.97),smoothstep(.1,-.6,p.y/rr));float sh=(1.-smoothstep(0.,3.,max(abs(p.y-2.)-w,max(-p.x,p.x-L))))*.35;r=vec4(c*a,a+sh*(1.-a));}
  else{float s=clamp(p.x/max(L,.01),0.,1.);float a=1.-smoothstep(-aa,aa,d);float v;vec2 t2=dir;if(ch){float w=rr*(.35+1.05*sin(min(1.,s*1.02)*2.7));v=(abs(p.y)-w*.92)/(rr*.42);float sl=cos(min(1.,s*1.02)*2.7)*2.8*rr/max(L,1.);t2=normalize(dir+vec2(-dir.y,dir.x)*sl*sign(p.y));v*=sign(p.y);}else v=(p.y-bow*L*4.*s*(1.-s))/rr;
   vec3 c=strand(t2,v,s,col,p.x);vec2 so=vec2(dot(vec2(1.1,1.7),dir),dot(vec2(1.1,1.7),vec2(-dir.y,dir.x)))*min(1.,rr/1.4);float ds=ch?ring(p-so):cap(p-so,rr);float sh=(1.-smoothstep(-.6,2.2,ds))*(ch?.62:.2);c*=1.-.34*smoothstep(-rr*.55,0.,d);r=vec4(c*a,a+sh*(1.-a));}}
 else{ // mirror, round or petal
  vec2 q=p/rr;float an=atan(q.y,q.x);float d;if(ty>2.5){vec2 z=vec2(dot(q,dir),abs(dot(q,vec2(-dir.y,dir.x))));d=(length(z+vec2(0.,.62))-1.18);}else d=length(q)-1.+.03*sin(an*3.+sd*20.)+.02*sin(an*5.+sd*9.);d*=rr;
  if(day>.5){float n=(ns(mid*.6)-.5)*.9;float l=length(q);float star=rr<7.?.72:.5+.16*cos(an*8.+sd*6.);vec3 c=mix(vec3(.957,.961,.945),vec3(.70,.23,.19),1.-smoothstep(-.06,.06,l-star+n*.07));c=mix(c,vec3(.957,.961,.945),1.-smoothstep(-.05,.05,l-.2+n*.05));float a=1.-smoothstep(-aa,aa,d+n);r=vec4(c,1.)*a;}
  else{vec2 tl=vec2(sin(sd*43.),cos(sd*71.))*.5+vec2(tn,tn*.6);vec2 ld=(lite-mid)/260.;vec2 f=q*.34+tl;float hz=f.y+f.x*.45+sin(q.x*3.+sd*12.)*.03;vec3 sky=mix(vec3(.50,.57,.68),vec3(.80,.85,.90),clamp(.5-hz,0.,1.));vec3 gr=mix(vec3(.10,.12,.21),vec3(.24,.28,.40),clamp(.6+hz*.5,0.,1.));vec3 c=mix(sky,gr,smoothstep(-.03,.03,hz));
   float hit=1.-smoothstep(.28,.62,length(ld*.55+f*1.15));c=mix(c,vec3(1.,.985,.94),hit);c*=1.-.5*smoothstep(-1.8,-.2,d);c+=.16*(1.-smoothstep(0.,.05,abs(f.x-f.y*.6-.13)))*(1.-hit);
   float a=1.-smoothstep(-aa,aa,d);float sh=(1.-smoothstep(-1.,2.5,d))*.5;r=vec4(c*a,a+sh*(1.-a));}}
 o=r*al;}`;
/* the solid block printed under the day bird */
const VP=`#version 300 es
precision highp float;layout(location=0)in vec2 q;uniform vec2 res;uniform vec3 home;uniform vec4 box;out vec2 uv;out vec2 P;void main(){uv=q;P=(box.xy+q*box.zw)*home.x+home.yz;gl_Position=vec4(P/res*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);}`;
const FP=`#version 300 es
precision highp float;in vec2 uv;in vec2 P;uniform sampler2D tx;uniform vec2 res;uniform float T,M;out vec4 o;void main(){vec4 c=texture(tx,uv);float g=c.r*.25;float w=P.x/res.x*.8+g;float a=smoothstep(0.,.12,M*1.35-w-.05);a*=1.-smoothstep(0.,.16,T*1.5-uv.x*.75-g);o=c*a;}`;
let CL=[];
class Loom{
 constructor(cv,o){this.cv=cv;this.o=o;const gl=this.gl=cv.getContext('webgl2',{alpha:true,premultipliedAlpha:true,antialias:false,preserveDrawingBuffer:!!o.keep});if(!gl)throw 0;
  const pr=(v,f)=>{const p=gl.createProgram();for(const[t,s]of[[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){const h=gl.createShader(t);gl.shaderSource(h,s);gl.compileShader(h);gl.attachShader(p,h)}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('kutch shader '+gl.getProgramInfoLog(p));const u={};for(let i=0,n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i<n;i++){const k=gl.getActiveUniform(p,i).name;u[k]=gl.getUniformLocation(p,k)}return{p,u}};
  this.P=pr(VS,FS);this.B=pr(VP,FP);const q=this.q=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,q);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([0,0,1,0,0,1,1,1]),gl.STATIC_DRAW);
  this.st=this.vao();this.dy=this.vao();gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
  this.T=o.T||0;this.M=o.M||0;this.lite=[300,120];this.sewn=[];this.beat=-1;this.cut=1e5;this.home=[1,0,0];this.W=this.H=1;
  const im=new Image;im.crossOrigin='anonymous';im.onload=()=>{if(this.dead)return;const t=this.tx=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);for(const k of[gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);this.o.wake?.()};if(!o.noprint)im.src=BASE+'print.webp'}
 vao(){const gl=this.gl,v=gl.createVertexArray(),b=gl.createBuffer();gl.bindVertexArray(v);gl.bindBuffer(gl.ARRAY_BUFFER,this.q);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);gl.bindBuffer(gl.ARRAY_BUFFER,b);
  [[1,4,0],[2,4,16],[3,4,32],[6,2,48]].forEach(([l,n,o])=>{gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,n,gl.FLOAT,false,64,o);gl.vertexAttribDivisor(l,1)});[[4,56],[5,60]].forEach(([l,o])=>{gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,4,gl.UNSIGNED_BYTE,true,64,o);gl.vertexAttribDivisor(l,1)});gl.bindVertexArray(null);return{v,b,n:0}}
 fill(o,L,use){const gl=this.gl,f=new Float32Array(L.length*16),u=new Uint8Array(f.buffer);L.forEach((s,i)=>{f.set(s.f,i*16);u.set(s.c,i*64+56)});gl.bindBuffer(gl.ARRAY_BUFFER,o.b);gl.bufferData(gl.ARRAY_BUFFER,f,use);o.n=L.length}
 /* lay the picture and the hem out for this size */
 layout(W,H,dpr,greet){const g=geo();this.W=W;this.H=H;this.dpr=dpr;this.cv.width=Math.round(W*dpr);this.cv.height=Math.round(H*dpr);const ph=W<620,side=(W-816)/2;
  if(this.o.home)this.home=this.o.home(W,H);
  else if(ph){const s=Math.min(.9,Math.max(.5,(greet-66)/385));this.home=[s,W*.135-326*s,(greet+56-400*s)/2-8]}
  else{const s=Math.max(.45,Math.min((greet-26)/414,(W-30)/860));this.home=[s,W-1168*s+(side<90?60*s:0),Math.max(-6,(greet-30-400*s)*.5)]}
  this.cut=(ph||side<120)&&!this.o.home?greet-24:1e5;this.vert=side>=96;
  /* hem: a sparse line of the bird's own mirrors with a little running stitch between */
  const hem=this.hem=[],V=this.vert,LEN=V?H-120:W-32,k=V?Math.max(9,Math.round(H/62)):7,at=(s,o=0)=>V?[W-30+Math.sin(s*7)*2.2+o,72+s*LEN]:[16+s*LEN,51+o];this.at=at;let r0=11;const rr=()=>(r0=(r0*16807)%2147483647)/2147483647;
  const noLeg=(ph||side<120)&&!this.o.home;const mir=g.S.filter(s=>!(noLeg&&s.g>3)&&s.type===2||s.type===3),pick=[];const vis=mir.filter(s=>{const x=s.a[0]*this.home[0]+this.home[1],y=s.a[1]*this.home[0]+this.home[2];return x>0&&x<W&&y<Math.min(H,this.cut)});for(let i=0;i<k&&vis.length;i++)pick.push(vis[Math.floor((i+.5)/k*vis.length)]);
  const spot=new Map;[...new Set(pick)].forEach((s,i,a)=>spot.set(s,{s:(i+.5+(rr()-.5)*.6)/a.length,r:V?3.2+rr()*3.2:2.4+rr()*1.8}));
  const L=[];this.track={};let r1=5;const r2=()=>(r1=(r1*48271)%2147483647)/2147483647;
  const win=[[.0,.2],[.04,.62],[.34,1],[.4,.95],[.3,.95],[.1,.5]];
  g.S.forEach(s=>{if(noLeg&&s.g>3)return;const w=win[s.g],ord=w[0]+(w[1]-w[0])*Math.min(1,s.o),sp=spot.get(s);(this.track[s.g]||=[]).push([ord,(s.a[0]+s.b[0])/2,(s.a[1]+s.b[1])/2,s]);
   let q=[0,0,0,0],e=0,da=0;if(sp){const p=at(sp.s);q=[p[0]-1,p[1],p[0]+1,p[1]];e=sp.r;da=255}
   const lo=s.g===5?(H-12-this.home[2])/this.home[0]-845:0;L.push({f:[s.a[0],s.a[1]+lo,s.b[0],s.b[1]+lo,...q,s.r,s.type,ord,r2(),e,0],c:[...s.n.map(v=>v|0),255,...s.d.map(v=>v|0),da]})});
  for(const k in this.track)this.track[k].sort((a,b)=>a[0]-b[0]);const sp=[...spot.values()].map(x=>x.s).sort((a,b)=>a-b);const hues=[N.rose,N.shell,N.must,N.coral];sp.forEach((s,i)=>{const n=1+Math.floor(rr()*3);for(let j=0;j<n;j++){const u=s+((V?15:13)+j*(V?14:12))/LEN,v=u+(V?8.5:7)/LEN;if((sp[i+1]??1)-v<10/LEN)break;L.push({f:[0,0,0,0,...at(u),...at(v),0,0,u,rr(),V?1.15:1,0],c:[...hues[i%4].map(v=>v|0),0,...(i%2?D.mad:D.ind).map(v=>v|0),255]})}});
  this.fill(this.st,L,this.gl.STATIC_DRAW)}
 /* the loose threads being drawn out, the needle, and what it has sewn */
 dyn(now){const L=[],put=(a,b,r,c,d,o={})=>L.push({f:[0,0,0,0,...a,...b,r,o.t||0,o.al??1,o.sd??.5,o.bow||0,2],c:[...c.map(v=>v|0),255,...d.map(v=>v|0),255]}),T=this.T;
  if(T>.002&&T<.998&&this.track){const G=[[1,.18,N.shell,D.ind],[1,.0,N.coral,D.mad],[2,0,N.rose,D.mad],[2,.03,N.must,D.ind],[3,0,N.blush,D.mad],[4,0,N.coral,D.ind]];
   G.forEach(([g,lag,cn,cd],i)=>{const t=this.track[g];if(!t)return;const f0=t[0][0]*.8,f1=t[t.length-1][0]*.8,tt=T-lag*.3;const w=Math.min(1,Math.max(0,(tt-.06)/.0001));if(!w)return;let k=t.findIndex(e=>e[0]*.8>=tt);if(k<0)k=t.length-1;if(tt<f0)return;const e=t[k],S=this.home[0],a=[e[1]*S+this.home[1],e[2]*S+this.home[2]];if(a[1]>this.cut)return;
    const z=this.at((i+.6)/G.length,this.vert?46:0);if(!this.vert)z[1]=-30;const hd=Math.min(1,(tt-f0)/.2),tl=Math.max(0,(tt-f1)/Math.max(.05,1-f1)),dx=z[0]-a[0],dy=z[1]-a[1],sg=i%2?1:-1,dl=Math.hypot(dx,dy);
    const c1=[a[0]+dx*.18+sg*dy*.3-20,a[1]+dy*.1+sg*90*(1-tl)+30],c2=[a[0]+dx*.66,z[1]-sg*(70+dl*.14)*(1-tl*.7)],bz=u=>{const v=1-u;return[0,1].map(j=>v*v*v*a[j]+3*v*v*u*c1[j]+3*v*u*u*c2[j]+u*u*u*z[j])};
    const n=Math.max(16,Math.round(dl/9)),e0=tl*tl,e1=1-(1-hd)*(1-hd);if(e1<=e0)return;let pv=bz(e0);for(let j=1;j<=n;j++){const p=bz(e0+(e1-e0)*j/n);put(pv,p,1.25,cn,cd);pv=p}})}
  if(T>.6){const fade=Math.min(1,Math.max(0,(T-.7)/.3)),o=this.vert?-15:0;for(const s of this.sewn){const g=Math.min(1,(now-s.t)/420),e=1-(1-g)**3;if(!s.a)continue;const b=[s.a[0]+(s.b[0]-s.a[0]),s.a[1]+(s.b[1]-s.a[1])];put(s.a,b,1.35,s.n,s.d,{al:fade,bow:(1-e)*.35})}
   if(this.nd){const n=this.nd;put(n.a,n.b,1.9,[230,230,235],[60,70,100],{t:this.M>.5?0:5,al:fade*n.al});if(n.th)put(n.th[0],n.th[1],1.1,n.c,n.cd,{al:fade*n.al,bow:.22})}}
  this.fill(this.dy,L,this.gl.DYNAMIC_DRAW)}
 draw(now){const gl=this.gl;this.dyn(now);gl.viewport(0,0,this.cv.width,this.cv.height);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);
  if(this.tx&&this.M>.001&&this.T<.999){const{p,u}=this.B;gl.useProgram(p);gl.bindVertexArray(this.st.v);gl.vertexAttribDivisor(0,0);gl.uniform2f(u.res,this.W,this.H);gl.uniform3f(u.home,...this.home);gl.uniform4f(u.box,...Loom.box);gl.uniform1f(u.T,this.T);gl.uniform1f(u.M,this.M);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,1)}
  const{p,u}=this.P;gl.useProgram(p);gl.uniform2f(u.res,this.W,this.H);gl.uniform3f(u.home,...this.home);gl.uniform2f(u.lite,...this.lite);gl.uniform1f(u.T,this.T);gl.uniform1f(u.M,this.M);gl.uniform1f(u.cut,this.cut);gl.uniform1f(u.px,1/this.dpr);
  for(const o of[this.st,this.dy])if(o.n){gl.bindVertexArray(o.v);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,o.n)}gl.bindVertexArray(null)}
 kill(){this.dead=1;this.gl.getExtension('WEBGL_lose_context')?.loseContext()}
}
Loom.box=[300,-20,1040,460];

function mount({app,stage,reduced}){
 const cv=stage.querySelector('canvas');let lo,raf=0,last=0,night=app.dataset.mode!=='day';if(!cv)return{};
 const chat=()=>app.dataset.view==='chat';
 try{lo=new Loom(cv,{T:chat()?1:0,M:night?0:1,wake:()=>wake()})}catch(e){if(e)console.warn(e);app.dataset.kutch='still';return{destroy(){delete app.dataset.kutch}}}
 cv.addEventListener('webglcontextlost',()=>{if(!stop){stop=true;app.dataset.kutch='still'}});
 let greet=500,ptr=null,seen=0,sweep=-1,nextSweep=performance.now()+2600,timer=0,needle=null,stop=false;
 const size=()=>{const W=stage.clientWidth,H=stage.clientHeight,h=app.querySelector('.home h1');if(!W)return;if(h)greet=h.offsetTop+56;else greet=Math.min(H-300,greet);const d=Math.min(2,Math.max(1,devicePixelRatio||1));lo.layout(W,H,d,greet);if(reduced())lo.lite=[W*.42,H*.12];wake()};
 const ro=new ResizeObserver(size);ro.observe(stage);document.fonts?.ready.then(()=>!stop&&size());
 const wake=()=>{if(!raf&&!stop&&!document.hidden)raf=requestAnimationFrame(tick)};
 /* light: follows the pointer; left alone, it crosses the cloth now and then */
 const move=e=>{const b=stage.getBoundingClientRect();ptr=[e.clientX-b.left,e.clientY-b.top];seen=performance.now();if(!reduced()&&lo.T<1)wake()};app.addEventListener('pointermove',move,{passive:true});
 const vis=()=>{if(!document.hidden){last=0;wake()}};document.addEventListener('visibilitychange',vis);
 const BEAT=560;
 const phase=p=>{if((p==='think'||p==='tool')&&!needle&&!reduced()){needle={t0:performance.now()+(lo.T<.98?350:0),n:0};}
  if(needle)needle.kind=p;if(p==='idle'||p==='write'){if(needle)needle.end=true}wake()};
 function sewing(now){const n=needle;if(!n)return;const V=lo.vert,LEN=V?lo.H-120:lo.W-32,step=(V?23:15)/LEN,o=V?-17:-6,max=Math.floor(.97/step);if(now<n.t0){return}
  const k=Math.floor((now-n.t0)/BEAT),f=((now-n.t0)%BEAT)/BEAT;const c=n.kind==='tool'?[N.must,D.ind]:[N.rose,D.mad];
  if(n.end&&n.k!==undefined&&k!==n.k||lo.sewn.length>=max){needle=null;lo.nd=null;return}
  const i0=lo.sewn.length;if(n.k===undefined)n.k=k;if(k!==n.k){n.k=k;const s=i0*step+.012;lo.sewn.push({a:lo.at(s,o),b:lo.at(s+step*.56,o),t:now-90,n:c[0],d:c[1]})}
  const e=f<.62?0:(x=>x*x*(3-2*x))((f-.62)/.38),dip=Math.sin(Math.PI*Math.min(1,f/.62)),s=(lo.sewn.length+e)*step+.012,p=lo.at(s,o),nl=V?30:20,ang=dip*.16,A=V?[p[0]-Math.sin(ang)*nl,p[1]-nl*.55+dip*nl*.38]:[p[0]-nl*.55+dip*nl*.38,p[1]-Math.sin(ang)*nl],l=nl*(1-dip*.45),B=V?[p[0],A[1]+l]:[A[0]+l,p[1]];
  const pr=lo.sewn[lo.sewn.length-1];lo.nd={a:A,b:B,al:1,th:pr?[pr.b,[A[0],A[1]+(V?2:0)]]:null,c:c[0],cd:c[1]}}
 function tick(now){raf=0;const dt=last?Math.min(260,now-last):16;last=now;const r=reduced(),tt=chat()?1:0,tm=app.dataset.mode==='day'?1:0;let busy=false;
  if(r){lo.T=tt;lo.M=tm}else{const a=dt/(tt?1450:1350),b=dt/1150;if(lo.T!==tt){lo.T=tt>lo.T?Math.min(tt,lo.T+a):Math.max(tt,lo.T-a);busy=true}else if(!tt&&lo.sewn.length)lo.sewn=[];if(lo.M!==tm){lo.M=tm>lo.M?Math.min(tm,lo.M+b):Math.max(tm,lo.M-b);busy=true}}
  if(!r){let g;if(ptr&&now-seen<2500)g=ptr;else if(now>nextSweep){sweep=(now-nextSweep)/5200;if(sweep>=1){nextSweep=now+6500;sweep=-1}else g=[lo.W*(.1+1.05*sweep),lo.H*(.1+.22*Math.sin(sweep*3.1))]}
   if(g){const k=1-Math.exp(-dt/240),x=g[0]-lo.lite[0],y=g[1]-lo.lite[1];lo.lite[0]+=x*k;lo.lite[1]+=y*k;if(Math.abs(x)+Math.abs(y)>1||sweep>=0)busy=true}
   if(needle){sewing(now);busy=true}else if(lo.sewn.some(s=>now-s.t<450))busy=true}
  lo.draw(now);clearTimeout(timer);if(busy)wake();else{last=0;if(!r&&(lo.M<.5))timer=setTimeout(wake,Math.max(60,nextSweep-performance.now()+20))}}
 size();
 return{change(n,p){if(n.view==='home'&&p.view!=='home'){needle=null;lo.nd=null;requestAnimationFrame(()=>!stop&&size())}if(n.view==='chat'&&(p.view!=='chat'||n.chat!==p.chat||n.phase==='think'&&p.phase==='idle')){lo.sewn=[];needle=null;lo.nd=null}if(n.phase!==p.phase||n.view!==p.view)phase(n.phase);last=0;wake()},
  destroy(){stop=true;delete app.dataset.kutch;cancelAnimationFrame(raf);clearTimeout(timer);ro.disconnect();app.removeEventListener('pointermove',move);document.removeEventListener('visibilitychange',vis);lo.kill()}}}

/* ---------- small needlework ---------- */
const V=s=>`var(--k-${s})`;
const svg=(b,v=28,c='')=>`<svg viewBox="0 0 ${v} ${v}" fill="none" stroke-linecap="round" stroke-linejoin="round" class="${c}" aria-hidden="true">${b}</svg>`;
const mark=()=>{const P=[[15,3.6],[27,24.6],[3,24.6]],t=[];for(let e=0;e<3;e++){const a=P[e],b=P[(e+1)%3];for(let i=1;i<8;i++){const f=i/8,x=a[0]+(b[0]-a[0])*f,y=a[1]+(b[1]-a[1])*f;t.push(`M${x.toFixed(1)} ${y.toFixed(1)}L${(x+(15-x)*.21).toFixed(1)} ${(y+(17.6-y)*.21).toFixed(1)}`)}}
 return svg(`<path d="M15 2.6C16.700 2.600 17.300 3.900 18 5.200L28 22.700C29.200 25 28 26.800 25.600 26.700C18.500 26.100 11.500 26.200 4.400 26.700C2 26.800.8 25 2 22.700L12.100 5.100C12.800 3.800 13.400 2.600 15 2.600Z" fill="${V('rose')}"/><path d="${t.join('')}" stroke="${V('shell')}" stroke-width="1.35"/><circle cx="15" cy="18" r="5" fill="${V('must')}"/><circle cx="15" cy="18" r="3.500" fill="${V('glass')}"/><path d="M12.400 19.900A3.500 3.500 0 0 0 18.200 16.600Z" fill="${V('glass2')}"/>`,30)};
const think=()=>svg(`<g stroke="${V('rose')}" stroke-width="2.4">${[2.6,8.6,14.6,20.6].map((x,i)=>`<path class="k-st" style="animation-delay:${i*.56}s" d="M${x} 17.${i%2?2:6}h3.600"/>`).join('')}</g><g class="k-nd"><path d="M-1 17.400C1 16.300 9 16.700 13 17.400C9 18.100 1 18.500-1 17.400Z" fill="${V('steel')}"/><path d="M1.200 17.400h1.800" stroke="rgb(var(--page))" stroke-width=".7"/></g>`,28,'k-think');
const tool=n=>n==='calculator'?svg([0,1,2,3,4,5,6,7,8].map(i=>{const x=6+i%3*8,y=6+(i/3|0)*8;return`<g class="k-dot" style="animation-delay:${i*.18}s"><circle cx="${x}" cy="${y}" r="3" fill="${V(i%4===0?'must':'rose')}"/><circle cx="${x}" cy="${y}" r="1" fill="rgb(var(--page))"/></g>`}).join(''),28,'k-calc')
 :svg(`<path d="M18.800 18.800L25 25" stroke="${V('rose')}" stroke-width="3" stroke-dasharray="3.200 3.400"/><circle cx="12" cy="12" r="8.600" stroke="${V('must')}" stroke-width="3" stroke-dasharray="1.500 2.360" stroke-linecap="butt"/><clipPath id="kutch-gl"><circle cx="12" cy="12" r="6.600"/></clipPath><g clip-path="url(#kutch-gl)"><circle cx="12" cy="12" r="6.600" fill="${V('glass2')}"/><path class="k-glint" d="M-3 20L9 4h5L2 20Z" fill="${V('glass')}"/></g>`,28,'k-search');
const icons=[svg(`<path d="M5.500 11.500h14.500C20 18 17.500 22 12.700 22S5.500 18 5.500 11.500Z" fill="${V('rose')}"/><path d="M8.600 13.500l-.1 2M11.400 13.500v5.500M14.200 13.500v5.500M17 13.500l.1 2" stroke="${V('shell')}" stroke-width="1.300"/><path d="M20.200 13.200c4-.8 4.300 4.600-1.300 5" stroke="${V('must')}" stroke-width="2"/><path d="M7 25.200h11.500" stroke="${V('must')}" stroke-width="2" stroke-dasharray="3 3.300"/><path d="M10 8.500c-1.500-2 1.500-3 0-5.500M15 8.500c-1.500-2 1.500-3 0-5.500" stroke="${V('steel')}" stroke-width="1.600" stroke-dasharray="2.200 2.300"/>`),
 svg(`<path d="M7.500 14.500C2 14.300 2.500 7.800 7.500 8.200C8.700 2.500 17 2.400 18.300 7.400C25 6.600 26.500 14 20.500 14.500Z" fill="${V('ink')}"/><circle cx="13.300" cy="9.600" r="2.500" fill="${V('glass')}" stroke="${V('must')}" stroke-width="1.300"/><path d="M8 18l-2.500 7M14.500 18l-2.500 7M21 18l-2.500 7" stroke="${V('rose')}" stroke-width="2.100" stroke-dasharray="2.600 3.200"/>`),
 svg(`<path d="M10 6L3.500 14L10 22M18 6L24.500 14L18 22" stroke="${V('rose')}" stroke-width="2.700" stroke-dasharray="3.300 3.500"/><path d="M15.500 9L12.500 19" stroke="${V('must')}" stroke-width="2.400" stroke-dasharray="2.700 3.300"/>`)];
/* sidebar foot: the rest of the flock, far out on the salt, a few stitches each */
const side=()=>{const b=(x,y,s,k,f=1)=>{const n=k?'M-7 -31C-15 -37 -20 -27 -18 -16L-16 -7':'M-7 -31C-15 -34 -7 -46 -12 -52C-15 -55 -19 -52 -19 -48';
  return`<g transform="translate(${x} ${y}) scale(${s*f} ${s})"><g class="${k?'k-peck':''}" stroke-width="${2.5}"><path d="${n}" stroke="${V('blush')}"/></g><path d="M-9 -31C-3 -36 7 -35 14 -28M-8 -28.500C-2 -32 6 -31 12 -26.500M-6 -26C0 -28.500 4 -28 9 -25" stroke="${V('coral')}" stroke-width="2.600"/><path d="M1 -24L1.500 -1M5 -24L4 -1" stroke="${V('rose')}" stroke-width="1.300" stroke-dasharray="6 2.600"/></g>`};
 return`<svg class="k-flock" viewBox="0 0 272 150" fill="none" stroke-linecap="round"><path d="M0 119.500C60 117.500 180 121 272 118.500" stroke="${V('line')}" stroke-width="1.500" stroke-dasharray="7 6"/><path d="M118 126.500h96M34 131h66M150 136h78" stroke="${V('line')}" stroke-width="1.300" stroke-dasharray="5 9"/>${b(46,120,.5,0)}${b(68,119,.44,1)}${b(148,121,.78,0)}${b(186,122,.86,1)}${b(218,120,.62,0,-1)}</svg>`};
let WV;const weave=()=>{if(WV)return WV;const n=320,c=document.createElement('canvas');c.width=c.height=n;const x=c.getContext('2d'),im=x.createImageData(n,n);let q=9;const r=()=>(q=(q*48271)%2147483647)/2147483647-.5,row=[],col=[],w=Array.from({length:n*n},r);for(let i=0;i<n;i++){row.push(r());col.push(r())}
 for(let j=0;j<n;j++)for(let i=0;i<n;i++){let a=0,b=0;for(let k=0;k<9;k++){a+=w[j*n+(i+k)%n];b+=w[(j+k)%n*n+i]}const tw=((i+j)%4<2?.5:-.5),v=tw*.55+((i-j+n)%4<2?a:b)*.42+w[j*n+i]*.5,k=(j*n+i)*4,s=v>0?165:0;im.data[k]=s;im.data[k+1]=s*1.05;im.data[k+2]=s*1.4;im.data[k+3]=Math.min(46,Math.abs(v)*20)}
 x.putImageData(im,0,0);return WV=c.toDataURL('image/png')};
const still=c=>`<div class="k-cloth" style="background-image:url(${weave()})"></div><div class="k-still ${c||''}"></div>`;
pack=({mark,think,tool,icons,side,stage:()=>`${still()}<canvas></canvas>`,mount});
})();
export default pack;
