export const soloQuestions = [
  'Who holds the NFL record for career receiving yards?',
  'Which team finished the 1972 season undefeated?',
  'Who threw 55 touchdown passes in the 2013 regular season?',
  'Which running back was nicknamed “Sweetness”?',
  'In which city do the Steelers play their home games?',
  'Which quarterback won seven Super Bowl titles?',
  'Who scored the winning touchdown on the Immaculate Reception?',
] as const;

const acceptedAnswers = [
  ['Jerry Rice', 'Rice'], ['Miami Dolphins', 'Dolphins', 'Miami'],
  ['Peyton Manning', 'Manning'], ['Walter Payton', 'Payton'], ['Pittsburgh'],
  ['Tom Brady', 'Brady'], ['Franco Harris', 'Harris'],
];

export const correctAnswer = (question: number) => acceptedAnswers[question][0];

function normalize(value: string) {
  return value.toLowerCase().replace(/^\s*the\s+/, '').replace(/[^a-z0-9]/g, '');
}

function spellingDistance(a: string, b: string) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) {
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + Number(a[i - 1] !== b[j - 1]));
    }
    row = next;
  }
  return row[b.length];
}

export function scoreAnswer(answer: string, question: number) {
  const input = normalize(answer);
  if (!input) return 0;
  return Math.max(0, ...acceptedAnswers[question].map(alias => {
    const target = normalize(alias);
    const similarity = 1 - spellingDistance(input, target) / Math.max(input.length, target.length);
    if (input === target) return 100;
    return Math.max(0, Math.min(90, Math.round((similarity - 0.4) / 0.6 * 10) * 10));
  }));
}
