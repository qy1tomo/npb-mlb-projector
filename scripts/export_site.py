"""Bundle everything the website needs into site/src/data/site.json."""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd

import contract as K
import model as M
from project import INFL

BAT_V, PIT_V = "t3s", "t3s_eradirect"
NPB_TEAM_EN = {
    "巨人": "Yomiuri Giants", "阪神": "Hanshin Tigers", "中日": "Chunichi Dragons", "広島": "Hiroshima Carp",
    "ヤクルト": "Yakult Swallows", "DeNA": "Yokohama DeNA BayStars", "横浜DeNA": "Yokohama DeNA BayStars",
    "横浜": "Yokohama BayStars", "大洋横浜": "Yokohama BayStars", "日本ハム": "Nippon-Ham Fighters",
    "西武": "Seibu Lions", "楽天": "Rakuten Eagles", "ロッテ": "Lotte Marines", "オリックス": "Orix Buffaloes",
    "ソフトバンク": "SoftBank Hawks", "ダイエーソフトバンク": "SoftBank Hawks", "巨人/ロッテ": "Giants / Marines",
}
POS_EN = {"投手": "P", "捕手": "C", "一塁手": "1B", "二塁手": "2B", "三塁手": "3B", "遊撃手": "SS",
          "外野手": "OF", "左翼手": "LF", "中堅手": "CF", "右翼手": "RF", "指名打者": "DH", "内野手": "IF"}
BAT_STATS = ["AVG", "OBP", "SLG", "ISO", "K%", "BB%", "wRC+"]
PIT_STATS = ["ERA", "FIP", "K%", "BB%", "K-BB%"]
NOTES = {
    "kaima-taira": ("Role change. Taira was mainly a reliever in NPB (2019–22, 2024–25) and started in 2023 "
                    "and 2026. We show both a starter and a reliever projection; the 3-year NPB input mixes both roles."),
    "teruaki-sato": "Projected as a hitter only; defence is not modelled.",
    "hiromi-ito": "",
}


def team_en(t):
    t = str(t)
    for k in sorted(NPB_TEAM_EN, key=len, reverse=True):
        if k in t:
            return NPB_TEAM_EN[k]
    return t


def pos_en(p):
    return ", ".join(dict.fromkeys(POS_EN.get(x.strip(), x.strip()) for x in str(p).split("、")))


def factors(kind, variant):
    recs, _, _ = M.load(kind)
    hist = [r for r in recs if r["group"] == "history" and r.get("mlb") is not None]
    mdl = M.Model(kind, next(v for v in M.VARIANTS if v.name == variant), hist)
    out = {}
    for c, f in mdl.fits.items():
        out[c] = {col.replace("a_", ""): float(np.exp(b)) for col, b in zip(f.cols, f.beta) if col.startswith("a_")}
        out[c]["tau"] = float(np.sqrt(f.tau2))
        out[c]["k"] = M.STAB[kind][c]
    return out, len(mdl.train)


def mae_table(df, stats, variants):
    rows = {}
    for v in variants:
        g = df[(df.variant == v) & df.core]
        w = g.vol.to_numpy()
        rows[v] = {s: float(np.sum(w * np.abs(g[f"pred_{s}"] - g[f"act_{s}"])) / np.sum(w)) for s in stats}
        rows[v]["n"] = int(len(g))
    return rows


def track(kind, df, variant, stats, infl, recs):
    g = df[df.variant == variant]
    byslug = {r["slug"]: r for r in recs}
    wiki = pd.read_csv(M.P / ("wiki_batting.csv" if kind == "bat" else "wiki_pitching.csv"))
    out = []
    for _, r in g.sort_values(["mlb_first", "slug"]).iterrows():
        rec = byslug[r.slug]
        mlb_row = wiki[(wiki.slug == r.slug) & (wiki.season == r.mlb_first) & (wiki.league == "MLB")]
        mlb_team = str(mlb_row.teams.iloc[0]) if len(mlb_row) else ""
        item = {"slug": r.slug, "name": rec["name"], "npb_season": rec["npb_last"], "mlb_season": int(r.mlb_first),
                "npb_team": team_en(rec["npb"][0]["line"].get("teams", "") or wiki[(wiki.slug == r.slug) & (wiki.season == rec["npb_last"])].teams.iloc[0]),
                "mlb_team": mlb_team, "role": r.role, "volume": float(r.vol), "pre2012": bool(not r.core),
                "short_season": int(r.mlb_first) == 2020, "league_proxy": rec.get("mlb_lg_season") != rec["mlb_first"],
                "note": rec.get("note", ""), "stats": {}}
        for s in stats:
            item["stats"][s] = {"pred": float(r[f"pred_{s}"]), "act": float(r[f"act_{s}"]),
                                "lo": float(r[f"lo{infl}_{s}"]), "hi": float(r[f"hi{infl}_{s}"])}
        out.append(item)
    return out


def coverage(df, variant, stats, infl):
    g = df[df.variant == variant]
    return {s: float(g[f"in{infl}_{s}"].mean()) for s in stats}


def clean(o):
    """JSON-safe: NaN/inf -> None, numpy scalars -> Python."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def main():
    bat = pd.read_csv(M.P / "loo_bat.csv")
    pit = pd.read_csv(M.P / "loo_pit.csv")
    proj = json.loads((M.P / "projections.json").read_text())
    comps = json.loads((M.P / "comps.json").read_text())
    bio = pd.read_csv(M.P / "wiki_bio.csv").set_index("slug")
    recs_b, _, _ = M.load("bat")
    recs_p, _, _ = M.load("pit")
    recmap = {r["slug"]: r for r in recs_b + recs_p}
    wiki_b = pd.read_csv(M.P / "wiki_batting.csv")
    wiki_p = pd.read_csv(M.P / "wiki_pitching.csv")

    players = {}
    for p in proj["players"]:
        slug = p["slug"]
        rec = recmap[slug]
        w = wiki_b if p["kind"] == "bat" else wiki_p
        if slug not in players:
            npb_lines = []
            for s in rec["npb"]:
                row = w[(w.slug == slug) & (w.season == s["season"]) & (w.league == "NPB")].iloc[0]
                line = {k: (None if pd.isna(v) else (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v))
                        for k, v in row.items() if k not in ("slug", "source", "accessed", "league")}
                lg = s["lg"]
                if p["kind"] == "bat":
                    rel = {"AVG": line["H"] / line["AB"], "OBP": (line["H"] + line["BB"] + line["HBP"]) / (line["AB"] + line["BB"] + line["HBP"] + line["SF"]),
                           "SLG": (line["H"] + line["2B"] + 2 * line["3B"] + 3 * line["HR"]) / line["AB"],
                           "K%": line["SO"] / line["PA"], "BB%": line["BB"] / line["PA"],
                           "lgK%": lg["SO"] / lg["PA"], "lgBB%": lg["BB"] / lg["PA"],
                           "lgAVG": lg["H"] / lg["AB"]}
                else:
                    rel = {"ERA": 9 * line["ER"] / line["IP"], "K%": line["SO"] / line["BF"], "BB%": line["BB"] / line["BF"],
                           "lgERA": 9 * lg["ER"] / lg["IP"], "lgK%": lg["SO"] / lg["BF"], "lgBB%": lg["BB"] / lg["BF"]}
                npb_lines.append({"season": s["season"], "league": s["league"], "team": team_en(row.teams),
                                  "line": line, "derived": rel})
            players[slug] = {
                "slug": slug, "name": p["name"], "kind": p["kind"], "age_2027": p["age_2027"],
                "birthdate": bio.loc[slug, "birthdate"], "position": pos_en(bio.loc[slug, "position_ja"]),
                "throws_bats_ja": bio.loc[slug, "throws_bats_ja"], "npb_team": npb_lines[0]["team"],
                "npb_league": p["npb_league"], "npb_lines": npb_lines, "note": NOTES.get(slug, ""),
                "wiki_source": bio.loc[slug, "source"], "scenarios": []}
        players[slug]["scenarios"].append({"role": p["role"], "stats": p["stats"], "volume_pool_n": p["volume_pool_n"],
                                           "contract": p["contract"], "war_assumption": p["war_assumption"]})
        players[slug]["comps"] = comps.get(slug)

    fb, nb = factors("bat", BAT_V)
    fp, np_ = factors("pit", PIT_V)
    imai_pending = [r["slug"] for r in recs_p if r["group"] == "history" and r.get("mlb") is None]

    _, _, mlb_lg = M.load("bat")
    lgb = M.baseline_mlb(mlb_lg, "bat")
    lgp = M.baseline_mlb(mlb_lg, "pit")
    lgp["IP"] = lgp["IPouts"] / 3
    lg_avg = {"bat": M.actual_bat(lgb, lgb), "pit": M.actual_pit({**lgp}, lgp)}
    site = {
        "generated": dt.date.today().isoformat(),
        "data_accessed": pd.read_csv(M.P / "wiki_bio.csv").accessed.iloc[0],
        "projection_season": 2027,
        "mlb_baseline_seasons": proj["mlb_baseline_seasons"],
        "mlb_league_avg": lg_avg,
        "model": {
            "bat": {"variant": BAT_V, "factors": fb, "n_movers": nb, "noise_multiplier": INFL["bat"]},
            "pit": {"variant": PIT_V, "factors": fp, "n_movers": np_, "noise_multiplier": INFL["pit"]},
            "npb_year_weights": [5, 4, 3],
            "draws": proj["draws"],
        },
        "validation": {
            "bat": {"mae": mae_table(bat, BAT_STATS, ["naive", "t1", "t1s", "t3s"]),
                    "coverage": coverage(bat, BAT_V, BAT_STATS, INFL["bat"])},
            "pit": {"mae": mae_table(pit, PIT_STATS, ["naive", "t1", "t1s", PIT_V]),
                    "coverage": coverage(pit, PIT_V, PIT_STATS, INFL["pit"])},
        },
        "players": list(players.values()),
        "contract_sources": {**K.SOURCE, "tiers": K.DOLLARS_PER_WAR[:2] + [[None, K.DOLLARS_PER_WAR[2][1]]],
                             "decline": K.DECLINE, "inflation": K.INFLATION},
        "track_record": {
            "bat": track("bat", bat, BAT_V, BAT_STATS, INFL["bat"], recs_b),
            "pit": track("pit", pit, PIT_V, PIT_STATS, INFL["pit"], recs_p),
            "pending": [recmap[s]["name"] for s in imai_pending],
        },
    }
    out = M.ROOT / "site/src/data/site.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(clean(site), indent=1, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print("wrote", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
