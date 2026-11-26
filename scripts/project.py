"""2027 MLB projections for this offseason's posted players.

Usage: python3 project.py [variant_name]

Point estimate = model prediction at the centre; 80% interval = 10th-90th
percentile of 4,000 bootstrap draws (movers resampled and the model refitted,
plus season-to-season noise for the simulated playing time).

Playing time (PA / IP) is not translated from NPB; it is drawn from what past
movers in the same role actually got in their first MLB season (2020 scaled to
162 games).

Output: data/processed/projections.json
"""
from __future__ import annotations

import json
import sys

import numpy as np

import model as M

B = 4000
SCENARIOS = {  # slug -> list of MLB roles to project
    "teruaki-sato": [None],
    "kaima-taira": ["SP", "RP"],
    "hiromi-ito": ["SP"],
}


def volumes(hist, kind, role):
    vols = []
    for r in hist:
        if r.get("mlb") is None:
            continue
        if kind == "pit" and r.get("mlb_role") != role:
            continue
        v = r["mlb"]["PA" if kind == "bat" else "BF"] * r.get("season_scale", 1.0)
        vols.append(v)
    return np.array(vols)


def q(arr):
    lo, mid, hi = np.quantile(arr, [0.1, 0.5, 0.9])
    return {"lo": float(lo), "median": float(mid), "hi": float(hi)}


INFL = {"bat": 1.3, "pit": 1.0}  # noise multipliers calibrated by leave-one-out coverage


def main(bat_variant="t3s", pit_variant="t3s_eradirect", out_name="projections.json"):
    chosen = {"bat": bat_variant, "pit": pit_variant}
    out = {"variants": chosen, "noise_multiplier": INFL, "draws": B, "players": []}
    for kind in ("bat", "pit"):
        variant = next(v for v in M.VARIANTS if v.name == chosen[kind])
        recs, npb_lg, mlb_lg = M.load(kind)
        hist = [r for r in recs if r["group"] == "history" and r.get("mlb") is not None]
        lg = M.baseline_mlb(mlb_lg, kind)
        mdl = M.Model(kind, variant, hist)
        for r in recs:
            if r["slug"] not in SCENARIOS:
                continue
            for role in SCENARIOS[r["slug"]]:
                vol_pool = volumes(hist, kind, role)
                vol = M.RNG.choice(vol_pool, B)
                lines = mdl.simulate_lines(r, vol, lg, role, B=B, infl=INFL[kind])
                pr = M.point_rates(mdl, r, lg, role)
                if kind == "bat":
                    point = M.bat_line(pr, lg)
                    stats = ["AVG", "OBP", "SLG", "ISO", "K%", "BB%", "wRC+"]
                else:
                    point = M.pit_line(pr, lg, variant.era)
                    stats = ["ERA", "FIP", "K%", "BB%", "K-BB%", "HR9"]
                res = {"slug": r["slug"], "name": r["name"], "kind": kind, "role": role or "",
                       "npb_role": r.get("npb_role", ""), "age_2027": r["age"],
                       "npb_season": r["npb"][0]["season"], "npb_league": r["npb_league"],
                       "npb_line": r["npb"][0]["line"], "stats": {}}
                for s in stats:
                    arr = np.array([ln[s] for ln in lines])
                    res["stats"][s] = {"point": float(point[s]), **q(arr)}
                if kind == "bat":
                    res["stats"]["PA"] = q(vol)
                    res["stats"]["HR"] = q(np.array([ln["HR"] for ln in lines]))
                else:
                    res["stats"]["IP"] = q(np.array([ln["IP"] for ln in lines]))
                res["volume_pool_n"] = int(len(vol_pool))
                out["players"].append(res)
                print(f"{r['slug']:14s} {role or '':3s}", "  ".join(
                    f"{s} {res['stats'][s]['point']:.3f} [{res['stats'][s]['lo']:.3f}-{res['stats'][s]['hi']:.3f}]" for s in stats))
    out["mlb_baseline_seasons"] = [2023, 2024, 2025]
    (M.P / out_name).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:4])
