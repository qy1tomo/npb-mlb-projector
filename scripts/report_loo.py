"""Turn loo_{bat,pit}.csv into docs/validation.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

import model as M
from validate_loo import BAT_STATS, PIT_STATS, fmt, summarise

from validate_loo import INFL

LABELS = {v.name: v.label for v in M.VARIANTS}


def coverage(df, stats, variant, infl):
    g = df[df.variant == variant]
    col = f"in{infl}_{stats[0]}"
    if col not in g or g[col].isna().all():
        return None
    return {s: float(g[f"in{infl}_{s}"].mean()) for s in stats}


def league_bias(df, stat, variant):
    g = df[df.variant == variant]
    return g.groupby("npb_league").apply(lambda x: pd.Series({
        "n": len(x), "mean_error": float(np.average(x[f"pred_{stat}"] - x[f"act_{stat}"], weights=x.vol))}),
        include_groups=False)


def player_table(df, stats, variant):
    g = df[df.variant == variant].sort_values("mlb_first")
    head = "| player | MLB yr | " + " | ".join(f"{s} pred / act" for s in stats) + " |\n|---|---|" + "---|" * len(stats) + "\n"
    rows = ""
    for _, r in g.iterrows():
        cells = []
        for s in stats:
            p, a = r[f"pred_{s}"], r[f"act_{s}"]
            if s.endswith("%"):
                cells.append(f"{100*p:.1f} / {100*a:.1f}")
            elif s in ("wRC+",):
                cells.append(f"{p:.0f} / {a:.0f}")
            elif s in ("ERA", "FIP"):
                cells.append(f"{p:.2f} / {a:.2f}")
            else:
                cells.append(f"{p:.3f} / {a:.3f}".replace("0.", "."))
        rows += f"| {r.slug} | {r.mlb_first} | " + " | ".join(cells) + " |\n"
    return head + rows


def main():
    bat = pd.read_csv(M.P / "loo_bat.csv")
    pit = pd.read_csv(M.P / "loo_pit.csv")
    md = ["# Leave-one-out validation\n",
          "Each past mover is predicted by a model fitted **without him**. Errors are mean absolute errors, "
          "weighted by the player's MLB PA (hitters) or batters faced (pitchers). Rates in percentage points. "
          "`core` = MLB debut 2012 or later; `all` also includes 2006–2011 debuts.\n",
          "## Variants\n"]
    for k, v in LABELS.items():
        md.append(f"- `{k}`: {v}")
    md.append("")
    for kind, df, stats in (("Hitters", bat, BAT_STATS), ("Pitchers", pit, PIT_STATS)):
        md.append(f"## {kind}\n")
        for core in (True, False):
            md.append(f"### MAE — {'core (2012+ debuts)' if core else 'all'}\n")
            md.append(fmt(summarise(df, stats, core), stats))
        for v in df.variant.unique():
            covs = [(i, coverage(df, stats, v, i)) for i in INFL]
            covs = [(i, c) for i, c in covs if c]
            if not covs:
                continue
            md.append(f"### 80% interval coverage — `{v}` by noise multiplier (target ≈ 80%)\n")
            md.append("| multiplier | " + " | ".join(stats) + " | mean |\n|---|" + "---|" * (len(stats) + 1))
            for i, c in covs:
                md.append(f"| {i} | " + " | ".join(f"{100*c[s]:.0f}%" for s in stats) + f" | {100*np.mean(list(c.values())):.0f}% |")
            md.append("")
        s0 = "wRC+" if kind == "Hitters" else "FIP"
        md.append(f"### CL vs PL bias (`t1s`, mean predicted − actual {s0})\n")
        md.append(league_bias(df, s0, "t1s").round(3).to_markdown() + "\n")
        md.append(f"### Player by player (`t1s`)\n")
        md.append(player_table(df, stats, "t1s"))
    (M.ROOT / "docs/validation.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
