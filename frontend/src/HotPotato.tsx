import {memo, useEffect, useMemo, useRef, useState, type CSSProperties} from 'react';

/** Advance from the current continuous aim to the target seat angle, always clockwise. */
function clockwiseTo(current: number, target: number) {
  const cur = ((current % 360) + 360) % 360;
  const tgt = ((target % 360) + 360) % 360;
  return current + ((tgt - cur + 360) % 360);
}

const BALL = [
  '......KKKKKK......',
  '...KKKBBBBBBKKK...',
  '.KKBBHHHBBBBBBBKK.',
  'KBWBHHBBLBLBLBBWBK',
  'KBWBBBLLLLLLLBBWDK',
  'KBWBBBBLBLBLBBBWDK',
  '.KKBBBBBBBBBBDDKK.',
  '...KKKBBBBDDDKK...',
  '......KKKKKK......',
];

const HEAT = [
  {body: '#8a4a24', shade: '#5e2f16', hi: '#c27a45', glow: '#ff9a3c00'},
  {body: '#9e4a20', shade: '#6a2a12', hi: '#d98a4a', glow: '#ff9a3c55'},
  {body: '#bd4520', shade: '#7c2412', hi: '#f2a05a', glow: '#ff7a2a88'},
  {body: '#d9381a', shade: '#8f1d10', hi: '#ffc06a', glow: '#ff5a1ab0'},
  {body: '#ff4a1a', shade: '#b41e0e', hi: '#ffe08a', glow: '#ffb02ae0'},
];

const SCALE = [1, 1.05, 1.1, 1.14, 1.18];

const Ball = memo(function Ball({heat}: {heat: number}) {
  const rects = useMemo(() => {
    const {body, shade, hi} = HEAT[heat];
    const colors: Record<string, string> = {K: '#0a1121', B: body, D: shade, H: hi, W: '#f4ecdc', L: '#f4ecdc'};
    return BALL.flatMap((row, y) => [...row].map((c, x) => c !== '.' && <rect key={`${x}-${y}`} x={x} y={y} width={1.02} height={1.02} fill={colors[c]}/>));
  }, [heat]);
  return <svg className="potato-ball" viewBox="0 0 18 9" shapeRendering="crispEdges" aria-hidden="true">{rects}</svg>;
});

const debris = Array.from({length: 10}, (_, i) => {
  const a = (i / 10) * Math.PI * 2;
  return {'--dx': `${Math.cos(a) * 130}px`, '--dy': `${Math.sin(a) * 110}px`} as CSSProperties;
});

/** Football stays upright; only the pointer aims at the current holder. */
export function HotPotato({heat, angle, exploded, holderName}: {heat: number; angle: number; exploded: boolean; holderName: string}) {
  const {glow} = HEAT[heat];
  const aimRef = useRef(angle);
  const [aim, setAim] = useState(angle);
  useEffect(() => {
    const next = clockwiseTo(aimRef.current, angle);
    aimRef.current = next;
    setAim(next);
  }, [angle]);
  return <div className="potato" data-heat={heat} data-boom={exploded || undefined}
    style={{'--potato-scale': SCALE[heat], '--potato-glow': glow, '--aim': `${aim}deg`} as CSSProperties}
    role="img" aria-label={exploded ? `The Puffer popped on ${holderName}` : `${holderName} is holding the Puffer. Stage ${heat + 1} of 5`}>
    {exploded ? <div className="potato-boom" aria-hidden="true">
      <span className="boom-flash"/>
      {debris.map((style, i) => <span key={i} className="boom-bit" style={style}/>)}
      <b className="boom-word">POP</b>
    </div> : <div className="potato-aim">
      <div className="potato-body">
        <Ball heat={heat}/>
        <span className="spark s1"/><span className="spark s2"/><span className="spark s3"/>
        <span className="spark s4"/><span className="spark s5"/><span className="spark s6"/>
      </div>
      <span className="potato-arrow" aria-hidden="true"/>
    </div>}
  </div>;
}
