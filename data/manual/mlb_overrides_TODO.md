# Manual MLB lines still needed

Retrosheet has not yet published 2026, and the Japanese Wikipedia table for the
player below had not been updated with 2026 MLB stats on 2026-11-26.
Add a row to `mlb_overrides.csv` (facts from an official box-score source,
with `source` filled in) and re-run `scripts/build_dataset.py`.

| slug | season | kind | needed |
|---|---|---|---|
| tatsuya-imai | 2026 | pit | G, GS, IP, BF, H, HR, BB, IBB, HBP, SO, R, ER |
