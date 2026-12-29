/* The caravan walks because you scroll. Figures are drawn on canvas from a few points and a gait. */

/* ---- figures: units where a camel's hump stands 100 above the ground, facing right, feet at y=0 ---- */
const f1=n=>Math.round(n*10)/10;
const smooth=(p,closed=true,k=.17)=>{const n=p.length,g=i=>closed?p[(i+n)%n]:p[Math.max(0,Math.min(n-1,i))];let d=`M${f1(p[0][0])} ${f1(p[0][1])}`;
 for(let i=0;i<(closed?n:n-1);i++){const a=g(i-1),b=g(i),c=g(i+1),e=g(i+2),s=b[2]?0:k,t=c[2]?0:k;d+=`C${f1(b[0]+(c[0]-a[0])*s)} ${f1(b[1]+(c[1]-a[1])*s)} ${f1(c[0]-(e[0]-b[0])*t)} ${f1(c[1]-(e[1]-b[1])*t)} ${f1(c[0])} ${f1(c[1])}`}return d+(closed?'Z':'')};
/* a brush stroke: points with half-widths, returned as one filled contour */
const brush=q=>{const L=[],R=[];q.forEach((a,i)=>{const b=q[Math.min(i+1,q.length-1)],c=q[Math.max(i-1,0)];let x=b[0]-c[0],y=b[1]-c[1],l=Math.hypot(x,y)||1;x/=l;y/=l;L.push([a[0]-y*a[2],a[1]+x*a[2]]);R.unshift([a[0]+y*a[2],a[1]-x*a[2]])});return smooth([...L,...R])};
const joint=(hx,hy,fx,fy,a,b,s)=>{const dx=fx-hx,dy=fy-hy,D=Math.min(Math.hypot(dx,dy),a+b-.05),A=Math.atan2(dy,dx),c=Math.acos((a*a+D*D-b*b)/(2*a*D));return[hx+a*Math.cos(A+s*c),hy+a*Math.sin(A+s*c)]};
/* a foot on the ground moves straight back at walking speed; in the air it swings forward */
const DUTY=.64,STEP=28,PER=STEP/DUTY; /* ground covered in one full cycle */
const foot=ph=>{ph=((ph%1)+1)%1;if(ph<DUTY)return[STEP/2-STEP*ph/DUTY,0,0];const t=(ph-DUTY)/(1-DUTY),e=t*t*(3-2*t);return[-STEP/2+STEP*e,-Math.sin(Math.PI*t)*8,Math.sin(Math.PI*t)]};
function camelLeg(front,ph,far){const[fx,fy,l]=foot(ph),o=far?3:0;
 if(front){const h=[27+o,-60],F=[29+o+fx,fy-3],k=joint(...h,...F,31,28,-1);
  return brush([[h[0]-1,h[1]-4,8],[h[0]+(k[0]-h[0])*.45,h[1]+(k[1]-h[1])*.45,5],[k[0],k[1]-3,3.7],[k[0]+.2,k[1]+2,3.8],[k[0]+(F[0]-k[0])*.45,k[1]+(F[1]-k[1])*.45,2.2],[F[0]-.6,F[1]-2,2.6]])+pad(F,l)}
 const h=[-33+o,-68],F=[-37+o+fx,fy-3],k=joint(...h,...F,39,30,1);
 const m=[h[0]+(k[0]-h[0])*.5+4,h[1]+(k[1]-h[1])*.5];
 return brush([[h[0],h[1],11],[m[0],m[1]-3,8.2],[k[0]+1.500,k[1]-5,3.6],[k[0],k[1],3.2],[k[0]+(F[0]-k[0])*.5,k[1]+(F[1]-k[1])*.5,2.2],[F[0]-.6,F[1]-2,2.6]])+pad(F,l)}
const pad=(F,l)=>{const r=l*.5,c=Math.cos(r),s=Math.sin(r);return smooth([[-4.200,.5],[-4,3],[6.800,3],[6.500,.8],[2,-3.800],[-3,-3.500]].map(([x,y])=>[F[0]+x*c-y*s,F[1]+x*s+y*c]))};
/* returns [[path, colourName], ...] back to front */
function camel(ph,kind,v=0){const o=[],w=Math.sin(ph*4*Math.PI),b=w*.8,n=Math.sin(ph*2*Math.PI+.6+v)*1.8,N=(x,y,k)=>[x+n*k*1.2,y+b+Math.abs(n)*.3*k];
 o.push([camelLeg(false,ph+.5,true),'far'],[camelLeg(true,ph+.62,true),'far']);
 o.push([camelLeg(false,ph,false),'hide'],[camelLeg(true,ph+.12,false),'hide']);
 const Y=y=>y+b;
 o.push([smooth([[-44,Y(-72)],[-41,Y(-80)],[-33,Y(-85)],[-22,Y(-90)],[-12,Y(-98)],[-3,Y(-101)],[6,Y(-97)],[15,Y(-88)],[25,Y(-83)],[35,Y(-79)],N(44,-77.500,.15),N(52,-82,.4),N(57,-91,.7),N(60,-102,1),N(62,-110,1),
  N(63,-116,1),N(65.500,-117.500,1),N(68,-114.500,1),N(73,-114,1),N(80,-109.500,1),N(87,-106.500,1),N(90,-103,1),N(88.500,-99.500,1),N(83,-98.500,1),N(76,-100.500,1),N(70,-101.500,1),N(67.500,-95,.85),N(64.500,-83,.6),N(57,-70,.35),[47,Y(-61)],[38,Y(-56)],[32,Y(-49)],[22,Y(-47)],[8,Y(-47.500)],[-10,Y(-51)],[-24,Y(-56)],[-36,Y(-60)]]),'hide']);
 o.push([brush([[-43,Y(-76),1.800],[-47.500+w*.8,Y(-66),1.200],[-47+w*1.500,Y(-55),1],[-46.500+w*2,Y(-49),2.200],[-46+w*2,Y(-44),.5]]),'far']);
 o.push([brush([N(78.500,-110.500,1).concat(.55),N(77,-105,1).concat(.6),N(77.500,-100,1).concat(.55)]),'red'],[brush([N(77,-105,1).concat(.5),N(70,-108,1).concat(.5),N(65,-111,1).concat(.5)]),'red']);
 o.push([brush([N(54,-86,.5).concat(1.300),N(58,-81,.5).concat(1.400),N(63.500,-79,.6).concat(1.300)]),'red'],[brush([N(60,-80,.5).concat(1.300),N(60.500,-74,.5).concat(1.800),N(60.500,-70.500,.5).concat(.6)]),'pale']);
 o.push([brush([N(70.500,-110.800,1).concat(.3),N(72.600,-111.400,1).concat(1),N(74.600,-110.300,1).concat(.3)]),'ink'],[brush([N(89,-102.300,1).concat(.3),N(85,-101.800,1).concat(.45),N(80.500,-103,1).concat(.2)]),'ink'],[brush([N(85.500,-105.600,1).concat(.3),N(87.300,-104.800,1).concat(.55)]),'ink']);
 o.push([brush([[37,Y(-74),.3],[36,Y(-66),1],[31,Y(-55),.8],[27,Y(-46),.2]]),'far'],[brush([[-22,Y(-70),.2],[-20,Y(-61),.9],[-22,Y(-56),.3]]),'far'],[brush([N(66,-96,.9).concat(.4),N(62.500,-84,.6).concat(1.500),N(55,-71.500,.35).concat(1.600),[45,Y(-62.500),.4]]),'far']);
 if(kind==='calf')return o;
 /* saddle cloth, hanging to the belly, with a border and tassels */
 o.push([smooth([[-23,Y(-91),1],[-12,Y(-99.500)],[-3,Y(-102.500)],[6,Y(-98.500)],[15,Y(-89),1],[17,Y(-75)],[17.500,Y(-60),1],[-2,Y(-57.500)],[-22,Y(-61),1],[-24,Y(-76)]]),kind==='cot'?'pale':'cloth']);
 o.push([brush([[-23,Y(-67),1.500],[-2,Y(-63.500),1.700],[17,Y(-66),1.500]]),kind==='cot'?'red':'pale']);
 o.push([brush([[-23.500,Y(-74),.8],[-2,Y(-71),.9],[17,Y(-73),.8]]),kind==='cot'?'blue':'red']);
 o.push([brush([[-12,Y(-95),.2],[-14,Y(-85),.7],[-14.500,Y(-76),.2]]),'fold'],[brush([[7,Y(-94),.2],[10,Y(-84),.7],[10.500,Y(-75),.2]]),'fold']);
 for(const x of[-20,-11,-2,7,15])o.push([brush([[x,Y(-60),.7],[x-w*.6,Y(-55),1.200],[x-w,Y(-52),.4]]),'red']);
 if(kind==='cot'){ /* the bed, tied on upside down, legs in the air; bedding rolled beneath */
  o.push([smooth([[-25,Y(-104)],[-10,Y(-110)],[8,Y(-109)],[20,Y(-102)],[17,Y(-95)],[-4,Y(-99)],[-23,Y(-95)]]),'blue'],[brush([[-24,Y(-100),.8],[-4,Y(-104),1],[19,Y(-99),.8]]),'pale']);
  const L=[[-31,-133],[-20,-129],[23,-131],[33,-126]];
  o.push([brush([[-20,Y(-109),1],[-20,Y(-128),1.500]]),'wood'],[brush([[23,Y(-108),1],[23.500,Y(-128),1.500]]),'wood']);
  o.push([brush([[-36,Y(-112),1.700],[0,Y(-111),1.500],[34,Y(-108),1.700]]),'wood']);
  o.push([brush([[-31,Y(-108),1.300],[-31,Y(-120),1.500],[-31.500,Y(-133),2.100]]),'wood'],[brush([[31,Y(-105),1.300],[31,Y(-117),1.500],[31.500,Y(-129),2.100]]),'wood'])}
 if(kind==='ride'){const s=n*.35;
  o.push([smooth([[-6,Y(-101)],[3,Y(-104)],[13,Y(-99)],[21,Y(-87)],[25,Y(-77)],[21,Y(-75)],[12,Y(-85)],[0,Y(-92)]]),'white'],[smooth([[21,Y(-78)],[25,Y(-78)],[30,Y(-73.500)],[28.500,Y(-72)],[21,Y(-74)]]),'wood']);
  o.push([smooth([[-9,Y(-98)],[-11,Y(-112)],[-8+s,Y(-127)],[-1+s,Y(-132)],[6+s,Y(-129)],[8+s,Y(-118)],[7,Y(-106)],[6,Y(-97)]]),'coat']);
  o.push([brush([[-5+s,Y(-126),.2],[-6,Y(-114),.7],[-3,Y(-101),.2]]),'coat2'],[brush([[1+s,Y(-126),2.700],[9,Y(-116),2.200],[18,Y(-110),1.500],[22,Y(-110),1.200]]),'coat'],[brush([[21,Y(-110),1.300],[24.500,Y(-110.500),1.200]]),'skin']);
  o.push([smooth([[1+s,Y(-131)],[.5+s,Y(-139)],[4+s,Y(-142)],[8.300+s,Y(-140)],[8.600+s,Y(-138)],[11+s,Y(-135.500),1],[8.900+s,Y(-134.800)],[8.300+s,Y(-131.300)],[4+s,Y(-129)]]),'skin']);
  o.push([smooth([[-2.500+s,Y(-139)],[-4+s,Y(-145)],[1+s,Y(-150)],[8+s,Y(-149)],[11.500+s,Y(-144)],[9+s,Y(-140)],[4+s,Y(-141)]]),'turban'],[brush([[5.500+s,Y(-133),.3],[8.300+s,Y(-134.200),1],[9.600+s,Y(-133),.4]]),'white'],[brush([[-2+s,Y(-143),1.400],[-7+s,Y(-135),1.800],[-11+w*.8,Y(-125),1.700],[-13+w*1.600,Y(-117),.6]]),'turban'])}
 return o}
function walker(ph,kind){const o=[],w=Math.sin(ph*4*Math.PI),b=-Math.abs(w)*.8,Y=y=>y+b;
 const leg=(p,c)=>{const[x,y]=foot(p),F=[x*.78+1,y*.6-1.500],k=joint(0,-40,...F,21,20,-1);return[[brush([[0,-42,4.200],[k[0],k[1],2.700],[F[0]-.6,F[1]-1,1.500]])+smooth([[F[0]-2.500,F[1]+1.500],[F[0]+5,F[1]+1.500],[F[0]+5.500,F[1]+.8],[F[0]+1,F[1]-2.600],[F[0]-2.500,F[1]-1.500]]),c]]};
 if(kind==='man'){
  o.push(...leg(ph+.5,'dim'),...leg(ph,'white'));
  o.push([smooth([[-5,Y(-64)],[-1,Y(-67)],[4.500,Y(-65)],[6,Y(-56)],[5,Y(-47)],[8.500,Y(-33)],[7.500,Y(-28)],[-1,Y(-26.500)],[-8.500,Y(-29)],[-6,Y(-46)]]),'white'],[brush([[-5.500,Y(-47),1.200],[0,Y(-45.500),1.500],[5.500,Y(-47),1.200]]),'red']);
  const h=[17,Y(-46)];o.push([brush([[h[0]-1.500,Y(-79),.8],[h[0],Y(-46),.9],[h[0]+2,Y(-3)+Math.abs(w),.7]]),'wood'],[brush([[1,Y(-62),2.400],[6,Y(-53),2],[h[0]-1,h[1]-2,1.200]]),'white'],[brush([[h[0]-3,h[1]-2,1.200],[h[0]+1,h[1]-1,1.200]]),'skin']);
  o.push([smooth([[-1,Y(-66)],[-1.500,Y(-72)],[2,Y(-75)],[5.800,Y(-73.500)],[6.200,Y(-72)],[8.400,Y(-69.800),1],[6.600,Y(-69)],[5.800,Y(-66)],[2,Y(-64)]]),'skin'],[smooth([[-4,Y(-72.500)],[-5.500,Y(-78)],[-1,Y(-82.500)],[5.500,Y(-81.500)],[8.500,Y(-77)],[6.500,Y(-73.500)],[1,Y(-74.500)]]),'turban'],[brush([[3.500,Y(-67.300),.3],[6,Y(-68.300),.9],[7.200,Y(-67.300),.3]]),'white'],[brush([[2.500,Y(-61),.2],[3.500,Y(-50),.5],[2,Y(-34),.2]]),'dim'],[brush([[-4,Y(-76),1.200],[-8,Y(-69),1.500],[-9.500+w,Y(-60),.5]]),'turban'])}
 else{const s=w*1.600;
  o.push([smooth([[-3+foot(ph)[0]*.4,-3],[2+foot(ph)[0]*.4,-4],[6+foot(ph)[0]*.4,-1],[5+foot(ph)[0]*.4,0],[-3+foot(ph)[0]*.4,0]]),'skin'],[smooth([[-3+foot(ph+.5)[0]*.4,-3],[2+foot(ph+.5)[0]*.4,-4],[6+foot(ph+.5)[0]*.4,-1],[5+foot(ph+.5)[0]*.4,0],[-3+foot(ph+.5)[0]*.4,0]]),'skin']);
  o.push([smooth([[-4,Y(-46)],[4,Y(-46)],[8,Y(-34)],[12+s,Y(-16)],[14+s,-5,1],[4+s*.5,-3],[-7,-3.500],[-15-s*.4,-5.500,1],[-11,Y(-24)],[-7,Y(-37)]]),'skirt'],[brush([[2,Y(-42),.2],[5,Y(-26),.7],[8,-9,.3]]),'coat2'],[brush([[-3,Y(-42),.2],[-5,Y(-26),.7],[-7,-9,.3]]),'coat2'],[brush([[-14-s*.4,-9,1.400],[0,-6.500,1.600],[13+s,-8.500,1.400]]),'pale']);
  o.push([smooth([[-4,Y(-44)],[-4,Y(-60)],[1,Y(-63)],[5,Y(-59)],[4.500,Y(-45)]]),'red'],[brush([[2,Y(-59),2],[7,Y(-51),1.700],[11,Y(-55),1.200]]),'skin']);
  o.push([smooth([[-1,Y(-62)],[-1,Y(-70)],[3,Y(-73)],[6,Y(-71)],[8.200,Y(-68),1],[6.400,Y(-67)],[6,Y(-64.500)],[3,Y(-62)]]),'skin']);
  o.push([smooth([[5,Y(-74)],[1,Y(-77)],[-4,Y(-74.500)],[-6.500,Y(-66)],[-9,Y(-52)],[-15,Y(-36)],[-22-w*2,Y(-24)],[-19-w*2,Y(-21)],[-10,Y(-25)],[-5,Y(-38)],[-1.500,Y(-52)],[1.500,Y(-61)],[2.500,Y(-69)]]),'cloth'],[brush([[-21-w*2,Y(-23),.9],[-13,Y(-38),.8],[-7,Y(-54),.7],[-3,Y(-70),.6]]),'pale'])}
 return o}
/* order of march, front to back: gap to the one ahead, in units */
const MARCH=[[0,'man',.1,.92],[92,'ride',.0,1],[190,'cot',.37,1.02],[118,'woman',.6,.9],[96,'camel',.72,.97],[122,'calf',.2,.62]];
const figure=(k,ph,v)=>k==='man'||k==='woman'?walker(ph*1.0,k):camel(ph,k,v);

const INK={"day": {"hide": "#a8683a", "far": "#7a4526", "red": "#b51f45", "pale": "#fff3dc", "cloth": "#12766c", "blue": "#2c3f97", "wood": "#54301f", "coat": "#b51f45", "skin": "#5b2f20", "turban": "#d92f5c", "white": "#fffaf0", "dim": "#c9bfae", "skirt": "#2c3f97", "ink": "#2a1224", "fold": "#0b4f4a", "coat2": "#1b2766", "shade": "#7a3a1c"}, "dawn": {"hide": "#5c2242", "far": "#3d1535", "red": "#f2a62c", "pale": "#ffe6c4", "cloth": "#14857c", "blue": "#2c3f97", "wood": "#3d1535", "coat": "#26307c", "skin": "#3a1626", "turban": "#f6b93b", "white": "#ffe9cf", "dim": "#d9a99a", "skirt": "#26307c", "ink": "#1f0a22", "fold": "#0b5a55", "coat2": "#141a52", "shade": "#3d0f35"}, "dusk": {"hide": "#a0514c", "far": "#6b2c48", "red": "#ffcf5e", "pale": "#ffe6c4", "cloth": "#14857c", "blue": "#2c3f97", "wood": "#3f1a35", "coat": "#c9224f", "skin": "#3f1a2c", "turban": "#ffcf5e", "white": "#ffeed8", "dim": "#c9bfae", "skirt": "#24306f", "ink": "#2a1224", "fold": "#0b4f4a", "coat2": "#1b2766", "shade": "#2a1148"}, "DAWN": [[-60, 662], [140, 668], [360, 650], [600, 600], [820, 566], [1000, 560], [1180, 580], [1360, 622], [1500, 650]], "WORLD": [[-160, 690], [150, 672], [420, 694], [720, 706], [1000, 676], [1300, 640], [1600, 646], [1850, 602], [2050, 588], [2300, 628], [2560, 662], [2800, 606], [2980, 590], [3220, 628], [3420, 640], [3640, 594], [3840, 596], [4100, 634], [4320, 600], [4560, 572], [4800, 584], [5100, 622], [5460, 640]]};
const curve=P=>{const n=P.length,G=P.map((p,i)=>{const a=P[i-1],b=P[i+1];if(!a)return(b[1]-p[1])/(b[0]-p[0]);if(!b)return(p[1]-a[1])/(p[0]-a[0]);const h=p[0]-a[0],k=b[0]-p[0];return(h*h*b[1]+(k*k-h*h)*p[1]-k*k*a[1])/(h*k*(h+k))});
 return x=>{x=Math.max(P[0][0],Math.min(P[n-1][0],x));let i=0;while(i<n-2&&x>P[i+1][0])i++;const[a,y]=P[i],[b,z]=P[i+1],h=b-a,t=(x-a)/h,q=t*t,c=q*t;return(2*c-3*q+1)*y+(c-2*q+t)*h*G[i]+(3*q-2*c)*z+(c-q)*h*G[i+1]}};
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),mix=(a,b,t)=>a+(b-a)*t,ease=t=>{t=clamp(t);return t*t*(3-2*t)};
const dawnY=curve(INK.DAWN),sandY=curve(INK.WORLD);
const LEN=MARCH.reduce((a,m)=>a+m[0],0);let run=0;const TROOP=MARCH.map(([g,k,ph,s])=>({k,ph,s,at:(run+=g)-LEN/2}));
const rgb=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)),blend=(A,B,t)=>{if(t<=0)return A;if(t>=1)return B;const C={};for(const k in A){const a=rgb(A[k]),b=rgb(B[k]);C[k]=`rgb(${a.map((v,i)=>Math.round(mix(v,b[i],t)))})`}return C};

/** When the page stands still: people who ask for less motion, and windows too short for the scenes. */
export const STILL='(prefers-reduced-motion: reduce),(max-height:500px)';
/** Starts the page inside `host`, the .karavan element, and returns a function that stops it. */
export default function mount(host){
const $=(s,e=host)=>e.querySelector(s),$$=(s,e=host)=>[...e.querySelectorAll(s)],move=host.classList.contains('move'),off=new AbortController(),on={signal:off.signal,passive:true};
let W=0,H=0,D=1,small=false;

/* one troop on one canvas pair. pose: {cx, ground(x)->y, z, step, face(i)->-1..1, ink, skew, fall} in css px */
const troop=(cs,cf,top,h)=>{const gs=cs.getContext('2d'),gf=cf.getContext('2d');let T=0;
 return{size(t,hh){T=t;for(const c of[cs,cf]){c.width=Math.round(W*D);c.height=Math.round(hh*D);c.style.height=hh+'px';c.style.transform=`translateY(${t}px)`}},
 draw(p,under){for(const g of[gs,gf]){g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,cs.width,cs.height)}if(under){gf.setTransform(D,0,0,D,0,-T*D);under(gf)}
  gs.fillStyle=p.ink.shade;TROOP.forEach((f,i)=>{const x=p.cx-f.at*p.z;if(x<-110*p.z||x>W+110*p.z)return;const y=p.ground(x)+3*p.z-T,k=p.z*f.s,fc=p.face?p.face(i):1,sx=Math.sign(fc||1)*Math.max(.1,Math.abs(fc)),L=figure(f.k,f.ph+p.step/f.s,f.at);
   gs.setTransform(sx*k*D,0,-p.skew*k*D,-p.fall*k*D,x*D,(y-p.z)*D);for(const[d]of L)gs.fill(new Path2D(d));
   gf.setTransform(sx*k*D,0,0,k*D,x*D,y*D);for(const[d,c]of L){gf.fillStyle=p.ink[c];gf.fill(new Path2D(d))}})}}};

/* ---- dawn ---- */
const dawn=$('.dawn'),dr=$('.dawn .ridge'),sun=$('.sun'),A=troop(...$$('.dawn canvas'));let dg={},born=0,t0=0;
const drawDawn=y=>{const u=H/900,w=dr.offsetWidth,l=dr.offsetLeft,top=dr.offsetTop-540*u,g=x=>top+dawnY((x-l)/w*1440)*u;
 const go=(born-1)*190*u+y*.42;A.draw({cx:dg.cx+go,ground:g,z:dg.z,step:go/dg.z/PER,ink:INK.dawn,skew:-.75,fall:.55});sun.style.transform=`translate3d(0,${(small?0:-y*.12)+(1-born)*46*u}px,0)`};

/* ---- the road: v is how far we have scrolled into it, in hundredths of a window ---- */
const road=$('.road'),land=$('.land'),world=$('.world'),noon=$('.noon'),gate=$('.gate'),two=$('.two'),three=$('.three'),talk=$('.talk'),wall=$('.wall-say'),stops=$$('.stop'),note=$('.note');
const Bt=troop(...$$('.land canvas'));
const KEY=[[-100,1560],[0,1680],[36,1700],[84,1770],[118,1830],[136,1950],[162,1965],[184,1500],[204,1490],[226,1090],[246,1080],[288,2690],[310,2705],[334,3490],[354,3505],[376,4270],[405,4440],[505,4860]];
const where=v=>{let i=0;while(i<KEY.length-2&&v>KEY[i+1][0])i++;const[a,x]=KEY[i],[b,z]=KEY[i+1];return mix(x,z,ease((v-a)/(b-a)))};
const LINE=[86,125,172,214,247,319,362];let rx=null,rv=0,shown=-2,rg={};
/* footprints: out, back, and out again, each a little lower on the slope */
const J=i=>((i*73)%17)/17-.5;
const prints=(g,x,v,cam,u,dy)=>{const legs=[];if(v>0)legs.push([1450,v<162?x:1965,13]);if(v>=162)legs.push([v<246?x:1080,1965,26]);if(v>=246)legs.push([1080,x,40]);
 g.fillStyle=v>330?'#2a1148':'#7a1f2c';g.globalAlpha=.62;for(const[a,b,d]of legs)for(let i=Math.ceil(Math.max(a,cam/u-20)/9),e=Math.min(b,(cam+W)/u+20)/9;i<e;i++){const px=i*9*u-cam,o=(d+(i%2?3.500:-2)+J(i)*3)*u,py=(sandY(i*9)*u)+dy+o;g.beginPath();g.ellipse(px,py,2.900*u,1.350*u,J(i)*.6,0,7);g.fill()}g.globalAlpha=1};
const drawRoad=(x,v)=>{const u=H/900,q=ease((v-40)/46),z=rg.z*mix(small?.94:.86,1,q),fx=rg.fx;let cam=x*u-W*mix(rg.f0,fx,q);cam=clamp(cam,-118*u,5398*u-W);const dy=mix(rg.dy,small?26*u:0,q);
 world.style.transform=`translate3d(${-cam-120*u}px,${dy}px,0)`;
 two.style.opacity=ease((x-2000)/800)*(v>240?1:0);three.style.opacity=ease((x-3400)/900);
 const turn=i=>1-2*ease((v-161-i*.9)/5)+2*ease((v-244-i*.9)/5);
 const ink=blend(INK.day,INK.dusk,ease((x-3300)/900));
 Bt.draw({cx:x*u-cam,ground:X=>sandY((X+cam)/u)*u+dy,z,step:x*u/z/PER,face:turn,ink,skew:mix(-.35,1.25,ease((x-1900)/2400)),fall:mix(.34,.5,ease((x-1900)/2400))},g=>prints(g,x,v,cam,u,dy));
 const s=mix(1,rg.S,Math.pow(clamp((v-40)/44),1.6));noon.style.transform=`scale(${s.toFixed(4)})`;noon.classList.toggle('gone',v>=84);noon.classList.toggle('on',v<40);
 const past=v>38;talk.classList.toggle('gone',past);wall.classList.toggle('gone',past);
 let n=-1;LINE.forEach((l,i)=>{if(v>=l)n=i});if(n!==shown){shown=n;stops.forEach((e,i)=>e.classList.toggle('on',i===n));note.classList.toggle('on',n>0)}note.style.visibility=v>398?'hidden':''};

/* ---- evening ---- */
const eve=$('.evening'),canopy=$('.canopy'),head=$('.head'),far=$('.far'),near=$('.near'),moon=$('.moon'),stars=$('.stars'),dusk=$('.dusk'),night=$('.night'),come=$('.come'),dsay=$('.dusk .say'),veil=$('.veil.dark'),mauve=$('.veil.mauve');
const drawEve=v=>{const a=ease((v-22)/44),b=ease((v-17)/56);
 canopy.style.transform=`translate3d(0,${-ease((v-20)/34)*W*.3-(v>0?0:0)}px,0)`;head.style.transform=`translate3d(${a*W*(small?1.3:.8)}px,${Math.sin(a*9)*6}px,0)`;
 mauve.style.opacity=ease((v-20)/26);veil.style.opacity=ease((v-40)/32);stars.style.opacity=ease((v-54)/24);moon.style.transform=`translate3d(0,${(1-b)*H*.4}px,0)`;moon.style.opacity=ease((v-38)/18);
 far.style.transform=`translate3d(0,${(1-b)*H*.95}px,0)`;near.style.transform=`translate3d(0,${(1-ease((v-34)/46))*H*.5}px,0)`;
 dsay.classList.toggle('gone',v>21);come.classList.toggle('gone',v<76);night.style.pointerEvents=v<76?'none':'';canopy.style.visibility=v>56?'hidden':''};


let tops={};
const measure=()=>{W=document.documentElement.clientWidth;const nh=dawn.offsetHeight;H=nh;D=Math.min(devicePixelRatio||1,2);small=matchMedia('(max-width:899px),(max-aspect-ratio:11/10)').matches;const u=H/900;
 dg={cx:small?W*.53:W*.705,z:(small?.5:1.16)*u};A.size(small?430*u:330*u,small?330*u:400*u);
 if(!move){drawDawn(0);return}
 H=$('.road .hold').offsetHeight;const U=H/900;let e=gate.offsetLeft,t=gate.offsetTop,w=gate.offsetWidth,h=gate.offsetHeight;
 const hx=small?[.13,.905,.18,.855]:[.145,.875,.24,.81],cx=e+w*(hx[0]+hx[1])/2,cy=t+h*(hx[2]+hx[3])/2;noon.style.transformOrigin=`${cx}px ${cy}px`;
 rg={z:(small?.56:.96)*U,fx:small?.5:.6,f0:cx/W,dy:small?t+h*.858-(sandY(1690)+62)*U:t+h*.81-(sandY(1690)+62)*U,S:1.12*Math.max(cx/(cx-e-w*hx[0]),(W-cx)/(e+w*hx[1]-cx),cy/(cy-t-h*hx[2]),(H-cy)/(t+h*hx[3]-cy))};
 Bt.size(400*U,460*U+Math.max(0,rg.dy)-(small?0:60*U));tops={road:road.offsetTop,eve:eve.offsetTop};rx=null;shown=-2};
let raf=0,last=0;
const frame=t=>{raf=0;const dt=Math.min(.05,(t-(last||t-16))/1000);last=t;let live=false;const y=scrollY;
 if(born<1){if(!t0)t0=t;born=clamp((t-t0)/4200);const k=born;born=1-Math.pow(1-k,2.600);if(k<1)live=true;else born=1;if(k<1){drawDawn(Math.min(y,H));born=Math.min(born,.99999)}}
 if(born>=1&&y<H*1.05)drawDawn(y);
 const v=(y-tops.road)/H*100;if(v>-105&&v<520){const to=where(v);if(rx===null||Math.abs(to-rx)>1500){rx=to;rv=v}const k=1-Math.exp(-dt*11);rx+=(to-rx)*k;rv+=(v-rv)*k;if(Math.abs(to-rx)>.4||Math.abs(v-rv)>.05)live=true;else{rx=to;rv=v}drawRoad(rx,rv)}else rx=null;
 const e=(y-tops.eve)/H*100;if(e>-110)drawEve(e);
 if(live&&!document.hidden)raf=requestAnimationFrame(frame);else last=0};
const wake=()=>{if(!raf&&move)raf=requestAnimationFrame(frame)};
let seen=null;
if(move){addEventListener('scroll',wake,on);document.addEventListener('visibilitychange',wake,on);
 seen=new IntersectionObserver(e=>e.forEach(x=>x.target.classList.toggle('burn',x.isIntersecting)));seen.observe($('.camp'));
 /* keyboard readers: bring a focused link's place into view */
 night.addEventListener('focusin',()=>{const y=tops.eve+H*1.24;if(scrollY<y-H*.1)scrollTo(0,y)},on);
 talk.addEventListener('focusin',()=>{if(Math.abs(scrollY-tops.road)>H*.36)scrollTo(0,tops.road+H*.05)},on)}
else born=1;
let rw=0,rt=0;const re=()=>{measure();wake()};addEventListener('resize',()=>{if(innerWidth===rw&&Math.abs(dawn.offsetHeight-H)<2)return;rw=innerWidth;clearTimeout(rt);rt=setTimeout(re,60)},on);
rw=innerWidth;re();addEventListener('load',re,on);document.fonts?.ready.then(()=>off.signal.aborted||re());
return()=>{off.abort();seen?.disconnect();clearTimeout(rt);cancelAnimationFrame(raf);raf=-1};
}
