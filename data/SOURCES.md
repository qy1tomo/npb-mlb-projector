# Data sources, licences and terms review

Terms reviewed: 2026-11-26 (UTC). Data accessed: 2026-11-26 (per-row `accessed` column).

## Sources used

| Data | Source | Licence / terms | How it is used |
|---|---|---|---|
| Player season lines, NPB and MLB (incl. 2026) | Japanese Wikipedia player articles (`年度別打撃成績` / `年度別投手成績` tables) | CC BY-SA 4.0 — attribution + share-alike | Parsed by `scripts/fetch_wiki_players.py`. Raw wikitext snapshots in `data/raw/wiki/`. Derived player tables in `data/processed/` are released under CC BY-SA 4.0. |
| MLB league totals 2006–2025; MLB player lines 2006–2025 (cross-check, and preferred over Wikipedia) | Retrosheet season CSVs | Free, incl. commercial use, provided this notice appears prominently: *"The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org."* | `scripts/fetch_retrosheet.py`. Zips are cached locally (git-ignored), not redistributed. |
| NPB league totals (CL / PL) 2005–2026 | npb.jp team batting / pitching pages (`/bis/<year>/stats/tmb_*.html`, `tmp_*.html`) | No robots.txt (404); no separate terms page. Footer: 「掲載の情報、画像、映像等の二次利用および無断転載を固く禁じます」 | Per the project owner's decision (2026-11-26): fetched once, ≥6 s between requests; **only league-level sums** (facts) are stored in the repo (`data/processed/npb_league.csv`); team pages are not reproduced and stay in the git-ignored cache. Source cited on the site. |

## Sources reviewed and NOT used

| Source | Finding |
|---|---|
| Baseball-Reference / Sports Reference | robots.txt allows player pages (`Crawl-delay: 3`, 20 req/min), but the Data Use page states "you should not create websites or tools based on data you scrape from Sports Reference", and the ToS bars using site statistics for "supporting machine learning methods used to predict". Not used. |
| FanGraphs | Every automated request gets a Cloudflare bot challenge. Not circumvented, not used. |
| MLB Stats API | Terms limit use to individual, non-commercial, non-bulk. Not used. |

## Coverage limits that follow from the sources

- npb.jp archives start in 2005, so players whose final NPB season was before 2005 (Ichiro 2000, Hideki Matsui 2002, Kaz Matsui 2003, Iguchi 2004, …) cannot be league-normalised and are excluded.
- Retrosheet had not published 2026 on 2026-11-26. For 2026 MLB rookies (Murakami, Okamoto, Imai) the MLB **player** line comes from Wikipedia and the MLB **league** baseline uses 2025 (flagged in `transitions_*.csv` as `mlb_league_proxy`). Re-run when Retrosheet 2026 is out.
- Tatsuya Imai's 2026 MLB line is not yet on Wikipedia → see `manual/mlb_overrides_TODO.md`. He is excluded from model fitting until filled.
- NPB league baselines are full-team totals and therefore include pitchers' plate appearances (CL had no DH through 2026). MLB baselines exclude pitchers' PAs. The constant part of this difference is absorbed by the translation factor; a CL-vs-PL residual check is part of validation.

## Cross-check

Wikipedia MLB lines were compared with Retrosheet for all 44 players with an MLB first season ≤ 2025: all matched exactly except Norichika Aoki 2012 SO (Wikipedia 53, Retrosheet 55). Retrosheet is used where available.
