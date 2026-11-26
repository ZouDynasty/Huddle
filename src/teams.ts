export type TeamPalette = { name: string; primary: string; secondary: string; accent: string };
const palette = (name: string, primary: string, secondary: string, accent: string): TeamPalette => ({ name, primary, secondary, accent });
export const teams = {
  ARI: palette('Arizona Cardinals', '#97233F', '#000000', '#FFB612'),
  ATL: palette('Atlanta Falcons', '#A71930', '#000000', '#A5ACAF'),
  BAL: palette('Baltimore Ravens', '#241773', '#000000', '#9E7C0C'),
  BUF: palette('Buffalo Bills', '#00338D', '#C60C30', '#FFFFFF'),
  CAR: palette('Carolina Panthers', '#0085CA', '#101820', '#BFC0BF'),
  CHI: palette('Chicago Bears', '#0B162A', '#C83803', '#FFFFFF'),
  CIN: palette('Cincinnati Bengals', '#FB4F14', '#000000', '#FFFFFF'),
  CLE: palette('Cleveland Browns', '#311D00', '#FF3C00', '#FFFFFF'),
  DAL: palette('Dallas Cowboys', '#003594', '#869397', '#FFFFFF'),
  DEN: palette('Denver Broncos', '#FB4F14', '#002244', '#FFFFFF'),
  DET: palette('Detroit Lions', '#0076B6', '#B0B7BC', '#FFFFFF'),
  GB: palette('Green Bay Packers', '#203731', '#FFB612', '#FFFFFF'),
  HOU: palette('Houston Texans', '#03202F', '#A71930', '#FFFFFF'),
  IND: palette('Indianapolis Colts', '#002C5F', '#FFFFFF', '#A2AAAD'),
  JAX: palette('Jacksonville Jaguars', '#006778', '#101820', '#D7A22A'),
  KC: palette('Kansas City Chiefs', '#E31837', '#FFB81C', '#FFFFFF'),
  LV: palette('Las Vegas Raiders', '#000000', '#A5ACAF', '#FFFFFF'),
  LAC: palette('Los Angeles Chargers', '#0080C6', '#FFC20E', '#FFFFFF'),
  LAR: palette('Los Angeles Rams', '#003594', '#FFA300', '#FFFFFF'),
  MIA: palette('Miami Dolphins', '#008E97', '#FC4C02', '#005778'),
  MIN: palette('Minnesota Vikings', '#4F2683', '#FFC62F', '#FFFFFF'),
  NE: palette('New England Patriots', '#002244', '#C60C30', '#B0B7BC'),
  NO: palette('New Orleans Saints', '#D3BC8D', '#101820', '#FFFFFF'),
  NYG: palette('New York Giants', '#0B2265', '#A71930', '#A5ACAF'),
  NYJ: palette('New York Jets', '#115740', '#FFFFFF', '#000000'),
  PHI: palette('Philadelphia Eagles', '#004C54', '#A5ACAF', '#000000'),
  PIT: palette('Pittsburgh Steelers', '#FFB612', '#101820', '#FFFFFF'),
  SF: palette('San Francisco 49ers', '#AA0000', '#B3995D', '#FFFFFF'),
  SEA: palette('Seattle Seahawks', '#002244', '#69BE28', '#A5ACAF'),
  TB: palette('Tampa Bay Buccaneers', '#D50A0A', '#34302B', '#FF7900'),
  TEN: palette('Tennessee Titans', '#4B92DB', '#0C2340', '#C8102E'),
  WAS: palette('Washington Commanders', '#5A1414', '#FFB612', '#FFFFFF'),
};
export type TeamId = keyof typeof teams;
export const teamIds = Object.keys(teams) as TeamId[];
export const NO_TEAM = 'NONE';
export type TeamChoice = TeamId | typeof NO_TEAM;
export const defaultPalette = palette('No team selected', '#1b2941', '#ff806b', '#ffd067');
export const paletteFor = (id: TeamChoice) => id === NO_TEAM ? defaultPalette : teams[id];
export function resolveTeam(value: unknown): TeamChoice {
  return typeof value === 'string' && Object.hasOwn(teams, value) ? value as TeamId : NO_TEAM;
}
