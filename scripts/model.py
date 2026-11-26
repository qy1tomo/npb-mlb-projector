"""NPB -> MLB translation model.

Everything is done on league-relative rates, in logs:

    x = log( player's NPB rate / NPB league rate that season )
    y = log( player's MLB rate / MLB league rate that season )

Per component (K%, BB%, HR%, ...) the model is

    y = a_role + s * x  (+ g * (age - 28))  + noise

  a_role : translation factor (how much a skill shrinks or grows going to MLB),
           estimated as a precision-weighted mean over past movers.
  s      : sample-size shrinkage of the NPB rate toward the NPB league average,
           s = n / (n + k), with k the usual "stabilisation" sample size for that
           stat (Marcel-style regression to the mean). s = 1 means no shrinkage.
  noise  : tau^2 (player-to-player spread in how skills translate, estimated by
           the DerSimonian-Laird method of moments) + binomial noise of the NPB
           and MLB samples, which depends on PA / BF.

Precision weights 1 / (tau^2 + var_npb + var_mlb) mean that players with more
PA/BF on both sides count for more.

Variants compared by leave-one-out are defined in VARIANTS.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from build_dataset import P, ROOT, age_on, league_table, mlb_line, npb_league_of

RNG = np.random.default_rng(20261126)

# ---------------------------------------------------------------- components
# (numerator, denominator) as functions of a stat-line dict
BAT_COMP = {
    "K": (lambda d: d["SO"], lambda d: d["PA"]),
    "BB": (lambda d: d["BB"], lambda d: d["PA"]),
    "HBP": (lambda d: d["HBP"], lambda d: d["PA"]),
    "HR": (lambda d: d["HR"], lambda d: d["PA"]),
    "BABIP": (lambda d: d["H"] - d["HR"], lambda d: d["AB"] - d["SO"] - d["HR"] + d["SF"]),
    "XBH": (lambda d: d["2B"] + d["3B"], lambda d: d["H"] - d["HR"]),
}
PIT_COMP = {
    "K": (lambda d: d["SO"], lambda d: d["BF"]),
    "BB": (lambda d: d["BB"], lambda d: d["BF"]),
    "HBP": (lambda d: d["HBP"], lambda d: d["BF"]),
    "HR": (lambda d: d["HR"], lambda d: d["BF"]),
    "BABIP": (lambda d: d["H"] - d["HR"], lambda d: d["BF"] - d["BB"] - d["HBP"] - d["SO"] - d["HR"]),
    "ER": (lambda d: d["ER"], lambda d: 3 * d["IP"]),  # earned runs per out
}
# Approximate stabilisation sample sizes (in the component's denominator units),
# after Russell Carleton's reliability studies (Baseball Prospectus, 2012-13).
STAB = {
    "bat": {"K": 60, "BB": 120, "HBP": 240, "HR": 170, "BABIP": 820, "XBH": 1610},
    "pit": {"K": 70, "BB": 170, "HBP": 640, "HR": 1320, "BABIP": 2000, "ER": 1500},
}

# Linear-weight wOBA (Tango, Lichtman & Dolphin, "The Book"), and the usual scale.
WOBA_W = {"BB": 0.69, "HBP": 0.72, "1B": 0.89, "2B": 1.27, "3B": 1.62, "HR": 2.10}
WOBA_SCALE = 1.20
FIP_W = {"HR": 13, "BBHBP": 3, "K": -2}


@dataclass
class Variant:
    name: str
    label: str
    shrink: bool = True
    years: int = 1          # NPB seasons used (1 = final season only; 3 = 5/4/3 weighted)
    age: bool = False
    translate: bool = True  # False = assume league-relative rates carry over 1:1
    pre2012: bool = True    # include movers whose MLB debut was before 2012 in fitting
    era: str = "fip"        # pitchers' ERA: "fip" | "direct" | "blend"


VARIANTS = [
    Variant("naive", "No translation (NPB ratio = MLB ratio)", shrink=False, translate=False),
    Variant("t1", "Translation factor only", shrink=False),
    Variant("t1s", "Translation + regression to the mean"),
    Variant("t1s_age", "Translation + regression + age", age=True),
    Variant("t3s", "3-year weighted NPB + translation + regression", years=3),
    Variant("t1s_post2012", "Translation + regression, fit on 2012+ movers only", pre2012=False),
    Variant("t1s_eradirect", "Translation + regression; ERA translated directly", era="direct"),
    Variant("t3s_eradirect", "3-year + translation + regression; ERA translated directly", years=3, era="direct"),
]


# ---------------------------------------------------------------- data
def _num(v):
    v = pd.to_numeric(v, errors="coerce")
    return 0.0 if pd.isna(v) else float(v)


def stat_dict(row) -> dict:
    return {k: _num(row[k]) for k in row.index if k not in ("slug", "league", "teams", "source", "accessed", "kind", "retro_id")}


def load(kind: str):
    """Return (players list of dicts, league tables)."""
    players = pd.read_csv(ROOT / "data/manual/players.csv")
    players = players[players.kind == ("H" if kind == "bat" else "P")]
    wiki = pd.read_csv(P / ("wiki_batting.csv" if kind == "bat" else "wiki_pitching.csv"))
    bio = pd.read_csv(P / "wiki_bio.csv").set_index("slug")
    retro = pd.read_csv(P / "retro_players.csv")
    over_path = ROOT / "data/manual/mlb_overrides.csv"
    over = pd.read_csv(over_path)
    over = over[over.kind == kind]
    npb_lg, mlb_lg = league_table()
    out = []
    for _, p in players.iterrows():
        base = p.slug.replace("-bat", "").replace("-pitch", "")
        rec = {"slug": p.slug, "name": p.name_en, "group": p.group, "birthdate": bio.loc[p.slug, "birthdate"],
               "npb_last": int(p.npb_last), "mlb_first": int(p.mlb_first),
               "note": p.note if isinstance(p.note, str) else ""}
        # NPB seasons, final first; each with its league baseline
        seasons = []
        for yr in (p.npb_last, p.npb_last - 1, p.npb_last - 2):
            w = wiki[(wiki.slug == p.slug) & (wiki.season == yr) & (wiki.league == "NPB")]
            if not len(w) or yr < 2005:
                continue
            w = w.iloc[0]
            lg = npb_league_of(w.teams)
            L = npb_lg[(npb_lg.season == yr) & (npb_lg.league == lg) & (npb_lg.kind == kind)].iloc[0]
            seasons.append({"season": int(yr), "league": lg, "line": stat_dict(w), "lg": stat_dict(L)})
        if not seasons or seasons[0]["season"] != p.npb_last:
            continue
        rec["npb"] = seasons
        rec["npb_league"] = seasons[0]["league"]
        rec["age"] = age_on(rec["birthdate"], int(p.mlb_first))
        if kind == "pit":
            f = seasons[0]["line"]
            rec["npb_role"] = "SP" if f["GS"] / f["G"] >= 0.5 else "RP"
        if p.group == "history":
            m, src = mlb_line(p.slug, base, int(p.mlb_first), kind, wiki, retro, over)
            if m is None:
                rec["mlb"] = None
            else:
                md = stat_dict(m)
                if kind == "pit" and "IP" not in md:
                    md["IP"] = md["IPouts"] / 3
                lg_season = min(int(p.mlb_first), int(mlb_lg.season.max()))
                ML = mlb_lg[(mlb_lg.season == lg_season) & (mlb_lg.kind == kind)].iloc[0]
                rec["mlb"] = md
                rec["mlb_lg"] = stat_dict(ML)
                rec["mlb_lg_season"] = lg_season
                rec["mlb_source"] = src
                if kind == "pit":
                    rec["mlb_role"] = "SP" if md.get("GS", 0) / max(md["G"], 1) >= 0.5 else "RP"
                rec["season_scale"] = 162 / 60 if int(p.mlb_first) == 2020 else 1.0
        out.append(rec)
    return out, npb_lg, mlb_lg


def baseline_mlb(mlb_lg: pd.DataFrame, kind: str, seasons=(2023, 2024, 2025)) -> dict:
    """League baseline for a future season: pooled totals of the last three seasons."""
    L = mlb_lg[(mlb_lg.kind == kind) & (mlb_lg.season.isin(seasons))].sum(numeric_only=True)
    return {k: float(v) for k, v in L.items()}


# ---------------------------------------------------------------- features
def comp_rate(d: dict, comp, lg_rate=None):
    num_f, den_f = comp
    n, k = float(num_f(d)), float(den_f(d))
    if lg_rate is not None:  # continuity: add half an event at league rate (handles zeros)
        n, k = n + 0.5, k + 0.5 / lg_rate
    return n, k


def x_feature(rec: dict, cname: str, comp, kind: str, v: Variant):
    """League-relative NPB log-ratio x, its sampling variance, and the sample size."""
    weights = [5, 4, 3][: v.years]
    num = den = 0.0
    wsum_n = 0.0
    w2n = 0.0
    for wgt, s in zip(weights, rec["npb"][: v.years]):
        ln, ld = comp_rate(s["lg"], comp)
        lg_rate = ln / ld
        n, k = comp_rate(s["line"], comp, lg_rate)
        if k <= 0:
            continue
        rel = (n / k) / lg_rate
        num += wgt * k * rel
        den += wgt * k
        w2n += wgt * wgt * k
        wsum_n += wgt * k
    rel = num / den
    n_eff = wsum_n ** 2 / w2n  # effective sample size of the weighted average
    p = rel * comp_rate(rec["npb"][0]["lg"], comp)[0] / comp_rate(rec["npb"][0]["lg"], comp)[1]
    p = min(max(p, 1e-4), 0.999)
    var = (1 - p) / (p * n_eff)
    x = np.log(rel)
    if v.shrink:
        s_ = n_eff / (n_eff + STAB[kind][cname])
        x, var = s_ * x, s_ * s_ * var
    return x, var, n_eff


def y_target(rec: dict, comp):
    ln, ld = comp_rate(rec["mlb_lg"], comp)
    lg_rate = ln / ld
    n, k = comp_rate(rec["mlb"], comp, lg_rate)
    p = min(max(n / k, 1e-4), 0.999)
    return np.log((n / k) / lg_rate), (1 - p) / (p * k), k


# ---------------------------------------------------------------- fitting
@dataclass
class Fit:
    beta: np.ndarray
    cov: np.ndarray
    tau2: float
    cols: list = field(default_factory=list)


def design(groups, ages, use_age, group_levels):
    cols = [f"a_{g}" for g in group_levels]
    X = np.array([[1.0 if g == lvl else 0.0 for lvl in group_levels] for g in groups])
    if use_age:
        X = np.column_stack([X, np.asarray(ages) - 28.0])
        cols.append("age")
    return X, cols


def fit_component(r, v_obs, X, cols, translate=True) -> Fit:
    """Meta-regression r ~ X beta with DerSimonian-Laird tau^2."""
    r, v_obs = np.asarray(r), np.asarray(v_obs)
    n, p = X.shape
    if not translate:
        X = X[:, :0]
        p = 0
    def wls(w):
        if p == 0:
            return np.zeros(0), np.zeros((0, 0))
        XtW = X.T * w
        A = XtW @ X + 1e-9 * np.eye(p)
        cov = np.linalg.inv(A)
        return cov @ (XtW @ r), cov
    w = 1 / v_obs
    beta, cov = wls(w)
    resid = r - (X @ beta if p else 0)
    Q = float(np.sum(w * resid ** 2))
    if p:
        XtW = X.T * w
        A_inv = np.linalg.inv(XtW @ X + 1e-9 * np.eye(p))
        c = w.sum() - np.trace(A_inv @ (X.T * w * w) @ X)
    else:
        c = w.sum() - (w * w).sum() / w.sum()
    tau2 = max(0.0, (Q - (n - p)) / c) if c > 0 else 0.0
    w = 1 / (v_obs + tau2)
    beta, cov = wls(w)
    return Fit(beta, cov, tau2, cols if translate else [])


def shrink_rp(fit: Fit) -> Fit:
    """Empirical-Bayes: pull the reliever translation toward the starter one."""
    if "a_RP" not in fit.cols or "a_SP" not in fit.cols:
        return fit
    i, j = fit.cols.index("a_RP"), fit.cols.index("a_SP")
    d = fit.beta[i] - fit.beta[j]
    var_d = fit.cov[i, i] + fit.cov[j, j] - 2 * fit.cov[i, j]
    d2 = max(0.0, d * d - var_d)
    wgt = d2 / (d2 + var_d) if d2 + var_d > 0 else 0.0
    b = fit.beta.copy()
    b[i] = fit.beta[j] + wgt * d
    return Fit(b, fit.cov, fit.tau2, fit.cols)


# ---------------------------------------------------------------- model object
class Model:
    def __init__(self, kind: str, variant: Variant, train: list[dict]):
        self.kind, self.v = kind, variant
        self.comps = BAT_COMP if kind == "bat" else PIT_COMP
        self.train = [t for t in train if t.get("mlb") is not None and (variant.pre2012 or t["mlb_first"] >= 2012)]
        self.levels = ["SP", "RP"] if kind == "pit" else ["ALL"]
        self.fits = {}
        self._fit()
        self.era_c = self._era_fip_noise() if kind == "pit" else 0.0

    def _era_fip_noise(self):
        """c such that Var(ERA - FIP) ~= c / IP, from past movers' MLB first seasons."""
        num = den = 0.0
        for t in self.train:
            a = actual_pit(t["mlb"], t["mlb_lg"])
            d = a["ERA"] - a["FIP"]
            num += d * d * t["mlb"]["IP"]
            den += 1
        return num / den

    def simulate_lines(self, rec, n_mlb, lg, role=None, B=2000, infl=1.0):
        """Full simulated stat lines (list of dicts), one per bootstrap draw."""
        sims = self.bootstrap(rec, n_mlb, lg, role, B, infl)
        lines = []
        for b in range(B):
            rates = {c: sims[c][b] for c in sims}
            if self.kind == "bat":
                lines.append(bat_line(rates, lg, pa=n_mlb[b]))
            else:
                ln = pit_line(rates, lg, self.v.era, bf=n_mlb[b])
                if self.v.era == "fip":
                    ip = n_mlb[b] * ln["IP_per_BF"]
                    ln["ERA"] += RNG.normal(0, infl * np.sqrt(self.era_c / max(ip, 1)))
                ln["IP"] = n_mlb[b] * ln["IP_per_BF"]
                lines.append(ln)
        return lines

    def group(self, rec, role=None):
        if self.kind == "bat":
            return "ALL"
        return role or rec.get("mlb_role", rec.get("npb_role"))

    def _fit(self, idx=None):
        data = self.train if idx is None else [self.train[i] for i in idx]
        fits = {}
        for c, comp in self.comps.items():
            xs, vx, ys, vy, ages, groups = [], [], [], [], [], []
            for t in data:
                x, vxx, _ = x_feature(t, c, comp, self.kind, self.v)
                y, vyy, _ = y_target(t, comp)
                xs.append(x); vx.append(vxx); ys.append(y); vy.append(vyy)
                ages.append(t["age"]); groups.append(self.group(t))
            levels = [l for l in self.levels if l in groups]
            X, cols = design(groups, ages, self.v.age, levels)
            r = np.array(ys) - np.array(xs)
            f = fit_component(r, np.array(vx) + np.array(vy), X, cols, self.v.translate)
            fits[c] = shrink_rp(f) if self.kind == "pit" else f
        return fits if idx is not None else self.fits.update(fits)

    def coef(self, fit: Fit, group, age):
        a = 0.0
        if f"a_{group}" in fit.cols:
            a += fit.beta[fit.cols.index(f"a_{group}")]
        elif fit.cols and any(c.startswith("a_") for c in fit.cols):
            a += fit.beta[0]
        if "age" in fit.cols:
            a += fit.beta[fit.cols.index("age")] * (age - 28.0)
        return a

    def predict_log(self, rec, role=None, fits=None):
        fits = fits or self.fits
        out = {}
        for c, comp in self.comps.items():
            x, vx, _ = x_feature(rec, c, comp, self.kind, self.v)
            f = fits[c]
            out[c] = (x + self.coef(f, self.group(rec, role), rec["age"]), vx + f.tau2)
        return out

    def bootstrap(self, rec, n_mlb, mlb_lg, role=None, B=2000, infl=1.0):
        """Simulated MLB league-relative log rates: refit on resampled movers, then add noise.

        n_mlb: array of B sample sizes (PA or BF) to use for the MLB-season noise.
        Returns dict comp -> array(B) of MLB rates.
        """
        n = len(self.train)
        sims = {c: np.empty(B) for c in self.comps}
        n_fits = min(B, 200)
        fit_sets = [self._fit(RNG.integers(0, n, n)) for _ in range(n_fits)]
        for b in range(B):
            fits = fit_sets[b % n_fits]
            pl = self.predict_log(rec, role, fits)
            for c, comp in self.comps.items():
                mu, var = pl[c]
                ln, ld = comp_rate(mlb_lg, comp)
                lg_rate = ln / ld
                p = min(max(lg_rate * np.exp(mu), 1e-4), 0.999)
                den = n_mlb[b] * self._den_share(c, mlb_lg)
                v_mlb = (1 - p) / (p * max(den, 1))
                sims[c][b] = lg_rate * np.exp(mu + RNG.normal(0, infl * np.sqrt(var + v_mlb)))
        return sims

    def _den_share(self, c, lg):
        """Denominator of component c per PA (bat) or per BF (pit), from league totals."""
        num_f, den_f = self.comps[c]
        base = lg["PA"] if self.kind == "bat" else lg["BF"]
        return den_f(lg) / base


# ---------------------------------------------------------------- derived lines
def bat_line(rates: dict, lg: dict, pa=600.0) -> dict:
    """Rebuild a slash line from component rates, per `pa` plate appearances."""
    sf = lg["SF"] / lg["PA"]
    sh = lg["SH"] / lg["PA"]
    K, BB, HBP, HR = (rates[c] * pa for c in ("K", "BB", "HBP", "HR"))
    SF = sf * pa
    AB = pa - BB - HBP - SF - sh * pa
    bip = AB - K - HR + SF
    H = HR + rates["BABIP"] * bip
    xb = rates["XBH"] * (H - HR)
    t_share = lg["3B"] / (lg["2B"] + lg["3B"])
    T3 = xb * t_share
    D2 = xb - T3
    S1 = H - HR - xb
    avg = H / AB
    obp = (H + BB + HBP) / (AB + BB + HBP + SF)
    slg = (S1 + 2 * D2 + 3 * T3 + 4 * HR) / AB
    woba = (WOBA_W["BB"] * BB + WOBA_W["HBP"] * HBP + WOBA_W["1B"] * S1 + WOBA_W["2B"] * D2
            + WOBA_W["3B"] * T3 + WOBA_W["HR"] * HR) / (AB + BB + SF + HBP)
    return {"AVG": avg, "OBP": obp, "SLG": slg, "ISO": slg - avg, "K%": K / pa, "BB%": BB / pa,
            "wOBA": woba, "wRC+": wrc_plus(woba, lg), "HR": HR}


def lg_woba(lg: dict) -> float:
    s1 = lg["H"] - lg["2B"] - lg["3B"] - lg["HR"]
    return (WOBA_W["BB"] * lg["BB"] + WOBA_W["HBP"] * lg["HBP"] + WOBA_W["1B"] * s1 + WOBA_W["2B"] * lg["2B"]
            + WOBA_W["3B"] * lg["3B"] + WOBA_W["HR"] * lg["HR"]) / (lg["AB"] + lg["BB"] + lg["SF"] + lg["HBP"])


def wrc_plus(woba: float, lg: dict) -> float:
    """wRC+-style index: 100 = MLB average non-pitcher. No park adjustment."""
    r_pa = lg["R"] / lg["PA"]
    return 100 * ((woba - lg_woba(lg)) / WOBA_SCALE + r_pa) / r_pa


def actual_bat(d: dict, lg: dict) -> dict:
    s1 = d["H"] - d["2B"] - d["3B"] - d["HR"]
    avg = d["H"] / d["AB"]
    slg = (s1 + 2 * d["2B"] + 3 * d["3B"] + 4 * d["HR"]) / d["AB"]
    obp = (d["H"] + d["BB"] + d["HBP"]) / (d["AB"] + d["BB"] + d["HBP"] + d["SF"])
    woba = (WOBA_W["BB"] * d["BB"] + WOBA_W["HBP"] * d["HBP"] + WOBA_W["1B"] * s1 + WOBA_W["2B"] * d["2B"]
            + WOBA_W["3B"] * d["3B"] + WOBA_W["HR"] * d["HR"]) / (d["AB"] + d["BB"] + d["SF"] + d["HBP"])
    return {"AVG": avg, "OBP": obp, "SLG": slg, "ISO": slg - avg, "K%": d["SO"] / d["PA"],
            "BB%": d["BB"] / d["PA"], "wOBA": woba, "wRC+": wrc_plus(woba, lg)}


def cfip(lg: dict) -> float:
    ip = lg["IP"] if "IP" in lg else lg["IPouts"] / 3
    return 9 * lg["ER"] / ip - (13 * lg["HR"] + 3 * (lg["BB"] + lg["HBP"]) - 2 * lg["SO"]) / ip


def pit_line(rates: dict, lg: dict, era_mode="fip", bf=700.0) -> dict:
    K, BB, HBP, HR = (rates[c] * bf for c in ("K", "BB", "HBP", "HR"))
    bip = bf - K - BB - HBP - HR
    H = HR + rates["BABIP"] * bip
    lg_ip = lg["IP"] if "IP" in lg else lg["IPouts"] / 3
    lg_outs_bf = 3 * lg_ip / lg["BF"]
    lg_onbase = (lg["H"] + lg["BB"] + lg["HBP"]) / lg["BF"]
    c = lg_outs_bf / (1 - lg_onbase)
    outs = (bf - H - BB - HBP) * c
    ip = outs / 3
    fip = (13 * HR + 3 * (BB + HBP) - 2 * K) / ip + cfip(lg)
    era_direct = 27 * rates["ER"]
    era = {"fip": fip, "direct": era_direct, "blend": 0.5 * (fip + era_direct)}[era_mode]
    return {"ERA": era, "FIP": fip, "K%": K / bf, "BB%": BB / bf, "K-BB%": (K - BB) / bf,
            "HR9": 9 * HR / ip, "IP_per_BF": ip / bf, "BABIP": rates["BABIP"]}


def actual_pit(d: dict, lg: dict) -> dict:
    ip = d["IP"]
    return {"ERA": 9 * d["ER"] / ip,
            "FIP": (13 * d["HR"] + 3 * (d["BB"] + d["HBP"]) - 2 * d["SO"]) / ip + cfip(lg),
            "K%": d["SO"] / d["BF"], "BB%": d["BB"] / d["BF"], "K-BB%": (d["SO"] - d["BB"]) / d["BF"]}


def point_rates(model: Model, rec, lg, role=None):
    pl = model.predict_log(rec, role)
    out = {}
    for c, comp in model.comps.items():
        ln, ld = comp_rate(lg, comp)
        out[c] = (ln / ld) * np.exp(pl[c][0])
    return out


# ---------------------------------------------------------------- WAR (simplified)
RUNS_PER_WIN = 10.0
REPL_RUNS_PER_600PA = 20.0
POS_ADJ_162 = {"C": 12.5, "SS": 7.5, "2B": 2.5, "3B": 2.5, "CF": 2.5, "LF": -7.5, "RF": -7.5, "OF": -7.5, "1B": -12.5, "DH": -17.5}
REPL_WINPCT = {"SP": 0.38, "RP": 0.47}


def bat_war(line: dict, pa: float, lg: dict, pos: str) -> float:
    """Batting runs + positional adjustment + replacement level; defence and baserunning = average."""
    bat_runs = (line["wOBA"] - lg_woba(lg)) / WOBA_SCALE * pa
    games = pa / 4.2
    pos_runs = POS_ADJ_162.get(pos, 0.0) * games / 162
    repl = REPL_RUNS_PER_600PA * pa / 600
    return (bat_runs + pos_runs + repl) / RUNS_PER_WIN


def pit_war(line: dict, ip: float, lg: dict, role: str) -> float:
    """FIP-based: runs saved vs. a replacement pitcher whose team would play .380 (SP) / .470 (RP) ball."""
    lg_ip = lg["IP"] if "IP" in lg else lg["IPouts"] / 3
    lg_ra9 = 9 * lg["R"] / lg_ip
    lg_era = 9 * lg["ER"] / lg_ip
    w = REPL_WINPCT[role]
    repl_ra9 = lg_ra9 * np.sqrt((1 - w) / w)
    ra9 = line["FIP"] * lg_ra9 / lg_era
    return ip / 9 * (repl_ra9 - ra9) / RUNS_PER_WIN
