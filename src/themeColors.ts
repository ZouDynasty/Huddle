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
export const defaultTokens = { '--team-primary': '#1b2941', '--team-secondary': '#ff806b', '--team-accent': '#ffd067',
  '--on-primary': '#ffffff', '--on-secondary': '#000000', '--cyan': '#60dce9', '--red': '#ff806b', '--gold': '#ffd067' };
export function themeTokens(team: TeamPalette) {
  return { '--team-primary': team.primary, '--team-secondary': team.secondary, '--team-accent': team.accent,
    '--on-primary': foreground(team.primary), '--on-secondary': foreground(team.secondary),
    '--cyan': readableAccent(team.primary), '--red': readableAccent(team.secondary), '--gold': readableAccent(team.accent) };
}
