import {useEffect,useRef,type CSSProperties,type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import './camera.css';

export const FLIGHT_MS = 3000;

type Props = {yards:number;total:number;question:number;count:number;landed:boolean;children:ReactNode};

export function PassCamera({yards,total,question,count,landed,children}:Props){
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{
    const element=dialog.current;
    element?.showModal();
    return ()=>element?.close();
  },[]);
  const distance=Math.max(0,Math.min(100,yards))*3.2;
  // Yard zero starts at 16vw; the ball ends no farther right than 62vw.
  const follow=Math.max(0,distance-46);
  const vars={'--travel':`${distance}vw`,'--follow':`${-follow}vw`,'--parallax':`${-follow*.28}vw`,'--flight-time':`${FLIGHT_MS}ms`} as CSSProperties;
  return createPortal(<dialog ref={dialog} className="pass-camera" style={vars} aria-label="Downfield pass camera" onCancel={e=>e.preventDefault()}>
    <div className="camera-panorama" aria-hidden="true"/>
    <div className="camera-world" aria-hidden="true">
      {Array.from({length:21},(_,i)=><div key={i} className={'camera-line '+(i%2?'minor':'')} style={{left:`${16+i*16}vw`}}>{i%2===0&&<span>{i*5}</span>}</div>)}
      <div className="camera-qb">{children}</div>
      <div className="camera-ball-track"><div className="camera-arc"><svg className="camera-ball" viewBox="0 0 28 16" shapeRendering="crispEdges"><path fill="#35252b" d="M0 6h2V4h3V2h4V0h10v2h4v2h3v2h2v4h-2v2h-3v2h-4v2H9v-2H5v-2H2v-2H0z"/><path fill="#c47845" d="M2 7h3V5h3V3h12v2h3v2h3v2h-3v2h-3v2H8v-2H5V9H2z"/><path fill="#f9ebcb" d="M6 5h2v6H6zm14 0h2v6h-2zM10 6h8v2h-8zm1-2h2v5h-2zm4 0h2v5h-2z"/></svg></div></div>
      {landed&&<div className="camera-pin">{yards} YD</div>}
    </div>
    <div className="camera-hud"><div><small>GRIDIRON BROADCAST</small><b>PASS CAM</b></div><div><small>PLAY {question}/{count}</small><b>{total} YDS</b></div></div>
    <div className="camera-call" role="status"><small>{landed?'PASS COMPLETE':'SOLO DRIVE / SIDELINE FEED'}</small><strong>{landed?`+${yards} YARDS`:'BALL IN FLIGHT'}</strong></div>
  </dialog>,document.body);
}
