import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react';
import { NO_TEAM, paletteFor, resolveTeam, teams, teamIds, type TeamChoice } from './teams';
import { defaultTokens, themeTokens } from './themeColors';

// Versioned so earlier saved picks don't override the new no-team default.
const key = 'huddle.team.v2';
const ThemeContext = createContext<{ id: TeamChoice; selectTeam: (id: string) => void } | null>(null);
export function TeamProvider({ children }: { children: ReactNode }) {
  const [id, setId] = useState<TeamChoice>(() => {
    try { return resolveTeam(localStorage.getItem(key)); } catch { return NO_TEAM; }
  });
  useLayoutEffect(() => {
    const tokens = id === NO_TEAM ? defaultTokens : themeTokens(teams[id]);
    for (const [token, color] of Object.entries(tokens)) document.documentElement.style.setProperty(token, color);
  }, [id]);
  function selectTeam(value: string) {
    const next = resolveTeam(value);
    setId(next);
    try { localStorage.setItem(key, next); } catch { /* Keep the session theme if browser storage is blocked. */ }
  }
  return <ThemeContext.Provider value={{ id, selectTeam }}>{children}</ThemeContext.Provider>;
}
export function useTeam() {
  const theme = useContext(ThemeContext);
  if (!theme) throw new Error('TeamProvider is required');
  return theme;
}
export function TeamOptions({ short = false }: { short?: boolean }) {
  return <><option value={NO_TEAM}>{short ? 'NONE' : 'No team selected'}</option>{teamIds.map(code => <option key={code} value={code}>{short ? code : teams[code].name}</option>)}</>;
}
export function TeamPicker() {
  const { id, selectTeam } = useTeam();
  return <label className="team-picker"><span>Select your team</span><select value={id} onChange={e => selectTeam(e.target.value)}><TeamOptions /></select><i aria-hidden="true" /></label>;
}
export function TeamBadge() {
  const { id } = useTeam();
  return <div className="solo-team">{id === 'ARI' ? <img className="team-logo" src="/cardinals-logo.png" alt="" width="44" height="44"/> : <span className="team-code" aria-hidden="true">{id === NO_TEAM ? 'FA' : id}</span>}<div><small>Team</small><strong>{id === NO_TEAM ? 'Free Agent' : paletteFor(id).name}</strong></div></div>;
}
