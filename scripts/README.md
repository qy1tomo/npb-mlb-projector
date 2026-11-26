# Pipeline

Run from `scripts/` (Python 3.11+, pandas, numpy):

```
python3 fetch_npb_league.py     # NPB league totals (slow: >=6 s/request, cached)
python3 fetch_wiki_players.py   # player lines from ja.wikipedia
python3 fetch_retrosheet.py     # MLB league totals + cross-check lines
python3 build_dataset.py        # -> data/processed/transitions_{bat,pit}.csv
```

All HTTP goes through `polite.py` (per-host delay, on-disk cache in `data/raw/cache/`, git-ignored).
