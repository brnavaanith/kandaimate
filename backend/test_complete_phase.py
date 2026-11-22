"""
KadaiMate - Complete Development Phase Verification Test Suite
Tests every major requirement:
1. User Registration with Full Name, Email, Password, Confirm Password
2. Direct Login without OTP / Email Verification
3. Duplicate Email Rejection & Validation
4. Automatic Welcome Email Triggering
5. Multi-Identifier Login (Email, Username, Mobile Phone)
6. Demo Login Persistence (demo / demo123)
7. Protected Dashboard Routes
8. Secure Forgot Password & Password Reset Workflow (Token creation, expiration, one-time use)
9. Multilingual AI Voice Assistant across ALL 6 Languages Independently (Tamil, Hindi, English, Telugu, Malayalam, Kannada)
10. Ambiguity Detection & Clarification Prompts (Preventing invalid DB writes)
"""

import sys
import random
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from backend.main import app
from backend.services.email_service import LAST_SENT_EMAIL
from backend.database import get_db_cursor

client = TestClient(app)


def test_authentication_and_recovery():
    print("\n==================================================")
    print("TEST SUITE 1: AUTHENTICATION, REGISTRATION & PASSWORD RECOVERY")
    print("==================================================")

    rand = random.randint(100000, 999999)
    test_name = f"Murugavel {rand}"
    test_email = f"merchant_{rand}@kiranamail.com"
    test_phone = f"97{random.randint(10000000, 99999999)}"
    test_shop = f"Murugavel Traders {rand}"
    test_password = f"P@ssword_{rand}"

    # 1. Registration Validation: Password Mismatch
    print("\n[1/12] Testing registration with mismatched passwords...")
    res_mismatch = client.post("/api/auth/register", json={
        "owner_name": test_name,
        "email": test_email,
        "password": test_password,
        "confirm_password": "different_password_123",
        "shop_name": test_shop
    })
    assert res_mismatch.status_code == 400
    assert "do not match" in res_mismatch.json()["detail"]
    print("-> PASS: Password mismatch correctly rejected with HTTP 400.")

    # 2. Registration Validation: Invalid Email
    print("\n[2/12] Testing registration with invalid email format...")
    res_bad_email = client.post("/api/auth/register", json={
        "owner_name": test_name,
        "email": "not-a-valid-email",
        "password": test_password,
        "confirm_password": test_password
    })
    assert res_bad_email.status_code == 400
    assert "valid email" in res_bad_email.json()["detail"]
    print("-> PASS: Invalid email format correctly rejected with HTTP 400.")

    # 3. Successful Registration (Direct Login, No OTP required)
    print(f"\n[3/12] Registering merchant '{test_name}' ({test_email})...")
    res_reg = client.post("/api/auth/register", json={
        "owner_name": test_name,
        "email": test_email,
        "phone": test_phone,
        "password": test_password,
        "confirm_password": test_password,
        "shop_name": test_shop,
        "preferred_language": "ta"
    })
    assert res_reg.status_code == 200, f"Registration failed: {res_reg.text}"
    reg_data = res_reg.json()
    assert "access_token" in reg_data
    assert reg_data["user"]["email"] == test_email
    assert reg_data["user"]["owner_name"] == test_name
    registered_username = reg_data["user"]["username"]
    token = reg_data["access_token"]
    print(f"-> PASS: Merchant registered successfully. Immediate token issued for '{registered_username}'.")

    # 4. Automatic Welcome Email Verification
    print("\n[4/12] Verifying automatic Welcome Email dispatch...")
    from backend.services import email_service
    assert email_service.LAST_SENT_EMAIL is not None
    assert email_service.LAST_SENT_EMAIL["to"] == test_email
    assert "Welcome to KadaiMate" in email_service.LAST_SENT_EMAIL["subject"]
    print(f"-> PASS: Welcome email dispatched to '{test_email}'. Subject: '{email_service.LAST_SENT_EMAIL['subject']}'.")

    # 5. Duplicate Email Registration Rejection
    print("\n[5/12] Testing rejection of duplicate email registration...")
    res_dup = client.post("/api/auth/register", json={
        "owner_name": "Another Owner",
        "email": test_email,
        "password": "another_password_123",
        "confirm_password": "another_password_123"
    })
    assert res_dup.status_code == 400
    assert "already exists" in res_dup.json()["detail"]
    print("-> PASS: Duplicate email registration rejected with HTTP 400.")

    # 6. Login using Registered Email
    print(f"\n[6/12] Logging in using Email '{test_email}'...")
    res_email_login = client.post("/api/auth/login", json={"username": test_email, "password": test_password})
    assert res_email_login.status_code == 200
    assert res_email_login.json()["user"]["email"] == test_email
    print("-> PASS: Direct login with email succeeded.")

    # 7. Login using Generated Username
    print(f"\n[7/12] Logging in using Username '{registered_username}'...")
    res_user_login = client.post("/api/auth/login", json={"username": registered_username, "password": test_password})
    assert res_user_login.status_code == 200
    assert res_user_login.json()["user"]["username"] == registered_username
    print("-> PASS: Login with username succeeded.")

    # 8. Login using Mobile Phone Number
    print(f"\n[8/12] Logging in using Mobile Phone '{test_phone}'...")
    res_phone_login = client.post("/api/auth/login", json={"username": test_phone, "password": test_password})
    assert res_phone_login.status_code == 200
    assert res_phone_login.json()["user"]["phone"] == test_phone
    print("-> PASS: Login with mobile phone succeeded.")

    # 9. Protected Dashboard Profile Access
    print("\n[9/12] Testing protected /api/auth/me endpoint...")
    res_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res_me.status_code == 200
    assert res_me.json()["email"] == test_email
    res_unauth = client.get("/api/auth/me")
    assert res_unauth.status_code in (401, 403)
    print("-> PASS: Protected route authenticated with token, rejected without token.")

    # 10. Demo Account Persistence
    print("\n[10/12] Verifying Demo Login (demo / demo123)...")
    res_demo = client.post("/api/auth/login", json={"username": "demo", "password": "demo123"})
    assert res_demo.status_code == 200
    assert res_demo.json()["user"]["username"] == "demo"
    assert res_demo.json()["user"]["shop_name"] == "Murugan Kirana Store"
    print("-> PASS: Demo account login preserved and fully operational.")

    # 11. Forgot Password Flow
    print(f"\n[11/12] Requesting Password Reset link for '{test_email}'...")
    res_forgot = client.post("/api/auth/forgot-password", json={"email": test_email})
    assert res_forgot.status_code == 200
    forgot_data = res_forgot.json()
    assert forgot_data["success"] is True
    assert "reset_link" in forgot_data
    reset_url = forgot_data["reset_link"]
    reset_token = reset_url.split("token=")[1]
    print(f"-> PASS: Reset token generated. Reset email sent with link: {reset_url}")

    # 12. Password Reset Flow (Token Validation, Expiration & Single-Use)
    print("\n[12/12] Executing Password Reset with token...")
    new_test_password = f"NewP@ssword_{rand}_Updated"

    # 12a. Mismatched confirm password on reset
    res_bad_reset = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": new_test_password,
        "confirm_password": "different_pw"
    })
    assert res_bad_reset.status_code == 400
    assert "do not match" in res_bad_reset.json()["detail"]

    # 12b. Successful Reset
    res_reset = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": new_test_password,
        "confirm_password": new_test_password
    })
    assert res_reset.status_code == 200
    assert res_reset.json()["success"] is True
    print("-> PASS: Password reset completed successfully.")

    # 12c. Verify old password no longer works
    res_old_login = client.post("/api/auth/login", json={"username": test_email, "password": test_password})
    assert res_old_login.status_code == 401
    print("-> PASS: Old password rejected with HTTP 401.")

    # 12d. Verify new password works
    res_new_login = client.post("/api/auth/login", json={"username": test_email, "password": new_test_password})
    assert res_new_login.status_code == 200
    print("-> PASS: Login with new password succeeded.")

    # 12e. Verify token cannot be reused
    res_reuse = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": "another_new_password_123",
        "confirm_password": "another_new_password_123"
    })
    assert res_reuse.status_code == 400
    assert "already been used" in res_reuse.json()["detail"]
    print("-> PASS: Reused token rejected with HTTP 400.")

    # 12f. Verify expired token rejection
    with get_db_cursor() as cursor:
        expired_token = f"expired_test_token_{rand}"
        past_time = datetime.datetime.now() - datetime.timedelta(hours=1)
        cursor.execute(
            "INSERT INTO password_resets (user_id, email, reset_token, expires_at, is_used) VALUES (%s, %s, %s, %s, FALSE);",
            (res_new_login.json()["user"]["id"], test_email, expired_token, past_time)
        )
    res_expired = client.post("/api/auth/reset-password", json={
        "token": expired_token,
        "new_password": "password_after_expiry_123",
        "confirm_password": "password_after_expiry_123"
    })
    assert res_expired.status_code == 400
    assert "expired" in res_expired.json()["detail"]
    print("-> PASS: Expired token rejected with HTTP 400.")

    print("\n-> All 12 Authentication, Registration & Recovery tests PASSED!")


def test_multilingual_voice_all_six_languages():
    print("\n==================================================")
    print("TEST SUITE 2: MULTILINGUAL VOICE ASSISTANT (ALL 6 LANGUAGES)")
    print("==================================================")

    test_matrix = {
        "Tamil (தமிழ்)": [
            {"text": "5 கிலோ அரிசி 250 ரூபாய்க்கு விற்றேன்", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "250 ரூபாய்க்கு 5 கிலோ அரிசி விற்றேன்", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "ஒன்றரை கிலோ அரிசி 75 ரூபாய்க்கு விற்றேன்", "action": "RECORD_SALE", "qty": 1.5, "amount": 75.0},
            {"text": "10 பால் பாக்கெட்டுகள் ஸ்டாக்கில் சேர்", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "பத்து பாக்கெட் பால் ஸ்டாக்கில் சேர்", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "அரிசி இருப்பு எவ்வளவு இருக்கு", "action": "CHECK_STOCK"},
            {"text": "இன்றைய விற்பனை வசூல் எவ்வளவு", "action": "CHECK_REVENUE"},
            {"text": "இன்னைக்கு கல்லா கலெக்ஷன் எவ்வளவு", "action": "CHECK_REVENUE"},
            {"text": "இரண்டாயிரம் ரூபாய் கடை வாடகை செலவு", "action": "RECORD_EXPENSE", "amount": 2000.0},
            {"text": "கார்த்திக் 350 ரூபாய் உதார் கடன்", "action": "ADD_CUSTOMER_CREDIT", "amount": 350.0},
            {"text": "அரிசி விற்றேன்", "action": "CLARIFICATION_NEEDED"},
        ],
        "Hindi (हिन्दी)": [
            {"text": "5 किलो चावल 250 रुपये में बेचा", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "250 रुपये में 5 किलो चावल बेचा", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "डेढ़ किलो चावल 75 रुपये में बेचा", "action": "RECORD_SALE", "qty": 1.5, "amount": 75.0},
            {"text": "स्टॉक में 10 दूध के पैकेट जोड़ो", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "दस पैकेट दूध स्टॉक में जोड़ो", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "चीनी का स्टॉक चेक करो", "action": "CHECK_STOCK"},
            {"text": "आज की कुल बिक्री और कमाई बताओ", "action": "CHECK_REVENUE"},
            {"text": "आज का गल्ला कितना है", "action": "CHECK_REVENUE"},
            {"text": "दुकान का बिजली बिल 500 रुपये खर्च", "action": "RECORD_EXPENSE", "amount": 500.0},
            {"text": "रमेश का 400 रुपये उधार लिखो", "action": "ADD_CUSTOMER_CREDIT", "amount": 400.0},
            {"text": "चावल बेचा", "action": "CLARIFICATION_NEEDED"},
        ],
        "English": [
            {"text": "Record 5 kg rice sold for 250 rupees", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "Sold for 250 rupees 5 kg rice", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "Add 10 packets milk to stock", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "Check stock of sugar", "action": "CHECK_STOCK"},
            {"text": "Check today's sales and revenue", "action": "CHECK_REVENUE"},
            {"text": "Record 1500 rupees electricity expense", "action": "RECORD_EXPENSE", "amount": 1500.0},
            {"text": "Customer took 500 rupees udhar", "action": "ADD_CUSTOMER_CREDIT", "amount": 500.0},
            {"text": "sold rice", "action": "CLARIFICATION_NEEDED"},
        ],
        "Telugu (తెలుగు)": [
            {"text": "5 కిలోల బియ్యం 250 రూపాయలకు అమ్మాను", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "250 రూపాయలకు 5 కిలోల బియ్యం అమ్మాను", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "పది ప్యాకెట్లు పాలు నిల్వ చేర్చు", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "చక్కెర సరుకు ఎంత ఉంది స్టాక్", "action": "CHECK_STOCK"},
            {"text": "ఈ రోజు అమ్మకాలు ఎంత ఆదాయం", "action": "CHECK_REVENUE"},
            {"text": "ఈ రోజు గల్లా ఎంత", "action": "CHECK_REVENUE"},
            {"text": "షాప్ అద్దె 1500 రూపాయలు ఖర్చు", "action": "RECORD_EXPENSE", "amount": 1500.0},
            {"text": "సురేష్ 600 రూపాయలు అప్పు బాకీ", "action": "ADD_CUSTOMER_CREDIT", "amount": 600.0},
            {"text": "బియ్యం అమ్మాను", "action": "CLARIFICATION_NEEDED"},
        ],
        "Malayalam (മലയാളം)": [
            {"text": "5 കിലോ അരി 250 രൂപയ്ക്ക് വിറ്റു", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "250 രൂപയ്ക്ക് 5 കിലോ അരി വിറ്റു", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "പത്ത് പാക്കറ്റ് പാൽ സ്റ്റോക്കിൽ ചേർക്കൂ", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "പഞ്ചസാര സാധനം എത്രയുണ്ട് സ്റ്റോക്ക്", "action": "CHECK_STOCK"},
            {"text": "ഇന്നത്തെ ആകെ വിൽപ്പന വരുമാനം എത്ര", "action": "CHECK_REVENUE"},
            {"text": "ഇന്നത്തെ വരവ് എത്രയായി", "action": "CHECK_REVENUE"},
            {"text": "കട വാടക 1200 രൂപ ചിലവ്", "action": "RECORD_EXPENSE", "amount": 1200.0},
            {"text": "മോഹൻ 300 രൂപ കടം ഉദ്ധാർ", "action": "ADD_CUSTOMER_CREDIT", "amount": 300.0},
            {"text": "അരി വിറ്റു", "action": "CLARIFICATION_NEEDED"},
        ],
        "Kannada (ಕನ್ನಡ)": [
            {"text": "5 ಕೆಜಿ ಅಕ್ಕಿಯನ್ನು 250 ರೂಪಾಯಿಗೆ ಮಾರಿದ್ದೇನೆ", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "250 ರೂಪಾಯಿಗೆ 5 ಕೆಜಿ ಅಕ್ಕಿಯನ್ನು ಮಾರಿದ್ದೇನೆ", "action": "RECORD_SALE", "qty": 5.0, "amount": 250.0},
            {"text": "ಹತ್ತು ಪ್ಯಾಕೆಟ್ ಹಾಲು ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಿ", "action": "ADD_STOCK", "qty": 10.0, "unit": "packet"},
            {"text": "ಸಕ್ಕರೆ ದಾಸ್ತಾನು ಎಷ್ಟಿದೆ", "action": "CHECK_STOCK"},
            {"text": "ಇಂದಿನ ಒಟ್ಟು ಮಾರಾಟ ಆದಾಯ ಎಷ್ಟು", "action": "CHECK_REVENUE"},
            {"text": "ಇಂದಿನ ಗಲ್ಲಾ ಎಷ್ಟಾಗಿದೆ", "action": "CHECK_REVENUE"},
            {"text": "ಅಂಗಡಿ ಬಾಡಿಗೆ 1800 ರೂಪಾಯಿ ಖರ್ಚು", "action": "RECORD_EXPENSE", "amount": 1800.0},
            {"text": "ರಾಜು 450 ರೂಪಾಯಿ ಉದ್ದರಿ ಸಾಲ", "action": "ADD_CUSTOMER_CREDIT", "amount": 450.0},
            {"text": "ಅಕ್ಕಿ ಮಾರಿದೆ", "action": "CLARIFICATION_NEEDED"},
        ]
    }

    lang_code_map = {
        "Tamil (தமிழ்)": "ta",
        "Hindi (हिन्दी)": "hi",
        "English": "en",
        "Telugu (తెలుగు)": "te",
        "Malayalam (മലയാളം)": "ml",
        "Kannada (ಕನ್ನಡ)": "kn"
    }

    total_voice_tests = 0
    passed_voice_tests = 0

    for lang_name, cases in test_matrix.items():
        lang_code = lang_code_map[lang_name]
        print(f"\n--- Testing Language: {lang_name} ({lang_code}) ---")
        for idx, tc in enumerate(cases, 1):
            total_voice_tests += 1
            res = client.post("/api/voice/process", json={"text": tc["text"], "language": lang_code})
            assert res.status_code == 200, f"Error calling voice API: {res.text}"
            data = res.json()
            act = data["detected_action"]
            entities = data["parsed_entities"]
            reply = data["speech_reply"]

            assert act == tc["action"], f"[{lang_code}] Expected {tc['action']} but got {act} for '{tc['text']}'"

            if "qty" in tc:
                assert entities.get("quantity") == tc["qty"], f"Expected qty {tc['qty']} but got {entities.get('quantity')} for '{tc['text']}'"
            if "amount" in tc:
                assert entities.get("total_amount") == tc["amount"], f"Expected amount {tc['amount']} but got {entities.get('total_amount')} for '{tc['text']}'"

            assert len(reply) > 5, f"Spoken reply too short for '{tc['text']}'"
            passed_voice_tests += 1
            print(f"  [{idx:02d}] PASS: {act:20s} | '{tc['text']}'")

    print(f"\n-> All {passed_voice_tests}/{total_voice_tests} multilingual voice tests passed across all 6 languages!")


def test_frontend_ui_integrity():
    print("\n==================================================")
    print("TEST SUITE 3: FRONTEND UI & WORKFLOW INTEGRITY")
    print("==================================================")

    res = client.get("/")
    assert res.status_code == 200
    html = res.text

    # 1. Verify Authentication Forms
    assert 'id="auth-view"' in html
    assert 'id="auth-login-form"' in html
    assert 'id="auth-register-form"' in html
    assert 'id="auth-forgot-form"' in html
    assert 'id="auth-reset-form"' in html
    print("[1/4] PASS: All 4 authentication forms (Sign In, Register, Forgot PW, Reset PW) present in HTML.")

    # 2. Verify Registration Fields
    assert 'name="reg_owner_name"' in html
    assert 'name="reg_email"' in html
    assert 'name="reg_password"' in html
    assert 'name="reg_confirm_password"' in html
    print("[2/4] PASS: Registration fields (Full Name, Email, Password, Confirm Password) verified.")

    # 3. Verify Forgot Password Trigger
    assert 'Forgot Password?' in html
    assert 'App.showForgotPasswordForm()' in html
    print("[3/4] PASS: Forgot Password link verified.")

    # 4. Verify Static Assets
    res_css = client.get("/static/css/main.css")
    assert res_css.status_code == 200
    assert ".auth-alert" in res_css.text
    res_app_js = client.get("/static/js/app.js")
    assert res_app_js.status_code == 200
    assert "handleForgotPassword" in res_app_js.text
    assert "handleResetPassword" in res_app_js.text
    print("[4/4] PASS: Static CSS and JavaScript client controllers serve cleanly.")


if __name__ == "__main__":
    test_authentication_and_recovery()
    test_multilingual_voice_all_six_languages()
    test_frontend_ui_integrity()
    print("\n==================================================")
    print("ALL VERIFICATION SUITES COMPLETED WITH 100% SUCCESS!")
    print("==================================================")
