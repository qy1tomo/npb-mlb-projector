# Pipeline

Run from `scripts/` (Python 3.11+, pandas, numpy):

```
python3 fetch_npb_league.py     # NPB league totals (slow: >=6 s/request, cached)
python3 fetch_wiki_players.py   # player lines from ja.wikipedia
python3 fetch_retrosheet.py     # MLB league totals + cross-check lines
python3 build_dataset.py        # -> data/processed/transitions_{bat,pit}.csv
```

All HTTP goes through `polite.py` (per-host delay, on-disk cache in `data/raw/cache/`, git-ignored).

Then:

```
python3 validate_loo.py && python3 report_loo.py   # -> docs/validation.md
python3 project.py                                 # -> data/processed/projections.json (t3s / t3s_eradirect, WAR, contract)
python3 comps.py                                   # -> data/processed/comps.json
python3 export_site.py                             # -> site/src/data/site.json
cd ../site && npm ci && npm run build              # -> site/dist (static)
```

## Hosting (Cloudflare Pages)

- Build command: `npm ci && npm run build`, root directory: `site`, output: `dist`.
- `site/src/data/site.json` is committed, so the host does not need Python.
- Environment variables: `SITE_URL` (canonical URL, e.g. https://example.com), `PUBLIC_CF_BEACON_TOKEN` (Cloudflare Web Analytics; optional).
