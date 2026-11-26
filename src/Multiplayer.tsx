import {useState,useEffect} from 'react';
import {Link} from 'react-router-dom';
import {ArrowLeft} from 'lucide-react';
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

  if(stage==='menu')return <Panel label="MODE 02 • 2–4 PLAYERS" title="MULTIPLAYER">
    <div className="lobbyactions">
      <div><h2>HOST A ROOM</h2><p>Take the captain&apos;s seat and invite up to three friends.</p><button className="arcbtn redbtn" onClick={()=>enter(true)}>CREATE ROOM →</button></div>
      <form onSubmit={e=>{e.preventDefault();enter(false)}}><label htmlFor="code">JOIN A ROOM</label><input id="code" required pattern="[A-Z0-9]{6}" title="Enter six letters or numbers" maxLength={6} placeholder="6-CHARACTER CODE" value={code} onChange={e=>setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g,''))}/><button className="arcbtn" type="submit">JOIN ROOM →</button></form>
    </div>
  </Panel>;

  const playing=stage==='play';
  const youStatus=playing?(pick===null?'THINKING':'LOCKED IN'):stage==='results'?'120 PTS':ready?'READY':'NOT READY';
  const rivalStatus=playing?'LOCKED IN':stage==='results'?'150 PTS':'READY';
  const seats:Seat[]=[
    {name:'You',avatar:'/avatars/rookie.png',team:teamTag,status:youStatus,ready:playing?pick!==null:stage==='results'||ready,host,you:true},
    {name:'BlitzKid',avatar:'/avatars/blitz.png',team:'KC',status:rivalStatus,ready:true,host:!host},
    null,
    null,
  ];
  const title=stage==='results'?'MATCH RESULTS':playing?'RIVALRY ROUND':'TEAM LOBBY';

  return <section className="huddle-room" aria-labelledby="huddle-title">
    <img className="huddle-backdrop" src="/locker-huddle.png" alt="" aria-hidden="true"/>
    <header className="huddle-top">
      <Link to="/" className="back"><ArrowLeft size={15}/> BACK TO ARCADE</Link>
      <h1 id="huddle-title">{title}</h1>
      <div className="room-code"><small>ROOM CODE</small><b>{code}</b><small>2/4 SEATS</small></div>
    </header>
    <PlayerCircle seats={seats}>
      {stage==='lobby'?<div className="stage-lobby">
        <p className="stage-kicker">HUDDLE UP</p>
        <h2>Waiting for the squad</h2>
        <p>Questions show up right here once the host kicks off.</p>
        <div className="actionrow"><button className="arcbtn" onClick={()=>setReady(!ready)}>{ready?'UNREADY':'READY UP'}</button><button className="arcbtn redbtn" disabled={!ready} onClick={()=>{setCount(3);set('countdown')}}>START MATCH →</button></div>
        <button className="textbtn" onClick={()=>set('menu')}>Leave room</button>
      </div>
      :stage==='countdown'?<div className="stage-count" aria-live="polite"><p className="stage-kicker">KICKOFF IN</p><span className="huddle-count">{count}</span></div>
      :playing?<div className="stage-play">
        <div className="metricbar"><span>ROUND <b>{round+1}/3</b></span><span>CLOCK <b><Clock key={round} active={pick===null}/></b></span></div>
        <h2 className="question">{plays[round].q}</h2>
        <Answers choices={plays[round].choices} selected={pick} onPick={setPick}/>
        {pick!==null&&<button className="arcbtn" onClick={()=>{if(round===2)set('results');else setRound(round+1);setPick(null)}}>{round===2?'MATCH RESULTS':'NEXT ROUND'} →</button>}
      </div>
      :<div className="stage-lobby">
        <p className="stage-kicker">FINAL WHISTLE</p>
        <h2>BlitzKid takes it 150–120</h2>
        <p>Three rounds in the books. Run it back?</p>
        <div className="actionrow"><button className="arcbtn" onClick={()=>enter(host)}>BACK TO LOBBY →</button></div>
      </div>}
    </PlayerCircle>
  </section>;
}
