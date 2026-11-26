"""Leave-one-out validation of all model variants.

For every past mover with an MLB first season: refit the model without him,
predict his MLB first season from his NPB numbers, compare with what happened.

Outputs
  data/processed/loo_{bat,pit}.csv     one row per player x variant (pred vs actual)
  docs/validation.md                   summary tables
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

import model as M

BAT_STATS = ["K%", "BB%", "AVG", "OBP", "SLG", "ISO", "wRC+"]
PIT_STATS = ["K%", "BB%", "K-BB%", "FIP", "ERA"]
COVER_B = 400
INFL = (1.0, 1.15, 1.3, 1.5)


def loo(kind: str, variants, coverage_for=()):
    recs, npb_lg, mlb_lg = M.load(kind)
    hist = [r for r in recs if r["group"] == "history" and r.get("mlb") is not None]
    rows = []
    for v in variants:
        for i, r in enumerate(hist):
            train = [t for t in hist if t is not r]
            mdl = M.Model(kind, v, train)
            lg = r["mlb_lg"]
            role = r.get("mlb_role")
            pr = M.point_rates(mdl, r, lg, role)
            if kind == "bat":
                pred = M.bat_line(pr, lg)
                act = M.actual_bat(r["mlb"], lg)
                vol = r["mlb"]["PA"]
            else:
                pred = M.pit_line(pr, lg, v.era)
                act = M.actual_pit(r["mlb"], lg)
                vol = r["mlb"]["BF"]
            row = {"variant": v.name, "slug": r["slug"], "mlb_first": r["mlb_first"], "npb_league": r["npb_league"],
                   "vol": vol, "core": r["mlb_first"] >= 2012, "role": role or ""}
            for s in (BAT_STATS if kind == "bat" else PIT_STATS):
                row[f"pred_{s}"], row[f"act_{s}"] = pred[s], act[s]
            if v.name in coverage_for:
                for infl in INFL:
                    lines = mdl.simulate_lines(r, np.full(COVER_B, vol), lg, role, B=COVER_B, infl=infl)
                    for s in (BAT_STATS if kind == "bat" else PIT_STATS):
                        arr = np.array([ln[s] for ln in lines])
                        lo, hi = np.quantile(arr, [0.1, 0.9])
                        row[f"in{infl}_{s}"] = bool(lo <= act[s] <= hi)
                        if infl == 1.0:
                            row[f"lo_{s}"], row[f"hi_{s}"] = lo, hi
            rows.append(row)
        print(kind, v.name, "done", file=sys.stderr, flush=True)
    return pd.DataFrame(rows)


def summarise(df: pd.DataFrame, stats, core_only: bool):
    d = df[df.core] if core_only else df
    out = []
    for v, g in d.groupby("variant", sort=False):
        row = {"variant": v, "n": len(g)}
        w = g.vol.to_numpy()
        for s in stats:
            err = np.abs(g[f"pred_{s}"] - g[f"act_{s}"]).to_numpy()
            row[s] = float(np.sum(w * err) / np.sum(w))
        out.append(row)
    return pd.DataFrame(out)


def fmt(df: pd.DataFrame, stats) -> str:
    def f(s, x):
        if s in ("wRC+",):
            return f"{x:.1f}"
        if s in ("FIP", "ERA"):
            return f"{x:.2f}"
        if s.endswith("%"):
            return f"{100 * x:.1f}"
        return f"{x:.3f}".lstrip("0")
    head = "| variant | n | " + " | ".join(stats) + " |\n|---|---|" + "---|" * len(stats) + "\n"
    body = ""
    for _, r in df.iterrows():
        body += f"| {r.variant} | {r.n} | " + " | ".join(f(s, r[s]) for s in stats) + " |\n"
    return head + body


if __name__ == "__main__":
    bat = loo("bat", [v for v in M.VARIANTS if "era" not in v.name], coverage_for=("t1s", "t3s"))
    pit = loo("pit", M.VARIANTS, coverage_for=("t1s", "t3s", "t1s_eradirect", "t3s_eradirect"))
    bat.to_csv(M.P / "loo_bat.csv", index=False)
    pit.to_csv(M.P / "loo_pit.csv", index=False)
    print("written")
