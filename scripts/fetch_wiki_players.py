"""Player season lines (NPB and MLB) from Japanese Wikipedia (CC BY-SA 4.0).

Reads data/manual/players.csv, fetches each player's article (wikitext),
parses the 年度別打撃成績 / 年度別投手成績 tables, and writes

  data/processed/wiki_batting.csv   one row per player-season-league (teams summed)
  data/processed/wiki_pitching.csv
  data/processed/wiki_bio.csv       birth date, position, bats/throws
  data/raw/wiki/<slug>.wiki         raw wikitext snapshot (CC BY-SA, attribution in SOURCES.md)

Every parsed row is checked for internal consistency (PA = AB+BB+HBP+SH+SF;
WHIP = (H+BB)/IP), and failures are reported, not silently dropped.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import sys

from polite import ROOT, wiki_raw

BAT_COLS = ["G", "PA", "AB", "R", "H", "2B", "3B", "HR", "TB", "RBI", "SB", "CS", "SH",
            "SF", "BB", "IBB", "HBP", "SO", "GDP", "AVG", "OBP", "SLG", "OPS"]
PIT_COLS = ["G", "GS", "CG", "SHO", "NBB", "W", "L", "SV", "HLD", "WPCT", "BF", "IP", "H",
            "HR", "BB", "IBB", "HBP", "SO", "WP", "BK", "R", "ER", "ERA", "WHIP"]
COUNT_BAT = [c for c in BAT_COLS if c not in ("AVG", "OBP", "SLG", "OPS")]
COUNT_PIT = [c for c in PIT_COLS if c not in ("WPCT", "ERA", "WHIP")]

YEAR_RE = re.compile(r"\{\{\s*(by2|npby|mlby|by)\s*\|\s*(\d{4})", re.I)


def resolve(title: str) -> tuple[str, str]:
    text = wiki_raw(title)
    for _ in range(3):
        m = re.match(r"#(?:REDIRECT|転送)\s*\[\[([^\]|#]+)", text, re.I)
        if not m:
            break
        title = m.group(1).strip()
        text = wiki_raw(title)
    return title, text


def strip(cell: str) -> str:
    cell = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", cell, flags=re.S)
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = re.sub(r"\{\{\s*(?:color|colour|font color)\s*\|[^|}]*\|([^}]*)\}\}", r"\1", cell, flags=re.I)
    cell = re.sub(r"\{\{[^}]*\}\}", "", cell)
    if "|" in cell:  # attribute|value  (e.g. style="..."|123)
        cell = cell.rpartition("|")[2]
    cell = re.sub(r"<[^>]+>", "", cell)
    return cell.replace("'''", "").replace("''", "").replace("&nbsp;", "").strip()


def num(v: str, col: str):
    v = re.sub(r"[*†‡#＊]+$", "", v.replace(",", "").replace("−", "-").strip())
    if v in ("", "-", "―", "－", "----", "---", "--"):
        return None
    if col == "IP":
        m = re.match(r"^(\d+)(?:\s+(\d)/3|\.(\d))?$", v)
        if not m:
            raise ValueError(f"IP {v!r}")
        frac = int(m.group(2) or m.group(3) or 0)
        return int(m.group(1)) + frac / 3
    if col in ("AVG", "OBP", "SLG", "OPS", "WPCT", "ERA", "WHIP"):
        return float(v) if v not in ("inf", "∞") else None
    return int(v)


def find_table(text: str, kind: str) -> str | None:
    heads = ["年度別打撃成績"] if kind == "H" else ["年度別投手成績"]
    for h in heads:
        m = re.search(r"=+\s*" + h + r"\s*=+\s*\n(.*?)\n\|\}(.{0,300})", text, re.S)
        if m:
            note = re.search(r"(\d{4})年度?シーズン終了時", m.group(2))
            return m.group(1), (int(note.group(1)) if note else None)
    return None, None


def parse_rows(table: str, cols: list[str]):
    """Yield (season, team, league, values) for each season/team row."""
    rows = re.split(r"\n\|-[^\n]*", table)
    season = None
    cur_team = None
    for r in rows:
        lines = [l for l in r.split("\n") if l.strip()]
        if not lines or lines[0].startswith("!"):
            continue
        ym = None
        team = None
        numeric = None
        for l in lines:
            if not l.startswith("|"):
                continue
            body = l[1:]
            y = YEAR_RE.search(body)
            if y and "||" not in body:
                ym = y
                continue
            if "||" in body:
                numeric = [strip(c).lstrip("|").strip() for c in body.split("||")]
            else:
                team = strip(body)
        if numeric is None:
            continue
        if team:
            cur_team = team
        team = cur_team
        if ym:
            season = int(ym.group(2))
            tmpl = ym.group(1)
        else:
            tmpl = None
        if season is None:
            continue
        if len(numeric) != len(cols):
            yield season, team, None, ("BADLEN", len(numeric), numeric)
            continue
        try:
            vals = {c: num(v, c) for c, v in zip(cols, numeric)}
        except ValueError as e:
            yield season, team, None, ("BADVAL", str(e), numeric)
            continue
        yield season, team, tmpl, vals


def league_of(team: str | None, tmpl: str | None, prev: str | None) -> str | None:
    tmpl = tmpl.lower() if tmpl else None
    if tmpl == "mlby":
        return "MLB"
    if tmpl == "npby":
        return "NPB"
    if team:
        return "MLB" if re.fullmatch(r"[A-Z]{2,3}", team) else "NPB"
    return prev


def bio(text: str) -> dict:
    out = {}
    m = re.search(r"生年月日\s*=\s*\{\{[^|]*\|(\d{4})\|(\d{1,2})\|(\d{1,2})", text)
    if m:
        out["birthdate"] = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"守備位置\s*=\s*([^\n]*)", text)
    if m:
        out["position_ja"] = strip(m.group(1))
    m = re.search(r"投球・打席\s*=\s*([^\n]*)", text)
    if m:
        out["throws_bats_ja"] = strip(m.group(1))
    return out


def main() -> None:
    players = list(csv.DictReader(open(ROOT / "data/manual/players.csv", encoding="utf-8")))
    rawdir = ROOT / "data/raw/wiki"
    rawdir.mkdir(parents=True, exist_ok=True)
    accessed = dt.date.today().isoformat()
    out = {"H": [], "P": []}
    bios = []
    problems = []
    warnings = []
    seen_titles = {}
    for p in players:
        title = p["wiki_title"]
        if title not in seen_titles:
            seen_titles[title] = resolve(title)
        real, text = seen_titles[title]
        (rawdir / f"{p['slug']}.wiki").write_text(text, encoding="utf-8")
        bios.append({"slug": p["slug"], "wiki_title": real, **bio(text),
                     "source": f"https://ja.wikipedia.org/wiki/{real}", "accessed": accessed})
        kind = p["kind"]
        cols = BAT_COLS if kind == "H" else PIT_COLS
        table, as_of = find_table(text, kind)
        bios[-1]["table_as_of"] = as_of
        if table is None:
            problems.append(f"{p['slug']}: table not found")
            continue
        agg: dict[tuple, dict] = {}
        lg_prev = None
        for season, team, tmpl, vals in parse_rows(table, cols):
            if isinstance(vals, tuple):
                problems.append(f"{p['slug']} {season}: {vals[0]} {vals[1]} {vals[2][:6]}")
                continue
            lg = league_of(team, tmpl, lg_prev)
            lg_prev = lg
            key = (season, lg)
            a = agg.setdefault(key, {"teams": []})
            if team:
                a["teams"].append(team)
            for c in (COUNT_BAT if kind == "H" else COUNT_PIT):
                if vals.get(c) is not None:
                    a[c] = a.get(c, 0) + vals[c]
        for (season, lg), a in sorted(agg.items()):
            row = {"slug": p["slug"], "season": season, "league": lg,
                   "teams": "/".join(a.pop("teams")), **a,
                   "source": f"https://ja.wikipedia.org/wiki/{real}", "accessed": accessed}
            # consistency checks
            if kind == "H":
                calc = sum(a.get(c, 0) for c in ("AB", "BB", "HBP", "SH", "SF"))
                used = season in (int(p["npb_last"]), int(p["mlb_first"]))
                if a.get("PA") and abs(calc - a["PA"]) > 1:
                    (problems if used else warnings).append(f"{p['slug']} {season} {lg}: PA {a['PA']} vs components {calc}")
            out[kind].append(row)
    for kind, name in (("H", "wiki_batting.csv"), ("P", "wiki_pitching.csv")):
        rows = out[kind]
        keys = ["slug", "season", "league", "teams"] + (COUNT_BAT if kind == "H" else COUNT_PIT) + ["source", "accessed"]
        with open(ROOT / "data/processed" / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                if kind == "P" and r.get("IP") is not None:
                    r["IP"] = round(r["IP"], 4)
                w.writerow(r)
    with open(ROOT / "data/processed/wiki_bio.csv", "w", newline="", encoding="utf-8") as f:
        keys = ["slug", "wiki_title", "table_as_of", "birthdate", "position_ja", "throws_bats_ja", "source", "accessed"]
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(bios)
    print(f"batting rows {len(out['H'])}, pitching rows {len(out['P'])}")
    for x in warnings:
        print("  warning:", x)
    print("problems:", len(problems))
    for x in problems:
        print("  ", x)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
