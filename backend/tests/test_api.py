"""API integration tests: endpoints, filters, pagination, validation, exports, uploads."""
import io

import pandas as pd
import pytest

API = "/api/v1"
YEAR = {"start_date": "2025-01-01", "end_date": "2025-12-31"}


def test_health(client):
    r = client.get(f"{API}/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    assert "x-response-time-ms" in r.headers


def test_openapi_docs_available(client):
    spec = client.get("/openapi.json").json()
    assert spec["info"]["title"] == "BizIntel API"
    assert len(spec["paths"]) >= 45


def test_filter_options(client, auth):
    o = client.get(f"{API}/filters/options", headers=auth["manager"]).json()
    assert {r["code"] for r in o["regions"]} >= {"NORTH", "SOUTH", "EAST", "WEST", "CENTRAL"}
    assert o["min_date"] <= o["default_start_date"] <= o["max_date"]


@pytest.mark.parametrize("path", [
    "/executive/kpis", "/executive/trend", "/executive/business-units", "/executive/regions", "/executive/alerts",
    "/sales/trend", "/sales/breakdown", "/sales/growth/monthly", "/sales/growth/yearly", "/sales/products",
    "/sales/products/underperforming", "/customers/summary", "/customers/retention", "/customers/cohorts",
    "/customers/segments", "/customers/clusters", "/customers/rfm-grid", "/customers/top", "/customers/behavior",
    "/inventory/summary", "/inventory/stock", "/inventory/turnover", "/inventory/movements", "/inventory/suppliers",
    "/inventory/expenses/monthly", "/inventory/expenses/by-region", "/forecast/scopes", "/forecast/evaluations",
    "/forecast/accuracy", "/anomalies", "/anomalies/summary", "/recommendations", "/analytics/runs",
    "/etl/runs", "/etl/quality", "/etl/rejected", "/uploads", "/reports/types",
])
def test_get_endpoints_ok(client, auth, path):
    r = client.get(f"{API}{path}", params=YEAR if not path.startswith(("/forecast", "/anomalies", "/etl", "/uploads", "/reports", "/analytics", "/recommendations")) else None,
                   headers=auth["admin"])
    assert r.status_code == 200, r.text


def test_filters_narrow_results(client, auth):
    all_regions = client.get(f"{API}/sales/breakdown", params={**YEAR, "dimension": "region"}, headers=auth["analyst"]).json()
    east = client.get(f"{API}/sales/breakdown", params={**YEAR, "dimension": "region", "region": "EAST"}, headers=auth["analyst"]).json()
    assert len(east) == 1 and east[0]["code"] == "EAST"
    expected = next(r for r in all_regions if r["code"] == "EAST")["revenue"]
    assert east[0]["revenue"] == pytest.approx(expected)
    k_all = client.get(f"{API}/executive/kpis", params=YEAR, headers=auth["analyst"]).json()
    k_east = client.get(f"{API}/executive/kpis", params={**YEAR, "region": ["EAST"]}, headers=auth["analyst"]).json()
    assert k_east["total_revenue"] < k_all["total_revenue"]


def test_multi_value_filters(client, auth):
    r = client.get(f"{API}/sales/breakdown", params=[("dimension", "category"), ("category", "Electronics"),
                                                      ("category", "Grocery")], headers=auth["analyst"]).json()
    assert {x["name"] for x in r} <= {"Electronics", "Grocery"}


def test_drilldown_category_to_subcategory(client, auth):
    r = client.get(f"{API}/sales/breakdown", params={"dimension": "subcategory", "category": "Electronics"}, headers=auth["analyst"]).json()
    assert r and all(x["name"].startswith("Electronics / ") for x in r)


def test_breakdown_shares_sum_to_100(client, auth):
    r = client.get(f"{API}/sales/breakdown", params={**YEAR, "dimension": "channel"}, headers=auth["analyst"]).json()
    assert sum(x["share_pct"] for x in r) == pytest.approx(100, abs=0.1)


def test_invalid_inputs_return_422(client, auth):
    h = auth["analyst"]
    assert client.get(f"{API}/sales/breakdown", params={"dimension": "planet"}, headers=h).status_code == 422
    assert client.get(f"{API}/executive/kpis", params={"start_date": "2025-12-31", "end_date": "2025-01-01"}, headers=h).status_code == 422
    assert client.get(f"{API}/executive/kpis", params={"start_date": "not-a-date"}, headers=h).status_code == 422
    assert client.get(f"{API}/sales/products", params={"page_size": 10000}, headers=h).status_code == 422
    assert client.get(f"{API}/sales/products", params={"page": 0}, headers=h).status_code == 422


def test_pagination(client, auth):
    p1 = client.get(f"{API}/sales/products", params={"page": 1, "page_size": 5}, headers=auth["analyst"]).json()
    p2 = client.get(f"{API}/sales/products", params={"page": 2, "page_size": 5}, headers=auth["analyst"]).json()
    assert len(p1["items"]) == 5 and p1["total"] >= 10 and p1["pages"] == -(-p1["total"] // 5)
    assert {i["product_code"] for i in p1["items"]}.isdisjoint({i["product_code"] for i in p2["items"]})
    assert p1["items"][0]["revenue"] >= p1["items"][-1]["revenue"] >= p2["items"][0]["revenue"]


def test_empty_result_for_future_dates(client, auth):
    r = client.get(f"{API}/sales/trend", params={"start_date": "2030-01-01", "end_date": "2030-12-31"}, headers=auth["analyst"])
    assert r.status_code == 200 and r.json() == []
    k = client.get(f"{API}/executive/kpis", params={"start_date": "2030-01-01", "end_date": "2030-12-31"}, headers=auth["analyst"]).json()
    assert k["total_revenue"] == 0 and k["profit_margin_pct"] is None


def test_not_found_errors(client, auth):
    assert client.get(f"{API}/etl/runs/999999", headers=auth["admin"]).status_code == 404
    r = client.get(f"{API}/forecast", params={"scope_type": "region", "scope_value": "Atlantis"}, headers=auth["admin"])
    assert r.status_code == 404 and "No forecast" in r.json()["error"]["message"]
    assert client.patch(f"{API}/recommendations/999999", json={"status": "DONE"}, headers=auth["admin"]).status_code == 404


def test_forecast_payload(client, auth):
    r = client.get(f"{API}/forecast", params={"forecast_type": "revenue", "scope_type": "total", "scope_value": "All"}, headers=auth["analyst"]).json()
    segments = {p["segment"] for p in r["points"]}
    assert segments == {"train", "test", "future"}
    assert any(e["is_selected"] for e in r["evaluations"])
    assert {e["model_name"] for e in r["evaluations"]} == {"seasonal_naive", "seasonal_naive_growth", "ridge_fourier"}
    test_pts = [p for p in r["points"] if p["segment"] == "test"]
    assert all(p["actual"] is not None and p["predicted"] is not None for p in test_pts)


def test_recommendation_status_update(client, auth):
    recs = client.get(f"{API}/recommendations", headers=auth["manager"]).json()
    assert recs
    rid = recs[0]["id"]
    r = client.patch(f"{API}/recommendations/{rid}", json={"status": "acknowledged"}, headers=auth["manager"])
    assert r.status_code == 200 and r.json()["status"] == "ACKNOWLEDGED"
    assert client.patch(f"{API}/recommendations/{rid}", json={"status": "bogus"}, headers=auth["manager"]).status_code == 422


def test_report_preview_and_exports(client, auth):
    body = {"report_type": "sales_summary", "group_by": ["year", "region"], "filters": {"regions": ["NORTH"]}}
    r = client.post(f"{API}/reports/preview", json=body, headers=auth["analyst"]).json()
    assert r["columns"][:2] == ["Year", "Region"] and all(row["Region"] == "North" for row in r["rows"])
    csv = client.get(f"{API}/reports/export", params={"report_type": "inventory_status", "format": "csv"}, headers=auth["analyst"])
    assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
    df = pd.read_csv(io.BytesIO(csv.content), encoding="utf-8-sig")
    assert "Days of cover" in df.columns and len(df) > 10
    xlsx = client.get(f"{API}/reports/export", params=[("report_type", "sales_summary"), ("format", "xlsx"),
                                                      ("group_by", "month")], headers=auth["analyst"])
    sheets = pd.read_excel(io.BytesIO(xlsx.content), sheet_name=None)
    assert set(sheets) == {"Report", "About"} and "Revenue" in sheets["Report"].columns


@pytest.mark.parametrize("rtype", ["product_performance", "customer_value", "expense_summary"])
def test_other_report_types(client, auth, rtype):
    r = client.post(f"{API}/reports/preview", json={"report_type": rtype}, headers=auth["analyst"])
    assert r.status_code == 200 and r.json()["total_rows"] > 0


def test_bad_report_group_by(client, auth):
    r = client.post(f"{API}/reports/preview", json={"report_type": "sales_summary", "group_by": ["planet"]}, headers=auth["analyst"])
    assert r.status_code == 422


def test_upload_and_etl_via_api(client, auth, raw_dir):
    h = auth["admin"]
    # wrong extension
    assert client.post(f"{API}/uploads", files={"file": ("x.pdf", b"%PDF", "application/pdf")}, headers=h).status_code == 422
    # empty file
    assert client.post(f"{API}/uploads", files={"file": ("sales.csv", b"", "text/csv")}, headers=h).status_code == 422
    content = b"region_code,region_name,hub_city\nISL,Islands,Port Blair\n"
    r = client.post(f"{API}/uploads", files={"file": ("regions_islands.csv", content, "text/csv")}, headers=h)
    assert r.status_code == 201 and r.json()["dataset_type"] == "regions"
    # identical content again -> 409 duplicate ingestion prevented
    assert client.post(f"{API}/uploads", files={"file": ("copy.csv", content, "text/csv")}, data={"dataset_type": "regions"}, headers=h).status_code == 409
    run = client.post(f"{API}/etl/run", params={"wait": True}, json={"refresh_analytics": False}, headers=h)
    assert run.status_code == 202 and run.json()["status"] == "SUCCESS"
    detail = client.get(f"{API}/etl/runs/{run.json()['id']}", headers=h).json()
    assert detail["files"][0]["rows_loaded"] == 1 and detail["logs"]
