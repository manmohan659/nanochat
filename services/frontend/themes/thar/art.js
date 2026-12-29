/** @type {any} */
let pack;
/* Thar, a direction for samosaChaat. Painted planes come from src/paint.py; the caravan and the window are drawn here. */
{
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

const U='/themes/thar/';
const RIDGE=[[-60,152],[120,164],[330,150],[560,96],[800,46],[960,34],[1110,52],[1290,104],[1500,150]];
const FRONT=[[-60,212],[150,238],[400,240],[640,214],[860,164],[1040,92],[1180,38],[1270,28],[1370,60],[1500,120]];
const grad=P=>P.map((p,i)=>{const a=P[i-1],b=P[i+1];if(!a)return(b[1]-p[1])/(b[0]-p[0]);if(!b)return(p[1]-a[1])/(p[0]-a[0]);
 const h0=p[0]-a[0],h1=b[0]-p[0];return(h0*h0*b[1]+(h1*h1-h0*h0)*p[1]-h1*h1*a[1])/(h0*h1*(h0+h1))}); /* numpy.gradient, so line and paint agree */
const along=(P,G)=>x=>{x=Math.max(-60,Math.min(1500,x));let i=0;while(i<P.length-2&&x>P[i+1][0])i++;const[a,y]=P[i],[b,z]=P[i+1],h=b-a,t=(x-a)/h,q=t*t,c=q*t;
 return(2*c-3*q+1)*y+(c-2*q+t)*h*G[i]+(3*q-2*c)*z+(c-q)*h*G[i+1]};
const ridge=along(RIDGE,grad(RIDGE)),front=along(FRONT,grad(FRONT));
const LEN=MARCH.reduce((a,m)=>a+m[0],0);let run=0;const TROOP=MARCH.map(([g,k,ph,s])=>({k,ph,s,at:(run+=g)-LEN/2}));
const INK={night:{hide:'#dcc294',far:'#a5865f',red:'#dd4f72',pale:'#f3e3c2',cloth:'#239683',blue:'#4a62cc',wood:'#9a6846',coat:'#c93a5f',skin:'#74402e',turban:'#f0c765',white:'#f6eedd',dim:'#bbab94',skirt:'#c93a5f',ink:'#3b1a28',fold:'#14695f',coat2:'#8e1c3c',shade:'#38081d'},
 day:{hide:'#a8683a',far:'#7a4526',red:'#b51f45',pale:'#fff3dc',cloth:'#12766c',blue:'#2c3f97',wood:'#54301f',coat:'#b51f45',skin:'#5b2f20',turban:'#d92f5c',white:'#fffaf0',dim:'#c9bfae',skirt:'#2c3f97',ink:'#2a1224',fold:'#0b4f4a',coat2:'#1b2766',shade:'#a07c62'}};
const paths=(L,C)=>L.map(([d,c])=>`<path d="${d}" fill="${C?C[c]:`var(--k-${c})`}"/>`).join('');
const svg=(vb,body,cls='')=>`<svg viewBox="${vb}" class="${cls}" fill="none">${body}</svg>`;
/* deterministic little irregularity for the drawn icons */
const B=(pts,c)=>`<path d="${brush(pts)}" fill="${c}"/>`;
const c={a:'var(--k-red)',b:'var(--k-cloth)',s:'var(--k-line)',i:'var(--k-blue)',y:'var(--k-turban)'};

const mark=()=>svg('0 0 30 30',
 `<path d="M14.6 2.300C15.700 1.700 16.700 2.300 17.500 3.600C21.200 9.500 25.300 16.400 28.300 23.200C29.100 25.200 28.300 26.700 26.200 27C18.800 28 11.400 28 4 27.100C1.700 26.800 1 25.100 2 23.200C5.400 16.200 9.600 9.200 13.200 3.600C13.600 3 14 2.600 14.600 2.300Z" fill="${c.a}"/>
 <path d="M15.300 2.100C16.200 2 16.900 2.600 17.500 3.600C21.200 9.500 25.300 16.400 28.300 23.200C29.100 25.200 28.300 26.700 26.200 27C21.500 27.600 16.900 27.800 12.200 27.600C17.200 23.300 19.300 18.800 18.600 13.800C18.100 10 16.400 6 15.300 2.100Z" fill="${c.b}"/>`+
 B([[11.300,8.500,.3],[14.500,9.700,.75],[17.300,9.200,.45]],c.s)+B([[7.300,15.200,.4],[11,17.600,.95],[15,15.800,.9],[18.600,17,.6]],c.s)+B([[3.400,22.300,.4],[7.500,24.200,1.050],[12,21.900,1],[16.300,23.100,.6]],c.s)+
 B([[17.700,9.500,.4],[20.300,13,.7],[22.600,14.300,.4]],c.s)+B([[18.500,17.300,.5],[21.200,18.900,.9],[24.400,22.600,.9],[27.700,23.600,.4]],c.s));

/* the thinking beast: eight positions of one stride */
const FR=8;const think=()=>{const base=camel(0,'plain').filter(([,k])=>!['ink','fold'].includes(k));const legs=[],body=[];base.forEach((p,i)=>(i<4?legs:body).push(p));
 let h='';for(let i=0;i<FR;i++){const f=camel(i/FR,'calf');h+=`<g class="tf" style="--i:${i}">${paths(f.slice(0,2))}${paths(f.slice(2,4))}</g>`}
 return svg('-54 -128 150 134',h+`<g class="tb">${paths(body)}</g>`,'thar-think')};
const tool=n=>n==='calculator'
 ?svg('0 0 28 28',[0,1,2,3,4,5,6,7,8].map(i=>{const x=6+(i%3)*8+(i%2?.4:-.3),y=6+(i/3|0)*8+(i%3===1?.5:-.2),r=2.600+(i*7%5)*.12;return`<path class="td" style="--i:${i}" d="${smooth([[x-r,y],[x-.4,y-r*1.050],[x+r,y+.3],[x+.2,y+r]],true,.28)}" fill="${[c.a,c.s,c.b][(i*2+(i/3|0))%3]}"/>`}).join(''),'thar-dots')
 :svg('0 0 28 28',`<g class="tl">`+B([[14,1,.6],[13.700,4,.7],[14,6.500,.6]],c.s)+`<path d="M9.500 9.500C10.500 7 12 6 14 6C16 6 17.500 7 18.500 9.500Z" fill="${c.a}"/><path d="M9.200 10.500C8 14 8.200 17.500 9.600 20.700C12.500 21.300 15.600 21.300 18.400 20.700C19.800 17.500 20 14 18.800 10.500C15.600 10 12.400 10 9.200 10.500Z" fill="${c.b}"/><path class="tw2" d="M14 12.200C15.900 14.200 16.600 15.600 16.200 17.400C15.700 19.200 12.400 19.200 11.800 17.400C11.300 15.600 12.300 14.200 14 12.200Z" fill="${c.y}"/><path d="M8.800 21.500C12.200 22.300 15.800 22.300 19.200 21.500L18.300 24C15.500 24.600 12.500 24.600 9.700 24Z" fill="${c.a}"/></g>`,'thar-lamp');
const icons=[
 svg('0 0 28 28',`<path d="M6 11.200C10.500 12.300 16.500 12.300 21 11.200C20.600 16.500 19.800 21.300 18.300 25.300C15 26.200 11.800 26.200 8.600 25.300C7.200 21.300 6.300 16.500 6 11.200Z" fill="${c.a}"/>`+B([[7,16,.5],[10,17.600,.9],[13.500,16.200,.9],[17,17.600,.9],[20.200,16,.5]],c.s)+B([[7.800,20.500,.4],[10.500,21.700,.7],[13.500,20.500,.7],[16.500,21.700,.7],[19.300,20.500,.4]],c.s)+B([[10.300,9,.4],[8.900,6.500,.9],[11,4.300,.8],[10,1.800,.3]],c.b)+B([[16,9,.4],[14.700,6.300,.9],[17,3.900,.8],[16.200,1.200,.3]],c.b)),
 svg('0 0 28 28',`<path d="M3.500 13C2 10.500 4 7.500 7 8C7.800 4.300 12.500 2.700 15.500 5.300C18.500 4 22 5.600 22.300 8.700C25.300 8.700 26.500 11.300 25 13.300C18 14.300 10.500 14.200 3.500 13Z" fill="${c.i}"/>`+[[8,.0],[14,1],[20,.3]].map(([x,o],i)=>B([[x+1,16+o,.4],[x-1.300,18.500+o,1],[x+.4,21+o,.9],[x-2.200,25.500+o*.6,.3]],[c.b,c.a,c.b][i])).join('')),
 svg('0 0 28 28',B([[9.500,5.500,.5],[6,9.500,1.300],[2.500,14,1.400],[6,18.500,1.300],[9.300,22.500,.5]],c.a)+B([[18.500,5.500,.5],[22,9.500,1.300],[25.500,14,1.400],[22,18.500,1.300],[18.700,22.500,.5]],c.b)+B([[16.300,4,.4],[14,11,1],[14.200,17,1],[11.700,24.200,.4]],c.i))];

/* a jharokha in a blue wall. One lamp is lit inside. Units: 272 wide, 340 high */
const window_=()=>{const P=(d,f,x='')=>`<path d="${d}" fill="var(--w-${f})" ${x}/>`,b=(p,f)=>P(brush(p),f);let s='';
 s+=P(`M-4 28${[...Array(8)].map((_,i)=>{const x=-6+i*36,y=26-i*.8;return`L${x+3} ${y+.6}C${x+2} ${y-9} ${x+7} ${y-13} ${x+12} ${y-17}C${x+14} ${y-19} ${x+15} ${y-22} ${x+16.5} ${y-24}C${x+18} ${y-21} ${x+19} ${y-19} ${x+21} ${y-17}C${x+27} ${y-13} ${x+31} ${y-9} ${x+30} ${y}`}).join('')}L276 20L276 364L-4 364Z`,'wall');
 s+=b([[-4,34,1.500],[60,32,2.200],[134,30.500,1.500],[210,29,2.200],[276,27,1.500]],'edge')+b([[-4,42,.5],[80,40,.9],[180,37,.5],[276,35,.8]],'edge');
 /* roof: a swooping bangla eave */
 s+=P('M136 81C137 78 136 74 138 70C140 74 139 78 140 81Z','stone');
 s+=P('M82 122C96 104 113 90 137 80C163 90 180 104 194 122C186 116 178 113 171 113C149 107 127 107 105 113C98 113 90 116 82 122Z','stone');
 s+=b([[92,113,.4],[112,99,1],[137,91,1.200],[163,99,1],[184,113,.4]],'red')+b([[112,106,.3],[137,100,.7],[162,106,.3]],'edge');
 for(let i=0;i<9;i++){const x=93+i*11;s+=b([[x,113.500+Math.abs(i-4)*.9,1.200],[x+.3,118+Math.abs(i-4)*.9,1.500],[x,121+Math.abs(i-4)*.9,.3]],'red')}
 s+=P('M99 118C125 113 151 113 177 118L176 126C150 122 126 122 100 126Z','stone2');
 /* room */
 s+=P('M103 125C126 121 150 121 173 125L173 216L103 216Z','stone');
 s+=`<path d="M112 214L112 160C112 154 115 152 118 152C117 147 121 143 125 144C126 139 131 136 134 137C135 134 137 132 138 130C139 132 141 134 142 137C146 136 150 139 151 144C155 143 159 147 158 152C161 152 164 154 164 160L164 214Z" fill="var(--w-dark)"/><path class="lit" d="M112 214L112 160C112 154 115 152 118 152C117 147 121 143 125 144C126 139 131 136 134 137C135 134 137 132 138 130C139 132 141 134 142 137C146 136 150 139 151 144C155 143 159 147 158 152C161 152 164 154 164 160L164 214Z" fill="var(--w-lamp)"/>`;
 /* lamp inside, and shutters for the day */
 s+=`<g class="lit">`+b([[138,131,.5],[138.300,146,.6],[138,158,.5]],'red')+P('M132 163C133 159 136 158 138 158C141 158 143 159 144.500 163L142 171C139.500 172 136.500 172 134.500 171Z','red')+P('M138 160.500C140 163 140.500 165 139.500 167C138.500 168 137 168 136.500 167C135.800 165 136.500 163 138 160.500Z','flame')+`</g>`;
 s+=`<g class="shut l"><path d="M112 214L112 158C116 148 126 140 138 131L138 214Z" fill="var(--w-shut)"/>${b([[117,163,.7],[116.700,185,.8],[117,209,.7]],'shut2')}${b([[132,150,.7],[131.700,180,.8],[132,209,.7]],'shut2')}${b([[116,184,.6],[124,183.500,.8],[133,184,.6]],'shut2')}</g><g class="shut r"><path d="M164 214L164 158C160 148 150 140 138 131L138 214Z" fill="var(--w-shut)"/>${b([[159,163,.7],[159.300,185,.8],[159,209,.7]],'shut2')}${b([[144,150,.7],[144.300,180,.8],[144,209,.7]],'shut2')}${b([[143,184,.6],[152,183.500,.8],[160,184,.6]],'shut2')}</g>`;
 /* slender columns */
 for(const x of[107.500,168.500])s+=b([[x,128,3.200],[x,134,2],[x+.2,160,2.400],[x,196,2.200],[x,204,3.200],[x,216,3.400]],'stone2')+b([[x-3.500,136,.8],[x,136.300,1.100],[x+3.500,136,.8]],'red')+b([[x-3.500,201,.8],[x,201.300,1.100],[x+3.500,201,.8]],'red');
 /* parapet: pierced stone */
 s+=P('M94 213C123 210 153 210 182 213L181 219C152 216.500 124 216.500 95 219Z','stone2')+P('M98 218C125 215.500 151 215.500 178 218L177 247C151 249.500 125 249.500 99 247Z','stone');
 for(let r=0;r<3;r++)for(let i=0;i<8-(r%2);i++){const x=104.500+i*9.600+(r%2)*4.800,y=224.500+r*7.600;s+=P(smooth([[x-3.300,y],[x,y-3.200],[x+3.300,y],[x,y+3.200]],true,.06),'pierce')}
 s+=P('M94 246C123 249.500 153 249.500 182 246L181 252.500C152 256 124 256 95 252.500Z','stone2');
 /* corbel, petal upon petal, tapering into the wall */
 s+=P('M99 254C124 257.500 152 257.500 177 254C175 266 166 274 157 278C151 289 145 295 138 303C131 295 125 289 119 278C110 274 101 266 99 254Z','stone');
 for(let i=0;i<7;i++){const x=106+i*10.700,o=Math.abs(i-3);s+=b([[x,257.500,.4],[x+(138-x)*.10,262,2.500],[x+(138-x)*.22,269-o*.8,1.800],[x+(138-x)*.32,273-o*1.300,.3]],'red')}
 s+=b([[118,277,.8],[138,281,1.500],[158,277,.8]],'stone2');for(let i=0;i<4;i++){const x=126+i*8;s+=b([[x,281.500,.3],[x+(138-x)*.25,286,1.800],[x+(138-x)*.55,292,.3]],'red')}
 /* its shadow on the wall, turning with the light */
 const sh=P('M178 124C190 140 196 160 197 190L196 250C190 270 176 286 160 302C152 306 146 306 140 304C150 292 166 276 178 254Z','shadow');
 return{edge:s.match(/d="([^"]+)"/)[1],sh:`<g class="ws">${sh}</g>`,wall:s.slice(0,s.indexOf('<path d="M136 81')),rest:s.slice(s.indexOf('<path d="M136 81'))}};
const side=()=>{const w=window_();return svg('0 -40 272 400',`<clipPath id="thar-wall"><path d="${w.edge}"/></clipPath>`+w.wall+`<g clip-path="url(#thar-wall)"><image href="${U}plaster.webp" y="-6" width="272" height="366" preserveAspectRatio="none"/></g><g transform="matrix(1.42 0 0 1.05 -58 6)">${w.sh}${w.rest}</g>`,'thar-window').replace('<svg','<svg preserveAspectRatio="xMidYMax slice"')};

/* demoiselle cranes, which winter in the Thar */
const cranes=()=>{const one=(x,y,s,f)=>`<g transform="translate(${x} ${y}) scale(${s})">`+B([[-12,1,.3],[-5,0,.8],[2,0,1.900],[9,-.4,.9],[17,-1,.5],[20,-.5,.2]],'#26306b')+B([[1,-.5,1.500],[f?-4:-1,-7,1.500],[f?-11:-7,-12,.3]],'#26306b')+B([[2,.5,1.500],[f?2:5,f?-8:7,1.200],[f?-1:3,f?-15:13,.3]],'#4a568f')+`</g>`;
 let h='';[[0,30,1,0],[-30,22,.92,1],[-27,44,.9,0],[-58,17,.86,0],[-56,55,.84,1],[-88,13,.8,1],[-85,68,.8,0],[-118,8,.76,0],[-150,5,.72,1]].forEach(([x,y,s,f])=>h+=one(x+170,y+8,s*.72,f));return svg('0 0 200 90',h,'cranes')};

const stage=()=>`<div class="sky-day"></div><div class="sky-night"></div><img class="moon" src="${U}moon.webp" alt=""><div class="flock">${cranes()}</div>
<div class="far"><img class="n" src="${U}ridge-night.webp" alt=""><img class="d" src="${U}ridge-day.webp" alt=""></div>
<div class="troop"><canvas class="sh"></canvas><canvas class="fg"></canvas></div>
<div class="near"><img class="n" src="${U}cloth-night.webp" alt=""><img class="d" src="${U}cloth-day.webp" alt=""></div>`;


const mix=(a,b,t)=>{let r='rgb(';for(let i=0;i<3;i++){const x=parseInt(a.substr(1+i*2,2),16),y=parseInt(b.substr(1+i*2,2),16);r+=Math.round(x+(y-x)*t)+(i<2?',':')')}return r};
const lerp=(a,b,t)=>a+(b-a)*t,clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));

function mount({app,stage,reduced}){
 const q=s=>stage.querySelector(s),far=q('.far'),near=q('.near'),troop=q('.troop'),cs=q('.sh'),cf=q('.fg'),gs=cs.getContext('2d'),gf=cf.getContext('2d'),sky=[q('.sky-night'),q('.sky-day')],moon=q('.moon'),flock=q('.flock');
 let W=0,H=0,dpr=1,dock=100,raf=0,last=0,cx=null,step=0,rest=0;
 const HB=340,UP=150; /* the strip of canvas that travels with the horizon */
 const S={p:{x:0,v:0,to:0},m:{x:app.dataset.mode==='day'?1:0,v:0,to:0},w:{x:0,v:0,to:0}};S.m.to=S.m.x;
 const g={};
 function measure(){const r=stage.getBoundingClientRect();W=r.width;H=r.height;dpr=Math.min(devicePixelRatio||1,2);const ph=W<620;
  g.sx=Math.max(W/1440,ph?.66:.72);g.sy=clamp(H/1045,.62,1.25);g.ox=ph?W*.5-900*g.sx:(W-1440*g.sx)*.55;
  g.y0=H*(ph?.105:.139);g.n0=H*(ph?.69:.578);g.z0=ph?.5:clamp(W/1168*.76,.62,.95);g.z1=ph?.27:.31;g.sq=.2*g.sy;
  if(!ph)g.z0=Math.min(g.z0,Math.max(.56,H/848*.86));g.y0=Math.max(g.y0,136*g.z0+(ph?56:26)-34*g.sy); /* heads stay clear of the buttons */
  for(const b of app.querySelectorAll('.sug')){const R=document.createRange();R.selectNodeContents(b.lastChild);const k=R.getBoundingClientRect();
   if(k.width)g.n0=Math.max(g.n0,k.bottom-r.top+app.querySelector('.scroll-y').scrollTop+16-front((k.right+10-r.left-g.ox)/g.sx)*g.sy)}
  const top=dockTop();g.y1=top-34*g.sq-(ph?5:7);
  for(const e of[far,near]){e.style.width=1440*g.sx+'px';e.style.left=g.ox+'px'}far.style.height=780*g.sy+'px';near.style.height=Math.max(520*g.sy,H-g.n0+30)+'px';
  for(const c of[cs,cf]){c.width=Math.round(W*dpr);c.height=HB*dpr;c.style.width=W+'px'}
  sky[0].style.height=330*g.sy+'px';if(cx===null)cx=W*(ph?.52:.655);S.w.x;draw()}
 /* composer top in conversation: dock is 0-high while hidden on the new chat screen, so use its fixed parts */
 function dockTop(){const d=app.querySelector('.dock');if(d&&!d.hidden&&d.querySelector('.composer'))g.dock=H-(d.offsetTop+parseFloat(getComputedStyle(d).paddingTop));return H-(g.dock||98)}
 function draw(){const p=S.p.x,m=clamp(S.m.x),e=clamp(p,-.03,1.03);
  const oy=lerp(g.y0,g.y1,e),sy=lerp(g.sy,g.sq,e),z=lerp(g.z0,g.z1,e);
  far.style.transform=`translate3d(0,${oy.toFixed(2)}px,0) scaleY(${(sy/g.sy).toFixed(4)})`;
  near.style.transform=`translate3d(0,${lerp(g.n0,H+30,clamp(e*1.25,-.03,1.05)).toFixed(2)}px,0)`;
  const o=clamp(1-e*1.35);sky[0].style.opacity=o*clamp(1-m*2.2);sky[1].style.opacity=o*m;sky[0].style.transform=`translate3d(0,${(-60*e).toFixed(1)}px,0)`;
  moon.style.opacity=W<620?0:clamp(1-e*1.7);moon.style.transform=`translate3d(${(W*(W<620?.2:.135)).toFixed(1)}px,${(H*(W<620?.075:.09)+ (m*.30+e*.25)*H).toFixed(1)}px,0)`;
  flock.style.opacity=clamp(1-e*1.7)*clamp(m*1.6-.6);flock.style.transform=`translate3d(${(W*(W<620?.06:.17)-(1-m)*110-e*60).toFixed(1)}px,${(H*.085-(1-m)*26-e*40).toFixed(1)}px,0)`;
  const top=oy+34*sy-UP;troop.style.transform=`translate3d(0,${top.toFixed(2)}px,0)`;
  for(const c of[gs,gf]){c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,cs.width,cs.height)}
  const C={};for(const k in INK.night)C[k]=mix(INK.night[k],INK.day[k],m);
  const L=LEN*z+190*z,span=W+L;const skew=lerp(-.95,1.15,m),fall=lerp(.72,.5,m)*lerp(1,.45,e);
  for(const f of TROOP){let x=cx+f.at*z;if(x<-70*z)x+=span;if(x>W+90*z)continue;const y=oy+ridge((x-g.ox)/g.sx)*sy-top+3*z,k=z*f.s,ls=figure(f.k,f.ph+step/f.s,f.at);
   gs.fillStyle=C.shade;gs.setTransform(-k*dpr,0,-skew*k*dpr,-fall*k*dpr,x*dpr,(y-1*z)*dpr);for(const[d]of ls)gs.fill(new Path2D(d));
   gf.setTransform(-k*dpr,0,0,k*dpr,x*dpr,y*dpr);for(const[d,c]of ls){gf.fillStyle=C[c];gf.fill(new Path2D(d))}}}
 const spring=(s,om,dt)=>{const a=s.x-s.to,ex=Math.exp(-om*dt),b=(s.v+om*a)*dt;s.x=s.to+(a+b)*ex;s.v=(s.v-om*b)*ex;const live=Math.abs(s.x-s.to)>.001||Math.abs(s.v)>.004;if(!live){s.x=s.to;s.v=0}return live};
 function tick(t){raf=0;const dt=Math.min((t-(last||t-16))/1000,.05);last=t;if(rest>0){rest-=dt;if(rest<=0&&S.w.to<2&&!busy())S.w.to=0}
  let live=rest>0;live=spring(S.p,5.2,dt)||live;live=spring(S.m,3.6,dt)||live;live=spring(S.w,3.4,dt)||live;
  const u=30*S.w.x*dt,z=lerp(g.z0,g.z1,clamp(S.p.x));cx-=u*z;step+=u/PER;const L=(LEN+190)*z;if(cx<-L/2)cx+=W+L;
  draw();if(live||S.w.to>0)raf=requestAnimationFrame(tick);else last=0}
 const busy=()=>/think|tool/.test(app.dataset.phase);
 const wake=()=>{if(!raf)raf=requestAnimationFrame(tick)};
 function change(now,prev){S.p.to=now.view==='chat'?1:0;S.m.to=now.mode==='day'?1:0;
  if(now.view!==prev.view||now.view==='home')measure();if(now.view!==prev.view)rest=now.view==='home'?7:1.6;
  S.w.to=busy()||rest>0?1:0;
  if(reduced()){for(const k in S){S[k].x=S[k].to;S[k].v=0}S.w.x=S.w.to=0;rest=0;measure();return}wake()}
 const ro=new ResizeObserver(()=>measure());ro.observe(stage);measure();document.fonts?.ready.then(()=>raf===-1||measure());
 if(!reduced()){rest=6;S.w.to=1;wake()}
 return{change,destroy(){cancelAnimationFrame(raf);raf=-1;ro.disconnect()}}}

pack=({mark,think,tool,icons,stage,side,mount});
}
export default pack;
