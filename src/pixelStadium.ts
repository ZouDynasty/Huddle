import type { TeamPalette } from './teams';

type Context = CanvasRenderingContext2D;
const navy = '#19283c', steel = '#415875', chalk = '#e6eccb';
const skin = ['#b47855','#e0ac81','#87543e','#c78b66'];
const fan = ['..hh..','..ff..','.tTTt.','.fTTf.','..pp..'];
const cheeringFan = ['f.hh.f','t.ff.t','.tTTt.','..TT..','..pp..'];
const seated = ['..HHH...','.HhhhH..','.HHffa..','..Hff...','.tTTTt..','tattTat.','tfTaaTf.','..TTTT..','..PPPp..','.PP..P..','.pp..pp.','bbb..bbb'];
const staff = ['..aaa...','.aaaaa..','..ffh...','..ff....','.tTTT...','tTaTTt..','tfTTTf..','..TTTf..','..PPp...','..P.P...','..p.p...','.bb.bb..'];
const digits:Record<string,string[]> = {'0':['111','101','101','101','111'],'1':['010','110','010','010','111'],'2':['111','001','111','100','111'],'3':['111','001','111','001','111'],'4':['101','101','111','001','001'],'5':['111','100','111','001','111']};
function ink(ctx:Context,color:string,x:number,y:number,w:number,h:number){ctx.fillStyle=color;ctx.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h));}
function sprite(ctx:Context,rows:string[],x:number,y:number,colors:Record<string,string>){rows.forEach((row,dy)=>Array.from(row).forEach((c,dx)=>{if(c!=='.')ink(ctx,colors[c],x+dx,y+dy,1,1)}));}
function noise(x:number,y:number){let n=Math.imul(x+219,73856093)^Math.imul(y+13,19349663);return ((n^(n>>>13))>>>0)%997;}
function supporters(ctx:Context,w:number,top:number,bottom:number,t:TeamPalette,cheer=false){
  for(let y=top;y<bottom;y+=8){
    ink(ctx,navy,0,y,w,8);ink(ctx,steel,0,y+6,w,1);
    for(let x=-6+((y-top)%16?3:0);x<w;x+=7){const n=noise(x,y);
      if(((x+1000)%83)<7){ink(ctx,'#80909a',x,y+4,6,2);continue;}
      if(n%13===0)continue;
      const jersey=[t.primary,t.primary,t.secondary,t.accent,'#8799aa'][n%5];
      sprite(ctx,cheer||n%9===0?cheeringFan:fan,x,y+1,{h:n%4===0?t.secondary:navy,f:skin[n%4],t:jersey,T:jersey,p:'#33465b'});
    }
  }
}
export function paintStadium(ctx:Context,w:number,h:number,scene:'home'|'sideline',art:HTMLImageElement,t:TeamPalette,cheer:boolean){
  ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality='high';
  if(scene==='home'){
    const bw=Math.max(w,h*1.49),ox=Math.round((w-bw)/2);
    ctx.drawImage(art,ox,0,bw,h);
    const sectors=[[[0,235],[199,307],[272,374],[0,317]],[[0,392],[263,407],[381,499],[216,534],[164,480],[111,493],[171,551],[0,584]],[[284,404],[981,404],[838,492],[426,492]]];
    for(const [i,points] of sectors.entries())for(const flip of (i===2?[false]:[false,true])){
      const poly=points.map(([x,y])=>[Math.round(ox+(flip?1264-x:x)*bw/1264),Math.round(y*h/848)]);
      // Scanline spans keep the banks' sloping edges on the same raster as the figures.
      const bank=document.createElement('canvas');bank.width=w;bank.height=h;const b=bank.getContext('2d')!;
      const lo=Math.min(...poly.map(p=>p[1])),hi=Math.max(...poly.map(p=>p[1]));supporters(b,w,lo,hi,t);
      for(let y=lo;y<hi;y++){const edges:number[]=[];poly.forEach(([ax,ay],j)=>{const [bx,by]=poly[(j+1)%poly.length];if((ay<=y&&by>y)||(by<=y&&ay>y))edges.push(Math.round(ax+(bx-ax)*(y-ay)/(by-ay)));});edges.sort((a,b)=>a-b);for(let j=0;j+1<edges.length;j+=2){const x=Math.max(0,edges[j]),width=Math.min(w,edges[j+1])-x;if(width>0)ctx.drawImage(bank,x,y,width,1,x,y,width,1);}}
    }return;
  }
  const top=Math.round(h*.21),edge=Math.round(h*.49),grass=edge+17;
  ctx.drawImage(art,0,0,art.width,Math.round(art.height*.206),0,0,w,top);
  supporters(ctx,w,top,edge,t,cheer);ink(ctx,steel,0,edge,w,4);ink(ctx,t.primary,0,edge+1,w,2);
  ink(ctx,'#888e82',0,edge+4,w,13);ink(ctx,'#bcc3ab',0,grass-1,w,1);
  for(let x=-12;x<w;x+=82){
    ink(ctx,navy,x,grass-7,34,2);ink(ctx,'#b4c1c2',x,grass-7,34,1);ink(ctx,steel,x+3,grass-5,2,4);ink(ctx,steel,x+29,grass-5,2,4);
    for(const [i,dx] of [2,13,24,45].entries()){const coach=i===3;const palette={H:t.secondary,h:t.accent,T:coach?t.secondary:t.primary,t:coach?t.primary:t.secondary,a:coach?t.primary:t.accent,f:skin[noise(x,i)%4],P:coach?navy:t.secondary,p:steel,b:navy};sprite(ctx,coach?staff:seated,x+dx,grass-13,palette);}
    ink(ctx,navy,x+61,grass-6,8,5);ink(ctx,t.primary,x+61,grass-6,8,3);ink(ctx,chalk,x+61,grass-7,8,1);
  }
  for(let y=grass;y<h;y++){const d=(y-grass)/(h-grass),step=w*(.080+.105*d),center=Math.floor(w/2);ink(ctx,'#487951',0,y,w,1);
    for(let n=-9;n<=9;n++){const x=Math.round(center+n*step);if(n%2===0)ink(ctx,'#43734e',x,y,Math.round(step),1);ink(ctx,chalk,x,y,Math.max(1+(d>.63?1:0),Math.ceil(Math.abs(n)*w*.105/(h-grass))),1);
      if([.32,.74].some(k=>Math.abs(k-d)<1/(h-grass)))for(let m=1;m<5;m++)ink(ctx,'#cad7bb',x+step*m/5,y,1,2);}
  }
  ink(ctx,chalk,0,grass,w,2);
  for(let i=-4;i<=4;i++){const num=String(50-Math.abs(i)*10),x=Math.round(w/2+i*w*.285);for(let j=0;j<num.length;j++)sprite(ctx,digits[num[j]].map(s=>s.replaceAll('0','.')),x+4+j*4,Math.round(grass+(h-grass)*.60),{'1':chalk});}
}
