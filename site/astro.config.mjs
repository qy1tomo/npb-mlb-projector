import { defineConfig } from 'astro/config';

// Set SITE_URL in the hosting provider once the domain is decided.
export default defineConfig({
  site: process.env.SITE_URL || 'https://npb-mlb-projector.pages.dev',
  trailingSlash: 'never',
  build: { format: 'file' },
  vite: { ssr: { external: ['@resvg/resvg-js'] } },
});
