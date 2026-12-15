# 09 · Business insights & recommendations (from the synthetic data)

These insights were produced by the platform itself (dashboards, `vw_*` views and the recommendation
engine) on the seeded synthetic dataset. Because the data is generated, some patterns were planted on
purpose (see `data/raw/generation_manifest.json`) – the point is to show that the platform *finds and
explains* them, not to claim facts about a real company.

## Headline performance (calendar 2025 vs 2024)
* Net revenue **₹28.98 Cr** vs ₹26.87 Cr in 2024 (**+7.8 %**); profit margin slipped from 19.6 % to **18.8 %**.
* Consumer Electronics is 67 % of revenue (₹19.48 Cr) but has a 13.6 % margin; Fashion & Beauty (34.1 %),
  Home & Living (28.4 %) and Sports & Outdoors (28.0 %) are far more profitable per rupee.
* Retail stores still bring 40.8 % of revenue but shrank 5.1 % YoY, while the Online Store (+18.1 %),
  Mobile App (+15.1 %) and Marketplace (+29.7 %) grew.

## What the platform flagged
| # | Insight | Evidence | Recommended action | Priority |
|---|---|---|---|---|
| 1 | **East region is declining** | Last 3 months revenue −32 % vs the same months last year, while the company as a whole was down only 2.7 % (full-year East is still +5.1 % because H1 was strong) | Regional review of pricing, promotions and store coverage; focus on the categories with the biggest drops | High |
| 2 | **Revenue is concentrated in loyal customers** | Champions + Loyal Customers = 30 % of customers, 68 % of revenue | Loyalty tier, account managers for corporate buyers, monthly retention tracking | High |
| 3 | **Valuable customers are lapsing** | "At Risk" + "Can't Lose Them" (1,095 customers) = 20 % of historical revenue | Targeted win-back campaign | High |
| 4 | **Some products lose money or barely break even** | e.g. a tablet at −2.1 % margin, a moisturiser at 0.2 % – far below category averages | Renegotiate cost, cut discounting, raise price or delist | High |
| 5 | **Imminent stock-outs** | 34 SKUs at high stock-out risk (cover < supplier lead time), 5 already out of stock | Raise POs with the suggested quantities shown | High |
| 6 | **Two unreliable suppliers** | Sahyadri Logistics Goods 60 % on time, BlueRiver Imports 65 % (others ≥ 85 %) | Performance review, late-delivery penalties, second source | High/Medium |
| 7 | **Cash tied up in overstock** | 21 SKUs with > 120 days of cover, ₹58.1 lakh of stock (~₹11.6 lakh/yr carrying cost at an assumed 20 %) | Pause re-orders, clearance bundles, supplier returns | Medium |
| 8 | **Expense spikes** | West marketing Aug-2025: ₹4.72 lakh vs ~₹1.3 lakh expected; Central logistics 57–84 % above expectation every month since Jul-2025 | Reconcile invoices; renegotiate courier/fuel contracts in Central | Medium |
| 9 | **Product momentum** | 5 products lost ₹75.3 lakh of quarterly revenue vs last year | Refresh assortment; reallocate marketing to growing items | High |
| 10 | **Channel shift** | Marketplace is the fastest-growing channel (+29.8 % on a trailing-12-month basis) | Shift incremental marketing budget to digital channels; review store cost base | Low |
| 11 | **Data issues are real business issues** | 14 sales at ~10 % of list price found by anomaly detection; 586 source rows rejected by validation | Fix the price master/POS controls; give source owners the rejected-rows report | – |

## How a consultant would present this
1. *Situation*: growth (+7.8 %) is hiding margin erosion and a sharp regional decline.
2. *Complication*: dependence on a small loyal base, lapsing high-value customers, supply reliability issues.
3. *Resolution*: three workstreams – (a) East recovery plan, (b) customer retention programme,
   (c) inventory & supplier optimisation – each tracked on the dashboard with the KPIs defined in `07_KPI_DEFINITIONS.md`.
