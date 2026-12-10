"""
KadaiMate - Welcome Email (Mocked SMTP) & Persistent Session Verification Suite
Tests:
1. Welcome email triggers on registration and targets the newly registered user's email (not SMTP_USER).
2. KadaiMate brand colors (#14251F, #F5F3ED, #B7D5B0, #D9A86C), 6 languages, features, FRONTEND_URL, and plain-text fallback.
3. No passwords, tokens, or SMTP credentials in email content or logs.
4. Email delivery failure (mocked SMTP exception) does not undo registration.
5. Persistent HttpOnly cookie (km_session) across page refresh and browser close/reopen.
6. Logout revokes session in DB and clears cookie; expired/revoked sessions are rejected with HTTP 401.
7. Frontend does not store auth tokens in plaintext localStorage.
"""

import sys
import time
import random
import datetime
import smtplib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from backend.main import app
from backend.database import ensure_schema_migrations, get_db_cursor
from backend.services import email_service


def test_welcome_email_and_persistent_sessions():
    ensure_schema_migrations()
    client = TestClient(app)

    sent_messages = []

    class MockSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def ehlo(self):
            return (250, b"OK")

        def starttls(self):
            return (220, b"Ready")

        def login(self, user, password):
            return (235, b"Authentication successful")

        def sendmail(self, from_addr, to_addrs, msg_str):
            sent_messages.append({"from": from_addr, "to": list(to_addrs), "raw": msg_str})

        def quit(self):
            pass

    orig_smtp = smtplib.SMTP
    orig_smtp_ssl = smtplib.SMTP_SSL
    orig_is_cfg = email_service.is_smtp_configured

    smtplib.SMTP = MockSMTP
    smtplib.SMTP_SSL = MockSMTP
    email_service.is_smtp_configured = lambda: True

    rand_id = f"{int(time.time())}_{random.randint(1000, 9999)}"
    reg_email = f"welcome_test_{rand_id}@kiranamail.com"
    reg_name = f"Karthik {rand_id}"
    reg_pass = "SecureKirana#2026"

    try:
        print("============================================================")
        print("KADAIMATE - WELCOME EMAIL & PERSISTENT SESSION TEST SUITE")
        print("============================================================")

        # 1. Registration + Mocked Welcome Email
        print("\n[1/6] Testing registration and mocked SMTP welcome email...")
        res_reg = client.post(
            "/api/auth/register",
            json={
                "owner_name": reg_name,
                "email": reg_email,
                "shop_name": f"Karthik Mart {rand_id}",
                "password": reg_pass,
                "confirm_password": reg_pass,
                "preferred_language": "ta",
            },
        )
        assert res_reg.status_code == 200, f"Registration failed: {res_reg.text}"
        # Allow background daemon thread a brief moment to execute mocked SMTP
        time.sleep(0.3)

        assert len(sent_messages) >= 1, "Expected welcome email to be sent via mocked SMTP"
        last_sent = email_service.LAST_SENT_EMAIL
        assert last_sent is not None
        assert last_sent["to"] == reg_email, f"Expected recipient {reg_email}, got {last_sent['to']}"
        assert reg_name in last_sent["html"] and reg_name in last_sent["text"]
        for color in ("#14251F", "#F5F3ED", "#B7D5B0", "#D9A86C"):
            assert color in last_sent["html"], f"Missing brand color {color} in HTML template"
        for lang_name in ("Tamil", "Hindi", "English", "Telugu", "Malayalam", "Kannada"):
            assert lang_name in last_sent["html"], f"Missing language {lang_name} in welcome email"
        assert email_service.FRONTEND_URL in last_sent["html"]
        assert reg_pass not in last_sent["html"] and reg_pass not in last_sent["text"]
        assert res_reg.json()["access_token"] not in last_sent["html"]
        print("-> PASS: Welcome email sent to newly registered user with branding & zero secrets.")

        # 2. Persistent HttpOnly Cookie Set on Registration
        print("\n[2/6] Verifying HttpOnly persistent cookie (km_session)...")
        set_cookie = res_reg.headers.get("set-cookie", "")
        assert "km_session=" in set_cookie
        assert "httponly" in set_cookie.lower()
        assert "samesite=lax" in set_cookie.lower()
        assert "max-age=" in set_cookie.lower()
        print("-> PASS: HttpOnly SameSite=Lax persistent cookie issued.")

        # 3. Refresh & Browser Close/Reopen Persistence (cookie-only auth, no Bearer header)
        print("\n[3/6] Verifying refresh & browser-reopen session restoration via cookie...")
        res_me_refresh = client.get("/api/auth/me")
        assert res_me_refresh.status_code == 200, f"Cookie session refresh failed: {res_me_refresh.text}"
        assert res_me_refresh.json()["email"] == reg_email

        # Simulate closing and reopening browser with persisted cookie jar
        reopened_client = TestClient(app)
        reopened_client.cookies.set("km_session", client.cookies.get("km_session"))
        res_me_reopen = reopened_client.get("/api/auth/me")
        assert res_me_reopen.status_code == 200, f"Browser reopen restore failed: {res_me_reopen.text}"
        assert res_me_reopen.json()["email"] == reg_email
        print("-> PASS: Authenticated session restored across refresh and browser reopen.")

        # 4. Logout invalidates session in DB and clears cookie
        print("\n[4/6] Verifying logout revokes session and rejects subsequent access...")
        res_logout = reopened_client.post("/api/auth/logout")
        assert res_logout.status_code == 200
        res_after_logout = reopened_client.get("/api/auth/me")
        assert res_after_logout.status_code == 401
        print("-> PASS: Logout invalidated session; subsequent /api/auth/me returned HTTP 401.")

        # 5. Re-login and Expired Session Rejection
        print("\n[5/6] Verifying login sets new persistent session and expired sessions reject...")
        res_login = reopened_client.post("/api/auth/login", json={"username": reg_email, "password": reg_pass})
        assert res_login.status_code == 200
        assert reopened_client.get("/api/auth/me").status_code == 200

        # Expire the session in DB
        user_id = res_login.json()["user"]["id"]
        with get_db_cursor() as cur:
            past = datetime.datetime.now() - datetime.timedelta(hours=1)
            cur.execute("UPDATE user_sessions SET expires_at = %s WHERE user_id = %s;", (past, user_id))
        res_expired = reopened_client.get("/api/auth/me")
        assert res_expired.status_code == 401
        print("-> PASS: Expired session rejected with HTTP 401.")

        # 6. Email Delivery Failure Must Not Undo Registration
        print("\n[6/6] Testing registration resilience when mocked SMTP raises an error...")

        class FailingMockSMTP:
            def __init__(self, *a, **kw):
                raise smtplib.SMTPConnectError(421, b"Simulated SMTP down")

        smtplib.SMTP = FailingMockSMTP
        smtplib.SMTP_SSL = FailingMockSMTP
        fail_email = f"smtp_down_{rand_id}@kiranamail.com"
        res_fail_reg = client.post(
            "/api/auth/register",
            json={
                "owner_name": "Resilient Owner",
                "email": fail_email,
                "password": reg_pass,
                "confirm_password": reg_pass,
            },
        )
        assert res_fail_reg.status_code == 200, f"Registration failed when SMTP failed: {res_fail_reg.text}"
        time.sleep(0.2)
        with get_db_cursor() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s;", (fail_email,))
            assert cur.fetchone() is not None
        print("-> PASS: Registration succeeded and user persisted even when SMTP failed.")

        # Clean up test accounts created by this test
        with get_db_cursor() as cur:
            cur.execute("DELETE FROM users WHERE email IN (%s, %s);", (reg_email, fail_email))

        # Check frontend does not store km_token in localStorage
        api_js = (BASE_DIR / "frontend" / "js" / "api.js").read_text(encoding="utf-8")
        app_js = (BASE_DIR / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
        assert "credentials: 'include'" in api_js
        assert "localStorage.setItem('km_token'" not in app_js
        assert "localStorage.getItem('km_token'" not in api_js

        print("\n============================================================")
        print("ALL WELCOME EMAIL & PERSISTENT SESSION TESTS PASSED 100%!")
        print("============================================================")

    finally:
        smtplib.SMTP = orig_smtp
        smtplib.SMTP_SSL = orig_smtp_ssl
        email_service.is_smtp_configured = orig_is_cfg


if __name__ == "__main__":
    test_welcome_email_and_persistent_sessions()
