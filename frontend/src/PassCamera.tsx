import {useEffect,useRef,type CSSProperties,type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import './camera.css';
import {Crowd} from './Crowd';
import {ReceiverSprite} from './ReceiverSprite';
import {sameName} from './soloBank';
import {tierFor} from './tiers';

/** How long the ball is in the air. Short checkdowns are quick; a bomb hangs a little longer; an incompletion is over fast. */
export const flightMsFor=(yards:number)=>yards===0?1100:1700+yards*7;
const PULLBACK_MS=650;
/** How far downfield (vw) an incomplete pass dies; the receiver is open a little beyond it. */
const DROP_VW=14;

function YardLines(){
  return Array.from({length:21},(_,i)=>{
    const number=Math.min(i,20-i)*5;
    return <div key={i} className="yard-stripe" style={{left:`${i*5}%`}}>{number>0 && number%10===0 && <span data-number={number}>{number}</span>}</div>;
  });
}

const BALL_PATHS=(<>
  <path fill="#35252b" d="M2 0h5v1h-5zM1 1h1v1h-1zM7 1h1v1h-1zM0 2h1v1h-1zM8 2h1v1h-1zM1 3h1v1h-1zM7 3h1v1h-1zM2 4h5v1h-5z"/>
  <path fill="#c47845" d="M2 1h1v1h-1zM6 1h1v1h-1zM2 2h5v1h-5zM2 3h5v1h-5z"/>
  <path fill="#f9ebcb" d="M1 2h1v1h-1zM7 2h1v1h-1z"/>
  <path className="ball-laces" fill="#f9ebcb" d="M3 1h3v1h-3z"/>
</>);

/** Stamped on the turf where an incomplete pass dies. */
const MISS_X=(<svg className="incomplete-x" viewBox="0 0 13 13" shapeRendering="crispEdges" aria-hidden="true">
  <path fill="#202539" d="M0 0h4v1h-4zM9 0h4v1h-4zM0 1h1v1h-1zM3 1h2v1h-2zM8 1h2v1h-2zM12 1h1v1h-1zM0 2h1v1h-1zM4 2h2v1h-2zM7 2h2v1h-2zM12 2h1v1h-1zM0 3h2v1h-2zM5 3h3v1h-3zM11 3h2v1h-2zM1 4h2v1h-2zM6 4h1v1h-1zM10 4h2v1h-2zM2 5h2v1h-2zM9 5h2v1h-2zM3 6h2v1h-2zM8 6h2v1h-2zM2 7h2v1h-2zM9 7h2v1h-2zM1 8h2v1h-2zM6 8h1v1h-1zM10 8h2v1h-2zM0 9h2v1h-2zM5 9h3v1h-3zM11 9h2v1h-2zM0 10h1v1h-1zM4 10h2v1h-2zM7 10h2v1h-2zM12 10h1v1h-1zM0 11h1v1h-1zM3 11h2v1h-2zM8 11h2v1h-2zM12 11h1v1h-1zM0 12h4v1h-4zM9 12h4v1h-4z"/>
  <path fill="#e5483f" d="M1 1h2v1h-2zM10 1h2v1h-2zM1 2h3v1h-3zM9 2h3v1h-3zM2 3h3v1h-3zM8 3h3v1h-3zM3 4h3v1h-3zM7 4h3v1h-3zM4 5h5v1h-5zM5 6h3v1h-3zM4 7h5v1h-5zM3 8h3v1h-3zM7 8h3v1h-3zM2 9h3v1h-3zM8 9h3v1h-3zM1 10h3v1h-3zM9 10h3v1h-3zM1 11h2v1h-2zM10 11h2v1h-2z"/>
</svg>);

/** Radial spark burst: each child flies out along its own angle (see .burst in camera.css). */
function Burst({count,className,colors}:{count:number;className:string;colors:string[]}){
  return <div className={className} aria-hidden="true">{Array.from({length:count},(_,i)=><i key={i} style={{'--a':`${i*360/count}deg`,'--spark':colors[i%colors.length],'--reach':`${.7+(i%3)*.22}`} as CSSProperties}/>)}</div>;
}

/** Peak height of the throw's arc in px; mirrors `--apex` in camera.css. */
function arcApex(routeVw:number){
  const {innerWidth:w,innerHeight:h}=window;
  return Math.min(.15*h,Math.max(.05*h,.05*h+.15*routeVw*w/100));
}

/** The camera tilts up to follow the ball, but only this fraction of its climb, so the arc still reads. */
const CAMERA_FOLLOW=.55;

type Props = {yards:number;total:number;question:number;count:number;landed:boolean;answer:string;counted:string|null;children:ReactNode;action?:ReactNode};

export function PassCamera({yards,total,question,count,landed,answer,counted,children,action}:Props){
  const flightMs=flightMsFor(yards);
  const tier=tierFor(yards);
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{
    const element=dialog.current;
    element?.showModal();
    return ()=>element?.close();
  },[]);
  const touchdown=landed && yards===100;
  const distance=Math.max(0,Math.min(100,yards))*100/120;
  // Impact shake strength: touchdowns catch hardest, short gains barely rattle the camera, a dead ball just thuds.
  const shake=yards===0?.45:yards>=100?1.3:.7;
  // Launch angle of the ball: steeper for short, lofted throws than for long ones; an incompletion is a flat, short toss.
  const routeVw=yards ? distance : DROP_VW;
  const pitch=yards ? Math.round(Math.max(12,Math.min(48,Math.atan(4*arcApex(routeVw)/(routeVw*window.innerWidth/100))*180/Math.PI))) : 24;
  const vars={'--travel':`${distance}vw`,'--route':`${routeVw}vw`,'--flight-time':`${flightMs}ms`,'--shake':shake,'--pitch':`${pitch}deg`} as CSSProperties;
  const scene=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(yards===0 || !scene.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const pullback=PULLBACK_MS;
    const route=distance;
    const apex=arcApex(route);
    const smooth=(t:number)=>t*t*(3-2*t);
    const frames=Array.from({length:85},(_,i)=>{
      const time=i/84*(flightMs+pullback);
      const flight=Math.max(0,Math.min(1,(time/flightMs-.16)/.84));
      const zoom=1+2.8*smooth(Math.min(1,flight/.18))*(1-smooth(Math.max(0,(time-flightMs)/pullback)));
      const ballX=100/12+route*flight;
      const pan=Math.max(100*(1-zoom),Math.min(0,50-ballX*zoom));
      const climb=apex*4*flight*(1-flight);
      return {transform:`translate(${pan}vw,${CAMERA_FOLLOW*climb*zoom}px) scale(${zoom})`};
    });
    const camera=scene.current.animate(frames,{duration:flightMs+pullback,fill:'both'});
    return ()=>camera.cancel();
  },[distance,yards,flightMs]);
  return createPortal(<dialog ref={dialog} className="pass-camera" data-incomplete={yards===0} data-caught={landed} data-complete={landed && yards>0} data-touchdown={touchdown} style={vars} aria-label={yards===0?'Incomplete pass replay':'Downfield pass camera'} onCancel={e=>e.preventDefault()}>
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
      <div className="camera-receiver"><div className="catch-pose"><ReceiverSprite/></div><Burst className="catch-burst" count={10} colors={['var(--gold)','var(--cream)','var(--cyan)']}/></div>
      <div className="camera-qb">{children}</div>
      <Burst className="release-puff" count={8} colors={['var(--cream)','var(--gold)']}/>
      {MISS_X}
      <Burst className="drop-dust" count={8} colors={['#d9c9a0','#b49a6c','#f1e4c6']}/>
      <div className="camera-ball-track"><div className="camera-arc"><div className="spiral-wake">{Array.from({length:7},(_,i)=><i key={i} style={{'--spark-delay':`${-i*57}ms`,'--scatter':`${(i%3-1)*.48}em` } as CSSProperties}/>)}</div><div className="ball-pitch"><svg className="camera-ball" viewBox="0 0 9 5" shapeRendering="crispEdges">{BALL_PATHS}</svg></div></div></div>
      {landed&&<div className="camera-pin">{yards} YD</div>}
    </div>
    </div>
    <div className="camera-hud"><div><small>HUDDLE BROADCAST</small><b>PASS CAM</b></div><div><small>PLAY {question}/{count}</small><b>{total} YDS</b></div></div>
    {touchdown && <div className="endzone-confetti" aria-hidden="true">{Array.from({length:32},(_,i)=><i key={i} style={{left:`${(i*31)%100}%`,animationDelay:`${i%7*80}ms`,background:['var(--gold)','var(--cyan)','var(--cream)'][i%3]}}/>)}</div>}
    <div className="camera-call" role="status">
      <small>{landed?`${tier.rarity.toUpperCase()} / ${yards?`+${yards} YARDS`:'NO GAIN'}`:'SOLO DRIVE / SIDELINE FEED'}</small>
      <strong>{landed?tier.call:'BALL IN FLIGHT'}</strong>
      {landed&&<p className="camera-answer"><span>YOUR ANSWER</span> {answer.trim()?`“${answer.trim()}”`:'NO ANSWER'}{counted&&!sameName(answer, counted)&&<em> counted as {counted}</em>}</p>}
    </div>
    {action && <div className="camera-action">{action}</div>}
  </dialog>,document.body);
}
