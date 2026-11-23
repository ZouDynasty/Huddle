import {useEffect, useState, type CSSProperties, type FormEvent} from 'react';
import {Panel} from './GameUI';
import {mockPassYards, soloQuestions} from './soloDemo';
import './solo.css';

function Quarterback(){const sprite=['  BBBB   ',' BBBBBW  ',' BBBSSSS ','   SSS   ',' WBBBW S ',' BBWWBSS ','  B1BB   ','  BBBB   ','  WWWW   ',' WW  WW  ',' BB   BB ','NNN   NNN'];const colors:Record<string,string>={B:'#3166bd',W:'#f6efd7',S:'#d99d69','1':'#fff',N:'#101a2c'};return <svg aria-hidden="true" viewBox="0 0 10 12" shapeRendering="crispEdges">{sprite.flatMap((line,y)=>[...line].map((s,x)=>colors[s]&&<rect key={`${x}-${y}`} x={x} y={y} width="1" height="1" fill={colors[s]}/>))}</svg>}

type Phase = 'question' | 'flight' | 'landed' | 'results';

function PassingField({yards, phase}: {yards:number; phase:Phase}) {
  return <div className="solo-pitch" style={{'--distance': `${yards}%`} as CSSProperties} aria-label={`Football field: ${phase==='landed' ? yards : 0} yards`}>
    <div className="pitch-lanes"><div className="pitch-scale">{Array.from({length:11},(_,i)=><span key={i} style={{left:`${i*10}%`}}>{i*10}</span>)}</div>
      <div className={'passer '+(phase==='flight'?'release':'')}><Quarterback/></div>
      {phase!=='question' && <div className="pass-flight"><span className="pigskin"/></div>}
      {phase==='landed' && <div className="landing-pin"/>}
    </div></div>;
}

export function Solo() {
  const [phase,setPhase]=useState<Phase>('question');
  const [answer,setAnswer]=useState('');
  const [yardage,setYardage]=useState<number[]>([]);
  const [pending,setPending]=useState(0);
  const total=yardage.reduce((sum,yards)=>sum+yards,0);
  const questionIndex=phase==='landed'?yardage.length-1:yardage.length;
  const count=soloQuestions.length;

  useEffect(()=>{
    if(phase==='flight') {
      const timer=window.setTimeout(()=>{setYardage(prev=>[...prev,pending]);setPhase('landed')},1500);
      return ()=>window.clearTimeout(timer);
    }
    if(phase==='landed') {
      const timer=window.setTimeout(()=>{setAnswer('');setPending(0);setPhase(yardage.length===count?'results':'question')},1800);
      return ()=>window.clearTimeout(timer);
    }
  },[phase,pending,yardage.length,count]);

  function submit(event:FormEvent) {
    event.preventDefault();
    if(phase!=='question'||!answer.trim())return;
    setPending(mockPassYards(answer));setPhase('flight');
  }
  function replay(){setAnswer('');setPending(0);setYardage([]);setPhase('question')}
  return <Panel label="MODE 01 • 1 PLAYER" title={phase==='results'?'FINAL WHISTLE':'SOLO DRIVE'}>
    {phase==='results'?<div className="drive-results"><div className="eyebrow">DRIVE COMPLETE</div><h2>{total} YARDS</h2><p>Your total across all {count} throws.</p><ol>{yardage.map((yards,i)=><li key={i}><span>Q{i+1}</span>+{yards}</li>)}</ol><button autoFocus className="arcbtn" onClick={replay}>REPLAY DRIVE →</button></div>:<>
      <div className="metricbar"><span>QUESTION <b>{questionIndex+1}/{count}</b></span><span>TOTAL SCORE <b>{total} YDS</b></span></div>
      <div className="play-stage"><PassingField phase={phase} yards={pending}/>
        {phase==='question' && <form className="play-call" onSubmit={submit} aria-labelledby="solo-question"><div className="eyebrow">PLAY CALL / {String(questionIndex+1).padStart(2,'0')}</div><h2 id="solo-question" className="question">{soloQuestions[questionIndex]}</h2><label htmlFor="solo-response">YOUR ANSWER</label><div className="response-row"><input autoFocus id="solo-response" autoComplete="off" value={answer} maxLength={200} onChange={e=>setAnswer(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&(e.nativeEvent.isComposing||e.nativeEvent.keyCode===229))e.preventDefault()}} placeholder="Type your answer…"/><button className="arcbtn" disabled={!answer.trim()}>THROW PASS →</button></div></form>}
      </div>
      <div className="pass-status" role="status">{phase==='question'?'FIRST DOWN · BALL ON THE 0':phase==='flight'?'PASS IN THE AIR…':`+${pending} YARDS`}</div><p className="note">Practice drive · Each typed answer earns 65 mock yards.</p>
    </>}
  </Panel>;
}
