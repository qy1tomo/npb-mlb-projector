import site from '../data/site.json';

export type Q = { point?: number; lo: number; median: number; hi: number };
export type Scenario = { role: string; stats: Record<string, Q>; volume_pool_n: number };
export type Player = (typeof site.players)[number] & { scenarios: Scenario[] };

export const SITE = site;
export const players = site.players as unknown as Player[];
export const SITE_NAME = 'NPB→MLB Projector';

export function seoTitle(p: Player): string {
  return `${p.name} MLB Projection ${site.projection_season}`;
}

export function roleLabel(role: string): string {
  return role === 'SP' ? 'as a starter' : role === 'RP' ? 'as a reliever' : '';
}

export function headline(p: Player): string {
  const s = p.scenarios[0].stats;
  if (p.kind === 'bat') {
    const f = (v: number) => v.toFixed(3).replace(/^0/, '');
    return `${f(s.AVG.point!)} / ${f(s.OBP.point!)} / ${f(s.SLG.point!)}`;
  }
  return `${s.ERA.point!.toFixed(2)} ERA`;
}
