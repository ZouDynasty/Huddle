import type { TeamPalette } from './teams';
const channels = (hex: string) => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
function luminance(hex: string) {
  const [r, g, b] = channels(hex).map(n => n / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}
function readableAccent(hex: string) {
  const rgb = channels(hex);
  // The brightest dark HUD surface is #20384d; retain the team hue while meeting WCAG AA.
  for (let step = 0; step <= 20; step++) {
    const tint = '#' + rgb.map(channel => Math.round(channel + (255 - channel) * step / 20).toString(16).padStart(2, '0')).join('');
    if ((luminance(tint) + .05) / (luminance('#20384d') + .05) >= 4.5) return tint;
  }
  return '#ffffff';
}
const foreground = (bg: string) => luminance(bg) > .179 ? '#000000' : '#ffffff';
// Very dark primaries would vanish against the sprite outline, so the jersey is lifted slightly.
function jerseyColor(hex: string) {
  if (luminance(hex) > .03) return hex;
  return '#' + channels(hex).map(c => Math.round(c + (255 - c) * .18).toString(16).padStart(2, '0')).join('');
}
function saturation(hex: string) {
  const [r, g, b] = channels(hex).map(n => n / 255);
  const max = Math.max(r, g, b);
  return max === 0 ? 0 : (max - Math.min(r, g, b)) / max;
}
// The team's most vivid color that still shows up on dark surfaces: used for borders, glows and tinted panels.
function brightColor(team: TeamPalette) {
  const candidates = [team.primary, team.secondary, team.accent];
  return candidates.find(c => luminance(c) > .06 && saturation(c) > .3)
    ?? candidates.find(c => luminance(c) > .2)
    ?? readableAccent(team.primary);
}
// Button fill: the primary color unless it is so dark (or so light) that it would vanish into the page.
const buttonColor = (hex: string, fallback: string) => luminance(hex) > .03 && luminance(hex) < .6 ? hex : fallback;
export const defaultTokens = { '--team-jersey': '#375c84', '--on-jersey': '#ffffff', '--team-primary': '#1b2941', '--team-secondary': '#ff806b', '--team-accent': '#ffd067',
  '--on-primary': '#ffffff', '--on-secondary': '#000000', '--cyan': '#60dce9', '--red': '#ff806b', '--gold': '#ffd067',
  '--team-bright': '#60dce9', '--team-ui': '#1b2941', '--on-ui': '#ffffff', '--team-ui-alt': '#ff806b', '--on-ui-alt': '#000000' };
export function themeTokens(team: TeamPalette) {
  const jersey = jerseyColor(team.primary);
  const bright = brightColor(team);
  const ui = buttonColor(team.primary, bright);
  const uiAlt = buttonColor(team.secondary, bright === team.secondary ? team.accent : bright);
  return { '--team-jersey': jersey, '--on-jersey': foreground(jersey), '--team-primary': team.primary, '--team-secondary': team.secondary, '--team-accent': team.accent,
    '--on-primary': foreground(team.primary), '--on-secondary': foreground(team.secondary),
    '--cyan': readableAccent(team.primary), '--red': readableAccent(team.secondary), '--gold': readableAccent(team.accent),
    '--team-bright': bright, '--team-ui': ui, '--on-ui': foreground(ui), '--team-ui-alt': uiAlt, '--on-ui-alt': foreground(uiAlt) };
}
