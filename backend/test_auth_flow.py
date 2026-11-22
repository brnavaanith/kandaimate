"""
KadaiMate - Authentication and Protected Route Verification Test
"""

import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def test_auth_workflow():
    print("==================================================")
    print("KADAIMATE - AUTHENTICATION & SECURITY VERIFICATION")
    print("==================================================")

    # 1. Test Demo Login
    print("\n[1/4] Testing Demo Login (demo / demo123) ...")
    res = client.post("/api/auth/login", json={"username": "demo", "password": "demo123"})
    assert res.status_code == 200, f"Demo login failed: {res.text}"
    auth_data = res.json()
    assert "access_token" in auth_data
    assert auth_data["user"]["username"] == "demo"
    assert auth_data["user"]["shop_name"] == "Murugan Kirana Store"
    demo_token = auth_data["access_token"]
    print("-> PASS: Demo login successful. Token issued.")

    # 2. Test Protected Profile Route with Token
    print("\n[2/4] Testing Protected Profile Route /api/auth/me ...")
    res_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {demo_token}"})
    assert res_me.status_code == 200
    assert res_me.json()["owner_name"] == "Murugan K"
    print("-> PASS: Protected /api/auth/me authenticated successfully.")

    # 3. Test Invalid Password
    print("\n[3/4] Testing Invalid Credentials Rejection ...")
    res_invalid = client.post("/api/auth/login", json={"username": "demo", "password": "wrongpassword"})
    assert res_invalid.status_code == 401
    print("-> PASS: Rejected invalid credentials with HTTP 401.")

    # 4. Verify Static Frontend Auth HTML contains Auth View & Demo button
    print("\n[4/4] Testing Frontend Auth View in index.html ...")
    res_html = client.get("/")
    assert res_html.status_code == 200
    assert 'id="auth-view"' in res_html.text
    assert '1-Click Demo Login' in res_html.text
    assert 'id="auth-login-form"' in res_html.text
    assert 'id="auth-register-form"' in res_html.text
    print("-> PASS: Frontend contains complete auth view with login and register forms.")

    print("\n==================================================")
    print("ALL AUTHENTICATION CHECKS PASSED WITH ZERO ERRORS!")
    print("==================================================")

if __name__ == "__main__":
    test_auth_workflow()
