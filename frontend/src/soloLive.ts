import raw from './soloLiveBank.json';
import type {Entry} from './soloBank';
import {TIERS} from './tiers';

export type LiveQuestion = {id: string; prompt: string; answers: Entry[]};

/** Questions per drive. Same length as the old demo drive. */
export const DRIVE_LENGTH = 7;

export const soloLiveQuestions = raw as LiveQuestion[];

export function dealSoloDrive(length = DRIVE_LENGTH): LiveQuestion[] {
  const copy = [...soloLiveQuestions];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy.slice(0, Math.min(length, copy.length));
}

if (import.meta.env?.DEV) {
  const valid = new Set(TIERS.map(t => t.yards));
  if (soloLiveQuestions.length < DRIVE_LENGTH) console.error(`solo live bank has ${soloLiveQuestions.length} questions`);
  for (const question of soloLiveQuestions) {
    if (!question.prompt || question.answers.length < 8) console.error(`solo live bank: thin question ${question.id}`);
    for (const answer of question.answers) {
      if (!valid.has(answer.yards) || answer.yards === 0) console.error(`solo live bank: bad yardage ${answer.yards} on ${question.id}`);
    }
  }
}
