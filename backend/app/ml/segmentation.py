"""Customer segmentation: RFM scoring, K-Means clustering and a simple CLV estimate.

RFM = Recency (days since last purchase), Frequency (number of orders),
Monetary (total net revenue). Each is scored 1-5 by quintile, then mapped to
named segments using widely used marketing rules (Champions, At Risk, ...).

K-Means runs on log-transformed, standardised R/F/M values; k is chosen by
silhouette score. Clusters get descriptive labels from their centroids.

CLV (customer lifetime value) uses the classic historical formula:
    CLV = average order value x orders per year x gross margin x expected lifespan (years)
with expected lifespan = 1 / annual churn rate (capped at 5 years). It is an
ESTIMATE for prioritisation, not a prediction of an individual's future spend.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

# Ordered rules: first match wins
SEGMENT_RULES = [
    ("Champions", lambda r, f, m: r >= 4 and f >= 4),
    ("Can't Lose Them", lambda r, f, m: r <= 2 and f >= 4 and m >= 4),
    ("Loyal Customers", lambda r, f, m: r >= 3 and f >= 4),
    ("At Risk", lambda r, f, m: r <= 2 and f >= 3),
    ("New Customers", lambda r, f, m: r == 5 and f == 1),
    ("Potential Loyalists", lambda r, f, m: r >= 4 and f >= 2),
    ("Promising", lambda r, f, m: r >= 4),
    ("Need Attention", lambda r, f, m: r == 3 and f >= 2),
    ("About to Sleep", lambda r, f, m: r == 3),
    ("Hibernating", lambda r, f, m: r == 2),
    ("Lost", lambda r, f, m: True),
]


def score_quintiles(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Score 1..5 by quintile. Ranking first breaks ties so qcut always has 5 bins."""
    ranks = values.rank(method="first", ascending=higher_is_better)
    return pd.qcut(ranks, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def rfm_table(transactions: pd.DataFrame, reference_date: pd.Timestamp) -> pd.DataFrame:
    """transactions columns: customer_key, sale_date, net_revenue, profit."""
    tx = transactions.copy()
    tx["sale_date"] = pd.to_datetime(tx["sale_date"])
    g = tx.groupby("customer_key")
    rfm = pd.DataFrame({
        "recency_days": (reference_date - g["sale_date"].max()).dt.days,
        "frequency": g.size(),
        "monetary": g["net_revenue"].sum(),
        "profit": g["profit"].sum(),
        "first_purchase": g["sale_date"].min(),
    })
    rfm["r_score"] = score_quintiles(rfm["recency_days"], higher_is_better=False)  # recent = better
    rfm["f_score"] = score_quintiles(rfm["frequency"])
    rfm["m_score"] = score_quintiles(rfm["monetary"])
    rfm["rfm_segment"] = [
        next(name for name, rule in SEGMENT_RULES if rule(r, f, m))
        for r, f, m in zip(rfm["r_score"], rfm["f_score"], rfm["m_score"])
    ]
    return rfm


def kmeans_clusters(rfm: pd.DataFrame, k_values=range(3, 7), random_state: int = 42,
                    sample_size: int = 4000) -> tuple[pd.Series, pd.Series, dict]:
    features = np.log1p(rfm[["recency_days", "frequency", "monetary"]].astype(float))
    X = StandardScaler().fit_transform(features)
    rng = np.random.default_rng(random_state)
    sample = X if len(X) <= sample_size else X[rng.choice(len(X), sample_size, replace=False)]
    best_k, best_score, scores = None, -1.0, {}
    for k in k_values:
        if k >= len(X):
            break
        labels = KMeans(n_clusters=k, n_init=10, random_state=random_state).fit_predict(sample)
        score = float(silhouette_score(sample, labels))
        scores[k] = round(score, 4)
        if score > best_score:
            best_k, best_score = k, score
    model = KMeans(n_clusters=best_k, n_init=10, random_state=random_state).fit(X)
    cluster = pd.Series(model.labels_, index=rfm.index)

    # Describe each cluster relative to the overall medians
    prof = rfm.assign(cluster=cluster).groupby("cluster")[["recency_days", "frequency", "monetary"]].median()
    med = rfm[["recency_days", "frequency", "monetary"]].median()
    labels = {}
    for cid, row in prof.iterrows():
        spend = "High-value" if row.monetary > med.monetary * 1.5 else ("Low-value" if row.monetary < med.monetary * 0.6 else "Mid-value")
        activity = "active" if row.recency_days < med.recency_days * 0.7 else ("dormant" if row.recency_days > med.recency_days * 1.5 else "occasional")
        labels[cid] = f"{spend} {activity}"
    # make duplicate labels unique
    seen: dict[str, int] = {}
    for cid in sorted(labels, key=lambda c: -prof.loc[c, "monetary"]):
        name = labels[cid]
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            labels[cid] = f"{name} ({seen[name]})"
    return cluster, cluster.map(labels), {"k": best_k, "silhouette": round(best_score, 4), "silhouette_by_k": scores}


def annual_churn_rate(transactions: pd.DataFrame, reference_date: pd.Timestamp) -> float:
    """Share of customers active in the 12 months before the last year who did not buy in the last year."""
    tx = transactions.copy()
    tx["sale_date"] = pd.to_datetime(tx["sale_date"])
    last_year = tx[tx["sale_date"] > reference_date - pd.Timedelta(days=365)]["customer_key"].unique()
    prior = tx[(tx["sale_date"] <= reference_date - pd.Timedelta(days=365))
               & (tx["sale_date"] > reference_date - pd.Timedelta(days=730))]["customer_key"].unique()
    if len(prior) == 0:
        return 0.5
    retained = len(set(prior) & set(last_year))
    return float(1 - retained / len(prior))


def estimate_clv(rfm: pd.DataFrame, reference_date: pd.Timestamp, churn_rate: float,
                 max_lifespan_years: float = 5.0) -> pd.Series:
    tenure_years = ((reference_date - rfm["first_purchase"]).dt.days / 365.25).clip(lower=0.25)
    orders_per_year = rfm["frequency"] / tenure_years
    aov = rfm["monetary"] / rfm["frequency"]
    margin = (rfm["profit"] / rfm["monetary"]).clip(lower=0)
    lifespan = min(1 / churn_rate, max_lifespan_years) if churn_rate > 0 else max_lifespan_years
    return (aov * orders_per_year * margin * lifespan).round(2)
