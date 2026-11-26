"""Contract and posting-fee estimates from projected WAR.

$/WAR: Ben Clemens, "What Are Teams Paying For A Win In Free Agency? 2026 Edition",
FanGraphs, 2026-02-24 (2025-26 free agents, Steamer-projected WAR):
  2+ WAR: $12.84M / WAR, 1-2 WAR: $8.51M, <1 WAR: $6.74M.
Same valuation of future years as that article: WAR declines 0.4 per year, and
future-year dollars grow 5% per year.

Posting (release) fee, MLB-NPB agreement (MLB.com glossary, "Japanese Posting System"):
  major-league contract: 20% of first $25M + 17.5% of next $25M + 15% above $50M (guaranteed value)
  minor-league contract: 25% of the signing bonus
Players under 25, or with fewer than six seasons in a recognised foreign league, are
international amateurs: minor-league contract, bonus limited by the club's bonus pool.
"""
from __future__ import annotations

DOLLARS_PER_WAR = [(2.0, 12.84), (1.0, 8.51), (float("-inf"), 6.74)]  # $M, by year-1 WAR tier
DECLINE = 0.4
INFLATION = 0.05
SOURCE = {
    "dollars_per_war": "Ben Clemens, “What Are Teams Paying For A Win In Free Agency? 2026 Edition”, FanGraphs, Feb 24, 2026",
    "dollars_per_war_url": "https://blogs.fangraphs.com/what-are-teams-paying-for-a-win-in-free-agency-2026-edition/",
    "posting_url": "https://www.mlb.com/glossary/transactions/japanese-posting-system",
}


def rate(war1: float) -> float:
    return next(r for lo, r in DOLLARS_PER_WAR if war1 >= lo)


def contract_value(war1: float, years: int) -> float:
    """Total guarantee in $M the market would pay for `years` seasons starting at `war1` WAR."""
    r = rate(war1)
    return sum(max(war1 - DECLINE * t, 0.0) * r * (1 + INFLATION) ** t for t in range(years))


def release_fee(guarantee: float) -> float:
    """$M release fee for a major-league contract with this total guarantee ($M)."""
    g = guarantee
    return 0.20 * min(g, 25) + 0.175 * min(max(g - 25, 0), 25) + 0.15 * max(g - 50, 0)


def is_international_amateur(age_at_signing: float, foreign_pro_seasons: int) -> bool:
    return age_at_signing < 25 or foreign_pro_seasons < 6


if __name__ == "__main__":
    for g in (10, 25, 40, 100):
        print(g, round(release_fee(g), 3))
    assert abs(release_fee(100) - 16.875) < 1e-9  # MLB.com worked example: ~$16.9M on $100M
