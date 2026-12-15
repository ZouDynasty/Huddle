const numbers:Record<string,string[]>={'0':['111','101','101','101','111'],'1':['010','110','010','010','111'],'2':['111','001','111','100','111'],'3':['111','001','111','001','111'],'4':['101','101','111','001','001'],'5':['111','100','111','001','111']};
export function drawFieldMarkings(ctx:CanvasRenderingContext2D,w:number,h:number){
  const touchline=441,depth=h-touchline;
  const step=(fraction:number)=>w*(.08+.105*fraction);
  ctx.fillStyle='#d1ddbf';
  for(let y=touchline;y<h;y++){
    const d=(y-touchline)/depth,s=step(d);
    for(let n=-7;n<=7;n++){
      const x=Math.round(w/2+n*s);
      ctx.fillRect(x,y,Math.ceil(2+2*d+Math.abs(n)*w*.105/depth),1);
      if([.32,.74].some(mark=>Math.abs(d-mark)<.008))for(let k=1;k<5;k++)ctx.fillRect(Math.round(x+k*s/5),y,3,1);
    }
  }
  for(let n=-4;n<=4;n++){const text=String(50-Math.abs(n)*10),y=Math.round(touchline+.6*depth);
    for(let row=0;row<15;row++){
      const d=(y+row-touchline)/depth;
      const stripeWidth=Math.ceil(2+2*d+Math.abs(2*n)*w*.105/depth);
      const x=Math.round(w/2+2*n*step(d))+stripeWidth+8;
      Array.from(text).forEach((digit,index)=>{
        const bits=numbers[digit][Math.floor(row/3)];
        for(let col=0;col<bits.length;col++) if(bits[col]==='1') ctx.fillRect(x+index*12+col*3,y+row,3,1);
      });
    }
  }
}
