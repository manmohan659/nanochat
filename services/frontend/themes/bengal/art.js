/** @type {any} */
let pack;
(()=>{
const N=(n)=>`<div class="bn-l bn-${n}"></div>`;
// small lines: filled brush touches, thick where the hand presses
const svg=(b,v='0 0 28 28')=>`<svg viewBox="${v}" aria-hidden="true">${b}</svg>`;
const ink=(d,c='')=>`<path class="bn-i ${c}" d="${d}"/>`;
const ring=(c)=>`<svg class="bn-ring ${c}" viewBox="0 0 200 40"><path d="M3 20C6 7 52 2 104 2.500 158 3 196 9 197.500 20 196 32 150 38.500 98 38 47 37.500 5 32 3 20ZM7 20.500C10 31 52 35.500 99 35.800 150 36 191 30 193.500 20.300 191 11 156 5.500 104 5 55 4.500 10 10 7 20.500Z"/></svg>`;
const boat=`<div class="bn-boat"><div class="bn-bob"><div class="bn-turn">
 ${N('back')}${N('lampin')}${N('sail')}<div class="bn-row">${N('oar')}</div>${N('ink')}<div class="bn-man">${N('mback')}${N('body')}</div>
 </div></div>${ring('a')}${ring('b')}<i class="bn-glint g1"></i><i class="bn-glint g2"></i><i class="bn-glint g3"></i></div>`;
const lamps=[[5,87.5,1],[13.5,85.6,.62],[24,88.6,1.15],[37,85.9,.7],[48,87.2,.55]].map(([x,y,s],i)=>
 `<svg class="bn-lamp" style="left:${x}%;top:${y}%;--s:${s};--i:${i}" viewBox="0 0 40 90"><path class="h" d="M1 24.500C8 29.500 27 31 39.500 21.500 35 32.500 12 35.500 1 24.500ZM28.400 27C28.600 20 28.300 13 27.600 7L28.800 6.800C29.800 13 30 20 29.900 26.500ZM12 26.300C12.300 22.500 11.500 21.500 12.500 18.500 13.200 16.800 15 17 15.500 18.700 16.300 21.500 16 24 16.500 27Z"/><path class="f" d="M24.800 9.200C26.500 8 29 8.200 30.700 9.400 31.700 12 31.500 14.700 30.400 17 28.500 18 26.500 17.800 25 16.800 23.900 14.500 23.900 11.500 24.800 9.200Z"/><path class="r" d="M21 39C25 37.500 31 38 35 39.500 31 41.700 25 41.600 21 39ZM24 47.500C27 46.300 32 46.500 34.500 48 31.500 50 27 49.700 24 47.500ZM20 57C24 55.800 28 56 31 57.200 28 59 23 58.800 20 57ZM25 67C27 66 30 66.200 32 67 30 68.300 27 68.300 25 67Z"/></svg>`).join('');
const cloud=n=>`<div class="bn-cloud bn-c-${n}"><b class="d"></b><b class="n"></b></div>`;
const stage=(x='')=>`<div class="bn-art ${x}"><div class="bn-scene">${N('curtain')}${cloud('far')}${cloud('near')}${N('river')}<div class="bn-lamps">${lamps}</div>
 <div class="bn-rain r1"></div><div class="bn-rain r2"></div>${N('line')}${boat}<div class="bn-veil"></div></div></div>`;
// kantha: rows of running stitch that part around one hilsa
const side=()=>{let s=9;const r=()=>(s=(s*16807)%2147483647)/2147483647;let o='';
 const top=x=>132-27*Math.sin(Math.PI*Math.min(1,Math.max(0,(x-62)/140)))**.8,bot=x=>132+25*Math.sin(Math.PI*Math.min(1,Math.max(0,(x-62)/140)))**.8;
 for(let k=0;k<13;k++){let x=-6+r()*10;const y0=44+k*14.500;while(x<276){const l=7+r()*4.500,g=4.500+r()*2.500,Y=q=>{const d=(y0-132)/14.500,f=Math.exp(-(((q-132)/74)**2)*1.1),p=d<0?-1:1;return y0+p*f*30*Math.exp(-Math.abs(d)/3.2)+2.500*Math.sin(q/23+k*.7)};
  const a=x,b=x+l;if(!(k===6&&b>44&&a<232))o+=`<path d="M${a.toFixed(1)} ${Y(a).toFixed(1)}L${b.toFixed(1)} ${(Y(b)+r()*.8-.4).toFixed(1)}"/>`;x=b+g}}
 return`<svg class="bn-kantha" viewBox="0 0 272 240" preserveAspectRatio="xMidYMax slice"><g class="w">${o}</g>
 </svg><div class="bn-fish"></div>`};
const D={
 // the samosa as a sail
 mark:()=>svg('<path class="bn-r" d="M17.300 2.600C20.500 7.200 23.400 12.600 25.400 18.300 19.300 20.300 12 20.700 5.300 19.500 8.200 13.200 12.400 7.200 17.300 2.600Z"/><path class="bn-st" d="M8.700 17.200C12.700 17.800 18 17.500 22.300 16.400"/><path class="bn-i" d="M1.600 20.300C5.600 23.300 10.300 24.200 15.300 24 20.800 23.800 25.400 21.900 29 17.700 27.600 24.700 21.800 28.300 15.400 28.400 9 28.500 3.700 25.600 1.600 20.300Z"/>','0 0 30 30'),
 think:()=>svg(`<path class="bn-r bn-drop" d="M15.200 3C17.400 6.600 18 8.800 17 10.500 15.800 12 13.500 11.700 12.900 10 12.500 8 13.800 5.600 15.200 3Z"/><path class="bn-i bn-rp p1" d="M8 19.500C9 17.400 19.500 17.200 20.500 19.300 19.600 21.600 9 21.800 8 19.500ZM9.600 19.500C11 20.700 17.800 20.600 19 19.400 17.600 18.400 11 18.500 9.600 19.500Z"/><path class="bn-i bn-rp p2" d="M2 19.500C4 14.500 24 14.200 26 19.200 24.500 24.600 4 25 2 19.500ZM3.600 19.600C6 23.300 22.500 23 24.600 19.300 22 15.800 6 16 3.600 19.600Z"/>`),
 tool:n=>n==='calculator'
  ?svg([5,10,15,20].map((x,i)=>ink(`M${x+1.800} 4.500C${x+3.400} 9 ${x+2.700} 17 ${x+.8} 23.500 ${x-.6} 24 ${x-.9} 23 ${x-.7} 22 ${x+.9} 16 ${x+.8} 9.500 ${x-.2} 5.200Z`,'bn-tl t'+i)).join('')+'<path class="bn-r bn-tl t4" d="M2 19.500C9 17 18 12.500 26.500 6.600 26.800 8.200 26 9.200 25 10 17.500 15.500 9.500 19.500 2.600 21.500Z"/>')
  :svg(ink('M3 6C10 2.200 19 3 24.500 8.300 18 5.200 10 5 3.400 8.200Z')+'<path class="bn-r bn-lure" d="M23.400 7.400L24.600 7.600C24.800 11 24.700 14 24.200 17 25.800 18.600 25.300 21 23.600 21.300 21.800 21 21.600 18.600 23 17 23.500 13.600 23.600 10.500 23.400 7.400Z"/>'+ink('M3 23.500C9 21.500 14 25.300 26 22.500 19 27 11 24.600 3 25.300Z')),
 icons:[
  svg(ink('M5 11.500C10 13.200 18 13 23 11.200 22.700 17 21 22 18.500 25.300 15.500 26.300 12 26.200 9.300 25.300 6.800 21.500 5.300 17 5 11.500ZM7 13.700C7.600 17.600 8.800 21 10.700 23.700 12.300 24.200 14 24.300 15.400 24.200 13 21 11.600 17.800 11.300 14.400 9.800 14.300 8.300 14.100 7 13.700Z')+'<path class="bn-r" d="M12 9.500C9.800 6.800 14.500 5.600 12.600 1.800 16.300 4.500 12.600 6.800 14 9.600ZM16.800 9.300C15.600 7.400 18.400 6.400 17.300 3.900 20 6 17.700 7.600 18.500 9.200Z"/>'),
  svg(ink('M1.500 4.500C5 11 10.500 14.500 16 13.500 21 12.600 25 9 27 3.500 26.500 11 22.500 17 16 17.600 9 18 3 12.500 1.500 4.500Z')+'<path class="bn-r" d="M10.400 20L11.500 20.200C10.800 22.600 9.800 24.800 8.500 26.500L7.700 26.100C8.900 24.200 9.800 22.200 10.400 20ZM16.200 20.400L17.300 20.500C16.800 22.600 16 24.300 15 25.800L14.200 25.400C15.200 23.800 15.800 22.200 16.200 20.400ZM22 18.500L23.100 18.700C22.500 21.200 21.500 23.400 20.200 25.300L19.400 24.900C20.700 22.900 21.500 20.800 22 18.500Z"/>'),
  svg(ink('M10.500 5.500C8.200 9 5.600 11.600 2.900 13.600 5.800 15.800 8.500 18.800 10.300 22.700 7 19.800 4 17 .8 14.600.6 13.800.7 13 1.200 12.500 4.600 10.600 7.700 8.300 10.500 5.500Z')+ink('M17.600 5.300C20.600 8 23.900 10.400 27.200 12.600 27.700 13.300 27.600 14.100 27 14.700 23.700 16.900 20.500 19.600 17.500 22.800 19.300 19 22 16 25 13.700 22 11.400 19.400 8.700 17.600 5.300Z')+'<path class="bn-r" d="M15.800 4C16.800 4.300 16.700 5 16.400 6 15.100 11.500 13.900 17 12.300 23.200 11.900 24.300 11 24 11.100 23 12.400 16.500 13.900 10.300 15.800 4Z"/>')],
 stage:()=>stage(),side,
 // every answer is one crossing: the boat leaves one bank as writing begins and rests on the other
 mount({app}){app.dataset.bank='r';app.dataset.face='l';let t=0,since=0;
  const set=(b,f)=>{app.dataset.bank=b;app.dataset.face=f};
  return{change(n,p){
   if(n.view!==p.view)since=performance.now();
   if(n.view==='home'){clearTimeout(t);if(p.view!=='home')app.dataset.pace='';set('r','l');return}
   if(n.phase!=='write')clearTimeout(t);
   // let the boat settle under the top bar first: a slow crossing that starts early would sail through the words
   if(p.phase!=='write'&&n.phase==='write')t=setTimeout(()=>{app.dataset.pace='cross';const to=app.dataset.bank==='r'?'l':'r';set(to,to)},Math.max(0,1700+since-performance.now()));
   else if(n.phase==='idle'&&(p.chat!==n.chat||p.view!==n.view)){app.dataset.pace='';}
   else if(n.phase==='think'){app.dataset.face=app.dataset.bank==='r'?'l':'r'}
  },destroy(){clearTimeout(t);delete app.dataset.pace;delete app.dataset.bank;delete app.dataset.face}}}};
pack=(D)})();
export default pack;
