import {useEffect, useState, type CSSProperties, type FormEvent} from 'react';
import {PassCamera, flightMsFor} from './PassCamera';
import {confirmEntries, judgeEntries, type Judgement} from './soloBank';
import {dealSoloDrive, type LiveQuestion} from './soloLive';
import {tierFor} from './tiers';
import './solo.css';
import {QuarterbackSprite} from './QuarterbackSprite';
import {sfx} from './sfx';

function Quarterback(){return <QuarterbackSprite/>}

type Phase = 'question' | 'flight' | 'landed' | 'results';

const QUESTION_SECONDS=25;
const COUNTDOWN_SECONDS=5;
const NO_RESULT:Judgement={yards:0,matched:null,corrected:false};

export function Solo() {
  const [phase,setPhase]=useState<Phase>('question');
  const [answer,setAnswer]=useState('');
  const [suggestion,setSuggestion]=useState<string|null>(null);
  const [notFound,setNotFound]=useState(false);
  const [yardage,setYardage]=useState<number[]>([]);
  const [result,setResult]=useState<Judgement>(NO_RESULT);
  const total=yardage.reduce((sum,yards)=>sum+yards,0);
  const questionIndex=phase==='landed'?yardage.length-1:yardage.length;
  const flightMs=flightMsFor(result.yards);

  const [drive,setDrive]=useState<LiveQuestion[]>(dealSoloDrive);
  const [timeLeft,setTimeLeft]=useState(QUESTION_SECONDS);
  const question=drive[Math.min(questionIndex,drive.length-1)];
  const count=drive.length;

  useEffect(()=>{
    if(phase!=='question')return;
    setTimeLeft(QUESTION_SECONDS);
    const deadline=Date.now()+QUESTION_SECONDS*1000;
    const tick=window.setInterval(()=>{
      const remaining=Math.max(0,Math.ceil((deadline-Date.now())/1000));
      setTimeLeft(remaining);
      if(remaining===0)window.clearInterval(tick);
    },250);
    // The countdown sound runs on its own timers, not on renders, so the ticks stay evenly spaced:
    // one per second at 5, 4, 3, 2, 1, then the buzzer at 0. Submitting early cancels the rest.
    const beats=Array.from({length:COUNTDOWN_SECONDS+1},(_,i)=>COUNTDOWN_SECONDS-i).map(seconds=>
      window.setTimeout(()=>{if(seconds>0)sfx.tick();else sfx.buzzer()},Math.max(0,deadline-Date.now()-seconds*1000)));
    return ()=>{window.clearInterval(tick);beats.forEach(window.clearTimeout)};
  },[phase,questionIndex]);

  useEffect(()=>{
    if(phase==='question'&&timeLeft===0){setResult(judgeEntries(answer,question.answers));setPhase('flight')}
  },[timeLeft,phase,answer,question]);

  // Sound for the play is scheduled on the audio clock to match the animation; the end-of-drive applause follows.
  // Anything still playing is faded out on NEXT / leaving.
  useEffect(()=>{if(phase==='flight')sfx.flight(result.yards,flightMs)},[phase,result,flightMs]);
  useEffect(()=>{if(phase==='results')sfx.drive(total,count)},[phase,total,count]);
  useEffect(()=>()=>sfx.hush(),[]);

  useEffect(()=>{
    if(phase==='flight') {
      const timer=window.setTimeout(()=>{setYardage(prev=>[...prev,result.yards]);setPhase('landed')},flightMs);
      return ()=>window.clearTimeout(timer);
    }
  },[phase,result,flightMs]);

  function next(){
    sfx.hush();
    setAnswer('');
    setSuggestion(null);
    setNotFound(false);
    setResult(NO_RESULT);
    // The clock freezes while the throw plays. Reset it with the phase change, or a leftover 0:00 starts another throw.
    setTimeLeft(QUESTION_SECONDS);
    setPhase(yardage.length===count?'results':'question');
  }

  function submit(event:FormEvent) {
    event.preventDefault();
    if(phase!=='question'||!answer.trim())return;
    const step=confirmEntries(answer, question.answers, suggestion);
    if(step.kind==='miss'){setSuggestion(null);setNotFound(true);return}
    if(step.kind==='confirm'&&step.judgement.matched){setNotFound(false);setSuggestion(step.judgement.matched);return}
    setSuggestion(null);
    setNotFound(false);
    if(step.judgement.corrected&&step.judgement.matched)setAnswer(step.judgement.matched);
    setResult(step.judgement);setPhase('flight');
  }
  function replay(){sfx.hush();setDrive(dealSoloDrive());setAnswer('');setSuggestion(null);setNotFound(false);setResult(NO_RESULT);setTimeLeft(QUESTION_SECONDS);setYardage([]);setPhase('question')}
  return <section className="solo-layout" aria-label="Solo drive">
    <div className="solo-scoreboard"><span>QUESTION <b>{Math.min(questionIndex+1,count)}/{count}</b></span><span>SCORE <b>{total} YDS</b></span></div>
    {phase==='results'?<div className="drive-results"><div className="eyebrow">DRIVE COMPLETE</div><h2>{total} YARDS</h2><p>Your total across all {count} plays.</p><ol>{yardage.map((yards,i)=><li key={i} title={tierFor(yards).call}><span>Q{i+1}</span>{yards===0?'INC':`+${yards}`}</li>)}</ol><button autoFocus className="arcbtn" onClick={replay}>REPLAY DRIVE →</button></div>:<>
      <div className="play-stage">{(phase==='flight'||phase==='landed')&&<PassCamera yards={result.yards} total={total} question={questionIndex+1} count={count} landed={phase==='landed'} answer={answer} counted={result.matched} action={phase==='landed'&&<button autoFocus className="arcbtn" onClick={next}>{yardage.length===count?'SEE RESULTS →':'NEXT →'}</button>}><Quarterback/></PassCamera>}
        {phase==='question' && <form className="play-call" onSubmit={submit} aria-labelledby="solo-question" style={{'--q-len':question.prompt.length} as CSSProperties}><div className="play-call-top"><div className="eyebrow">SOLO DRIVE</div><div className={`play-clock${timeLeft<=5?' urgent':''}`} role="timer" aria-label={`${timeLeft} seconds left`}><span aria-hidden="true">0:{String(timeLeft).padStart(2,'0')}</span></div></div><h2 id="solo-question" className="question">{question.prompt}</h2><div className="play-call-answer"><label htmlFor="solo-response">YOUR ANSWER</label>{suggestion&&<p className="answer-correct" aria-live="polite" aria-label={`${answer.trim()}, corrected to ${suggestion}`}><span>{answer.trim()}</span><span aria-hidden="true">→</span><b>{suggestion}</b></p>}{notFound&&<p className="answer-miss" aria-live="polite">Try again. Answer not found.</p>}<div className="response-row"><input autoFocus id="solo-response" autoComplete="off" value={answer} maxLength={200} onChange={e=>{setAnswer(e.target.value);setSuggestion(null);setNotFound(false)}} onKeyDown={e=>{if(e.key==='Enter'&&(e.nativeEvent.isComposing||e.nativeEvent.keyCode===229))e.preventDefault()}} placeholder="Type your answer…"/><button className="arcbtn" disabled={!answer.trim()}>THROW PASS →</button></div></div></form>}
      </div>
    </>}
  </section>;
}
