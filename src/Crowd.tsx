import type { CSSProperties } from 'react';
export function Crowd({ scene }: { scene: 'home' | 'sideline' }) {
  return <div className="crowd" aria-hidden="true">{[0, 1, 2].map(i => <i key={i} style={{ '--mask': `url(/crowd-${scene}-${i}.png)` } as CSSProperties} />)}</div>;
}
