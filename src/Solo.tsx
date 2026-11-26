import {useEffect, useState, type CSSProperties, type FormEvent} from 'react';
import {PassCamera, FLIGHT_MS} from './PassCamera';
import {scoreAnswer, soloQuestions} from './soloDemo';
import './solo.css';

function Quarterback(){return <img className="athlete-art" src="/quarterback.png" alt=""/>}

type Phase = 'question' | 'flight' | 'landed' | 'results';

const QUESTION_SECONDS=25;



export function Solo() {
  const [phase,setPhase]=useState<Phase>('question');
  const [answer,setAnswer]=useState('');
  const [yardage,setYardage]=useState<number[]>([]);
  const [pending,setPending]=useState(0);
  const total=yardage.reduce((sum,yards)=>sum+yards,0);
  const questionIndex=phase==='landed'?yardage.length-1:yardage.length;
  const count=soloQuestions.length;

  const [timeLeft,setTimeLeft]=useState(QUESTION_SECONDS);

  useEffect(()=>{
    if(phase!=='question')return;
    setTimeLeft(QUESTION_SECONDS);
    const deadline=Date.now()+QUESTION_SECONDS*1000;
    const tick=window.setInterval(()=>{
      const remaining=Math.max(0,Math.ceil((deadline-Date.now())/1000));
      setTimeLeft(remaining);
      if(remaining===0)window.clearInterval(tick);
    },250);
    return ()=>window.clearInterval(tick);
  },[phase,questionIndex]);

  useEffect(()=>{
    if(phase==='question'&&timeLeft===0){setPending(scoreAnswer(answer,questionIndex));setPhase('flight')}
  },[timeLeft,phase,answer,questionIndex]);

  useEffect(()=>{
    if(phase==='flight') {
      const timer=window.setTimeout(()=>{setYardage(prev=>[...prev,pending]);setPhase('landed')},FLIGHT_MS);
      return ()=>window.clearTimeout(timer);
    }
  },[phase,pending]);

  function next(){setAnswer('');setPending(0);setPhase(yardage.length===count?'results':'question')}

  function submit(event:FormEvent) {
    event.preventDefault();
    if(phase!=='question'||!answer.trim())return;
    setPending(scoreAnswer(answer, questionIndex));setPhase('flight');
  }
  function replay(){setAnswer('');setPending(0);setYardage([]);setPhase('question')}
  return <section className="solo-layout" aria-label="Solo drive">
    <div className="solo-scoreboard"><span>QUESTION <b>{Math.min(questionIndex+1,count)}/{count}</b></span><span>SCORE <b>{total} YDS</b></span></div>
    {phase==='results'?<div className="drive-results"><div className="eyebrow">DRIVE COMPLETE</div><h2>{total} YARDS</h2><p>Your total across all {count} plays.</p><ol>{yardage.map((yards,i)=><li key={i}><span>Q{i+1}</span>{yards===0?'SACK':`+${yards}`}</li>)}</ol><button autoFocus className="arcbtn" onClick={replay}>REPLAY DRIVE →</button></div>:<>
      <div className="play-stage">{(phase==='flight'||phase==='landed')&&<PassCamera yards={pending} total={total} question={questionIndex+1} count={count} landed={phase==='landed'}><Quarterback/></PassCamera>}
        {phase==='landed'&&<div className="solo-next"><button autoFocus className="arcbtn" onClick={next}>{yardage.length===count?'SEE RESULTS →':'NEXT QUESTION →'}</button></div>}
        {phase==='question' && <form className="play-call" onSubmit={submit} aria-labelledby="solo-question" style={{'--q-len':soloQuestions[questionIndex].length} as CSSProperties}><div className="play-call-top"><div className="eyebrow">SOLO DRIVE</div><div className={`play-clock${timeLeft<=5?' urgent':''}`} role="timer" aria-label={`${timeLeft} seconds left`}><span aria-hidden="true">0:{String(timeLeft).padStart(2,'0')}</span></div></div><div className="clock-bar" aria-hidden="true"><i style={{transform:`scaleX(${timeLeft/QUESTION_SECONDS})`}}/></div><h2 id="solo-question" className="question">{soloQuestions[questionIndex]}</h2><label htmlFor="solo-response">YOUR ANSWER</label><div className="response-row"><input autoFocus id="solo-response" autoComplete="off" value={answer} maxLength={200} onChange={e=>setAnswer(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&(e.nativeEvent.isComposing||e.nativeEvent.keyCode===229))e.preventDefault()}} placeholder="Type your answer…"/><button className="arcbtn" disabled={!answer.trim()}>THROW PASS →</button></div></form>}
      </div>
    </>}
  </section>;
}
