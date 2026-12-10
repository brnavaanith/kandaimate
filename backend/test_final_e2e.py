"""
KadaiMate - Final End-to-End Integration & Safety Verification Suite
Runs STRICTLY against isolated test database (DB_NAME=kadaimate_test_db).
Never touches development database kadaimate_db.
"""

import os
import sys
import time
import random
import datetime
import smtplib
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.database import DB_NAME, ensure_schema_migrations, get_db_cursor

assert DB_NAME != "kadaimate_db", (
    "SAFETY ABORT: Refusing to run mutating E2E tests against development database 'kadaimate_db'. "
    "Set DB_NAME=kadaimate_test_db."
)

from fastapi.testclient import TestClient
from backend.main import app
from backend.services import email_service
from backend.services.gemini_service import process_voice_command
from backend.utils.tts_formatter import format_quantity_for_speech, format_currency_for_speech


def run_final_e2e():
    ensure_schema_migrations()
    client = TestClient(app)

    # Mock SMTP so zero real emails are ever sent in automated tests
    sent_emails = []

    class MockSMTP:
        def __init__(self, host, port, timeout=10):
            pass
        def ehlo(self):
            return (250, b"OK")
        def starttls(self):
            return (220, b"Ready")
        def login(self, u, p):
            return (235, b"OK")
        def sendmail(self, frm, to, msg):
            sent_emails.append({"from": frm, "to": list(to), "msg": msg})
        def quit(self):
            pass

    orig_smtp = smtplib.SMTP
    orig_ssl = smtplib.SMTP_SSL
    orig_cfg = email_service.is_smtp_configured
    smtplib.SMTP = MockSMTP
    smtplib.SMTP_SSL = MockSMTP
    email_service.is_smtp_configured = lambda: True

    try:
        print("============================================================")
        print(f"KADAIMATE FINAL E2E SUITE (ISOLATED DB: {DB_NAME})")
        print("============================================================")

        # ------------------------------------------------------------------
        # A. AUTHENTICATION, PERSISTENT SESSIONS & PASSWORD RESET
        # ------------------------------------------------------------------
        rand = f"{int(time.time())}_{random.randint(1000, 9999)}"
        email = f"owner_{rand}@kiranamail.com"
        phone = f"98{random.randint(10000000, 99999999)}"
        pw = "KiranaPass#2026"

        # 1. Register + Welcome Email
        res_reg = client.post("/api/auth/register", json={
            "owner_name": f"Arun {rand}",
            "email": email,
            "phone": phone,
            "shop_name": f"Arun Kirana {rand}",
            "password": pw,
            "confirm_password": pw,
            "preferred_language": "ta",
        })
        assert res_reg.status_code == 200, res_reg.text
        time.sleep(0.25)
        assert any(e["to"] == [email] for e in sent_emails), "Welcome email not sent to new user"
        user_id = res_reg.json()["user"]["id"]
        username = res_reg.json()["user"]["username"]

        # Verify password is hashed (not plaintext)
        with get_db_cursor() as cur:
            cur.execute("SELECT password_hash FROM users WHERE id = %s;", (user_id,))
            pw_hash = cur.fetchone()["password_hash"]
            assert pw_hash.startswith("600000$") and pw not in pw_hash

        # 2. Invalid login rejected
        assert client.post("/api/auth/login", json={"username": email, "password": "wrong"}).status_code == 401

        # 3. Login + HttpOnly Cookie + Refresh + Browser Reopen
        res_login = client.post("/api/auth/login", json={"username": email, "password": pw})
        assert res_login.status_code == 200
        assert "km_session=" in res_login.headers.get("set-cookie", "")
        assert client.get("/api/auth/me").status_code == 200

        reopened = TestClient(app)
        reopened.cookies.set("km_session", client.cookies.get("km_session"))
        assert reopened.get("/api/auth/me").status_code == 200

        # 4. Logout & Revocation
        assert reopened.post("/api/auth/logout").status_code == 200
        assert reopened.get("/api/auth/me").status_code == 401

        # 5. Forgot Password & Token Reset (check DB token since live SMTP hides reset_link)
        res_fp = client.post("/api/auth/forgot-password", json={"email": email})
        assert res_fp.status_code == 200
        assert res_fp.json().get("reset_link") is None  # Never leak link when SMTP is live
        with get_db_cursor() as cur:
            cur.execute("SELECT reset_token FROM password_resets WHERE user_id = %s AND is_used = FALSE ORDER BY id DESC LIMIT 1;", (user_id,))
            reset_tok = cur.fetchone()["reset_token"]
        new_pw = "KiranaNew#2026"
        assert client.post("/api/auth/reset-password", json={"token": "invalid_tok_12345", "new_password": new_pw, "confirm_password": new_pw}).status_code == 400
        assert client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": new_pw, "confirm_password": new_pw}).status_code == 200
        assert client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": new_pw, "confirm_password": new_pw}).status_code == 400  # Single-use
        assert client.post("/api/auth/login", json={"username": email, "password": new_pw}).status_code == 200
        print("[PASS] A. Authentication, Persistent Sessions, Welcome Email & Password Reset")

        # ------------------------------------------------------------------
        # B. MULTILINGUAL VOICE ASSISTANT (ALL 6 LANGUAGES + NEW CASES)
        # ------------------------------------------------------------------
        voice_cases = [
            # Required examples
            ("Add 5 kg rice to stock", "en", "ADD_STOCK", 5.0, "kg", None),
            ("Sell 250 grams of sugar for 15 rupees", "en", "RECORD_SALE", 250.0, "gm", 15.0),
            ("Add 1.5 litres of oil to stock", "en", "ADD_STOCK", 1.5, "ltr", None),
            ("Sell 2 packets biscuits at ₹45 each", "en", "RECORD_SALE", 2.0, "packet", 90.0),
            ("Add 10 items soap at ₹12 each to stock", "en", "ADD_STOCK", 10.0, "pcs", 120.0),
            ("Correct the quantity from 5 to 8", "en", "CORRECT_QUANTITY", 8.0, None, None),
            # Mixed-language code-switching
            ("5 kg அரிசி 250 rs sold", "ta", "RECORD_SALE", 5.0, "kg", 250.0),
            ("2 packets sugar ₹90 में बेचा", "hi", "RECORD_SALE", 2.0, "packet", 90.0),
            ("1.5 ltr నూనె stock add", "te", "ADD_STOCK", 1.5, "ltr", None),
            ("500 ml പാൽ 30 rupees sold", "ml", "RECORD_SALE", 500.0, "ml", 30.0),
            ("3 kg ಅಕ್ಕಿ 180 rs bill", "kn", "RECORD_SALE", 3.0, "kg", 180.0),
            # Ambiguous commands (must ask clarification, never guess)
            ("Add rice to stock", "en", "CLARIFICATION_NEEDED", None, None, None),
            ("Sold sugar for 50 rupees", "en", "CLARIFICATION_NEEDED", None, None, None),
        ]
        for text, lang, exp_act, exp_qty, exp_unit, exp_amt in voice_cases:
            res = process_voice_command(text, lang)
            assert res["detected_action"] == exp_act, f"Voice action mismatch for {text!r}: {res}"
            ent = res["parsed_entities"]
            if exp_qty is not None:
                assert ent.get("quantity") == exp_qty, f"Qty mismatch for {text!r}: {ent}"
            if exp_unit is not None:
                assert ent.get("unit") == exp_unit, f"Unit mismatch for {text!r}: {ent}"
            if exp_amt is not None:
                assert ent.get("total_amount") == exp_amt, f"Amount mismatch for {text!r}: {ent}"

        # Natural TTS checks
        assert format_quantity_for_speech(2, "kg", "en") == "two kilograms"
        assert format_currency_for_speech(45.50, "en") == "forty five rupees and fifty paise"
        print("[PASS] B. Multilingual Voice Assistant (6 languages, multiplication, corrections, mixed-lang, ambiguity)")

        # ------------------------------------------------------------------
        # C. BUSINESS FUNCTIONALITY & DASHBOARD UPDATES
        # ------------------------------------------------------------------
        # Empty dashboard check before transactions
        with get_db_cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM sales;")
            initial_sales = cur.fetchone()["c"]

        # Create product
        p_res = client.post("/api/inventory", json={
            "name": f"Test Rice {rand}",
            "category": "Grains",
            "unit": "kg",
            "cost_price": "40.00",
            "selling_price": "55.00",
            "current_stock": "20.000",
            "min_stock_level": "5.000",
        })
        assert p_res.status_code == 201, p_res.text
        prod_id = p_res.json()["id"]

        # Adjust stock (+5 kg)
        adj_res = client.post(f"/api/inventory/{prod_id}/adjust", json={"quantity_change": "5.000", "change_type": "PURCHASE"})
        assert adj_res.status_code == 200
        assert Decimal(str(adj_res.json()["current_stock"])) == Decimal("25.000")

        # Create customer + Udhar sale + payment
        c_res = client.post("/api/customers", json={"name": f"Raju {rand}", "phone": f"91{random.randint(10000000,99999999)}", "credit_limit": "2000.00"})
        assert c_res.status_code == 201
        cust_id = c_res.json()["id"]

        s_res = client.post("/api/sales", json={
            "customer_id": cust_id,
            "payment_method": "UDHAR",
            "items": [{"product_id": prod_id, "product_name": f"Test Rice {rand}", "quantity": "2.000", "unit_price": "55.00"}],
        })
        assert s_res.status_code == 201, s_res.text
        assert Decimal(str(s_res.json()["total_amount"])) == Decimal("110.00")

        # Verify stock deducted to 23.000
        p_after = client.get(f"/api/inventory/{prod_id}").json()
        assert Decimal(str(p_after["current_stock"])) == Decimal("23.000")

        # Record customer payment
        pay_res = client.post(f"/api/customers/{cust_id}/transactions", json={"customer_id": cust_id, "type": "PAYMENT", "amount": "50.00", "payment_mode": "CASH"})
        assert pay_res.status_code == 201
        assert Decimal(str(client.get(f"/api/customers/{cust_id}").json()["current_balance"])) == Decimal("60.00")

        # Record expense
        e_res = client.post("/api/expenses", json={"title": "Shop Power", "category": "Electricity", "amount": "120.00", "payment_method": "CASH", "expense_date": datetime.date.today().isoformat()})
        assert e_res.status_code == 201

        # Verify analytics updated
        ov = client.get("/api/analytics/overview").json()
        assert ov["today_orders"] >= 1
        assert ov["today_revenue"] >= 110.0
        assert ov["today_expenses"] >= 120.0
        assert len(client.get("/api/analytics/weekly").json()) == 7

        # Delete product
        assert client.delete(f"/api/inventory/{prod_id}").status_code == 200
        print("[PASS] C. Business Functionality (Inventory, Stock Movements, Sales, Khata, Expenses, Analytics)")

        print("\n============================================================")
        print("FINAL E2E VERIFICATION SUITE PASSED 100%!")
        print("============================================================")
    finally:
        smtplib.SMTP = orig_smtp
        smtplib.SMTP_SSL = orig_ssl
        email_service.is_smtp_configured = orig_cfg


if __name__ == "__main__":
    run_final_e2e()
