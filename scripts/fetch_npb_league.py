"""NPB league totals (Central / Pacific) by season, from npb.jp team stats pages.

Per the data policy agreed for this project, only *league aggregate* numbers
(sum of the six teams) are written to the repository. Team-level rows stay in
the git-ignored HTTP cache. Facts only; source and access date are recorded.

Output: data/processed/npb_league.csv
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import re

from polite import ROOT, fetch

YEARS = range(2005, 2027)
LEAGUES = {"c": "CL", "p": "PL"}

BAT_MAP = {
    "試合": "G", "打席": "PA", "打数": "AB", "得点": "R", "安打": "H", "二塁打": "2B",
    "三塁打": "3B", "本塁打": "HR", "盗塁": "SB", "盗塁刺": "CS", "犠打": "SH",
    "犠飛": "SF", "四球": "BB", "故意四": "IBB", "死球": "HBP", "三振": "SO", "併殺打": "GDP",
}
PIT_MAP = {
    "打者": "BF", "投球回": "IP", "安打": "H", "本塁打": "HR", "四球": "BB",
    "故意四": "IBB", "死球": "HBP", "三振": "SO", "失点": "R", "自責点": "ER",
}


def cell_text(c: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", c)).strip().replace("　", "")


def parse_ip(s: str) -> float:
    s = s.replace(" ", "")
    if "." in s:
        whole, frac = s.split(".")
        return int(whole or 0) + int(frac or 0) / 3
    return float(s)


def parse_table(page: str, mapping: dict[str, str]) -> list[dict]:
    rows = re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", page)
    header = None
    out = []
    for r in rows:
        cells = [cell_text(c) for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", r)]
        if not cells:
            continue
        if cells[0] == "チーム":
            header = cells
            continue
        if header is None or len(cells) != len(header):
            continue
        d = {"team": cells[0]}
        for h, v in zip(header, cells):
            if h in mapping:
                key = mapping[h]
                d[key] = parse_ip(v) if key == "IP" else int(v.replace(",", ""))
        out.append(d)
    return out


def main() -> None:
    accessed = dt.date.today().isoformat()
    out_rows = []
    for y in YEARS:
        for code, lg in LEAGUES.items():
            for kind, mapping, page in (("bat", BAT_MAP, "tmb"), ("pit", PIT_MAP, "tmp")):
                url = f"https://npb.jp/bis/{y}/stats/{page}_{code}.html"
                teams = parse_table(fetch(url), mapping)
                if len(teams) != 6:
                    raise SystemExit(f"{url}: expected 6 teams, got {len(teams)}")
                tot = {k: sum(t[k] for t in teams) for k in mapping.values()}
                if kind == "bat":
                    tot["G"] = tot["G"] // 1  # team-games
                out_rows.append({"season": y, "league": lg, "kind": kind,
                                 **{k: round(v, 3) if isinstance(v, float) else v for k, v in tot.items()},
                                 "source": url, "accessed": accessed})
                print(y, lg, kind, "ok", flush=True)
    keys = ["season", "league", "kind"] + sorted({k for r in out_rows for k in r} - {"season", "league", "kind", "source", "accessed"}) + ["source", "accessed"]
    path = ROOT / "data" / "processed" / "npb_league.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(out_rows)
    print("wrote", path, len(out_rows))


if __name__ == "__main__":
    main()
