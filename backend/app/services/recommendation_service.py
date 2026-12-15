"""Rule-based, explainable business recommendations.

Each rule:
  * runs a transparent SQL query (or reads stored model output),
  * compares the result against a documented threshold,
  * emits a recommendation with EVIDENCE (the numbers that triggered it),
    a PRIORITY (High/Medium/Low, from the money at stake) and a
    SUGGESTED ACTION.

Thresholds live in RULES_CONFIG so they can be tuned and documented
(see docs/BUSINESS_RULES.md).
"""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Anomaly, Recommendation
from app.repositories.base import fetch_all, fetch_one

RULES_CONFIG = {
    "region_decline_pct": -5.0,          # last 3 months vs same months last year
    "region_decline_high_pct": -15.0,
    "low_margin_pct": 8.0,               # product profit margin below this ...
    "low_margin_min_revenue_share": 0.2,  # ... and product revenue share (%) at least this
    "supplier_on_time_pct": 75.0,
    "expense_ratio_gap_pp": 3.0,         # region expense/revenue above company average by this many points
    "declining_product_pct": -40.0,      # last 90 days vs previous 90 days
    "at_risk_revenue_share_pct": 5.0,
}


def _inr(x: float | None) -> str:
    return "n/a" if x is None else f"₹{x:,.0f}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.1f}%"


def _priority(amount_at_stake: float, high: float, medium: float) -> tuple[str, float]:
    label = "High" if amount_at_stake >= high else ("Medium" if amount_at_stake >= medium else "Low")
    return label, round(float(amount_at_stake), 2)


def rule_region_decline(session: Session) -> list[dict]:
    rows = fetch_all(session, """
        WITH ref AS (SELECT DATE_TRUNC('month', MAX(sale_date))::date AS last_month FROM vw_sales_enriched),
        windows AS (
            SELECT (last_month - INTERVAL '2 months')::date AS cur_start, (last_month + INTERVAL '1 month' - INTERVAL '1 day')::date AS cur_end,
                   (last_month - INTERVAL '14 months')::date AS prev_start, (last_month - INTERVAL '11 months' - INTERVAL '1 day')::date AS prev_end
            FROM ref
        ),
        region AS (
            SELECT s.region_name,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN w.cur_start AND w.cur_end)   AS cur,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN w.prev_start AND w.prev_end) AS prev,
                   MIN(w.cur_start) AS cur_start, MIN(w.cur_end) AS cur_end
            FROM vw_sales_enriched s CROSS JOIN windows w
            GROUP BY s.region_name
        )
        SELECT region_name, cur, prev, cur_start, cur_end,
               ROUND(100.0 * (cur - prev) / NULLIF(prev, 0), 2) AS change_pct,
               ROUND(100.0 * (SUM(cur) OVER () - SUM(prev) OVER ()) / NULLIF(SUM(prev) OVER (), 0), 2) AS company_change_pct
        FROM region
    """)
    recs = []
    for r in rows:
        if r["change_pct"] is None or r["change_pct"] > RULES_CONFIG["region_decline_pct"]:
            continue
        worst = fetch_all(session, """
            SELECT s.category,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN :cs AND :ce) AS cur,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN :cs - INTERVAL '1 year' AND :ce - INTERVAL '1 year') AS prev
            FROM vw_sales_enriched s WHERE s.region_name = :region
            GROUP BY s.category ORDER BY (COALESCE(SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN :cs AND :ce), 0)
                   - COALESCE(SUM(s.net_revenue) FILTER (WHERE s.sale_date BETWEEN :cs - INTERVAL '1 year' AND :ce - INTERVAL '1 year'), 0)) ASC
            LIMIT 3
        """, {"cs": r["cur_start"], "ce": r["cur_end"], "region": r["region_name"]})
        lost = (r["prev"] or 0) - (r["cur"] or 0)
        label = "High" if r["change_pct"] <= RULES_CONFIG["region_decline_high_pct"] else "Medium"
        recs.append({
            "rule_code": "REGION_DECLINE", "category": "Sales",
            "title": f"Sales in the {r['region_name']} region are declining ({_pct(r['change_pct'])} YoY)",
            "description": (f"Revenue in {r['region_name']} for the last 3 months ({r['cur_start']:%b %Y}-{r['cur_end']:%b %Y}) "
                            f"was {_inr(r['cur'])} vs {_inr(r['prev'])} in the same months last year, while the company "
                            f"overall changed {_pct(r['company_change_pct'])}."),
            "priority": label, "priority_score": round(lost, 2),
            "suggested_action": ("Review regional pricing, promotions and store/channel coverage in "
                                 f"{r['region_name']}; prioritise the categories with the largest drops "
                                 f"({', '.join(w['category'] for w in worst)}) and set a recovery target with the regional manager."),
            "evidence": [
                {"label": "Revenue, last 3 months", "value": r["cur"], "unit": "INR"},
                {"label": "Revenue, same months last year", "value": r["prev"], "unit": "INR"},
                {"label": "Year-over-year change", "value": r["change_pct"], "unit": "%"},
                {"label": "Company year-over-year change", "value": r["company_change_pct"], "unit": "%"},
                {"label": "Revenue lost vs last year", "value": round(lost, 2), "unit": "INR"},
            ] + [{"label": f"{w['category']} change", "value": round((w['cur'] or 0) - (w['prev'] or 0), 2), "unit": "INR"}
                 for w in worst],
        })
    return recs


def rule_replenishment(session: Session, limit: int = 6) -> list[dict]:
    rows = fetch_all(session, """
        SELECT v.product_code, v.product_name, v.category, v.supplier_name, v.on_hand, v.reorder_point,
               v.avg_daily_demand, v.days_of_cover, v.lead_time_days, v.stockout_risk, p.list_price,
               GREATEST(CEIL(v.avg_daily_demand * (v.lead_time_days + 30)) - v.on_hand, 0)::int AS order_qty,
               v.avg_daily_demand * p.list_price AS daily_revenue_at_risk
        FROM vw_inventory_status v JOIN dim_product p ON p.product_code = v.product_code
        WHERE v.stockout_risk = 'High' AND v.avg_daily_demand > 0
        ORDER BY daily_revenue_at_risk DESC
        LIMIT :limit
    """, {"limit": limit})
    recs = []
    for r in rows:
        gap_days = max(float(r["lead_time_days"]) - float(r["days_of_cover"] or 0), 0)
        at_risk = gap_days * float(r["daily_revenue_at_risk"])
        label, score = _priority(at_risk, 100_000, 25_000)
        recs.append({
            "rule_code": "REPLENISH", "category": "Inventory",
            "title": f"Replenish {r['product_name']} - {r['days_of_cover'] or 0:.0f} days of stock left",
            "description": (f"{r['on_hand']:.0f} units on hand cover about {r['days_of_cover'] or 0:.1f} days of demand "
                            f"({r['avg_daily_demand']:.2f} units/day, last 90 days), but the supplier lead time is "
                            f"{r['lead_time_days']} days. Without an order now the item is likely to stock out."),
            "priority": label, "priority_score": score,
            "suggested_action": (f"Raise a purchase order for about {r['order_qty']} units with {r['supplier_name']} "
                                 "(lead-time demand + 30 days of cover), or transfer stock from another location."),
            "evidence": [
                {"label": "Units on hand", "value": r["on_hand"], "unit": "units"},
                {"label": "Average daily demand (90d)", "value": round(float(r["avg_daily_demand"]), 2), "unit": "units/day"},
                {"label": "Days of cover", "value": r["days_of_cover"], "unit": "days"},
                {"label": "Supplier lead time", "value": r["lead_time_days"], "unit": "days"},
                {"label": "Estimated revenue at risk", "value": round(at_risk, 2), "unit": "INR"},
            ],
        })
    return recs


def rule_low_margin(session: Session, limit: int = 5) -> list[dict]:
    rows = fetch_all(session, """
        WITH t AS (SELECT SUM(revenue) AS total FROM vw_product_performance)
        SELECT v.product_code, v.product_name, v.category, v.revenue, v.profit, v.profit_margin_pct,
               ROUND(100.0 * v.revenue / t.total, 2) AS revenue_share_pct,
               (SELECT ROUND(AVG(profit_margin_pct), 2) FROM vw_product_performance x WHERE x.category = v.category) AS category_margin_pct
        FROM vw_product_performance v CROSS JOIN t
        WHERE v.profit_margin_pct < :margin AND 100.0 * v.revenue / t.total >= :share
        ORDER BY v.revenue DESC
        LIMIT :limit
    """, {"margin": RULES_CONFIG["low_margin_pct"], "share": RULES_CONFIG["low_margin_min_revenue_share"],
          "limit": limit})
    recs = []
    for r in rows:
        # profit gained if the product reached its category's average margin
        uplift = max(((r["category_margin_pct"] or 0) - r["profit_margin_pct"]) / 100 * r["revenue"], 0)
        label, score = _priority(uplift, 1_000_000, 250_000)
        recs.append({
            "rule_code": "LOW_MARGIN", "category": "Profitability",
            "title": f"Low profitability: {r['product_name']} earns a {r['profit_margin_pct']:.1f}% margin",
            "description": (f"{r['product_name']} ({r['category']}) generated {_inr(r['revenue'])} revenue but only "
                            f"{_inr(r['profit'])} profit. Its category averages {r['category_margin_pct']:.1f}%."),
            "priority": label, "priority_score": score,
            "suggested_action": ("Renegotiate the purchase cost with the supplier, review discounting on this item, "
                                 "or raise the list price; if none is possible consider delisting or bundling it."),
            "evidence": [
                {"label": "Revenue", "value": r["revenue"], "unit": "INR"},
                {"label": "Profit margin", "value": r["profit_margin_pct"], "unit": "%"},
                {"label": "Category average margin", "value": r["category_margin_pct"], "unit": "%"},
                {"label": "Profit uplift at category margin", "value": round(uplift, 2), "unit": "INR"},
            ],
        })
    return recs


def rule_expense_anomalies(session: Session) -> list[dict]:
    """Group stored expense anomalies by region/category into one recommendation each."""
    rows = session.scalars(select(Anomaly).where(Anomaly.domain == "expenses", Anomaly.direction == "spike",
                                              Anomaly.severity.in_(["High", "Medium"]))
                           .order_by(Anomaly.anomaly_date)).all()
    groups: dict[str, list[Anomaly]] = {}
    for a in rows:
        groups.setdefault(a.entity, []).append(a)
    recs = []
    for entity, items in groups.items():
        excess = sum(a.observed_value - (a.expected_value or 0) for a in items)
        months = ", ".join(a.anomaly_date.strftime("%b %Y") for a in items)
        if excess < 20_000:  # immaterial
            continue
        label, score = _priority(excess, 500_000, 100_000)
        recs.append({
            "rule_code": "EXPENSE_SPIKE", "category": "Cost",
            "title": f"Unusually high {entity.split(' / ')[1]} expenses in {entity.split(' / ')[0]}",
            "description": (f"{entity} spending was abnormally high in {months}. Combined excess over the "
                            f"seasonally adjusted expectation: {_inr(excess)}."),
            "priority": label, "priority_score": round(excess, 2),
            "suggested_action": ("Ask the regional finance owner to reconcile these invoices against budget and "
                                 "contracts; if the increase is structural (e.g. fuel or courier rates) renegotiate or "
                                 "re-route, otherwise recover the overspend."),
            "evidence": [{"label": f"{a.anomaly_date:%b %Y} actual", "value": round(a.observed_value, 2), "unit": "INR"}
                         for a in items[:6]]
                        + [{"label": "Total excess", "value": round(excess, 2), "unit": "INR"}],
        })
    return recs


def rule_expense_efficiency(session: Session) -> list[dict]:
    rows = fetch_all(session, """
        WITH ref AS (SELECT MAX(sale_date) AS hi FROM vw_sales_enriched),
        exp AS (SELECT r.region_name, SUM(e.amount) AS expenses
                FROM fact_expenses e JOIN dim_date d ON d.date_key = e.date_key
                JOIN dim_region r ON r.region_key = e.region_key, ref
                WHERE d.full_date > ref.hi - INTERVAL '12 months' GROUP BY r.region_name),
        rev AS (SELECT s.region_name, SUM(s.net_revenue) AS revenue FROM vw_sales_enriched s, ref
                WHERE s.sale_date > ref.hi - INTERVAL '12 months' GROUP BY s.region_name)
        SELECT exp.region_name, exp.expenses, rev.revenue,
               ROUND(100.0 * exp.expenses / NULLIF(rev.revenue, 0), 2) AS ratio,
               ROUND(100.0 * SUM(exp.expenses) OVER () / NULLIF(SUM(rev.revenue) OVER (), 0), 2) AS company_ratio
        FROM exp JOIN rev USING (region_name)
    """)
    recs = []
    for r in rows:
        gap = (r["ratio"] or 0) - (r["company_ratio"] or 0)
        if gap < RULES_CONFIG["expense_ratio_gap_pp"]:
            continue
        savings = gap / 100 * r["revenue"]
        label, score = _priority(savings, 1_000_000, 300_000)
        recs.append({
            "rule_code": "EXPENSE_EFFICIENCY", "category": "Operational efficiency",
            "title": f"{r['region_name']} spends {r['ratio']:.1f}% of revenue on operations vs {r['company_ratio']:.1f}% company-wide",
            "description": (f"Over the last 12 months {r['region_name']} incurred {_inr(r['expenses'])} of operating "
                            f"expenses against {_inr(r['revenue'])} revenue."),
            "priority": label, "priority_score": round(savings, 2),
            "suggested_action": ("Benchmark the region's cost lines (rent, staffing, logistics) against peer regions; "
                                 "consider consolidating stores/warehouses or adjusting staffing to demand."),
            "evidence": [
                {"label": "Region expense-to-revenue", "value": r["ratio"], "unit": "%"},
                {"label": "Company expense-to-revenue", "value": r["company_ratio"], "unit": "%"},
                {"label": "Savings if at company ratio", "value": round(savings, 2), "unit": "INR"},
            ],
        })
    return recs


def rule_customer_segments(session: Session) -> list[dict]:
    rows = fetch_all(session, """
        SELECT rfm_segment, COUNT(*) AS customers, SUM(monetary) AS revenue, AVG(estimated_clv) AS avg_clv,
               ROUND((100.0 * SUM(monetary) / SUM(SUM(monetary)) OVER ())::numeric, 2) AS revenue_share_pct,
               ROUND((100.0 * COUNT(*) / SUM(COUNT(*)) OVER ())::numeric, 2) AS customer_share_pct
        FROM customer_segment GROUP BY rfm_segment
    """)
    by_seg = {r["rfm_segment"]: r for r in rows}
    recs = []
    top = [by_seg[s] for s in ("Champions", "Loyal Customers") if s in by_seg]
    if top:
        rev_share = sum(t["revenue_share_pct"] for t in top)
        cust_share = sum(t["customer_share_pct"] for t in top)
        revenue = sum(t["revenue"] for t in top)
        recs.append({
            "rule_code": "HIGH_VALUE_SEGMENT", "category": "Customer",
            "title": f"Protect high-value customers: {cust_share:.0f}% of customers drive {rev_share:.0f}% of revenue",
            "description": ("Champions and Loyal Customers (high recency and frequency scores) generate a "
                            "disproportionate share of revenue; losing even a few of them has an outsized impact."),
            "priority": "High" if rev_share >= 50 else "Medium", "priority_score": round(revenue * 0.01, 2),
            "suggested_action": ("Launch a loyalty tier for these customers (early access, free delivery, account "
                                 "manager for corporate buyers) and track their retention monthly."),
            "evidence": [{"label": f"Customers in {t['rfm_segment']}", "value": t["customers"], "unit": "customers"} for t in top]
                        + [{"label": "Share of revenue", "value": round(rev_share, 2), "unit": "%"},
                           {"label": "Share of customers", "value": round(cust_share, 2), "unit": "%"}],
        })
    risk = [by_seg[s] for s in ("At Risk", "Can't Lose Them") if s in by_seg]
    if risk:
        rev_share = sum(r["revenue_share_pct"] for r in risk)
        if rev_share >= RULES_CONFIG["at_risk_revenue_share_pct"]:
            revenue = sum(r["revenue"] for r in risk)
            recs.append({
                "rule_code": "WIN_BACK", "category": "Customer",
                "title": f"Win back lapsing customers who represent {rev_share:.0f}% of historical revenue",
                "description": ("Customers segmented as 'At Risk' or 'Can't Lose Them' used to buy often but have not "
                                "purchased recently."),
                "priority": "High" if rev_share >= 15 else "Medium", "priority_score": round(revenue * 0.05, 2),
                "suggested_action": ("Run a targeted win-back campaign (personal offer, satisfaction survey) and have "
                                     "sales contact corporate accounts in this group directly."),
                "evidence": [{"label": f"Customers in {r['rfm_segment']}", "value": r["customers"], "unit": "customers"} for r in risk]
                            + [{"label": "Historical revenue", "value": round(revenue, 2), "unit": "INR"},
                               {"label": "Share of revenue", "value": round(rev_share, 2), "unit": "%"}],
            })
    return recs


def rule_overstock(session: Session) -> list[dict]:
    r = fetch_one(session, """
        SELECT COUNT(*) AS skus, COALESCE(SUM(stock_value), 0) AS value,
               STRING_AGG(product_name, ', ' ORDER BY stock_value DESC) FILTER (WHERE rn <= 5) AS top_items
        FROM (SELECT *, ROW_NUMBER() OVER (ORDER BY stock_value DESC) AS rn
              FROM vw_inventory_status WHERE stock_status = 'Overstock') x
    """)
    if not r or not r["skus"]:
        return []
    carrying = 0.20 * r["value"]  # assumed 20%/year holding cost (documented assumption)
    label, score = _priority(carrying, 2_000_000, 500_000)
    return [{
        "rule_code": "OVERSTOCK", "category": "Inventory",
        "title": f"{r['skus']} products are overstocked, tying up {_inr(r['value'])}",
        "description": (f"These items hold more than 120 days of demand (or have no recent demand). Largest: {r['top_items']}."),
        "priority": label, "priority_score": score,
        "suggested_action": ("Pause re-orders for these SKUs, run clearance promotions or bundles, and return "
                             "excess to suppliers where contracts allow."),
        "evidence": [
            {"label": "Overstocked SKUs", "value": r["skus"], "unit": "SKUs"},
            {"label": "Stock value", "value": round(r["value"], 2), "unit": "INR"},
            {"label": "Est. annual carrying cost (20%)", "value": round(carrying, 2), "unit": "INR"},
        ],
    }]


def rule_supplier(session: Session) -> list[dict]:
    rows = fetch_all(session, "SELECT * FROM vw_supplier_performance WHERE on_time_rate_pct < :t ORDER BY on_time_rate_pct",
                     {"t": RULES_CONFIG["supplier_on_time_pct"]})
    recs = []
    for r in rows:
        recs.append({
            "rule_code": "SUPPLIER_RELIABILITY", "category": "Supply chain",
            "title": f"{r['supplier_name']} delivers on time only {r['on_time_rate_pct']:.0f}% of the time",
            "description": (f"Across {r['deliveries']} deliveries the average delay was {r['avg_delay_days']} days "
                            f"(worst {r['worst_delay_days']} days) against a contracted lead time of "
                            f"{r['contracted_lead_time_days']} days. Late deliveries force higher safety stock and cause stock-outs."),
            "priority": "High" if r["on_time_rate_pct"] < 65 else "Medium",
            "priority_score": round(float(r["units_received"]) * (100 - float(r["on_time_rate_pct"])) / 10, 2),
            "suggested_action": ("Hold a supplier performance review, add late-delivery penalties to the contract, "
                                 "and qualify a second supplier for the affected products."),
            "evidence": [
                {"label": "On-time delivery rate", "value": r["on_time_rate_pct"], "unit": "%"},
                {"label": "Average delay", "value": r["avg_delay_days"], "unit": "days"},
                {"label": "Deliveries analysed", "value": r["deliveries"], "unit": "deliveries"},
            ],
        })
    return recs


def rule_declining_products(session: Session, limit: int = 5) -> list[dict]:
    rows = fetch_all(session, """
        WITH ref AS (SELECT MAX(sale_date) AS hi FROM vw_sales_enriched),
        p AS (
            SELECT s.product_name, s.category,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date > ref.hi - 90) AS last_90,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date <= ref.hi - 90 AND s.sale_date > ref.hi - 180) AS prev_90,
                   SUM(s.net_revenue) FILTER (WHERE s.sale_date > ref.hi - 455 AND s.sale_date <= ref.hi - 365) AS last_90_ly
            FROM vw_sales_enriched s CROSS JOIN ref GROUP BY s.product_name, s.category
        )
        SELECT *, ROUND(100.0 * (COALESCE(last_90, 0) - last_90_ly) / NULLIF(last_90_ly, 0), 2) AS yoy_change_pct
        FROM p WHERE last_90_ly > 100000
        ORDER BY yoy_change_pct ASC
        LIMIT :limit
    """, {"limit": limit})
    rows = [r for r in rows if (r["yoy_change_pct"] or 0) <= RULES_CONFIG["declining_product_pct"]]
    if not rows:
        return []
    lost = sum((r["last_90_ly"] or 0) - (r["last_90"] or 0) for r in rows)
    label, score = _priority(lost, 2_000_000, 500_000)
    return [{
        "rule_code": "DECLINING_PRODUCTS", "category": "Sales",
        "title": f"{len(rows)} products lost {_inr(lost)} of quarterly revenue vs last year",
        "description": "Products whose last-90-day revenue fell sharply compared with the same period last year: "
                       + "; ".join(f"{r['product_name']} ({_pct(r['yoy_change_pct'])})" for r in rows) + ".",
        "priority": label, "priority_score": round(lost, 2),
        "suggested_action": ("Check for price competitiveness, stock availability and product reviews; refresh or "
                             "replace these items in the assortment and reallocate shelf/marketing space to growing products."),
        "evidence": [{"label": r["product_name"], "value": r["yoy_change_pct"], "unit": "%"} for r in rows],
    }]


def rule_channel_growth(session: Session) -> list[dict]:
    rows = fetch_all(session, """
        WITH ref AS (SELECT MAX(sale_date) AS hi FROM vw_sales_enriched)
        SELECT s.channel_name,
               SUM(s.net_revenue) FILTER (WHERE s.sale_date > ref.hi - 365) AS last_12m,
               SUM(s.net_revenue) FILTER (WHERE s.sale_date <= ref.hi - 365 AND s.sale_date > ref.hi - 730) AS prev_12m
        FROM vw_sales_enriched s CROSS JOIN ref GROUP BY s.channel_name
    """)
    for r in rows:
        r["growth"] = 100 * ((r["last_12m"] or 0) - (r["prev_12m"] or 0)) / r["prev_12m"] if r["prev_12m"] else None
    rows = [r for r in rows if r["growth"] is not None]
    if len(rows) < 2:
        return []
    best = max(rows, key=lambda r: r["growth"])
    worst = min(rows, key=lambda r: r["growth"])
    return [{
        "rule_code": "CHANNEL_MIX", "category": "Sales",
        "title": f"{best['channel_name']} is the fastest-growing channel ({_pct(best['growth'])} YoY)",
        "description": (f"Over the last 12 months {best['channel_name']} grew {_pct(best['growth'])} while "
                        f"{worst['channel_name']} changed {_pct(worst['growth'])}."),
        "priority": "Low", "priority_score": round((best["last_12m"] or 0) * 0.01, 2),
        "suggested_action": (f"Shift incremental marketing budget toward {best['channel_name']}, and review the cost "
                             f"structure of {worst['channel_name']} to keep it profitable."),
        "evidence": [{"label": f"{r['channel_name']} YoY growth", "value": round(r["growth"], 2), "unit": "%"} for r in rows],
    }]


RULES = [rule_region_decline, rule_replenishment, rule_low_margin, rule_expense_anomalies, rule_expense_efficiency,
         rule_customer_segments, rule_overstock, rule_supplier, rule_declining_products, rule_channel_growth]


def generate(session: Session, run_id: int | None) -> dict:
    """Re-generate all recommendations; keep the status a user set on an identical recommendation."""
    previous = {(r.rule_code, r.title): r.status for r in session.scalars(select(Recommendation))}
    recs = []
    for rule in RULES:
        recs.extend(rule(session))
    session.execute(delete(Recommendation))
    for r in recs:
        session.add(Recommendation(**r, status=previous.get((r["rule_code"], r["title"]), "OPEN"),
                                   analytics_run_id=run_id))
    session.flush()
    counts: dict[str, int] = {}
    for r in recs:
        counts[r["priority"]] = counts.get(r["priority"], 0) + 1
    return {"recommendations": len(recs), "by_priority": counts}
