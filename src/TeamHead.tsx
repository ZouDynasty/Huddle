import {memo, useMemo} from 'react';
import {paletteFor, type TeamChoice} from './teams';

export type Animal = 'pup' | 'fox' | 'bear' | 'cat';

const SIZE = 24;
const CX = 11.5;

const furs: Record<Animal, {fur: string; light: string; ear: 'round' | 'point'}> = {
  pup: {fur: '#e89a3c', light: '#fff1dc', ear: 'round'},
  fox: {fur: '#e2652a', light: '#fff4e4', ear: 'point'},
  bear: {fur: '#8a5a36', light: '#e0bc92', ear: 'round'},
  cat: {fur: '#a3acb7', light: '#f4f4f2', ear: 'point'},
};

function buildGrid(animal: Animal) {
  const grid: string[][] = Array.from({length: SIZE}, () => Array(SIZE).fill(''));
  const set = (x: number, y: number, c: string) => { if (x >= 0 && x < SIZE && y >= 0 && y < SIZE) grid[y][x] = c; };
  const fill = (test: (x: number, y: number) => boolean, c: string) => {
    for (let y = 0; y < SIZE; y++) for (let x = 0; x < SIZE; x++) if (test(x, y)) set(x, y, c);
  };
  const mirror = (x: number, y: number, c: string) => { set(x, y, c); set(23 - x, y, c); };
  const inEllipse = (x: number, y: number, cx: number, cy: number, rx: number, ry: number) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1;

  if (furs[animal].ear === 'round') {
    fill((x, y) => inEllipse(x, y, 4.5, 4, 3, 3) || inEllipse(x, y, 18.5, 4, 3, 3), 'F');
    fill((x, y) => inEllipse(x, y, 4.5, 4, 1.4, 1.4) || inEllipse(x, y, 18.5, 4, 1.4, 1.4), 'p');
  } else {
    for (let y = 1; y <= 7; y++) for (let x = 2; x <= 9; x++) {
      const t = y - 1;
      if (x >= 4 - t * 0.35 && x <= 4 + t * 0.85) mirror(x, y, 'F');
      if (t >= 2 && x >= 4.3 - t * 0.2 && x <= 3.8 + t * 0.6) mirror(x, y, 'p');
    }
  }

  fill((x, y) => y <= 17 && inEllipse(x, y, CX, 10.5, 9.6, 9.6), 'H');
  fill((x, y) => grid[y][x] === 'H' && (x === 11 || x === 12) && y <= 7, 'S');
  [[5, 7], [5, 6], [6, 5], [7, 4], [8, 3]].forEach(([x, y]) => set(x, y, 'W'));

  fill((x, y) => inEllipse(x, y, CX, 14.2, 7.7, 6.4), 'F');
  fill((x, y) => grid[y][x] === 'F' && y >= 8 && [[0, 1], [0, -1], [1, 0], [-1, 0]].some(([dx, dy]) => ['H', 'S', 'W'].includes(grid[y + dy]?.[x + dx] ?? '')), 'K');
  fill((x, y) => inEllipse(x, y, CX, 17.4, 3.9, 2.6), 'f');

  [[4, 16], [5, 16]].forEach(([x, y]) => mirror(x, y, 'B'));
  for (let y = 12; y <= 14; y++) for (let x = 6; x <= 8; x++) mirror(x, y, 'E');
  [[6, 12], [7, 12], [6, 13]].forEach(([x, y]) => { set(x, y, 'w'); set(x + 9, y, 'w'); });
  [10, 11, 12, 13].forEach(x => set(x, 15, 'N'));
  [11, 12].forEach(x => set(x, 16, 'N'));
  [9, 10, 13, 14].forEach(x => set(x, 17, 'K'));
  [11, 12].forEach(x => set(x, 17, 'N'));
  [10, 13].forEach(x => set(x, 18, 'K'));
  [11, 12].forEach(x => set(x, 18, 'P'));

  for (let x = 7; x <= 16; x++) set(x, 20, 'G');
  for (let y = 16; y <= 20; y++) mirror(5, y, 'G');
  for (let x = 3; x <= 5; x++) mirror(x, 16, 'G');

  const filled = grid.map(row => row.map(c => c !== ''));
  for (let y = 0; y < SIZE; y++) for (let x = 0; x < SIZE; x++) {
    if (filled[y][x]) continue;
    if ([[0, 1], [0, -1], [1, 0], [-1, 0]].some(([dx, dy]) => filled[y + dy]?.[x + dx])) grid[y][x] = 'K';
  }
  return grid;
}

const grids = Object.fromEntries((Object.keys(furs) as Animal[]).map(a => [a, buildGrid(a)])) as Record<Animal, string[][]>;

export const TeamHead = memo(function TeamHead({team, animal, size = 76, label}: {team: TeamChoice; animal: Animal; size?: number; label?: string}) {
  const rects = useMemo(() => {
    const {primary, secondary} = paletteFor(team);
    const {fur, light} = furs[animal];
    const colors: Record<string, string> = {
      K: '#0a1121', H: primary, S: secondary, W: '#ffffff8c', G: '#bcc6d0',
      F: fur, f: light, p: '#f6a5b0', B: '#f28b95', E: '#0a1121', w: '#ffffff', N: '#2a1a14', P: '#ff7a8a',
    };
    return grids[animal].flatMap((row, y) => row.map((c, x) => c && <rect key={`${x}-${y}`} x={x} y={y} width={1.02} height={1.02} fill={colors[c]}/>));
  }, [team, animal]);

  return <svg className="team-head" viewBox="0 -1.5 24 24" width={size} height={size} shapeRendering="crispEdges" role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}>{rects}</svg>;
});
