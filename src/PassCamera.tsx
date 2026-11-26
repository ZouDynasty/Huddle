import {useEffect,useRef,type CSSProperties,type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import './camera.css';
import {Crowd} from './Crowd';

export const FLIGHT_MS = 3400;

function YardLines(){
  return Array.from({length:21},(_,i)=>{
    const number=Math.min(i,20-i)*5;
    return <div key={i} className="yard-stripe" style={{left:`${i*5}%`}}>{number>0 && number%10===0 && <span data-number={number}>{number}</span>}</div>;
  });
}

type Props = {yards:number;total:number;question:number;count:number;landed:boolean;children:ReactNode;action?:ReactNode};

export function PassCamera({yards,total,question,count,landed,children,action}:Props){
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{
    const element=dialog.current;
    element?.showModal();
    return ()=>element?.close();
  },[]);
  const touchdown=landed && yards===100;
  const distance=Math.max(0,Math.min(100,yards))*100/120;
  const vars={'--travel':`${distance}vw`,'--route':`${yards ? distance : 5}vw`,'--flight-time':`${FLIGHT_MS}ms`} as CSSProperties;
  const scene=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(yards===0 || !scene.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const pullback=800;
    const route=yards ? distance : 5;
    const smooth=(t:number)=>t*t*(3-2*t);
    const frames=Array.from({length:85},(_,i)=>{
      const time=i/84*(FLIGHT_MS+pullback);
      const flight=Math.max(0,Math.min(1,(time/FLIGHT_MS-.16)/.84));
      const zoom=1+2.8*smooth(Math.min(1,flight/.18))*(1-smooth(Math.max(0,(time-FLIGHT_MS)/pullback)));
      const ballX=100/12+route*flight;
      const pan=Math.max(100*(1-zoom),Math.min(0,50-ballX*zoom));
      return {transform:`translateX(${pan}vw) scale(${zoom})`};
    });
    const camera=scene.current.animate(frames,{duration:FLIGHT_MS+pullback,fill:'both'});
    return ()=>camera.cancel();
  },[distance,yards]);
  return createPortal(<dialog ref={dialog} className="pass-camera" data-sack={yards===0} data-caught={landed} data-complete={landed && yards>0} data-touchdown={touchdown} style={vars} aria-label={yards===0?'Quarterback sack replay':'Downfield pass camera'} onCancel={e=>e.preventDefault()}>
    <div ref={scene} className="tracking-shot" aria-hidden="true">
    <div className="camera-panorama" aria-hidden="true"><Crowd scene="sideline" replay/></div>
    <div className="stadium-fans" data-cheering={landed} aria-hidden="true">
      {Array.from({length:32},(_,i)=><svg key={i} viewBox="0 0 14 16" shapeRendering="crispEdges" style={{'--delay':`${(i%8)*48}ms`,color:['var(--team-primary)','var(--team-secondary)','var(--team-accent)'][i%3]} as CSSProperties}>
        <g fill={['#e8b98b','#b47c54','#ca9669'][i%3]}><path d="M5 3h5v5H5z"/><g className="fan-arms"><path d="M0 3h2v3h2v3H2V7H0zm12 0h2v4h-2v2h-2V6h2z"/></g></g>
        <path fill="#252f41" d="M5 2h5v2H5zm-1 9h7v5H8v-3H7v3H4z"/><path fill="currentColor" d="M4 8h7v5H4zM3 8h2v3H3zm7 0h2v3h-2z"/>
      </svg>)}
    </div>
    <div className="camera-world" aria-hidden="true">
      <div className="camera-turf"><div className="playing-field">
        <YardLines/>
      </div></div>
      <div className="flight-turf"><div className="flight-markings"><YardLines/></div></div>
      <div className="camera-receiver"><div className="catch-pose"><img className="athlete-art" src="/receiver.png" alt=""/><span className="caught-football"/></div></div>
      <div className="camera-qb">{children}</div>
      {yards===0 && <div className="sack-defender"><img className="athlete-art" src="/rusher.png" alt=""/></div>}
      <div className="camera-ball-track"><div className="camera-arc"><div className="spiral-wake">{Array.from({length:7},(_,i)=><i key={i} style={{'--spark-delay':`${-i*57}ms`,'--scatter':`${(i%3-1)*.48}em` } as CSSProperties}/>)}</div><svg className="camera-ball" viewBox="0 0 28 16" shapeRendering="crispEdges"><path fill="#35252b" d="M0 6h2V4h3V2h4V0h10v2h4v2h3v2h2v4h-2v2h-3v2h-4v2H9v-2H5v-2H2v-2H0z"/><path fill="#c47845" d="M2 7h3V5h3V3h12v2h3v2h3v2h-3v2h-3v2H8v-2H5V9H2z"/><path fill="#f9ebcb" d="M6 5h2v6H6zm14 0h2v6h-2z"/><path className="ball-laces" fill="#f9ebcb" d="M10 6h8v2h-8zm1-2h2v5h-2zm4 0h2v5h-2z"/></svg></div></div>
      {landed&&<div className="camera-pin">{yards} YD</div>}
    </div>
    </div>
    <div className="camera-hud"><div><small>HUDDLE BROADCAST</small><b>{yards===0?'POCKET CAM':'PASS CAM'}</b></div><div><small>PLAY {question}/{count}</small><b>{total} YDS</b></div></div>
    {touchdown && <div className="endzone-confetti" aria-hidden="true">{Array.from({length:32},(_,i)=><i key={i} style={{left:`${(i*31)%100}%`,animationDelay:`${i%7*80}ms`,background:['var(--gold)','var(--cyan)','var(--cream)'][i%3]}}/>)}</div>}
    <div className="camera-call" role="status"><small>{touchdown?'PERFECT PLAY / +100 YARDS':landed?(yards?'PASS COMPLETE':'NO YARDS GAINED'):'SOLO DRIVE / SIDELINE FEED'}</small><strong>{touchdown?'TOUCHDOWN!':yards===0?(landed?'SACK!':'UNDER PRESSURE'):landed?`+${yards} YARDS`:'BALL IN FLIGHT'}</strong></div>
    {action && <div className="camera-action">{action}</div>}
  </dialog>,document.body);
}
