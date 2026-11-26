// Build-time OG card renderer (satori -> SVG -> resvg -> PNG).
import satori from 'satori';
import { Resvg } from '@resvg/resvg-js';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const font = (pkg: string, file: string) =>
  readFileSync(require.resolve(`@fontsource/${pkg}/files/${file}`));

const FONTS = [
  { name: 'Plex', data: font('ibm-plex-sans', 'ibm-plex-sans-latin-400-normal.woff'), weight: 400 as const, style: 'normal' as const },
  { name: 'Plex', data: font('ibm-plex-sans', 'ibm-plex-sans-latin-600-normal.woff'), weight: 600 as const, style: 'normal' as const },
  { name: 'PlexMono', data: font('ibm-plex-mono', 'ibm-plex-mono-latin-400-normal.woff'), weight: 400 as const, style: 'normal' as const },
];

type El = { type: string; props: Record<string, unknown> & { children?: unknown } };
export const h = (type: string, style: Record<string, unknown>, children?: unknown): El => ({
  type, props: { style, children },
});

export const C = { bg: '#fbfaf7', ink: '#16181d', muted: '#5d6470', rule: '#e3e1db', accent: '#1f4fbf', soft: '#d6e0f7' };

export async function renderPng(tree: El): Promise<Buffer> {
  const svg = await satori(tree as any, { width: 1200, height: 630, fonts: FONTS });
  return new Resvg(svg, { fitTo: { mode: 'width', value: 1200 } }).render().asPng();
}

// Right arrow drawn as SVG (the subset font has no U+2192 glyph).
export const arrow = (size = 24, color = C.accent): El => ({
  type: 'svg',
  props: { width: size, height: size, viewBox: '0 0 24 24', style: { margin: '0 6px' },
    children: { type: 'path', props: { d: 'M3 12h16M13 6l6 6-6 6', stroke: color, 'stroke-width': 2.5, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' } } },
});
