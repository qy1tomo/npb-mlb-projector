"""Join player lines with league totals and compute league-relative rates.

Inputs  data/manual/players.csv, data/manual/mlb_overrides.csv,
        data/processed/{wiki_batting,wiki_pitching,wiki_bio,retro_players,npb_league,mlb_league}.csv
Outputs data/processed/transitions_bat.csv, data/processed/transitions_pit.csv,
        data/processed/build_log.txt

Conventions
- Age = age on June 30 of the season (the usual MLB convention).
- NPB league baseline = the player's league (CL or PL), all team batting/pitching.
  A player who changed league mid-season gets the NPB-wide (CL+PL) baseline.
- MLB league baseline = all of MLB; batting excludes pitchers' plate appearances.
- MLB player lines: Retrosheet when available (through 2025), else Wikipedia.
- MLB league totals for a season Retrosheet has not published yet (2026) fall
  back to the latest published season, and the row is flagged.
- Role: SP if GS / G >= 0.5 in that season, else RP.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from polite import ROOT

P = ROOT / "data/processed"
CL = {"巨人", "阪神", "中日", "広島", "ヤクルト", "DeNA", "横浜DeNA", "横浜", "大洋横浜"}
PL = {"日本ハム", "西武", "楽天", "ロッテ", "オリックス", "ソフトバンク", "近鉄"}

log: list[str] = []


def npb_league_of(teams: str) -> str:
    """CL / PL from the team label(s); labels can be merged, e.g. 'ダイエーソフトバンク'."""
    t = str(teams)
    in_cl = any(k in t for k in CL)
    in_pl = any(k in t for k in PL)
    if in_cl and not in_pl:
        return "CL"
    if in_pl and not in_cl:
        return "PL"
    return "NPB"


def age_on(birth: str, season: int) -> float:
    b = dt.date.fromisoformat(birth)
    ref = dt.date(season, 6, 30)
    return round((ref - b).days / 365.25, 2)


def league_table() -> tuple[pd.DataFrame, pd.DataFrame]:
    npb = pd.read_csv(P / "npb_league.csv")
    both = npb.groupby(["season", "kind"], as_index=False).sum(numeric_only=True)
    both["league"] = "NPB"
    npb = pd.concat([npb, both], ignore_index=True)
    mlb = pd.read_csv(P / "mlb_league.csv")
    mlb = mlb[mlb.league == "MLB"].copy()
    mlb["IP"] = mlb["IPouts"] / 3
    return npb, mlb


def bat_rates(d: pd.DataFrame) -> pd.DataFrame:
    o = pd.DataFrame(index=d.index)
    o["K"] = d.SO / d.PA
    o["BB"] = d.BB / d.PA
    o["HBP"] = d.HBP / d.PA
    o["HR"] = d.HR / d.PA
    o["BABIP"] = (d.H - d.HR) / (d.AB - d.SO - d.HR + d.SF)
    o["XBH"] = (d["2B"] + d["3B"]) / (d.H - d.HR)
    o["AVG"] = d.H / d.AB
    o["OBP"] = (d.H + d.BB + d.HBP) / (d.AB + d.BB + d.HBP + d.SF)
    o["SLG"] = (d.H + d["2B"] + 2 * d["3B"] + 3 * d.HR) / d.AB
    o["ISO"] = o.SLG - o.AVG
    return o


def pit_rates(d: pd.DataFrame) -> pd.DataFrame:
    o = pd.DataFrame(index=d.index)
    o["K"] = d.SO / d.BF
    o["BB"] = d.BB / d.BF
    o["HBP"] = d.HBP / d.BF
    o["HR"] = d.HR / d.BF
    o["BABIP"] = (d.H - d.HR) / (d.BF - d.BB - d.HBP - d.SO - d.HR)
    o["ERA"] = 9 * d.ER / d.IP
    o["RA9"] = 9 * d.R / d.IP
    o["OUTS_PER_BF"] = 3 * d.IP / d.BF
    return o


def one_row(s: pd.Series) -> pd.DataFrame:
    """A single stat line as a one-row numeric DataFrame (non-numeric fields dropped)."""
    vals = {k: pd.to_numeric(v, errors="coerce") for k, v in s.items()}
    return pd.DataFrame([{k: v for k, v in vals.items() if not pd.isna(v)}], dtype=float)


def mlb_line(slug: str, base: str, season: int, kind: str, wiki: pd.DataFrame, retro: pd.DataFrame, over: pd.DataFrame):
    r = retro[(retro.slug == base) & (retro.season == season) & (retro.kind == kind)]
    if len(r):
        r = r.iloc[0].copy()
        if kind == "pit":
            r["IP"] = r["IPouts"] / 3
        return r, "Retrosheet"
    o = over[(over.slug == slug) & (over.season == season)]
    if len(o) and o.iloc[0].notna().all():
        return o.iloc[0], "manual: " + str(o.iloc[0].get("source", ""))
    w = wiki[(wiki.slug == slug) & (wiki.season == season) & (wiki.league == "MLB")]
    if len(w):
        return w.iloc[0], "Wikipedia (ja)"
    return None, None


def build(kind: str) -> pd.DataFrame:
    players = pd.read_csv(ROOT / "data/manual/players.csv")
    players = players[players.kind == ("H" if kind == "bat" else "P")]
    wiki = pd.read_csv(P / ("wiki_batting.csv" if kind == "bat" else "wiki_pitching.csv"))
    bio = pd.read_csv(P / "wiki_bio.csv").set_index("slug")
    retro = pd.read_csv(P / "retro_players.csv")
    over_path = ROOT / "data/manual/mlb_overrides.csv"
    over = pd.read_csv(over_path) if over_path.exists() else pd.DataFrame(columns=["slug", "season"])
    over = over[over.get("kind", kind) == kind] if "kind" in over else over
    npb_lg, mlb_lg = league_table()
    rates = bat_rates if kind == "bat" else pit_rates
    vol = "PA" if kind == "bat" else "BF"
    max_mlb = int(mlb_lg.season.max())
    rows = []
    for _, p in players.iterrows():
        base = p.slug.replace("-bat", "").replace("-pitch", "")
        rec = {"slug": p.slug, "name": p.name_en, "group": p.group, "note": p.note if isinstance(p.note, str) else ""}
        rec["birthdate"] = bio.loc[p.slug, "birthdate"]
        rec["position_ja"] = bio.loc[p.slug, "position_ja"]
        # --- NPB final season
        n = wiki[(wiki.slug == p.slug) & (wiki.season == p.npb_last) & (wiki.league == "NPB")]
        if not len(n):
            log.append(f"{p.slug}: no NPB {p.npb_last} line")
            continue
        n = n.iloc[0]
        lg = npb_league_of(n.teams)
        L = npb_lg[(npb_lg.season == p.npb_last) & (npb_lg.league == lg) & (npb_lg.kind == kind)]
        if not len(L):
            log.append(f"{p.slug}: no NPB league totals for {p.npb_last}")
            continue
        rec.update({"npb_season": int(p.npb_last), "npb_league": lg, "npb_teams": n.teams,
                    "npb_age": age_on(rec["birthdate"], int(p.npb_last))})
        pr = rates(one_row(n))
        lr = rates(L)
        for c in pr.columns:
            rec[f"npb_{c}"] = float(pr[c].iloc[0])
            rec[f"npblg_{c}"] = float(lr[c].iloc[0])
        rec[f"npb_{vol}"] = float(n[vol])
        if kind == "pit":
            rec["npb_IP"] = float(n.IP)
            rec["npb_G"], rec["npb_GS"] = int(n.G), int(n.GS)
            rec["npb_role"] = "SP" if n.GS / n.G >= 0.5 else "RP"
        rec["npb_source"] = n.source
        # --- MLB first season
        if p.group == "history":
            m, src = mlb_line(p.slug, base, int(p.mlb_first), kind, wiki, retro, over)
            if m is None:
                log.append(f"{p.slug}: no MLB {p.mlb_first} line yet -> excluded from fitting")
                rec["mlb_season"] = int(p.mlb_first)
                rec["mlb_missing"] = True
                rows.append(rec)
                continue
            lg_season = min(int(p.mlb_first), max_mlb)
            if lg_season != int(p.mlb_first):
                rec["mlb_league_proxy"] = lg_season
                log.append(f"{p.slug}: MLB league totals for {p.mlb_first} not published yet, using {lg_season}")
            ML = mlb_lg[(mlb_lg.season == lg_season) & (mlb_lg.kind == kind)]
            mr = rates(one_row(m))
            mlr = rates(ML)
            rec.update({"mlb_season": int(p.mlb_first), "mlb_age": age_on(rec["birthdate"], int(p.mlb_first)),
                        "mlb_source": src, "mlb_missing": False})
            for c in mr.columns:
                rec[f"mlb_{c}"] = float(mr[c].iloc[0])
                rec[f"mlblg_{c}"] = float(mlr[c].iloc[0])
            rec[f"mlb_{vol}"] = float(m[vol])
            if kind == "pit":
                rec["mlb_IP"] = float(m.IP)
                rec["mlb_G"] = int(m.G)
                gs = m.get("GS")
                rec["mlb_GS"] = int(gs) if gs is not None and not pd.isna(gs) else None
                rec["mlb_role"] = "SP" if rec["mlb_GS"] is not None and rec["mlb_GS"] / rec["mlb_G"] >= 0.5 else "RP"
            if int(p.mlb_first) == 2020:
                rec["season_scale"] = 162 / 60
        rows.append(rec)
    return pd.DataFrame(rows)


def main() -> None:
    for kind in ("bat", "pit"):
        df = build(kind)
        df.to_csv(P / f"transitions_{kind}.csv", index=False)
        print(kind, len(df), "rows")
    (P / "build_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))


if __name__ == "__main__":
    main()
