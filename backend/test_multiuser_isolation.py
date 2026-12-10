"""
KadaiMate - Multi-User Data Isolation Security Test Suite
Tests strict ownership and tenant isolation between Account A and Account B
using ONLY the isolated kadaimate_test_db database.
"""

import os
import sys
import time
from unittest.mock import patch

os.environ.setdefault("DB_NAME", "kadaimate_test_db")

from backend.database import DB_NAME, ensure_schema_migrations

assert DB_NAME != "kadaimate_db", f"SAFETY ABORT: Refusing to run tests against '{DB_NAME}'"

from fastapi.testclient import TestClient
from backend.main import app


def run_isolation_tests():
    print(f"[INFO] Running multi-user isolation suite on isolated DB: {DB_NAME}")
    mig = ensure_schema_migrations()
    assert mig.get("success"), f"Schema migration failed: {mig}"
    print(f"[INFO] Schema migrations check: {mig.get('message')}")

    ts = int(time.time() * 1000)

    with patch("backend.routes.auth.send_welcome_email", return_value={"success": True}):
        client_anon = TestClient(app)
        # 0. Unauthenticated requests must be rejected with 401
        for method, path, body in [
            ("GET", "/api/inventory", None),
            ("GET", "/api/sales", None),
            ("GET", "/api/expenses", None),
            ("GET", "/api/customers", None),
            ("GET", "/api/analytics/overview", None),
            ("POST", "/api/voice/process", {"text": "check revenue", "language": "en"}),
        ]:
            resp = client_anon.request(method, path, json=body)
            assert resp.status_code == 401, f"Expected 401 for unauthenticated {method} {path}, got {resp.status_code}"
        print("[PASS] 0. Unauthenticated business & voice endpoints return 401")

        # 1. Register Account A and Account B in separate cookie jars
        client_a = TestClient(app)
        reg_a = client_a.post(
            "/api/auth/register",
            json={
                "owner_name": "Shopkeeper A",
                "email": f"iso_a_{ts}@example.com",
                "shop_name": "Store A",
                "phone": None,
                "password": "PasswordA123!",
                "confirm_password": "PasswordA123!",
                "preferred_language": "en",
            },
        )
        assert reg_a.status_code == 200, f"Account A register failed: {reg_a.text}"

        client_b = TestClient(app)
        reg_b = client_b.post(
            "/api/auth/register",
            json={
                "owner_name": "Shopkeeper B",
                "email": f"iso_b_{ts}@example.com",
                "shop_name": "Store B",
                "phone": None,
                "password": "PasswordB123!",
                "confirm_password": "PasswordB123!",
                "preferred_language": "en",
            },
        )
        assert reg_b.status_code == 200, f"Account B register failed: {reg_b.text}"
        print("[PASS] 1. Registered Account A and Account B")

        # 2. Account A adds a product; Account B sees zero products
        barcode_shared = f"BC-{ts}"
        prod_a_resp = client_a.post(
            "/api/inventory",
            json={
                "name": f"Alpha Rice {ts}",
                "barcode": barcode_shared,
                "category": "Grains",
                "unit": "kg",
                "cost_price": 50,
                "selling_price": 75,
                "current_stock": 20,
                "min_stock_level": 5,
            },
        )
        assert prod_a_resp.status_code == 201, f"Account A add product failed: {prod_a_resp.text}"
        prod_a = prod_a_resp.json()
        prod_a_id = prod_a["id"]

        b_inv = client_b.get("/api/inventory").json()
        assert b_inv == [], f"Account B saw Account A's products: {b_inv}"
        b_cats = client_b.get("/api/inventory/categories").json()
        assert b_cats == [], f"Account B saw Account A's categories: {b_cats}"
        b_bc = client_b.get(f"/api/inventory/barcode/{barcode_shared}").json()
        assert b_bc is None, f"Account B looked up Account A's barcode: {b_bc}"
        print("[PASS] 2. Account A product hidden from Account B inventory, categories, and barcode lookup")

        # 3. Account B adds its own product (with same barcode) -> Account A cannot see B's product
        prod_b_resp = client_b.post(
            "/api/inventory",
            json={
                "name": f"Beta Sugar {ts}",
                "barcode": barcode_shared,
                "category": "Sweeteners",
                "unit": "kg",
                "cost_price": 35,
                "selling_price": 48,
                "current_stock": 15,
                "min_stock_level": 3,
            },
        )
        assert prod_b_resp.status_code == 201, f"Account B add product failed: {prod_b_resp.text}"
        prod_b_id = prod_b_resp.json()["id"]

        a_inv = client_a.get("/api/inventory").json()
        assert len(a_inv) == 1 and a_inv[0]["id"] == prod_a_id, f"Account A inventory leaked B's product: {a_inv}"
        print("[PASS] 3. Account B product created (same barcode allowed per-user) and hidden from Account A")

        # 4. Account B cannot read, update, adjust stock, or delete Account A's product by guessed ID
        assert client_b.get(f"/api/inventory/{prod_a_id}").status_code == 404
        assert client_b.put(f"/api/inventory/{prod_a_id}", json={"selling_price": 999}).status_code == 404
        assert client_b.post(
            f"/api/inventory/{prod_a_id}/adjust",
            json={"quantity_change": 5, "change_type": "PURCHASE", "notes": "hack"},
        ).status_code == 404
        assert client_b.delete(f"/api/inventory/{prod_a_id}").status_code == 404
        # Confirm A's product is unchanged
        assert float(client_a.get(f"/api/inventory/{prod_a_id}").json()["selling_price"]) == 75.0
        print("[PASS] 4. Cross-user product read/update/adjust/delete blocked with 404")

        # 5. Customers & Khata isolation
        shared_phone = f"9{str(ts)[-9:]}"
        cust_a_resp = client_a.post(
            "/api/customers",
            json={"name": "Cust A", "phone": shared_phone, "credit_limit": 2000},
        )
        assert cust_a_resp.status_code == 201, cust_a_resp.text
        cust_a_id = cust_a_resp.json()["id"]

        assert client_b.get("/api/customers").json() == []
        assert client_b.get(f"/api/customers/{cust_a_id}").status_code == 404
        assert client_b.put(f"/api/customers/{cust_a_id}", json={"name": "Hacked"}).status_code == 404
        assert client_b.post(
            f"/api/customers/{cust_a_id}/transactions",
            json={"customer_id": cust_a_id, "type": "PAYMENT", "amount": 100, "payment_mode": "CASH"},
        ).status_code == 404
        assert client_b.get(f"/api/customers/{cust_a_id}/ledger").status_code == 404

        # Account B can register a customer with the same phone number
        cust_b_resp = client_b.post(
            "/api/customers",
            json={"name": "Cust B", "phone": shared_phone, "credit_limit": 3000},
        )
        assert cust_b_resp.status_code == 201, cust_b_resp.text
        print("[PASS] 5. Customer & Khata isolation + per-user phone uniqueness verified")

        # 6. Sales & Sale Items isolation (including cross-user product_id / customer_id rejection)
        # Account B tries to create a sale referencing Account A's product_id or customer_id -> 404
        cross_prod_sale = client_b.post(
            "/api/sales",
            json={
                "payment_method": "CASH",
                "items": [{"product_id": prod_a_id, "product_name": "Hack", "quantity": 1, "unit": "kg", "unit_price": 75}],
            },
        )
        assert cross_prod_sale.status_code == 404, f"Expected 404 for cross-user product_id in sale, got {cross_prod_sale.status_code}"

        cross_cust_sale = client_b.post(
            "/api/sales",
            json={
                "customer_id": cust_a_id,
                "payment_method": "UDHAR",
                "items": [{"product_id": prod_b_id, "product_name": "Beta Sugar", "quantity": 1, "unit": "kg", "unit_price": 48}],
            },
        )
        assert cross_cust_sale.status_code == 404, f"Expected 404 for cross-user customer_id in sale, got {cross_cust_sale.status_code}"

        # Account A creates a real Udhar sale
        sale_a_resp = client_a.post(
            "/api/sales",
            json={
                "customer_id": cust_a_id,
                "payment_method": "UDHAR",
                "items": [{"product_id": prod_a_id, "product_name": prod_a["name"], "quantity": 2, "unit": "kg", "unit_price": 75}],
            },
        )
        assert sale_a_resp.status_code == 201, sale_a_resp.text
        sale_a_id = sale_a_resp.json()["id"]

        assert client_b.get("/api/sales").json() == []
        assert client_b.get(f"/api/sales/{sale_a_id}").status_code == 404
        print("[PASS] 6. Sales & sale_items isolation + cross-user product/customer FK check verified")

        # 7. Expenses isolation
        exp_a_resp = client_a.post(
            "/api/expenses",
            json={"title": "Store A Rent", "category": "Rent", "amount": 500, "payment_method": "CASH"},
        )
        assert exp_a_resp.status_code == 201, exp_a_resp.text
        exp_a_id = exp_a_resp.json()["id"]

        assert client_b.get("/api/expenses").json() == []
        assert client_b.put(f"/api/expenses/{exp_a_id}", json={"amount": 1}).status_code == 404
        assert client_b.delete(f"/api/expenses/{exp_a_id}").status_code == 404
        print("[PASS] 7. Expenses read/update/delete isolation verified")

        # 8. Dashboard analytics isolation
        b_overview = client_b.get("/api/analytics/overview").json()
        assert b_overview["today_orders"] == 0
        assert b_overview["today_revenue"] == 0.0
        assert b_overview["today_expenses"] == 0.0
        assert b_overview["total_products"] == 1  # Only Beta Sugar
        assert b_overview["total_outstanding_udhar"] == 0.0
        assert client_b.get("/api/analytics/top-selling").json() == []
        weekly_b = client_b.get("/api/analytics/weekly").json()
        assert all(d["revenue"] == 0.0 and d["expenses"] == 0.0 for d in weekly_b)
        print("[PASS] 8. Analytics overview, weekly trend, and top-selling isolation verified")

        # 9. Voice command isolation (simulated text API)
        voice_a_rev = client_a.post("/api/voice/process", json={"text": "What is today's revenue?", "language": "en"})
        assert voice_a_rev.status_code == 200
        assert voice_a_rev.json()["execution_result"]["orders"] == 1
        assert voice_a_rev.json()["execution_result"]["revenue"] == 150.0

        voice_b_rev = client_b.post("/api/voice/process", json={"text": "What is today's revenue?", "language": "en"})
        assert voice_b_rev.status_code == 200
        assert voice_b_rev.json()["execution_result"]["orders"] == 0
        assert voice_b_rev.json()["execution_result"]["revenue"] == 0.0

        voice_b_stock = client_b.post("/api/voice/process", json={"text": f"Check stock for Alpha Rice {ts}", "language": "en"})
        assert voice_b_stock.status_code == 200
        assert voice_b_stock.json()["execution_result"] is None
        print("[PASS] 9. Voice assistant commands strictly isolated per authenticated user")

    print("\nALL MULTI-USER DATA ISOLATION SECURITY TESTS PASSED 100%!")


if __name__ == "__main__":
    run_isolation_tests()
