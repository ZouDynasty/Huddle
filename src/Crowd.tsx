import {useLayoutEffect,useRef} from 'react';
import {useTeam} from './TeamTheme';
import {teams} from './teams';
import {paintStadium} from './pixelStadium';

export function Crowd({scene,cheering=false}:{scene:'home'|'sideline';cheering?:boolean}) {
  const ref=useRef<HTMLCanvasElement>(null),{id}=useTeam();
  useLayoutEffect(()=>{
    const canvas=ref.current!, parent=canvas.parentElement!,ctx=canvas.getContext('2d');
    if(!ctx)return;
    const art=new Image();art.crossOrigin='anonymous';
    function draw(){
      if(!ctx||!art.naturalWidth)return;
      const width=parent.clientWidth,height=parent.clientHeight;
      if(!width||!height)return;
      const pixel=Math.max(2,Math.round(Math.min(width/410,height/195)));
      canvas.width=Math.ceil(width/pixel);canvas.height=Math.ceil(height/pixel);
      canvas.style.width=`${canvas.width*pixel}px`;canvas.style.height=`${canvas.height*pixel}px`;
      paintStadium(ctx,canvas.width,canvas.height,scene,art,teams[id],cheering);
    }
    art.onload=draw;art.src=scene==='home'?'/stadium.webp':'/sideline.png';
    const observer=new ResizeObserver(draw);observer.observe(parent);
    return ()=>{observer.disconnect();art.onload=null;};
  },[scene,id,cheering]);
  return <canvas ref={ref} className="stadium-raster" aria-hidden="true"/>;
}
