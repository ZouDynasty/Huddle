/** How far a pass travels, by how rare the submitted answer is. */
export type Tier = {yards: number; call: string; rarity: string};

export const TIERS: readonly Tier[] = [
  {yards: 100, call: 'TOUCHDOWN!', rarity: 'Legendary hidden answer'},
  {yards: 85, call: 'HAIL MARY!', rarity: 'Extremely obscure answer'},
  {yards: 60, call: 'DEEP SHOT!', rarity: 'Rare answer'},
  {yards: 30, call: 'SLANT!', rarity: 'Relatively common answer'},
  {yards: 10, call: 'CHECKDOWN!', rarity: 'Obvious answer'},
  {yards: 0, call: 'INCOMPLETE!', rarity: 'Incorrect answer'},
];

export const tierFor = (yards: number): Tier => TIERS.find(t => t.yards === yards) ?? TIERS[TIERS.length - 1];
