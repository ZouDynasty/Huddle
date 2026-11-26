import {useState, useEffect, type CSSProperties} from 'react';
import {Link} from 'react-router-dom';
import {ArrowLeft} from 'lucide-react';
import {Panel, Clock} from './GameUI';
import {soloQuestions, scoreAnswer, correctAnswer} from './soloDemo';
import {useTeam} from './TeamTheme';
import {paletteFor} from './teams';
import {PlayerCircle, type Seat} from './PlayerCircle';

type Stage = 'menu' | 'lobby' | 'countdown' | 'play' | 'results';
const ROUNDS = 3;
const rivals = [
  {name: 'BlitzKid', team: 'KC', animal: 'fox', scores: [100, 80, 100]},
  {name: 'HailMary', team: 'DAL', animal: 'bear', scores: [90, 100, 0]},
] as const;

export function Multiplayer() {
  const [stage, set] = useState<Stage>('menu');
  const [code, setCode] = useState('');
  const {id: team} = useTeam();
  const [host, setHost] = useState(true);
  const [ready, setReady] = useState(false);
  const [round, setRound] = useState(0);
  const [answer, setAnswer] = useState('');
  const [locked, setLocked] = useState<{text: string; points: number} | null>(null);
  const [total, setTotal] = useState(0);
  const [count, setCount] = useState(3);

  useEffect(() => {
    if (stage !== 'countdown') return;
    const t = setTimeout(() => { if (count === 1) set('play'); else setCount(count - 1); }, 1000);
    return () => clearTimeout(t);
  }, [stage, count]);

  function enter(create: boolean) {
    setHost(create); if (create) setCode('BOWL24');
    setReady(false); setRound(0); setAnswer(''); setLocked(null); setTotal(0); set('lobby');
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (stage !== 'play' || locked || !answer.trim()) return;
    const points = scoreAnswer(answer, round);
    setLocked({text: answer.trim(), points}); setTotal(total + points);
  }

  function next() {
    if (round === ROUNDS - 1) set('results'); else setRound(round + 1);
    setLocked(null); setAnswer('');
  }

  if (stage === 'menu') return <Panel label="MODE 02 • 2–4 PLAYERS" title="MULTIPLAYER">
    <div className="lobbyactions">
      <div><h2>HOST A ROOM</h2><p>Take the captain&apos;s seat and invite up to three friends.</p><button className="arcbtn redbtn" onClick={() => enter(true)}>CREATE ROOM →</button></div>
      <form onSubmit={e => { e.preventDefault(); enter(false); }}><label htmlFor="code">JOIN A ROOM</label><input id="code" required pattern="[A-Z0-9]{6}" title="Enter six letters or numbers" maxLength={6} placeholder="6-CHARACTER CODE" value={code} onChange={e => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}/><button className="arcbtn" type="submit">JOIN ROOM →</button></form>
    </div>
  </Panel>;

  const playing = stage === 'play';
  const done = stage === 'results';
  const rivalTotals = rivals.map(r => r.scores.reduce<number>((a, b) => a + b, 0));
  const youStatus = playing ? (locked ? 'LOCKED IN' : 'THINKING') : done ? `${total} PTS` : ready ? 'READY' : 'NOT READY';
  const seats: Seat[] = [
    {name: 'You', team, animal: 'pup', status: youStatus, ready: playing ? !!locked : done || ready, host, you: true},
    ...rivals.map((r, i): Seat => ({
      name: r.name, team: r.team, animal: r.animal, host: i === 0 && !host, ready: true,
      status: playing ? (i === 0 || locked ? 'LOCKED IN' : 'THINKING') : done ? `${rivalTotals[i]} PTS` : 'READY',
    })),
    null,
  ];
  const standings = [{name: 'You', pts: total}, ...rivals.map((r, i) => ({name: r.name, pts: rivalTotals[i]}))].sort((a, b) => b.pts - a.pts);
  const title = done ? 'MATCH RESULTS' : playing ? 'RIVALRY ROUND' : 'TEAM LOBBY';
  const palette = paletteFor(team);
  const filled = seats.filter(Boolean).length;
  const canAnswer = playing && !locked;

  return <section className="huddle-room" aria-labelledby="huddle-title">
    <div className="huddle-backdrop" aria-hidden="true">
      <img src="/locker-floor.png" alt=""/>
      <div className="floor-logo" style={{'--logo-fill': palette.primary, '--logo-ring': palette.secondary, '--logo-ink': palette.accent} as CSSProperties}>
        <span>{team === 'NONE' ? 'HDL' : team}</span><span>{team === 'NONE' ? 'HDL' : team}</span>
      </div>
    </div>
    <header className="huddle-top">
      <Link to="/" className="back"><ArrowLeft size={15}/> BACK TO ARCADE</Link>
      <h1 id="huddle-title">{title}</h1>
      <div className="room-code"><small>ROOM CODE</small><b>{code}</b><small>{filled}/4 SEATS</small></div>
    </header>
    <PlayerCircle seats={seats} footer={
      <form className="answer-bar" onSubmit={submit}>
        <label htmlFor="mp-answer" className="sr-only">Your answer</label>
        <input id="mp-answer" autoComplete="off" maxLength={200} disabled={!canAnswer} value={answer}
          placeholder={canAnswer ? 'Type your answer…' : playing ? 'Answer locked in' : 'Answers open at kickoff'}
          onChange={e => setAnswer(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && (e.nativeEvent.isComposing || e.keyCode === 229)) e.preventDefault(); }}/>
        <button className="arcbtn redbtn" type="submit" disabled={!canAnswer || !answer.trim()}>LOCK IN →</button>
      </form>
    }>
      {stage === 'lobby' ? <div className="stage-lobby">
        <p className="stage-kicker">HUDDLE UP</p>
        <h2>Waiting for the squad</h2>
        <p>Questions show up right here once the host kicks off.</p>
        <div className="actionrow"><button className="arcbtn" onClick={() => setReady(!ready)}>{ready ? 'UNREADY' : 'READY UP'}</button><button className="arcbtn redbtn" disabled={!ready} onClick={() => { setCount(3); set('countdown'); }}>START MATCH →</button></div>
        <button className="textbtn" onClick={() => set('menu')}>Leave room</button>
      </div>
      : stage === 'countdown' ? <div className="stage-count" aria-live="polite"><p className="stage-kicker">KICKOFF IN</p><span className="huddle-count">{count}</span></div>
      : playing ? <div className="stage-play">
        <div className="metricbar"><span>ROUND <b>{round + 1}/{ROUNDS}</b></span><span>CLOCK <b><Clock key={round} active={!locked}/></b></span></div>
        <h2 className="question">{soloQuestions[round]}</h2>
        {locked ? <div className="lock-result" aria-live="polite">
          <p>You said <b>{locked.text}</b> · <em>+{locked.points} PTS</em></p>
          <p>Answer: <b>{correctAnswer(round)}</b></p>
          <button className="arcbtn" onClick={next}>{round === ROUNDS - 1 ? 'MATCH RESULTS' : 'NEXT ROUND'} →</button>
        </div> : <p className="stage-hint">Free response. Type your answer below and lock it in.</p>}
      </div>
      : <div className="stage-lobby">
        <p className="stage-kicker">FINAL WHISTLE</p>
        <h2>{standings[0].name === 'You' ? 'You take the trophy' : `${standings[0].name} takes it`}</h2>
        <ol className="standings">{standings.map(s => <li key={s.name}><span>{s.name}</span><b>{s.pts} PTS</b></li>)}</ol>
        <div className="actionrow"><button className="arcbtn" onClick={() => enter(host)}>BACK TO LOBBY →</button></div>
      </div>}
    </PlayerCircle>
  </section>;
}
