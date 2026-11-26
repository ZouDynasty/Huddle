import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react';
import { resolveTeam, teams, teamIds, type TeamId } from './teams';
import { themeTokens } from './themeColors';

const key = 'huddle.team';
const ThemeContext = createContext<{ id: TeamId; selectTeam: (id: string) => void } | null>(null);
export function TeamProvider({ children }: { children: ReactNode }) {
  const [id, setId] = useState<TeamId>(() => {
    try { return resolveTeam(localStorage.getItem(key)); } catch { return 'ARI'; }
  });
  useLayoutEffect(() => {
    for (const [token, color] of Object.entries(themeTokens(teams[id]))) document.documentElement.style.setProperty(token, color);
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
export function TeamPicker() {
  const { id, selectTeam } = useTeam();
  return <label className="team-picker"><span>Select your team</span><select value={id} onChange={e => selectTeam(e.target.value)}>{teamIds.map(code => <option key={code} value={code}>{teams[code].name}</option>)}</select><i aria-hidden="true" /></label>;
}
export function TeamBadge() {
  const { id } = useTeam();
  return <div className="solo-team">{id === 'ARI' ? <img src="/cardinals-pixel.png" alt="" width="44" height="44"/> : <span className="team-code" aria-hidden="true">{id}</span>}<div><small>Team</small><strong>{teams[id].name}</strong></div></div>;
}
