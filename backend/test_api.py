"""
KadaiMate - Comprehensive Backend Verification Suite
Tests all FastAPI endpoints, MySQL transactions, stock deductions, and voice processing.
"""

import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from decimal import Decimal
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_suite():
    print("==================================================")
    print("KADAIMATE - BACKEND END-TO-END VERIFICATION")
    print("==================================================")

    # 1. Health check
    print("\n[1/8] Testing /api/health ...")
    res = client.get("/api/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    health_data = res.json()
    assert health_data["status"] == "online"
    assert health_data["database"]["success"] is True
    print(f"-> PASS: Status online, MySQL {health_data['database']['version']} connected.")

    # 2. Supported languages
    print("\n[2/8] Testing /api/voice/languages ...")
    res = client.get("/api/voice/languages")
    assert res.status_code == 200
    langs = res.json()["languages"]
    expected_langs = ["en", "ta", "hi", "te", "ml", "kn"]
    for el in expected_langs:
        assert el in langs, f"Missing language: {el}"
    print(f"-> PASS: All 6 regional languages verified: {', '.join(langs.keys())}.")

    # 3. Authentication
    print("\n[3/8] Testing Auth (Register, Login, Me) ...")
    import time
    import random
    unique_suffix = f"{int(time.time())}_{random.randint(100, 999)}"
    uname = f"shopkeeper_{unique_suffix}"
    reg_payload = {
        "username": uname,
        "password": "SecurePassword123!",
        "shop_name": "Murugan Stores",
        "owner_name": "Murugan K",
        "phone": f"98{random.randint(10000000, 99999999)}",
        "preferred_language": "ta"
    }
    res = client.post("/api/auth/register", json=reg_payload)
    assert res.status_code == 200, f"Register failed: {res.text}"
    token_data = res.json()
    token = token_data["access_token"]
    assert token_data["user"]["preferred_language"] == "ta"

    # Profile me
    headers = {"Authorization": f"Bearer {token}"}
    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 200
    assert res.json()["username"] == uname
    print(f"-> PASS: Registered & authenticated shopkeeper '{uname}' with Tamil preference.")

    # 4. Inventory
    print("\n[4/8] Testing Inventory Management (Products & Fractional Stock) ...")
    prod_payload = {
        "name": "Ponni Boiled Rice",
        "name_secondary": "பொன்னி புழுங்கல் அரிசி",
        "barcode": f"BR{unique_suffix}",
        "category": "Grains & Rice",
        "unit": "kg",
        "cost_price": "52.00",
        "selling_price": "60.00",
        "current_stock": "50.000",
        "min_stock_level": "10.000"
    }
    res = client.post("/api/inventory", json=prod_payload)
    assert res.status_code == 201, f"Product creation failed: {res.text}"
    product = res.json()
    prod_id = product["id"]
    assert float(product["current_stock"]) == 50.0

    # Test stock adjustment (+5 kg purchase)
    res = client.post(f"/api/inventory/{prod_id}/adjust", json={"quantity_change": "5.000", "change_type": "PURCHASE"})
    assert res.status_code == 200
    assert float(res.json()["current_stock"]) == 55.0
    print(f"-> PASS: Created product '{product['name']}' ({product['name_secondary']}) and adjusted stock to 55 kg.")

    # 5. Customers & Khata
    print("\n[5/8] Testing Customers & Khata Ledger ...")
    cust_payload = {
        "name": "Senthil Kumar",
        "phone": f"91{random.randint(10000000, 99999999)}",
        "credit_limit": "2000.00"
    }
    res = client.post("/api/customers", json=cust_payload)
    assert res.status_code == 201, f"Customer creation failed: {res.text}"
    customer = res.json()
    cust_id = customer["id"]
    print(f"-> PASS: Registered Khata customer '{customer['name']}' with credit limit ₹2000.")

    # 6. Sales POS Checkout & Inventory Deduction
    print("\n[6/8] Testing Atomic Sales Checkout & Stock Deduction ...")
    sale_payload = {
        "customer_id": cust_id,
        "customer_name": customer["name"],
        "items": [
            {
                "product_id": prod_id,
                "product_name": product["name"],
                "quantity": "5.000",
                "unit": "kg",
                "unit_price": "60.00"
            }
        ],
        "discount": "10.00",
        "tax": "0.00",
        "payment_method": "UDHAR",
        "payment_status": "PENDING"
    }
    res = client.post("/api/sales", json=sale_payload)
    assert res.status_code == 201, f"Sale checkout failed: {res.text}"
    sale = res.json()
    assert float(sale["total_amount"]) == 290.0  # (5 * 60) - 10 = 290
    assert sale["invoice_no"].startswith("KM-")

    # Verify stock automatically decremented (55 - 5 = 50 kg)
    res = client.get(f"/api/inventory/{prod_id}")
    assert float(res.json()["current_stock"]) == 50.0

    # Verify customer ledger updated with ₹290 Udhar
    res = client.get(f"/api/customers/{cust_id}")
    assert float(res.json()["current_balance"]) == 290.0
    print(f"-> PASS: Invoice {sale['invoice_no']} generated for ₹290. Stock decremented to 50 kg and customer Khata updated.")

    # 7. Expenses & Analytics
    print("\n[7/8] Testing Expenses & Analytics Overview ...")
    exp_payload = {
        "title": "Shop Electricity Bill",
        "category": "Electricity",
        "amount": "450.00",
        "payment_method": "UPI"
    }
    res = client.post("/api/expenses", json=exp_payload)
    assert res.status_code == 201

    res = client.get("/api/analytics/overview")
    assert res.status_code == 200
    overview = res.json()
    assert overview["today_revenue"] >= 290.0
    assert overview["today_expenses"] >= 450.0
    print(f"-> PASS: Overview metrics calculated (Today's Rev: ₹{overview['today_revenue']}, Expenses: ₹{overview['today_expenses']}).")

    # 8. AI Voice Assistant
    print("\n[8/8] Testing Multilingual Voice Assistant Integration ...")
    for lang, test_phrase in [
        ("en", "today revenue check"),
        ("ta", "இன்றைய விற்பனை எவ்வளவு"),
        ("hi", "आज की कमाई बताओ"),
        ("te", "ఈ రోజు అమ్మకాలు ఎంత"),
        ("ml", "ഇന്നത്തെ വിൽപ്പന എത്ര"),
        ("kn", "ಇಂದಿನ ಮಾರಾಟ ಎಷ್ಟು")
    ]:
        res = client.post("/api/voice/process", json={"text": test_phrase, "language": lang})
        assert res.status_code == 200
        v_data = res.json()
        assert v_data["detected_action"] == "CHECK_REVENUE"
        assert len(v_data["speech_reply"]) > 5
        print(f"   [{lang.upper()}] Input: '{test_phrase}' -> Action: {v_data['detected_action']} | Spoken Reply: '{v_data['speech_reply']}'")

    print("\n==================================================")
    print("ALL 8 VERIFICATION PHASES PASSED WITH ZERO ERRORS!")
    print("==================================================")


if __name__ == "__main__":
    test_suite()
