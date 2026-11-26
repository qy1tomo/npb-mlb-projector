# Data sources & terms review

Reviewed: 2026-11-26 (UTC)

| Source | robots.txt | Terms of use | Automated collection | Notes |
|---|---|---|---|---|
| npb.jp | none (404) | No separate ToS page. Site footer: 「掲載の情報、画像、映像等の二次利用および無断転載を固く禁じます」(secondary use / reproduction of posted information prohibited) | Not blocked technically, but footer prohibits secondary use | Do not scrape. Use as a manual cross-check only, pending decision. |
| baseball-reference.com (Sports Reference) | Player/league pages allowed, `Crawl-delay: 3`; rate limit 20 req/min | Data Use page: "you should not create websites or tools based on data you scrape from Sports Reference"; ToS also bars using site statistics for "supporting machine learning methods used to predict" | **Not permitted for this project** | They note facts themselves are not copyrightable, but site terms govern use of the site. |
| fangraphs.com | Stats pages not disallowed | (ToS not reachable) | Cloudflare bot challenge on all requests — **do not circumvent** | Not used for data. |

Decision pending: see docs/PLAN.md "Data sourcing".
