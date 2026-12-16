export type TeamPalette = { name: string; primary: string; secondary: string; accent: string; logo: string };
// primary = the team's main uniform color, secondary = its second brand color, accent = a highlight that reads on
// dark surfaces. Official nflverse team colors, adjusted so the three never collapse into black-on-black or
// near-duplicates (black trim becomes silver/white, near-black navy keeps a vivid secondary).
const palette = (id: string, name: string, primary: string, secondary: string, accent: string): TeamPalette => ({ name, primary, secondary, accent, logo: `/teams/${id}.png` });
export const teams = {
  ARI: palette('ARI', 'Arizona Cardinals', '#97233F', '#FFB612', '#FFFFFF'),
  ATL: palette('ATL', 'Atlanta Falcons', '#A71930', '#A5ACAF', '#FFFFFF'),
  BAL: palette('BAL', 'Baltimore Ravens', '#4A2FA8', '#C9A227', '#C60C30'),
  BUF: palette('BUF', 'Buffalo Bills', '#00338D', '#C60C30', '#FFFFFF'),
  CAR: palette('CAR', 'Carolina Panthers', '#0085CA', '#BFC0BF', '#FFFFFF'),
  CHI: palette('CHI', 'Chicago Bears', '#0B162A', '#E64100', '#FFFFFF'),
  CIN: palette('CIN', 'Cincinnati Bengals', '#FB4F14', '#FFFFFF', '#FFB27A'),
  CLE: palette('CLE', 'Cleveland Browns', '#5A3416', '#FF3C00', '#FFFFFF'),
  DAL: palette('DAL', 'Dallas Cowboys', '#003594', '#869397', '#FFFFFF'),
  DEN: palette('DEN', 'Denver Broncos', '#FB4F14', '#002244', '#FFFFFF'),
  DET: palette('DET', 'Detroit Lions', '#0076B6', '#B0B7BC', '#FFFFFF'),
  GB: palette('GB', 'Green Bay Packers', '#2A5C4A', '#FFB612', '#FFFFFF'),
  HOU: palette('HOU', 'Houston Texans', '#0A3550', '#C8102E', '#FFFFFF'),
  IND: palette('IND', 'Indianapolis Colts', '#00479D', '#A2AAAD', '#FFFFFF'),
  JAX: palette('JAX', 'Jacksonville Jaguars', '#006778', '#D7A22A', '#FFFFFF'),
  KC: palette('KC', 'Kansas City Chiefs', '#E31837', '#FFB81C', '#FFFFFF'),
  LV: palette('LV', 'Las Vegas Raiders', '#1A1A1A', '#A5ACAF', '#FFFFFF'),
  LAC: palette('LAC', 'Los Angeles Chargers', '#0080C6', '#FFC20E', '#FFFFFF'),
  LAR: palette('LAR', 'Los Angeles Rams', '#003594', '#FFD100', '#FFFFFF'),
  MIA: palette('MIA', 'Miami Dolphins', '#008E97', '#FC4C02', '#FFFFFF'),
  MIN: palette('MIN', 'Minnesota Vikings', '#4F2683', '#FFC62F', '#FFFFFF'),
  NE: palette('NE', 'New England Patriots', '#002244', '#C60C30', '#B0B7BC'),
  NO: palette('NO', 'New Orleans Saints', '#D3BC8D', '#2A2A2A', '#FFFFFF'),
  NYG: palette('NYG', 'New York Giants', '#0B2265', '#A71930', '#A5ACAF'),
  NYJ: palette('NYJ', 'New York Jets', '#115740', '#FFFFFF', '#A5ACAF'),
  PHI: palette('PHI', 'Philadelphia Eagles', '#004C54', '#A5ACAF', '#FFFFFF'),
  PIT: palette('PIT', 'Pittsburgh Steelers', '#FFB612', '#2A2A2A', '#C60C30'),
  SF: palette('SF', 'San Francisco 49ers', '#AA0000', '#B3995D', '#FFFFFF'),
  SEA: palette('SEA', 'Seattle Seahawks', '#002244', '#69BE28', '#A5ACAF'),
  TB: palette('TB', 'Tampa Bay Buccaneers', '#D50A0A', '#B1BABF', '#FF7900'),
  TEN: palette('TEN', 'Tennessee Titans', '#4B92DB', '#0C2340', '#C8102E'),
  WAS: palette('WAS', 'Washington Commanders', '#5A1414', '#FFB612', '#FFFFFF'),
};
export type TeamId = keyof typeof teams;
export const teamIds = Object.keys(teams) as TeamId[];
export const NO_TEAM = 'NONE';
export type TeamChoice = TeamId | typeof NO_TEAM;
export const defaultPalette: TeamPalette = { name: 'No team selected', primary: '#1b2941', secondary: '#ff806b', accent: '#ffd067', logo: '' };
export const paletteFor = (id: TeamChoice) => id === NO_TEAM ? defaultPalette : teams[id];
export function resolveTeam(value: unknown): TeamChoice {
  return typeof value === 'string' && Object.hasOwn(teams, value) ? value as TeamId : NO_TEAM;
}
