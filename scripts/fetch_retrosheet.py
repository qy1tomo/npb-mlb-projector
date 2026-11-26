"""MLB league totals and Japanese players' MLB season lines from Retrosheet.

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Outputs
  data/processed/mlb_league.csv     season x league(AL/NL/MLB) x kind(bat/pit)
                                    bat = non-pitcher batting only (a batter's line in
                                    a game in which he also pitched is excluded)
  data/processed/retro_players.csv  season lines for players in data/manual/players.csv,
                                    used to cross-check the Wikipedia lines
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from collections import defaultdict

from polite import ROOT, fetch

YEARS = range(2006, 2026)
AL = {"BAL", "BOS", "NYA", "TBA", "TOR", "CHA", "CLE", "DET", "KCA", "MIN", "HOU", "LAA", "ANA",
      "OAK", "ATH", "SEA", "TEX"}
BAT = ["b_pa", "b_ab", "b_h", "b_d", "b_t", "b_hr", "b_sh", "b_sf", "b_hbp", "b_w", "b_iw", "b_k", "b_r", "b_sb", "b_cs", "b_gdp"]
PIT = ["p_ipouts", "p_bfp", "p_h", "p_hr", "p_r", "p_er", "p_w", "p_iw", "p_k", "p_hbp", "p_gs"]
BAT_OUT = dict(zip(BAT, ["PA", "AB", "H", "2B", "3B", "HR", "SH", "SF", "HBP", "BB", "IBB", "SO", "R", "SB", "CS", "GDP"]))
PIT_OUT = dict(zip(PIT, ["IPouts", "BF", "H", "HR", "R", "ER", "BB", "IBB", "SO", "HBP", "GS"]))

# Retrosheet name -> our slug, for the cross-check.
NAMES = {
    ("Johjima", "Kenji"): "kenji-johjima", ("Iwamura", "Akinori"): "akinori-iwamura",
    ("Fukudome", "Kosuke"): "kosuke-fukudome", ("Nishioka", "Tsuyoshi"): "tsuyoshi-nishioka",
    ("Aoki", "Nori"): "norichika-aoki", ("Kawasaki", "Munenori"): "munenori-kawasaki",
    ("Tanaka", "Kensuke"): "kensuke-tanaka", ("Ohtani", "Shohei"): "shohei-ohtani",
    ("Tsutsugo", "Yoshi"): "yoshitomo-tsutsugo", ("Akiyama", "Shogo"): "shogo-akiyama",
    ("Suzuki", "Seiya"): "seiya-suzuki", ("Yoshida", "Masataka"): "masataka-yoshida",
    ("Saito", "Takashi"): "takashi-saito", ("Igawa", "Kei"): "kei-igawa",
    ("Matsuzaka", "Daisuke"): "daisuke-matsuzaka", ("Okajima", "Hideki"): "hideki-okajima",
    ("Kuwata", "Masumi"): "masumi-kuwata", ("Kuroda", "Hiroki"): "hiroki-kuroda",
    ("Kobayashi", "Masahide"): "masahide-kobayashi", ("Yabuta", "Yasuhiko"): "yasuhiko-yabuta",
    ("Fukumori", "Kazuo"): "kazuo-fukumori", ("Uehara", "Koji"): "koji-uehara",
    ("Kawakami", "Kenshin"): "kenshin-kawakami", ("Takahashi", "Ken"): "ken-takahashi",
    ("Igarashi", "Ryota"): "ryota-igarashi", ("Takahashi", "Hisanori"): "hisanori-takahashi",
    ("Tateyama", "Yoshinori"): "yoshinori-tateyama", ("Iwakuma", "Hisashi"): "hisashi-iwakuma",
    ("Darvish", "Yu"): "yu-darvish", ("Fujikawa", "Kyuji"): "kyuji-fujikawa",
    ("Tanaka", "Masahiro"): "masahiro-tanaka", ("Maeda", "Kenta"): "kenta-maeda",
    ("Hirano", "Yoshihisa"): "yoshihisa-hirano", ("Makita", "Kazuhisa"): "kazuhisa-makita",
    ("Kikuchi", "Yusei"): "yusei-kikuchi", ("Yamaguchi", "Shun"): "shun-yamaguchi",
    ("Arihara", "Kohei"): "kohei-arihara", ("Sawamura", "Hirokazu"): "hirokazu-sawamura",
    ("Senga", "Kodai"): "kodai-senga", ("Fujinami", "Shintaro"): "shintaro-fujinami",
    ("Yamamoto", "Yoshinobu"): "yoshinobu-yamamoto", ("Imanaga", "Shota"): "shota-imanaga",
    ("Matsui", "Yuki"): "yuki-matsui", ("Uwasawa", "Naoyuki"): "naoyuki-uwasawa",
    ("Sasaki", "Roki"): "roki-sasaki", ("Sugano", "Tomoyuki"): "tomoyuki-sugano",
    ("Ogasawara", "Shinnosuke"): "shinnosuke-ogasawara",
}


def rows(z: zipfile.ZipFile, suffix: str):
    name = next(n for n in z.namelist() if n.endswith(suffix))
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))


def as_int(v: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def main() -> None:
    accessed = dt.date.today().isoformat()
    league_rows, player_rows = [], []
    for y in YEARS:
        url = f"https://www.retrosheet.org/downloads/{y}/{y}csvs.zip"
        z = zipfile.ZipFile(io.BytesIO(fetch(url, binary=True)))
        ids = {}
        for r in rows(z, "allplayers.csv"):
            key = (r["last"], r["first"])
            if key in NAMES:
                ids[r["id"]] = NAMES[key]
        pitched = set()
        pit = defaultdict(lambda: defaultdict(int))
        ppit = defaultdict(lambda: defaultdict(int))
        for r in rows(z, "pitching.csv"):
            if r.get("gametype") != "regular" or r.get("stattype") != "value":
                continue
            pitched.add((r["gid"], r["id"]))
            lg = "AL" if r["team"] in AL else "NL"
            for c in PIT:
                v = as_int(r[c])
                pit[lg][c] += v
                pit["MLB"][c] += v
            if r["id"] in ids:
                ppit[r["id"]][c] += 0
                for c in PIT:
                    ppit[r["id"]][c] += as_int(r[c])
                ppit[r["id"]]["G"] += 1
        bat = defaultdict(lambda: defaultdict(int))
        pbat = defaultdict(lambda: defaultdict(int))
        for r in rows(z, "batting.csv"):
            if r.get("gametype") != "regular" or r.get("stattype") != "value":
                continue
            if r["id"] in ids:
                for c in BAT:
                    pbat[r["id"]][c] += as_int(r[c])
            if (r["gid"], r["id"]) in pitched:
                continue
            lg = "AL" if r["team"] in AL else "NL"
            for c in BAT:
                v = as_int(r[c])
                bat[lg][c] += v
                bat["MLB"][c] += v
        for lg in ("AL", "NL", "MLB"):
            league_rows.append({"season": y, "league": lg, "kind": "bat",
                                **{BAT_OUT[c]: bat[lg][c] for c in BAT}, "source": url, "accessed": accessed})
            league_rows.append({"season": y, "league": lg, "kind": "pit",
                                **{PIT_OUT[c]: pit[lg][c] for c in PIT}, "source": url, "accessed": accessed})
        for pid, slug in ids.items():
            if pid in pbat and pbat[pid]["b_pa"] > 0:
                player_rows.append({"retro_id": pid, "slug": slug, "season": y, "kind": "bat",
                                    **{BAT_OUT[c]: pbat[pid][c] for c in BAT}})
            if pid in ppit:
                player_rows.append({"retro_id": pid, "slug": slug, "season": y, "kind": "pit", "G": ppit[pid]["G"],
                                    **{PIT_OUT[c]: ppit[pid][c] for c in PIT}})
        print(y, "ok", len(ids), "players matched", flush=True)

    def write(path, data):
        keys = []
        for d in data:
            for k in d:
                if k not in keys:
                    keys.append(k)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(data)
        print("wrote", path, len(data))

    write(ROOT / "data/processed/mlb_league.csv", league_rows)
    write(ROOT / "data/processed/retro_players.csv", player_rows)


if __name__ == "__main__":
    main()
