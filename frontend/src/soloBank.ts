import {TIERS} from './tiers';

/**
 * Demo question bank still used by multiplayer. Solo plays the scored bank in soloLiveBank.json.
 * Every answer is filed under the yardage its rarity earns (see tiers.ts).
 */
export type Entry = {name: string; yards: number; aliases?: string[]};
type Question = {prompt: string; entries: Entry[]};

const tiered = (prompt: string, byYards: Record<number, string[]>, aliases: Record<string, string[]> = {}): Question => ({
  prompt,
  entries: Object.entries(byYards).flatMap(([yards, names]) => names.map(name => ({name, yards: Number(yards), aliases: aliases[name]}))),
});

const bank: Question[] = [
  tiered('Name a quarterback who has won a Super Bowl.', {
    10: ['Tom Brady', 'Patrick Mahomes', 'Peyton Manning', 'Joe Montana'],
    30: ['Eli Manning', 'Aaron Rodgers', 'Drew Brees', 'Troy Aikman', 'John Elway', 'Ben Roethlisberger', 'Terry Bradshaw', 'Steve Young', 'Russell Wilson', 'Kurt Warner', 'Brett Favre'],
    60: ['Joe Flacco', 'Nick Foles', 'Phil Simms', 'Jim McMahon', 'Roger Staubach', 'Joe Namath', 'Bart Starr', 'Matthew Stafford', 'Jalen Hurts', 'Bob Griese', 'Len Dawson', 'Jim Plunkett', 'Ken Stabler'],
    85: ['Trent Dilfer', 'Brad Johnson', 'Doug Williams', 'Mark Rypien', 'Jeff Hostetler', 'Joe Theismann'],
    100: ['Earl Morrall'],
  }),
  tiered('Name a wide receiver in the Pro Football Hall of Fame.', {
    10: ['Jerry Rice', 'Randy Moss', 'Terrell Owens'],
    30: ['Michael Irvin', 'Cris Carter', 'Marvin Harrison', 'Tim Brown', 'Lynn Swann', 'Andre Reed', 'Steve Largent', 'Art Monk'],
    60: ['Fred Biletnikoff', 'Lance Alworth', 'Raymond Berry', 'John Stallworth', 'James Lofton', 'Charley Taylor', 'Paul Warfield', 'Don Maynard', 'Charlie Joiner', 'Bob Hayes'],
    85: ['Don Hutson', 'Tommy McDonald', 'Harold Carmichael'],
    100: ['Elroy Hirsch', 'Tom Fears', 'Dante Lavelli', 'Pete Pihos'],
  }, {'Elroy Hirsch': ['Crazylegs Hirsch']}),
  tiered('Name a running back in the Pro Football Hall of Fame.', {
    10: ['Walter Payton', 'Barry Sanders', 'Emmitt Smith', 'Jim Brown'],
    30: ['Eric Dickerson', 'O.J. Simpson', 'Marcus Allen', 'Thurman Thomas', 'Tony Dorsett', 'Earl Campbell', 'Gale Sayers', 'LaDainian Tomlinson', 'Curtis Martin', 'Jerome Bettis', 'Marshall Faulk', 'Terrell Davis', 'Franco Harris'],
    60: ['John Riggins', 'Larry Csonka', 'Edgerrin James', 'Floyd Little', 'Leroy Kelly', 'Paul Hornung', 'Jim Taylor', 'Frank Gifford', 'Lenny Moore', 'Hugh McElhenny', 'Joe Perry'],
    85: ['Ollie Matson', 'Marion Motley', 'Tony Canadeo', 'Charley Trippi', 'Bobby Mitchell', 'Steve Van Buren'],
    100: ['Cliff Battles', 'Ken Strong', 'Joe Guyon'],
  }),
  tiered('Name a Super Bowl MVP.', {
    10: ['Tom Brady', 'Patrick Mahomes', 'Joe Montana'],
    30: ['Peyton Manning', 'Eli Manning', 'Terry Bradshaw', 'Aaron Rodgers', 'Drew Brees', 'Kurt Warner', 'Steve Young', 'Troy Aikman', 'Emmitt Smith', 'Jerry Rice', 'John Elway', 'Ray Lewis', 'Von Miller', 'Bart Starr'],
    60: ['Joe Namath', 'Roger Staubach', 'Franco Harris', 'Lynn Swann', 'Jim Plunkett', 'Marcus Allen', 'Phil Simms', 'Terrell Davis', 'Hines Ward', 'Santonio Holmes', 'Julian Edelman', 'Cooper Kupp', 'Nick Foles', 'Joe Flacco', 'Jalen Hurts', 'Larry Csonka', 'John Riggins', 'Richard Dent', 'Len Dawson'],
    85: ['Deion Branch', 'Malcolm Smith', 'Dexter Jackson', 'Desmond Howard', 'Larry Brown', 'Mark Rypien', 'Doug Williams', 'Ottis Anderson', 'Jake Scott', 'Fred Biletnikoff', 'Randy White'],
    100: ['Chuck Howley', 'Harvey Martin'],
  }),
  tiered('Name a player who has won the AP NFL Most Valuable Player award.', {
    10: ['Tom Brady', 'Peyton Manning', 'Patrick Mahomes', 'Aaron Rodgers'],
    30: ['Lamar Jackson', 'Josh Allen', 'Joe Montana', 'Steve Young', 'Brett Favre', 'Dan Marino', 'John Elway', 'Kurt Warner', 'Barry Sanders', 'Emmitt Smith', 'LaDainian Tomlinson', 'Adrian Peterson', 'Cam Newton', 'Walter Payton'],
    60: ['Marshall Faulk', 'Terrell Davis', 'Matt Ryan', 'Lawrence Taylor', 'O.J. Simpson', 'Earl Campbell', 'Fran Tarkenton', 'Ken Stabler', 'Joe Theismann', 'Terry Bradshaw', 'Jim Brown', 'Johnny Unitas', 'Rich Gannon', 'Boomer Esiason', 'Steve McNair'],
    85: ['Bert Jones', 'Brian Sipe', 'Ken Anderson', 'Roman Gabriel', 'John Brodie', 'Paul Hornung', 'Y.A. Tittle', 'Jim Taylor', 'Bart Starr', 'Larry Brown', 'Shaun Alexander'],
    100: ['Mark Moseley', 'Earl Morrall', 'Alan Page'],
  }),
  tiered('Name a head coach who has won a Super Bowl.', {
    10: ['Bill Belichick', 'Andy Reid', 'Vince Lombardi'],
    30: ['Mike Tomlin', 'Pete Carroll', 'Bill Walsh', 'Joe Gibbs', 'Chuck Noll', 'Don Shula', 'Tom Landry', 'Bill Parcells', 'Jimmy Johnson', 'Tom Coughlin', 'Mike Ditka', 'John Madden', 'Sean McVay', 'John Harbaugh', 'Sean Payton'],
    60: ['Mike McCarthy', 'Tony Dungy', 'Jon Gruden', 'Mike Holmgren', 'Mike Shanahan', 'George Seifert', 'Barry Switzer', 'Bill Cowher', 'Dick Vermeil', 'Brian Billick', 'Doug Pederson', 'Nick Sirianni', 'Tom Flores', 'Gary Kubiak'],
    85: ['Hank Stram', 'Weeb Ewbank'],
    100: ['Don McCafferty'],
  }),
  tiered('Name a defensive player in the Pro Football Hall of Fame.', {
    10: ['Lawrence Taylor', 'Reggie White', 'Ray Lewis', 'Deion Sanders'],
    30: ['Ronnie Lott', 'Bruce Smith', 'Michael Strahan', 'Dick Butkus', 'Joe Greene', 'Jack Lambert', 'Jack Ham', 'Deacon Jones', 'Derrick Brooks', 'Brian Urlacher', 'Ed Reed', 'Charles Woodson', 'Champ Bailey', 'Junior Seau', 'Rod Woodson'],
    60: ['Mike Singletary', 'Cortez Kennedy', 'Warren Sapp', 'Willie Brown', 'Dick Lane', 'Merlin Olsen', 'Alan Page', 'Jack Youngblood', 'Randy White', 'Harry Carson', 'Carl Eller', 'Bob Lilly'],
    85: ['Willie Davis', 'Herb Adderley', 'Lem Barney', 'Joe Schmidt', 'Emlen Tunnell', 'Dick LeBeau', 'Dave Wilcox', 'Andy Robustelli'],
    100: ['Ernie Stautner', 'Gino Marchetti', 'Bill George'],
  }, {'Joe Greene': ['Mean Joe Greene'], 'Dick Lane': ['Night Train Lane']}),
];

export const soloQuestions: readonly string[] = bank.map(q => q.prompt);

const SUFFIXES = new Set(['jr', 'junior', 'sr', 'senior', 'ii', 'iii', 'iv', 'v']);

/** Lowercase, drop accents / punctuation / a leading "the", so "O.J. Simpson" == "oj simpson". */
function normalize(value: string) {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9 ]/g, '').replace(/^\s*the\s+/, '').replace(/\s+/g, ' ').trim();
}

const squash = (value: string) => normalize(value).replace(/ /g, '');

/** Drop a trailing Jr / Sr / II / III / IV. The suffix is not a different player. */
function stripSuffix(value: string) {
  const parts = normalize(value).split(' ').filter(Boolean);
  while (parts.length > 1 && SUFFIXES.has(parts[parts.length - 1])) parts.pop();
  return parts.join(' ');
}

const bareSquash = (value: string) => stripSuffix(value).replace(/ /g, '');
const surname = (name: string) => stripSuffix(name).split(' ').at(-1) ?? '';

/** True when two spellings are the same player once a suffix is ignored. */
export function sameName(typed: string, matched: string) {
  return bareSquash(typed) === bareSquash(matched);
}

function distance(a: string, b: string) {
  let row = Array.from({length: b.length + 1}, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + Number(a[i - 1] !== b[j - 1]));
    row = next;
  }
  return row[b.length];
}

export type Judgement = {yards: number; matched: string | null; corrected: boolean};

/** Canonical key for unique-answer checks (multiplayer rounds). */
export const answerKey = (name: string) => squash(name);

/** Pick a still-unused valid answer for a bot turn. Prefers common names when any remain. */
export function pickUnusedAnswer(question: number, usedKeys: readonly string[]): string | null {
  const taken = new Set(usedKeys);
  const pool = bank[question].entries.filter(e => !taken.has(squash(e.name)));
  if (!pool.length) return null;
  const easy = pool.filter(e => e.yards <= 30);
  const pickFrom = easy.length ? easy : pool;
  return pickFrom[Math.floor(Math.random() * pickFrom.length)].name;
}

/**
 * Judge a typed answer. Tries, in order: the full name (or alias), a surname that belongs to exactly one
 * accepted answer, then a close misspelling. A vague answer shared by several people (e.g. "Manning") is
 * given the least generous yardage, so guessing a surname never beats naming the person.
 */
export function judgeEntries(answer: string, entries: readonly Entry[]): Judgement {
  const typed = stripSuffix(answer);
  const input = typed.replace(/ /g, '');
  if (input.length < 2) return {yards: 0, matched: null, corrected: false};
  const lowest = (hits: Entry[], corrected: boolean): Judgement => {
    const best = hits.reduce((a, b) => (b.yards < a.yards ? b : a));
    return {yards: best.yards, matched: best.name, corrected};
  };

  const exact = entries.filter(e => [e.name, ...(e.aliases ?? [])].some(n => bareSquash(n) === input));
  if (exact.length) return lowest(exact, false);

  if (!typed.includes(' ')) {
    const bySurname = entries.filter(e => squash(surname(e.name)) === input);
    if (bySurname.length) return lowest(bySurname, true);
  }

  // Misspellings: allow roughly one slip per six letters, never for very short inputs.
  if (input.length >= 5) {
    const allowed = Math.max(1, Math.floor(input.length / 6));
    let bestDistance = allowed + 1;
    let hits: Entry[] = [];
    for (const entry of entries) {
      const d = Math.min(...[entry.name, ...(entry.aliases ?? [])].map(n => distance(input, bareSquash(n))), distance(input, squash(surname(entry.name))));
      if (d < bestDistance) { bestDistance = d; hits = [entry]; } else if (d === bestDistance && d <= allowed) hits.push(entry);
    }
    if (hits.length) return lowest(hits, true);
  }
  return {yards: 0, matched: null, corrected: false};
}

export function judge(answer: string, question: number): Judgement {
  return judgeEntries(answer, bank[question].entries);
}

/**
 * A corrected name (a typo or a surname) is not accepted on the first submit.
 * `pending` is the name already offered; submitting again accepts it.
 */
export function confirmEntries(answer: string, entries: readonly Entry[], pending: string | null): {kind: 'miss' | 'confirm' | 'accept'; judgement: Judgement} {
  const judgement = judgeEntries(answer, entries);
  if (!judgement.matched) return {kind: 'miss', judgement};
  if (judgement.corrected && pending !== judgement.matched) return {kind: 'confirm', judgement};
  return {kind: 'accept', judgement};
}

export function confirmCorrection(answer: string, question: number, pending: string | null): {kind: 'miss' | 'confirm' | 'accept'; judgement: Judgement} {
  return confirmEntries(answer, bank[question].entries, pending);
}

if (import.meta.env?.DEV) {
  // Catch data-entry mistakes early: every yardage must be a real tier, and a name may appear once per question.
  const valid = new Set(TIERS.map(t => t.yards));
  bank.forEach((q, i) => {
    const seen = new Set<string>();
    for (const e of q.entries) {
      if (!valid.has(e.yards) || e.yards === 0) console.error(`soloBank Q${i + 1}: bad yardage ${e.yards} for ${e.name}`);
      if (seen.has(squash(e.name))) console.error(`soloBank Q${i + 1}: duplicate answer ${e.name}`);
      seen.add(squash(e.name));
    }
  });
}
