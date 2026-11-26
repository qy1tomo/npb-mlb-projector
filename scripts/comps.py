"""Comparable past movers by NPB profile.

Profile = the same league-relative, 3-year weighted, regressed NPB rates the
projection uses (log of player / league):
  hitters:  K, BB, HR, BABIP, XBH
  pitchers: K, BB, HR, BABIP
Each feature is divided by its standard deviation across all past movers, so a
one-SD gap in walk rate counts the same as a one-SD gap in home-run rate.
Distance = Euclidean. Pitchers are compared only with pitchers who had the same
role (starter / reliever) in their final NPB season. Similarity = 100 * 2^(-(d / d_typ)^2), where d_typ is the
median distance between two past movers: 100 = identical profile, 50 = as alike
as a typical pair of movers.

Output: data/processed/comps.json
"""
from __future__ import annotations

import json

import numpy as np

import model as M

FEATURES = {"bat": ["K", "BB", "HR", "BABIP", "XBH"], "pit": ["K", "BB", "HR", "BABIP"]}
VARIANT = next(v for v in M.VARIANTS if v.name == "t3s")
TARGETS = {"teruaki-sato", "kaima-taira", "hiromi-ito"}
TOP = 3


def profile(rec, kind):
    comps = M.BAT_COMP if kind == "bat" else M.PIT_COMP
    return np.array([M.x_feature(rec, c, comps[c], kind, VARIANT)[0] for c in FEATURES[kind]])


def main():
    out = {}
    for kind in ("bat", "pit"):
        recs, _, _ = M.load(kind)
        pool = [r for r in recs if r["group"] == "history" and r.get("mlb") is not None]
        P = np.array([profile(r, kind) for r in pool])
        sd = P.std(axis=0, ddof=1)
        Z = P / sd
        d_pairs = [np.linalg.norm(Z[i] - Z[j]) for i in range(len(Z)) for j in range(i + 1, len(Z))]
        d_typ = float(np.median(d_pairs))
        for r in recs:
            if r["slug"] not in TARGETS:
                continue
            z = profile(r, kind) / sd
            d = np.linalg.norm(Z - z, axis=1)
            if kind == "pit":  # same role in the final NPB season
                d = np.where([c.get("npb_role") == r.get("npb_role") for c in pool], d, np.inf)
            order = np.argsort(d)[:TOP]
            items = []
            for i in order:
                c = pool[i]
                lg = c["mlb_lg"]
                act = M.actual_bat(c["mlb"], lg) if kind == "bat" else M.actual_pit(c["mlb"], lg)
                items.append({
                    "slug": c["slug"], "name": c["name"], "npb_season": c["npb_last"], "mlb_season": c["mlb_first"],
                    "npb_role": c.get("npb_role", ""), "mlb_role": c.get("mlb_role", ""),
                    "similarity": float(100 * 2 ** (-(d[i] / d_typ) ** 2)),
                    "profile": dict(zip(FEATURES[kind], map(float, np.exp(P[i])))),
                    "mlb_year1": act,
                    "mlb_volume": c["mlb"]["PA" if kind == "bat" else "BF"],
                })
            out[r["slug"]] = {"features": FEATURES[kind], "profile": dict(zip(FEATURES[kind], map(float, np.exp(profile(r, kind))))),
                              "comps": items, "pool_size": len(pool)}
            print(r["slug"], [(x["name"], round(x["similarity"])) for x in items])
    (M.P / "comps.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
