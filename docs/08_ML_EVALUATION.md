# 08 · Machine learning: methods and evaluation

All numbers below were produced by `backend/scripts/measure_impact.py` on the synthetic dataset
(full table: [`IMPACT_REPORT.md` §4](IMPACT_REPORT.md#4-forecast-accuracy-chronological-hold-out-last-16-complete-weeks)).
Nothing here is a claim about real-world accuracy.

## 1. Sales & demand forecasting
**Granularity.** Weekly (Monday-start) series; a partial final week is dropped so it cannot look like a
sales collapse. Series: total revenue, revenue by region (5), by business unit (5), and unit demand by
category (7) – 18 series in total.

**Models** (`app/ml/forecasting.py`)
| Model | Idea | Why include it |
|---|---|---|
| `seasonal_naive` | next week = same week last year | the **required baseline**; any model must beat it to be useful |
| `seasonal_naive_growth` | seasonal naive × recent YoY growth (last 26 weeks vs same weeks a year earlier, clipped to 0.5–2.0) | adds trend in one explainable number |
| `ridge_fourier` | Ridge regression on log(sales) with a linear trend + 4 Fourier sine/cosine pairs for yearly seasonality | smooth seasonality + trend; regularisation (alpha) chosen by `TimeSeriesSplit` CV **inside the training data only** |

**Evaluation protocol**
* Chronological split: train = Jan 2024 → 1 Sep 2025 (88 weeks); test = the last **16 complete weeks**
  (8 Sep → 22 Dec 2025, which includes the festive peak).
* Models are fitted on training weeks only and forecast the 16 test weeks in one go (multi-step, like real planning).
  A unit test proves that changing test-period values does not change the predictions (no look-ahead leakage).
* Metrics: **MAE** and **RMSE** (in ₹ or units per week) and **MAPE**. MAPE is computed only when no
  actual value is near zero (it is undefined/unstable otherwise) – the code returns `None` in that case.
* Selection: lowest test MAE. The chosen model is then **refitted on all data** and forecasts 26 weeks ahead.
* Prediction interval: ± 1.96 × the selected model's *test* RMSE – an honest, out-of-sample error band (not in-sample residuals).

**Results (measured)**
| Series | Selected | MAE / week | MAPE | Seasonal-naive MAPE |
|---|---|---:|---:|---:|
| Total revenue | ridge_fourier | ₹10.65 lakh | 14.0 % | 18.9 % |
| Region North | ridge_fourier | ₹3.56 lakh | 16.9 % | 39.8 % |
| Region East (declining) | ridge_fourier | ₹3.26 lakh | 32.2 % | 100.9 % |
| BU Consumer Electronics | ridge_fourier | ₹9.23 lakh | 17.3 % | 25.7 % |
| Demand – Electronics (units) | seasonal_naive | 50.8 units | 14.8 % | 14.8 % |
| Demand – Sports (units) | ridge_fourier | 28.6 units | 16.3 % | 22.2 % |

On 13 of the 18 series a model beat the seasonal-naive baseline on MAE; on the other 5 the baseline
itself was best and is used – an honest result, not a failure.

**Interpretation & caveats**
* Weekly revenue is noisy because a few large corporate orders of expensive electronics dominate some
  weeks. That is why region-level MAPE is 15–32 % even for the best model, and why intervals are wide.
* The East region's decline makes last-year values a poor guide (baseline MAPE 101 %); the trend term helps.
* **Selection bias:** the model is chosen on the same 16 weeks used to report its score, so the selected
  model's score is slightly optimistic. A stricter design would add a validation window or rolling-origin
  back-tests (listed in future enhancements).
* One hold-out window only; results may differ for other periods.

## 2. Customer segmentation
**RFM** (`app/ml/segmentation.py`): recency (days since last purchase, relative to the day after the latest
sale), frequency (orders) and monetary (net revenue) are scored 1–5 by quintile (ranks break ties so all
five bins exist), then mapped to 11 standard segments (Champions, Loyal Customers, Potential Loyalists,
New Customers, Promising, Need Attention, About to Sleep, At Risk, Can't Lose Them, Hibernating, Lost).

**K-Means**: features log1p(R, F, M) → standardised; k from 3–6 chosen by silhouette score on a 4,000
customer sample. Measured: **k = 4, silhouette 0.344** (k=3: 0.333, k=5: 0.329, k=6: 0.328) – a
moderate structure, which is typical for customer data; clusters are labelled from their centroids
(e.g. *High-value active*, *High-value dormant*, *Mid-value active*, *Low-value dormant*).

**CLV**: AOV × orders/year × gross margin × lifespan, lifespan = 1 / annual churn (measured churn 44.1 %
→ 2.27 years, capped at 5). Documented as a ranking estimate, not a forecast.

## 3. Anomaly detection
| Area | Method | Why |
|---|---|---|
| Daily company revenue | Robust z-score vs the **same weekday** in the surrounding ±4 weeks (median/MAD), threshold 5 | removes weekly pattern and slow seasonality; median/MAD are not distorted by the outliers being searched for |
| Expenses (month × region × category) | Robust z-score of actual / expected, where expected = region's typical level × **company-wide seasonal index** (median across regions) | festive marketing peaks hit all regions and cancel out; one region's spike does not move the median |
| Transaction prices | Robust z-score of log(price ÷ product's median price), threshold 8 | pricing / data-entry errors |
| Other transactions | Isolation Forest on (quantity ÷ product median, price ÷ list price, discount); contamination 0.1 %, top 25 kept | multi-feature outliers such as very large or heavily discounted orders |
| Inventory write-offs | Isolation Forest on (units, value, weeks-of-sales lost) for negative adjustments | large shrinkage relative to the product's normal flow |

Each anomaly stores observed vs expected, score, severity, method and a **business-impact explanation**
– for example: *"Aero Atta sold at ₹15 vs list ₹159 (10% of list) to Sharma Industries. Possible pricing or data-entry error causing revenue leakage; review the POS / price master and the approval of this sale."*

**Lesson learned (worth telling in an interview):** the first version used Isolation Forest alone for
transactions and it **missed all of the injected pricing errors**. They form a small *cluster* (all at
~10 % of list price), and clustered outliers "mask" each other in Isolation Forest because they are not
isolated individually. A simple per-product robust rule catches all of them, so the final design uses the
right tool for each pattern instead of one model for everything.

**Validation against known injected events (measured on the full dataset):** the 2025-07-15 flash-sale
spike – detected; the West marketing spike in Aug 2025 – detected; 3 of 3 injected large write-offs –
detected; 14 pricing errors flagged (15 were injected; one of those rows is rejected by the ETL for another reason). Daily revenue also flags genuine-but-unusual days caused by very large orders,
which is the intended behaviour (they are real outliers worth a look), so not every flag is "bad".
Precision/recall cannot be computed properly because the generator's natural heavy tail also creates
unlabelled outliers; this is stated rather than inventing a number.

## 4. Tests that guard the ML code (`tests/test_ml.py`)
Known-value metric checks; MAPE `None` with zero actuals; chronological split order; seasonal-naive
correctness; **no-leakage test**; Ridge beats naive on a clean seasonal series; interval contains the
forecast; partial weeks dropped; RFM scoring/segments; CLV formula; spike detection; expense method ignores
company-wide seasonality.
