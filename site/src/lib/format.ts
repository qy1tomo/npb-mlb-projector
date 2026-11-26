// Number formatting shared by pages and OG images.
export type StatKey = 'AVG' | 'OBP' | 'SLG' | 'ISO' | 'K%' | 'BB%' | 'wRC+' | 'ERA' | 'FIP' | 'K-BB%' | 'HR9' | 'PA' | 'IP' | 'HR';

export function fmt(stat: string, v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  switch (stat) {
    case 'AVG': case 'OBP': case 'SLG': case 'ISO': case 'wOBA':
      return v.toFixed(3).replace(/^0/, '').replace(/^-0/, '-');
    case 'K%': case 'BB%': case 'K-BB%':
      return (100 * v).toFixed(1) + '%';
    case 'wRC+': case 'PA': case 'IP': case 'HR':
      return Math.round(v).toString();
    case 'ERA': case 'FIP': case 'HR9':
      return v.toFixed(2);
    default:
      return String(v);
  }
}

export function fmtErr(stat: string, v: number): string {
  const s = v >= 0 ? '+' : '−';
  const a = Math.abs(v);
  switch (stat) {
    case 'K%': case 'BB%': case 'K-BB%': return s + (100 * a).toFixed(1);
    case 'wRC+': return s + Math.round(a);
    case 'ERA': case 'FIP': return s + a.toFixed(2);
    default: return s + a.toFixed(3).replace(/^0/, '');
  }
}

export const LABEL: Record<string, string> = {
  AVG: 'AVG', OBP: 'OBP', SLG: 'SLG', ISO: 'ISO', 'K%': 'K%', 'BB%': 'BB%', 'wRC+': 'wRC+*',
  ERA: 'ERA', FIP: 'FIP', 'K-BB%': 'K−BB%', HR9: 'HR/9', PA: 'PA', IP: 'IP', HR: 'HR',
};

export const DESC: Record<string, string> = {
  AVG: 'Batting average', OBP: 'On-base percentage', SLG: 'Slugging percentage',
  ISO: 'Isolated power (SLG − AVG)', 'K%': 'Strikeouts per plate appearance', 'BB%': 'Walks per plate appearance',
  'wRC+': 'Run creation vs. MLB average (100 = average). Our own wRC+-style index, not FanGraphs’ wRC+.',
  ERA: 'Earned runs per 9 innings', FIP: 'Fielding-independent pitching (strikeouts, walks, HBP, home runs)',
  'K-BB%': 'Strikeout rate minus walk rate', HR9: 'Home runs allowed per 9 innings',
};

// Lower is better for these.
export const LOWER_BETTER = new Set(['K%', 'ERA', 'FIP', 'HR9']);
export function isLowerBetter(stat: string, kind: 'bat' | 'pit'): boolean {
  if (stat === 'K%') return kind === 'bat';
  if (stat === 'BB%') return kind === 'pit';
  return LOWER_BETTER.has(stat);
}
