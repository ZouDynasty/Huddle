import {useState, useEffect, useRef, type FormEvent} from 'react';
import {Link} from 'react-router-dom';
import {ArrowLeft} from 'lucide-react';
import {Panel} from './GameUI';
import {soloQuestions, confirmCorrection, answerKey, pickUnusedAnswer} from './soloBank';
import {useTeam} from './TeamTheme';
import {PlayerCircle, seatAngle, type Seat} from './PlayerCircle';
import {HotPotato} from './HotPotato';

type Stage = 'menu' | 'lobby' | 'countdown' | 'play' | 'results';
type ChatLine = {id: number; who: string; text: string; you?: boolean};

/** Grace period before the Puffer can pop; after this it can explode at a random moment. */
const MIN_SAFE_SECONDS = 8;
/** Extra random seconds after the grace period (fuse length = 8 … 20s). */
const MAX_EXTRA_SECONDS = 12;
const START_LIVES = 3;
const MIN_PLAYERS = 2;
const MAX_PLAYERS = 4;
const TICK = 0.2;
const rivals = [
  {name: 'BlitzKid', team: 'KC', animal: 'fox'},
  {name: 'HailMary', team: 'DAL', animal: 'bear'},
  {name: 'GridIron', team: 'PHI', animal: 'cat'},
] as const;

const rollFuse = () => MIN_SAFE_SECONDS + Math.random() * MAX_EXTRA_SECONDS;

/** Clockwise steps around the ring from one occupied seat to the next living player. */
function nextAlive(from: number, out: number[], occupied: number[]) {
  const start = occupied.indexOf(from);
  if (start < 0) return occupied.find(seat => !out.includes(seat)) ?? from;
  for (let step = 1; step <= occupied.length; step++) {
    const seat = occupied[(start + step) % occupied.length];
    if (!out.includes(seat)) return seat;
  }
  return from;
}

const freshLives = (count: number): number[] => Array.from({length: MAX_PLAYERS}, (_, i) => i < count ? START_LIVES : 0);

export function Multiplayer() {
  const [stage, set] = useState<Stage>('menu');
  const [code, setCode] = useState('');
  const {id: team} = useTeam();
  const [host, setHost] = useState(true);
  /** Demo lobby: you + this many bot rivals (1–3 → 2–4 players total). */
  const [rivalCount, setRivalCount] = useState(2);
  const [count, setCount] = useState(3);
  const [answer, setAnswer] = useState('');
  const [holder, setHolder] = useState(0);
  const [question, setQuestion] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [fuse, setFuse] = useState(rollFuse);
  const [boom, setBoom] = useState(false);
  const [out, setOut] = useState<number[]>([]);
  const [lives, setLives] = useState(() => freshLives(3));
  const [used, setUsed] = useState<string[]>([]);
  const [feedback, setFeedback] = useState<{ok: boolean; text: string} | null>(null);
  const [suggestion, setSuggestion] = useState<string | null>(null);
  const [passes, setPasses] = useState(0);
  const [victim, setVictim] = useState(0);
  const [lifeFlash, setLifeFlash] = useState<number | null>(null);
  const [dying, setDying] = useState<number | null>(null);
  const [rivalTyping, setRivalTyping] = useState('');
  const [chat, setChat] = useState<ChatLine[]>([
    {id: 1, who: 'BlitzKid', text: 'Who is ready to get burned?'},
    {id: 2, who: 'HailMary', text: 'Bring the deep ball.'},
  ]);
  const [chatDraft, setChatDraft] = useState('');
  const chatLog = useRef<HTMLUListElement>(null);
  const chatId = useRef(3);
  const deathPending = useRef(false);

  const playerCount = 1 + rivalCount;
  const occupied = Array.from({length: playerCount}, (_, i) => i);
  const outRef = useRef(out);
  const usedRef = useRef(used);
  const questionRef = useRef(question);
  const occupiedRef = useRef(occupied);
  outRef.current = out;
  usedRef.current = used;
  questionRef.current = question;
  occupiedRef.current = occupied;

  const playing = stage === 'play';

  useEffect(() => {
    if (stage !== 'countdown') return;
    const t = setTimeout(() => {
      if (count === 1) {
        setFuse(rollFuse());
        setElapsed(0);
        setUsed([]);
        set('play');
      } else setCount(count - 1);
    }, 1000);
    return () => clearTimeout(t);
  }, [stage, count]);

  useEffect(() => {
    if (!playing || boom) return;
    const t = setInterval(() => setElapsed(e => e + TICK), TICK * 1000);
    return () => clearInterval(t);
  }, [playing, boom]);

  useEffect(() => {
    if (!playing || boom || elapsed < fuse) return;
    const popped = holder;
    deathPending.current = false;
    setBoom(true);
    setVictim(popped);
    setLifeFlash(popped);
    setRivalTyping('');
    setAnswer('');
    setSuggestion(null);
    setFeedback(null);
    setLives(current => {
      const remaining = Math.max(0, current[popped] - 1);
      deathPending.current = remaining === 0;
      const next = [...current];
      next[popped] = remaining;
      return next;
    });
  }, [playing, boom, elapsed, fuse, holder]);

  // After a pop: sting (and death anim if needed), then reset the football on the next living player.
  useEffect(() => {
    if (!playing || !boom) return;
    const popped = victim;
    const willDie = deathPending.current;
    if (willDie) setDying(popped);
    const flash = window.setTimeout(() => setLifeFlash(null), 700);
    const advance = window.setTimeout(() => {
      let eliminated = outRef.current;
      if (willDie) {
        eliminated = eliminated.includes(popped) ? eliminated : [...eliminated, popped];
        setOut(eliminated);
        setDying(null);
      }
      const ring = occupiedRef.current;
      const alive = ring.filter(s => !eliminated.includes(s));
      if (alive.length <= 1) {
        setBoom(false);
        set('results');
        return;
      }
      handoff(popped, eliminated, true);
    }, willDie ? 1700 : 750);
    return () => { window.clearTimeout(flash); window.clearTimeout(advance); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, boom, victim]);

  useEffect(() => {
    if (!playing || boom || holder === 0) return;
    let cancelled = false;
    const timers: number[] = [];
    const name = pickUnusedAnswer(questionRef.current, usedRef.current);
    if (!name) {
      setUsed([]);
      setQuestion(q => (q + 1) % soloQuestions.length);
      setFeedback({ok: false, text: 'Prompt cleared — new names needed.'});
      return;
    }
    setRivalTyping('');
    const think = 500 + holder * 200 + Math.random() * 400;
    timers.push(window.setTimeout(() => {
      if (cancelled) return;
      let i = 0;
      const typeNext = () => {
        if (cancelled) return;
        i += 1;
        setRivalTyping(name.slice(0, i));
        if (i < name.length) {
          timers.push(window.setTimeout(typeNext, 55 + Math.random() * 70));
          return;
        }
        timers.push(window.setTimeout(() => {
          if (cancelled) return;
          const rival = rivals[holder - 1];
          setUsed(u => [...u, answerKey(name)]);
          setFeedback({ok: true, text: `${rival?.name ?? 'Rival'}: ${name}`});
          setRivalTyping('');
          pass(holder);
        }, 280));
      };
      typeNext();
    }, think));
    return () => {
      cancelled = true;
      timers.forEach(window.clearTimeout);
      setRivalTyping('');
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-arming on fuse ticks would cancel the rival turn
  }, [playing, boom, holder, question]);

  function pass(from: number) {
    handoff(from, outRef.current, false);
  }

  /** Reset the fuse on the next living player after a correct pass or a pop. */
  function handoff(from: number, eliminated: number[], newQuestion: boolean) {
    const ring = occupiedRef.current;
    const to = nextAlive(from, eliminated, ring);
    setHolder(to);
    setElapsed(0);
    setFuse(rollFuse());
    setBoom(false);
    setAnswer('');
    setSuggestion(null);
    setRivalTyping('');
    setLifeFlash(null);
    setFeedback(null);
    if (newQuestion) {
      setQuestion(q => (q + 1) % soloQuestions.length);
      setUsed([]);
    }
    setPasses(n => n + 1);
  }

  function enter(create: boolean) {
    setHost(create); if (create) setCode('BOWL24');
    setAnswer(''); setSuggestion(null); setFeedback(null); setPasses(0);
    setRivalCount(2);
    setHolder(0); setQuestion(0);
    setElapsed(0); setFuse(rollFuse()); setBoom(false);
    setOut([]); setLives(freshLives(3)); setUsed([]); setVictim(0);
    setLifeFlash(null); setDying(null); setRivalTyping('');
    deathPending.current = false;
    setChat([
      {id: 1, who: 'BlitzKid', text: 'Who is ready to get burned?'},
      {id: 2, who: 'HailMary', text: 'Bring the deep ball.'},
    ]);
    chatId.current = 3;
    setChatDraft('');
    set('lobby');
  }

  function setPlayers(total: number) {
    const next = Math.max(MIN_PLAYERS, Math.min(MAX_PLAYERS, total));
    const bots = next - 1;
    setRivalCount(bots);
    setLives(freshLives(next));
    setOut([]);
    setHolder(0);
  }

  function sendChat(e: FormEvent) {
    e.preventDefault();
    const text = chatDraft.trim();
    if (!text) return;
    const id = chatId.current++;
    setChat(lines => [...lines, {id, who: 'You', text, you: true}]);
    setChatDraft('');
  }

  useEffect(() => {
    const log = chatLog.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [chat]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!playing || boom || holder !== 0 || !answer.trim()) return;
    const step = confirmCorrection(answer, question, suggestion);
    const matched = step.judgement.matched;
    if (!matched) {
      setSuggestion(null);
      setFeedback({ok: false, text: 'Try again. Answer not found.'});
      return;
    }
    const key = answerKey(matched);
    if (usedRef.current.includes(key)) {
      setSuggestion(null);
      setFeedback({ok: false, text: 'Already named this round. Try someone else.'});
      return;
    }
    if (step.kind === 'confirm') {
      setSuggestion(matched);
      setFeedback(null);
      return;
    }
    setSuggestion(null);
    setUsed(u => [...u, key]);
    setFeedback({ok: true, text: matched});
    pass(0);
  }

  if (stage === 'menu') return <Panel label="MODE 02 • 2–4 PLAYERS" title="MULTIPLAYER">
    <div className="lobbyactions">
      <div><h2>HOST A ROOM</h2><p>Take the captain&apos;s seat and invite 1–3 friends (2–4 players).</p><button className="arcbtn redbtn" onClick={() => enter(true)}>CREATE ROOM →</button></div>
      <form onSubmit={e => { e.preventDefault(); enter(false); }}><label htmlFor="code">JOIN A ROOM</label><input id="code" required pattern="[A-Z0-9]{6}" title="Enter six letters or numbers" maxLength={6} placeholder="6-CHARACTER CODE" value={code} onChange={e => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}/><button className="arcbtn" type="submit">JOIN ROOM →</button></form>
    </div>
  </Panel>;

  const done = stage === 'results';
  const live = playing || done;
  const names = ['You', ...rivals.slice(0, rivalCount).map(r => r.name)];
  const statusFor = (seat: number, idle: string) => {
    if (!live) return idle;
    if (out.includes(seat)) return 'OUT';
    if (done) return 'SURVIVOR';
    if (seat === holder) return 'HOLDING PUFFER';
    return 'SAFE';
  };

  const drafting = (seat: number) => playing && !boom && !out.includes(seat) && holder === seat;
  const typingFor = (seat: number) => {
    if (!drafting(seat)) return undefined;
    if (seat === 0) return answer;
    return rivalTyping || undefined;
  };

  // Seat slots stay fixed for the match roster; eliminated players remain on the ring.
  const seats: Seat[] = [
    {name: 'You', team, animal: 'pup', status: statusFor(0, 'IN LOBBY'), ready: true, host, you: true, holding: playing && holder === 0, out: out.includes(0), lives: live ? lives[0] : undefined, typing: typingFor(0), drafting: drafting(0), lifeLost: lifeFlash === 0 && dying !== 0, dying: dying === 0},
    ...rivals.slice(0, rivalCount).map((r, i): Seat => ({
      name: r.name, team: r.team, animal: r.animal, host: i === 0 && !host, ready: true,
      status: statusFor(i + 1, 'IN LOBBY'), holding: playing && holder === i + 1, out: out.includes(i + 1), lives: live ? lives[i + 1] : undefined, typing: typingFor(i + 1), drafting: drafting(i + 1), lifeLost: lifeFlash === i + 1 && dying !== i + 1, dying: dying === i + 1,
    })),
  ];

  const survivors = occupied.filter(s => !out.includes(s));
  const standings = [
    ...[...survivors].sort((a, b) => lives[b] - lives[a] || a - b),
    ...[...out].reverse(),
  ].map(s => names[s]);
  const title = done ? 'MATCH RESULTS' : playing ? 'PUFFER PARTY' : 'TEAM LOBBY';
  const filled = seats.length;
  const canStart = filled >= MIN_PLAYERS && filled <= MAX_PLAYERS;
  const yourTurn = playing && !boom && holder === 0 && !out.includes(0);
  const heat = Math.min(4, Math.floor((elapsed / Math.max(fuse, 0.001)) * 5));
  const aim = seatAngle(boom ? victim : holder, playerCount);

  const below = stage === 'lobby' ? <div className="stage-lobby">
      <p className="stage-kicker">HUDDLE UP</p>
      <h2>Waiting for the squad</h2>
      <p>Pass the ticking Puffer by naming valid NFL players. Each player has 3 lives. Need {MIN_PLAYERS}–{MAX_PLAYERS} players.</p>
      <div className="player-stepper" role="group" aria-label="Players in room">
        <button type="button" className="arcbtn" disabled={filled <= MIN_PLAYERS} onClick={() => setPlayers(filled - 1)} aria-label="Remove a player">−</button>
        <b>{filled} / {MAX_PLAYERS}</b>
        <button type="button" className="arcbtn" disabled={filled >= MAX_PLAYERS} onClick={() => setPlayers(filled + 1)} aria-label="Add a player">+</button>
      </div>
      <div className="actionrow"><button className="arcbtn redbtn" disabled={!canStart} onClick={() => { setCount(3); setLives(freshLives(filled)); set('countdown'); }}>START MATCH →</button></div>
      <button className="textbtn" onClick={() => set('menu')}>Leave room</button>
    </div>
    : done ? <div className="stage-lobby">
        <p className="stage-kicker">FINAL WHISTLE</p>
        <h2>{standings[0] === 'You' ? 'You won Puffer Party' : `${standings[0]} won Puffer Party`}</h2>
        <ol className="standings">{standings.map((n, i) => {
          const seat = names.indexOf(n);
          const tag = i === 0
            ? `${passes && n === 'You' ? `${passes} PASSES · ` : ''}LAST ONE STANDING`
            : out.includes(seat) ? 'ELIMINATED' : `${lives[seat]} LIVES`;
          return <li key={n}><span>{n}</span><b>{tag}</b></li>;
        })}</ol>
        <div className="actionrow"><button className="arcbtn" onClick={() => enter(host)}>BACK TO LOBBY →</button></div>
      </div>
    : stage === 'countdown' ? null
    : null;

  const center = stage === 'countdown'
    ? <div className="stage-count" aria-live="polite"><p className="stage-kicker">KICKOFF IN</p><span className="huddle-count">{count}</span></div>
    : playing ? <HotPotato heat={heat} angle={aim} exploded={boom} holderName={names[boom ? victim : holder]}/>
    : null;

  return <section className="huddle-room" data-playing={playing || undefined} aria-labelledby="huddle-title">
    <div className="huddle-backdrop" aria-hidden="true"><img src="/locker-room.png" alt=""/></div>
    <header className="huddle-top">
      <Link to="/" className="back"><ArrowLeft size={15}/> BACK TO ARCADE</Link>
      <h1 id="huddle-title">{title}</h1>
      <div className="room-code"><small>ROOM CODE</small><b>{code}</b><small>{filled}/{MAX_PLAYERS} SEATS</small></div>
    </header>
    <PlayerCircle seats={seats} center={center} below={below}/>
    {playing && <form className="answer-bar answer-dock" data-play onSubmit={submit}>
      <p className="answer-question" aria-live="polite">
        <span>{yourTurn ? 'YOUR TURN · NAME SOMEONE UNIQUE' : `${names[holder].toUpperCase()} IS UP`}</span>
        {soloQuestions[question]}
      </p>
      {suggestion && yourTurn && <p className="answer-correct" aria-live="polite" aria-label={`${answer.trim()}, corrected to ${suggestion}`}><span>{answer.trim()}</span><span aria-hidden="true">→</span><b>{suggestion}</b></p>}
      {feedback && <p className={`potato-feedback${feedback.ok ? ' ok' : ''}`} aria-live="polite">{feedback.text}</p>}
      {boom && <p className="potato-feedback" aria-live="assertive">
        {names[victim]} {(lives[victim] ?? 0) <= 0 && dying === victim ? 'is out!' : 'lost a life!'}
      </p>}
      <div className="answer-row">
        <label htmlFor="mp-answer" className="sr-only">Your answer</label>
        <input id="mp-answer" autoComplete="off" maxLength={200} disabled={!yourTurn} value={answer}
          placeholder={yourTurn ? 'Type a valid NFL name…' : boom ? 'Handing off…' : `Waiting on ${names[holder]}…`}
          onChange={e => { setAnswer(e.target.value); setSuggestion(null); if (feedback && !feedback.ok) setFeedback(null); }}
          onKeyDown={e => { if (e.key === 'Enter' && (e.nativeEvent.isComposing || e.keyCode === 229)) e.preventDefault(); }}/>
        <button className="arcbtn redbtn" type="submit" disabled={!yourTurn || !answer.trim()}>PASS →</button>
      </div>
    </form>}
    <aside className="huddle-chat" aria-label="Room chat">
      <header><small>ROOM CHAT</small></header>
      <ul ref={chatLog}>
        {chat.map(line => <li key={line.id} data-you={line.you || undefined}><b>{line.who}</b><span>{line.text}</span></li>)}
      </ul>
      <form onSubmit={sendChat}>
        <label htmlFor="mp-chat" className="sr-only">Chat message</label>
        <input id="mp-chat" maxLength={160} autoComplete="off" placeholder="Say something…" value={chatDraft} onChange={e => setChatDraft(e.target.value)}/>
        <button className="arcbtn" type="submit" disabled={!chatDraft.trim()}>SEND</button>
      </form>
    </aside>
  </section>;
}
