export const soloQuestions = [
  'Who holds the NFL record for career receiving yards?',
  'Which team finished the 1972 season undefeated?',
  'Who threw 55 touchdown passes in the 2013 regular season?',
  'Which running back was nicknamed “Sweetness”?',
  'In which city do the Steelers play their home games?',
  'Which quarterback won seven Super Bowl titles?',
  'Who scored the winning touchdown on the Immaculate Reception?',
] as const;

export function mockPassYards(answer: string) {
  return answer.trim() ? 65 : 0;
}
