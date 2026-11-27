import {useEffect,useRef} from 'react';
import {paletteFor} from './teams';
import {useTeam} from './TeamTheme';
import {drawFieldMarkings} from './pixelStadium';

function loadArt(url:string){return new Promise<HTMLImageElement>((resolve,reject)=>{const image=new Image();image.crossOrigin='anonymous';image.onload=()=>resolve(image);image.onerror=reject;image.src=url;});}

export function Crowd({scene,replay=false}:{scene:'home'|'sideline';replay?:boolean}){
  const ref=useRef<HTMLCanvasElement>(null),{id}=useTeam();
  useEffect(()=>{
    let active=true;
    Promise.all([loadArt(scene==='home'?'/stadium.webp':'/sideline.png'),loadArt(`/uniform-${scene}.png`)]).then(([art,mask])=>{
      const canvas=ref.current;if(!active||!canvas)return;
      const ctx=canvas.getContext('2d',{willReadFrequently:true});if(!ctx)return;
      const w=canvas.width=art.naturalWidth,h=canvas.height=art.naturalHeight;
      ctx.drawImage(mask,0,0);const roles=ctx.getImageData(0,0,w,h).data;
      ctx.drawImage(art,0,0);const frame=ctx.getImageData(0,0,w,h);
      const t=paletteFor(id),colors=[t.primary,t.secondary,t.accent].map(hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)));
      for(let i=0;i<roles.length;i+=4){const role=roles[i];if(!role)continue;const shade=roles[i+1]/180;for(let c=0;c<3;c++)frame.data[i+c]=colors[role-1][c]*shade;}
      ctx.putImageData(frame,0,0);if(scene==='sideline'&&!replay)drawFieldMarkings(ctx,w,h);
    }).catch(()=>{/* The original CSS artwork remains visible if the overlay cannot load. */});
    return ()=>{active=false;};
  },[id,scene,replay]);
  return <canvas ref={ref} className={`stadium-raster ${scene}`} aria-hidden="true"/>;
}
