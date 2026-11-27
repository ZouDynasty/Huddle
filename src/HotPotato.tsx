import {memo, useMemo, type CSSProperties} from 'react';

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

const SCALE = [1, 1.16, 1.34, 1.55, 1.8];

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

export function HotPotato({heat, angle, exploded, holderName}: {heat: number; angle: number; exploded: boolean; holderName: string}) {
  const {glow} = HEAT[heat];
  return <div className="potato" data-heat={heat} data-boom={exploded || undefined}
    style={{'--potato-scale': SCALE[heat], '--potato-glow': glow} as CSSProperties}
    role="img" aria-label={exploded ? `The football exploded on ${holderName}` : `${holderName} is holding the football. Heat level ${heat + 1} of 5`}>
    {exploded ? <div className="potato-boom" aria-hidden="true">
      <span className="boom-flash"/>
      {debris.map((style, i) => <span key={i} className="boom-bit" style={style}/>)}
      <b className="boom-word">BOOM</b>
    </div> : <div className="potato-aim" style={{rotate: `${angle}deg`}}>
      <div className="potato-body">
        <Ball heat={heat}/>
        <span className="spark s1"/><span className="spark s2"/><span className="spark s3"/>
        <span className="spark s4"/><span className="spark s5"/><span className="spark s6"/>
      </div>
      <span className="potato-arrow" aria-hidden="true"/>
    </div>}
  </div>;
}
