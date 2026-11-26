import type { APIRoute } from 'astro';
import { players, SITE, type Player } from '../../lib/data';
import { fmt, LABEL } from '../../lib/format';
import { h, C, renderPng, arrow } from '../../lib/og';

export function getStaticPaths() {
  return players.map((p) => ({ params: { slug: p.slug }, props: { p } }));
}

function statBox(label: string, value: string, range: string) {
  return h('div', { display: 'flex', flexDirection: 'column', width: 250, paddingRight: 20 }, [
    h('div', { fontSize: 26, color: C.muted }, label),
    h('div', { fontSize: 58, fontWeight: 600, color: C.ink, fontFamily: 'PlexMono', letterSpacing: -2 }, value),
    h('div', { fontSize: 24, color: C.muted, fontFamily: 'PlexMono' }, range),
  ]);
}

export const GET: APIRoute = async ({ props }) => {
  const p = (props as { p: Player }).p;
  const sc = p.scenarios[0];
  const s = sc.stats;
  const keys = p.kind === 'bat' ? ['AVG', 'OBP', 'SLG', 'wRC+'] : ['ERA', 'FIP', 'K%', 'BB%'];
  const role = p.kind === 'pit' ? (sc.role === 'SP' ? ' · as starter' : ' · as reliever') : '';
  const tree = h('div', { width: 1200, height: 630, display: 'flex', flexDirection: 'column', background: C.bg, padding: '60px 70px', fontFamily: 'Plex' }, [
    h('div', { fontSize: 26, color: C.muted, letterSpacing: 3, textTransform: 'uppercase' }, `${SITE.projection_season} MLB projection${role}`),
    h('div', { fontSize: 84, fontWeight: 600, color: C.ink, marginTop: 6, letterSpacing: -2 }, p.name),
    h('div', { fontSize: 28, color: C.muted, marginTop: 2 }, `${p.position} · ${p.npb_team} · from NPB`),
    h('div', { display: 'flex', marginTop: 56, borderTop: `3px solid ${C.ink}`, paddingTop: 26 },
      keys.map((k) => statBox(LABEL[k] ?? k, fmt(k, s[k].point ?? s[k].median), `80%: ${fmt(k, s[k].lo)}–${fmt(k, s[k].hi)}`))),
    h('div', { display: 'flex', marginTop: 'auto', justifyContent: 'space-between', fontSize: 24, color: C.muted }, [
      h('div', { display: 'flex', alignItems: 'center' }, [h('span', { color: C.ink, fontWeight: 600 }, 'NPB'), arrow(24), h('span', { color: C.ink, fontWeight: 600 }, 'MLB Projector')]),
      h('div', {}, 'Independent · not affiliated with NPB or MLB'),
    ]),
  ]);
  return new Response(await renderPng(tree), { headers: { 'Content-Type': 'image/png' } });
};
