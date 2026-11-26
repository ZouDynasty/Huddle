import {useState,useEffect} from 'react';
import {Panel,Clock,Answers} from './GameUI';
import {plays} from './demo';
import {useTeam} from './TeamTheme';
import {PlayerCircle,type Seat} from './PlayerCircle';

type Stage='menu'|'lobby'|'countdown'|'play'|'results';

export function Multiplayer(){
  const [stage,set]=useState<Stage>('menu');
  const [code,setCode]=useState('');
  const {id:team}=useTeam();
  const teamTag=team==='NONE'?'FA':team;
  const [host,setHost]=useState(true);
  const [ready,setReady]=useState(false);
  const [round,setRound]=useState(0);
  const [pick,setPick]=useState<number|null>(null);
  const [count,setCount]=useState(3);

  useEffect(()=>{
    if(stage!=='countdown')return;
    const t=setTimeout(()=>{if(count===1)set('play');else setCount(count-1)},1000);
    return()=>clearTimeout(t);
  },[stage,count]);

  function enter(create:boolean){setHost(create);if(create)setCode('BOWL24');setReady(false);setRound(0);setPick(null);set('lobby')}

  const seats:Seat[]=[
    {name:'You',avatar:'/avatars/dog.png',team:teamTag,status:ready?'READY':'NOT READY',host:host,you:true},
    {name:'BlitzKid',avatar:'/avatars/bear.png',team:'KC',status:'READY',host:!host},
    null,
    null,
  ];

  const title=stage==='menu'?'MULTIPLAYER':stage==='results'?'MATCH RESULTS':stage==='play'?'RIVALRY ROUND':'TEAM LOBBY';

  return <Panel label="MODE 02 • 2–4 PLAYERS" title={title}>
    {stage==='menu'?<div className="lobbyactions">
      <div><h2>HOST A ROOM</h2><p>Take the captain&apos;s seat and invite up to three friends.</p><button className="arcbtn redbtn" onClick={()=>enter(true)}>CREATE ROOM →</button></div>
      <form onSubmit={e=>{e.preventDefault();enter(false)}}><label htmlFor="code">JOIN A ROOM</label><input id="code" required pattern="[A-Z0-9]{6}" title="Enter six letters or numbers" maxLength={6} placeholder="6-CHARACTER CODE" value={code} onChange={e=>setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g,''))}/><button className="arcbtn" type="submit">JOIN ROOM →</button></form>
    </div>
    :stage==='lobby'||stage==='countdown'?<>
      <PlayerCircle seats={seats} center={stage==='countdown'?<span className="huddle-count" aria-live="polite">{count}</span>:<><small>ROOM CODE</small><b>{code}</b><small>2/4 SEATS</small></>}/>
      <div className="actionrow">{stage==='countdown'?<p aria-live="polite">KICKOFF IN {count}…</p>:<><button className="arcbtn" onClick={()=>setReady(!ready)}>{ready?'UNREADY':'READY UP'}</button><button className="arcbtn redbtn" disabled={!ready} onClick={()=>{setCount(3);set('countdown')}}>START MATCH →</button></>}</div>
      <button className="textbtn" onClick={()=>set('menu')}>Leave room</button>
    </>
    :stage==='play'?<>
      <div className="metricbar"><span>ROUND <b>{round+1}/3</b></span><span>CLOCK <b><Clock key={round} active={pick===null}/></b></span></div>
      <h2 className="question">{plays[round].q}</h2>
      <Answers choices={plays[round].choices} selected={pick} onPick={setPick}/>
      <div className="slot"><img src="/avatars/bear.png" alt=""/><span>BlitzKid · KC</span><b>LOCKED IN · {(round+1)*50} PTS</b></div>
      <div className="slot"><img src="/avatars/dog.png" alt=""/><span>You · {teamTag}</span><b>{pick===null?'THINKING':`LOCKED IN · ${(round+1)*40} PTS`}</b></div>
      {pick!==null&&<button className="arcbtn" onClick={()=>{if(round===2)set('results');else setRound(round+1);setPick(null)}}>{round===2?'MATCH RESULTS':'NEXT ROUND'} →</button>}
    </>
    :<>
      <p className="intro">Three rounds in the books. Final standings:</p>
      <div className="slot"><img src="/avatars/bear.png" alt=""/><span>#1 BlitzKid · KC</span><b>150 PTS</b></div>
      <div className="slot"><img src="/avatars/dog.png" alt=""/><span>#2 You · {teamTag}</span><b>120 PTS</b></div>
      <button className="arcbtn" onClick={()=>enter(host)}>BACK TO LOBBY →</button>
    </>}
  </Panel>;
}
