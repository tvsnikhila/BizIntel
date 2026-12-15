"""Generate a Postman (v2.1) collection from the live OpenAPI schema.

The collection logs in first (the test script stores the JWT in the
collection variable `token`) and then every request uses Bearer auth.

Usage (from backend/):  python scripts/export_postman.py  -> ../docs/postman/
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET_KEY", "export-only-secret-key-123456789")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/x")

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "postman"
EXAMPLES = {"start_date": "2025-01-01", "end_date": "2025-12-31", "dimension": "region", "scope_value": "All",
            "granularity": "month", "page": "1", "page_size": "20", "format": "csv", "report_type": "sales_summary"}


def main():
    spec = app.openapi()
    folders: dict[str, list] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            if path.endswith("/auth/login"):
                continue
            query = [{"key": p["name"], "value": EXAMPLES.get(p["name"], ""), "disabled": p["name"] not in EXAMPLES}
                     for p in op.get("parameters", []) if p["in"] == "query"]
            raw_path = path.replace("{", ":").replace("}", "")
            req = {"name": op.get("summary") or f"{method.upper()} {path}",
                   "request": {"method": method.upper(), "header": [],
                               "url": {"raw": "{{baseUrl}}" + raw_path, "host": ["{{baseUrl}}"],
                                       "path": [s for s in raw_path.split("/") if s], "query": query}}}
            if "requestBody" in op and "application/json" in op["requestBody"]["content"]:
                req["request"]["header"].append({"key": "Content-Type", "value": "application/json"})
                req["request"]["body"] = {"mode": "raw", "raw": "{}"}
            folders.setdefault(op.get("tags", ["Other"])[0], []).append(req)
    login = {"name": "Login (stores token)", "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        "pm.test('status 200', () => pm.response.to.have.status(200));",
        "pm.collectionVariables.set('token', pm.response.json().access_token);"]}}],
        "request": {"method": "POST", "auth": {"type": "noauth"},
                    "body": {"mode": "urlencoded", "urlencoded": [{"key": "username", "value": "{{email}}"},
                                                                  {"key": "password", "value": "{{password}}"}]},
                    "url": {"raw": "{{baseUrl}}/api/v1/auth/login", "host": ["{{baseUrl}}"],
                            "path": ["api", "v1", "auth", "login"]}}}
    collection = {
        "info": {"name": "BizIntel API", "description": "Generated from the OpenAPI schema. Run 'Login' first.",
                 "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{token}}", "type": "string"}]},
        "variable": [{"key": "baseUrl", "value": "http://localhost:8000"}, {"key": "email", "value": "admin@bizintel.local"},
                     {"key": "password", "value": ""}, {"key": "token", "value": ""}],
        "item": [{"name": "Authentication", "item": [login]}]
                + [{"name": name, "item": items} for name, items in folders.items()],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "BizIntel.postman_collection.json").write_text(json.dumps(collection, indent=2))
    (OUT / "openapi.json").write_text(json.dumps(spec, indent=2))
    print(f"wrote {sum(len(f['item']) for f in collection['item'])} requests to {OUT}")


if __name__ == "__main__":
    main()
