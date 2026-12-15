import {useState, useEffect} from 'react';
import {Link} from 'react-router-dom';
import {ArrowLeft} from 'lucide-react';
import {Panel} from './GameUI';
import {soloQuestions, scoreAnswer, correctAnswer} from './soloDemo';
import {useTeam} from './TeamTheme';
import {PlayerCircle, type Seat} from './PlayerCircle';
import {HotPotato} from './HotPotato';

type Stage = 'menu' | 'lobby' | 'countdown' | 'play' | 'results';
const FUSE_SECONDS = 20;
const TICK = 0.2;
const PASS_ORDER = [0, 2, 1, 3];
const SEAT_ANGLE = [90, 270, 180, 0];
const rivals = [
  {name: 'BlitzKid', team: 'KC', animal: 'fox'},
  {name: 'HailMary', team: 'DAL', animal: 'bear'},
] as const;
const OCCUPIED = [0, 1, 2];

function nextAlive(from: number, out: number[]) {
  const start = PASS_ORDER.indexOf(from);
  for (let step = 1; step <= PASS_ORDER.length; step++) {
    const seat = PASS_ORDER[(start + step) % PASS_ORDER.length];
    if (OCCUPIED.includes(seat) && !out.includes(seat)) return seat;
  }
  return from;
}

const clockwise = (from: number, to: number) => ((SEAT_ANGLE[to] - SEAT_ANGLE[from] + 360) % 360) || 360;

export function Multiplayer() {
  const [stage, set] = useState<Stage>('menu');
  const [code, setCode] = useState('');
  const {id: team} = useTeam();
  const [host, setHost] = useState(true);
  const [ready, setReady] = useState(false);
  const [count, setCount] = useState(3);
  const [answer, setAnswer] = useState('');
  const [holder, setHolder] = useState(0);
  const [angle, setAngle] = useState(SEAT_ANGLE[0]);
  const [question, setQuestion] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [boom, setBoom] = useState(false);
  const [out, setOut] = useState<number[]>([]);
  const [feedback, setFeedback] = useState<{ok: boolean; text: string} | null>(null);
  const [total, setTotal] = useState(0);

  const playing = stage === 'play';

  useEffect(() => {
    if (stage !== 'countdown') return;
    const t = setTimeout(() => { if (count === 1) set('play'); else setCount(count - 1); }, 1000);
    return () => clearTimeout(t);
  }, [stage, count]);

  useEffect(() => {
    if (!playing || boom) return;
    const t = setInterval(() => setElapsed(e => e + TICK), TICK * 1000);
    return () => clearInterval(t);
  }, [playing, boom]);

  useEffect(() => {
    if (!playing || boom || elapsed < FUSE_SECONDS) return;
    setBoom(true);
    setOut(o => [...o, holder]);
  }, [playing, boom, elapsed, holder]);

  useEffect(() => {
    if (!playing || boom || holder === 0) return;
    const t = setTimeout(() => pass(holder), 1800 + holder * 500);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-arming on every fuse tick would cancel the rival's turn
  }, [playing, boom, holder]);

  function pass(from: number) {
    const to = nextAlive(from, out);
    setAngle(a => a + clockwise(from, to));
    setHolder(to);
    setQuestion(q => (q + 1) % soloQuestions.length);
    setAnswer('');
  }

  function enter(create: boolean) {
    setHost(create); if (create) setCode('BOWL24');
    setReady(false); setAnswer(''); setFeedback(null); setTotal(0);
    setHolder(0); setAngle(SEAT_ANGLE[0]); setQuestion(0); setElapsed(0); setBoom(false); setOut([]);
    set('lobby');
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!playing || boom || holder !== 0 || !answer.trim()) return;
    const points = scoreAnswer(answer, question);
    if (points >= 70) {
      setFeedback({ok: true, text: `${correctAnswer(question)} · +${points} PTS`});
      setTotal(total + points);
      pass(0);
    } else {
      setFeedback({ok: false, text: 'Not quite. Try again before it blows.'});
    }
  }

  function relight() {
    const victim = out[out.length - 1];
    const to = nextAlive(victim, out);
    setAngle(a => a + clockwise(victim, to));
    setHolder(to); setElapsed(0); setBoom(false); setFeedback(null); setAnswer('');
    setQuestion(q => (q + 1) % soloQuestions.length);
  }

  if (stage === 'menu') return <Panel label="MODE 02 • 2–4 PLAYERS" title="MULTIPLAYER">
    <div className="lobbyactions">
      <div><h2>HOST A ROOM</h2><p>Take the captain&apos;s seat and invite up to three friends.</p><button className="arcbtn redbtn" onClick={() => enter(true)}>CREATE ROOM →</button></div>
      <form onSubmit={e => { e.preventDefault(); enter(false); }}><label htmlFor="code">JOIN A ROOM</label><input id="code" required pattern="[A-Z0-9]{6}" title="Enter six letters or numbers" maxLength={6} placeholder="6-CHARACTER CODE" value={code} onChange={e => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}/><button className="arcbtn" type="submit">JOIN ROOM →</button></form>
    </div>
  </Panel>;

  const done = stage === 'results';
  const live = playing || done;
  const names = ['You', rivals[0].name, rivals[1].name];
  const statusFor = (seat: number, idle: string) => !live ? idle
    : out.includes(seat) ? 'BURNED' : done ? 'SURVIVOR' : seat === holder ? 'HOT POTATO' : 'SAFE';
  const seats: Seat[] = [
    {name: 'You', team, animal: 'pup', status: statusFor(0, ready ? 'READY' : 'NOT READY'), ready: live ? !out.includes(0) : ready, host, you: true, holding: playing && holder === 0, out: out.includes(0)},
    ...rivals.map((r, i): Seat => ({
      name: r.name, team: r.team, animal: r.animal, host: i === 0 && !host, ready: live ? !out.includes(i + 1) : true,
      status: statusFor(i + 1, 'READY'), holding: playing && holder === i + 1, out: out.includes(i + 1),
    })),
    null,
  ];
  const survivors = OCCUPIED.filter(s => !out.includes(s));
  const standings = [...survivors, ...[...out].reverse()].map(s => names[s]);
  const title = done ? 'MATCH RESULTS' : playing ? 'HOT POTATO' : 'TEAM LOBBY';
  const filled = seats.filter(Boolean).length;
  const yourTurn = playing && !boom && holder === 0 && !out.includes(0);
  const heat = Math.min(4, Math.floor((elapsed / FUSE_SECONDS) * 5));
  const victim = out[out.length - 1];

  return <section className="huddle-room" aria-labelledby="huddle-title">
    <div className="huddle-backdrop" aria-hidden="true"><img src="/locker-room.png" alt=""/></div>
    <header className="huddle-top">
      <Link to="/" className="back"><ArrowLeft size={15}/> BACK TO ARCADE</Link>
      <h1 id="huddle-title">{title}</h1>
      <div className="room-code"><small>ROOM CODE</small><b>{code}</b><small>{filled}/4 SEATS</small></div>
    </header>
    <PlayerCircle seats={seats} footer={
      <form className="answer-bar" onSubmit={submit}>
        {playing && !boom && <p className="answer-question" aria-live="polite">
          <span>{yourTurn ? 'YOUR TURN' : `${names[holder].toUpperCase()} IS UP`}</span>{soloQuestions[question]}
        </p>}
        <div className="answer-row">
          <label htmlFor="mp-answer" className="sr-only">Your answer</label>
          <input id="mp-answer" autoComplete="off" maxLength={200} disabled={!yourTurn} value={answer}
            placeholder={yourTurn ? 'Type your answer…' : playing && !boom ? `Waiting on ${names[holder]}…` : 'Answers open at kickoff'}
            onChange={e => { setAnswer(e.target.value); if (feedback && !feedback.ok) setFeedback(null); }}
            onKeyDown={e => { if (e.key === 'Enter' && (e.nativeEvent.isComposing || e.keyCode === 229)) e.preventDefault(); }}/>
          <button className="arcbtn redbtn" type="submit" disabled={!yourTurn || !answer.trim()}>SUBMIT →</button>
        </div>
      </form>
    }>
      {stage === 'lobby' ? <div className="stage-lobby">
        <p className="stage-kicker">HUDDLE UP</p>
        <h2>Waiting for the squad</h2>
        <p>Answer right to pass the football. Whoever holds it when it blows is out.</p>
        <div className="actionrow"><button className="arcbtn" onClick={() => setReady(!ready)}>{ready ? 'UNREADY' : 'READY UP'}</button><button className="arcbtn redbtn" disabled={!ready} onClick={() => { setCount(3); set('countdown'); }}>START MATCH →</button></div>
        <button className="textbtn" onClick={() => set('menu')}>Leave room</button>
      </div>
      : stage === 'countdown' ? <div className="stage-count" aria-live="polite"><p className="stage-kicker">KICKOFF IN</p><span className="huddle-count">{count}</span></div>
      : playing ? <div className="stage-potato">
        <HotPotato heat={heat} angle={angle} exploded={boom} holderName={names[boom ? victim : holder]}/>
        {boom ? <div className="boom-card" aria-live="assertive">
          <p><b>{names[victim]}</b> got burned.</p>
          {survivors.length > 1
            ? <button className="arcbtn redbtn" onClick={relight}>RELIGHT FUSE →</button>
            : <button className="arcbtn" onClick={() => set('results')}>FINAL WHISTLE →</button>}
        </div> : feedback && <p className={`potato-feedback${feedback.ok ? ' ok' : ''}`} aria-live="polite">{feedback.text}</p>}
      </div>
      : <div className="stage-lobby">
        <p className="stage-kicker">FINAL WHISTLE</p>
        <h2>{standings[0] === 'You' ? 'You survived the heat' : `${standings[0]} survived the heat`}</h2>
        <ol className="standings">{standings.map((n, i) => <li key={n}><span>{n}</span><b>{i === 0 ? `${total && n === 'You' ? total + ' PTS · ' : ''}LAST ONE STANDING` : 'BURNED'}</b></li>)}</ol>
        <div className="actionrow"><button className="arcbtn" onClick={() => enter(host)}>BACK TO LOBBY →</button></div>
      </div>}
    </PlayerCircle>
  </section>;
}
