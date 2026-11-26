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

import datetime as dt

import pandas as pd

import contract as K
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
    lo, q25, mid, q75, hi = np.quantile(arr, [0.1, 0.25, 0.5, 0.75, 0.9])
    return {"lo": float(lo), "q25": float(q25), "median": float(mid), "q75": float(q75), "hi": float(hi)}


INFL = {"bat": 1.3, "pit": 1.0}
POSITION = {"teruaki-sato": "3B"}  # WAR positional assumption (defence itself = average)
SIGNING_DATE = dt.date(2026, 12, 15)
CONTRACT_YEARS = (3, 5, 7)


def npb_seasons(slug: str) -> int:
    w = pd.concat([pd.read_csv(M.P / "wiki_batting.csv"), pd.read_csv(M.P / "wiki_pitching.csv")])
    return int(w[(w.slug == slug) & (w.league == "NPB")].season.nunique())


def contract_block(slug, birthdate, war):
    age = (SIGNING_DATE - dt.date.fromisoformat(birthdate)).days / 365.25
    seasons = npb_seasons(slug)
    amateur = K.is_international_amateur(age, seasons)
    out = {"age_at_signing": age, "npb_seasons": seasons, "international_amateur": amateur}
    if amateur:
        out["note"] = ("Under 25 or fewer than six foreign pro seasons: international amateur rules apply. "
                       "Minor-league contract only; signing bonus capped by the club's international bonus pool; "
                       "release fee = 25% of the signing bonus.")
        return out
    rows = []
    for n in CONTRACT_YEARS:
        row = {"years": n}
        for k in ("q25", "point", "q75"):
            v = K.contract_value(war[k], n)
            row[k] = v
            row[f"fee_{k}"] = K.release_fee(v)
        rows.append(row)
    out["rows"] = rows
    out["dollars_per_war"] = K.rate(war["point"])
    out["war"] = war
    return out  # noise multipliers calibrated by leave-one-out coverage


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
                    pos = POSITION.get(r["slug"], "DH")
                    wars = np.array([M.bat_war(lines[b], vol[b], lg, pos) for b in range(B)])
                    war_point = M.bat_war(M.bat_line(pr, lg), float(np.median(vol)), lg, pos)
                    res["war_assumption"] = f"position {pos}, average defence and baserunning"
                else:
                    rl = role or r.get("npb_role", "SP")
                    wars = np.array([M.pit_war(ln, ln["IP"], lg, rl) for ln in lines])
                    med_ip = float(np.median([ln["IP"] for ln in lines]))
                    war_point = M.pit_war(point, med_ip, lg, rl)
                    res["war_assumption"] = f"FIP-based, {'starter' if rl == 'SP' else 'reliever (no leverage credit)'}"
                res["stats"]["WAR"] = {"point": float(war_point), **q(wars)}
                # Contract band: performance uncertainty only, at the median playing time.
                med = np.full(B, float(np.median(vol)))
                fixed = mdl.simulate_lines(r, med, lg, role, B=B, infl=INFL[kind])
                if kind == "bat":
                    wf = np.array([M.bat_war(ln, med[0], lg, pos) for ln in fixed])
                else:
                    wf = np.array([M.pit_war(ln, ln["IP"], lg, rl) for ln in fixed])
                res["war_at_median_time"] = q(wf)
                res["contract"] = contract_block(r["slug"], r["birthdate"],
                                                 {"point": float(war_point), "q25": float(np.quantile(wf, .25)), "q75": float(np.quantile(wf, .75))})
                if kind == "bat":
                    res["stats"]["PA"] = q(vol)
                    res["stats"]["HR"] = q(np.array([ln["HR"] for ln in lines]))
                else:
                    res["stats"]["IP"] = q(np.array([ln["IP"] for ln in lines]))
                res["volume_pool_n"] = int(len(vol_pool))
                out["players"].append(res)
                print(f"{r['slug']:14s} {role or '':3s} WAR {war_point:.1f} [{res['stats']['WAR']['lo']:.1f}-{res['stats']['WAR']['hi']:.1f}]",
                      {k: round(v, 1) for k, v in res["contract"].get("rows", [{}])[1].items()}, "  ".join(
                    f"{s} {res['stats'][s]['point']:.3f} [{res['stats'][s]['lo']:.3f}-{res['stats'][s]['hi']:.3f}]" for s in stats))
    out["mlb_baseline_seasons"] = [2023, 2024, 2025]
    (M.P / out_name).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:4])
