import type { APIRoute } from 'astro';
import { players, SITE, headline } from '../../lib/data';
import { h, C, renderPng, arrow } from '../../lib/og';

export const GET: APIRoute = async () => {
  const rows = players.map((p) =>
    h('div', { display: 'flex', justifyContent: 'space-between', borderBottom: `2px solid ${C.rule}`, padding: '16px 0' }, [
      h('div', { fontSize: 40, fontWeight: 600, color: C.ink }, p.name),
      h('div', { fontSize: 40, color: C.ink, fontFamily: 'PlexMono' }, headline(p)),
    ]));
  const tree = h('div', { width: 1200, height: 630, display: 'flex', flexDirection: 'column', background: C.bg, padding: '60px 70px', fontFamily: 'Plex' }, [
    h('div', { display: 'flex', alignItems: 'center', fontSize: 26, color: C.muted, letterSpacing: 3 }, [h('span', {}, 'NPB'), arrow(22, C.muted), h('span', {}, `MLB PROJECTIONS ${SITE.projection_season}`)]),
    h('div', { fontSize: 64, fontWeight: 600, color: C.ink, marginTop: 8, marginBottom: 28, letterSpacing: -1.5 }, 'What NPB stars would do in MLB'),
    ...rows,
    h('div', { display: 'flex', marginTop: 'auto', fontSize: 24, color: C.muted }, 'With 80% ranges and a public track record · independent, not affiliated with NPB or MLB'),
  ]);
  return new Response(await renderPng(tree), { headers: { 'Content-Type': 'image/png' } });
};
