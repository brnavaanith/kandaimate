"""
KadaiMate - Rigorous Multilingual Voice Test Across All 6 Languages
Tests speech parsing, database execution, and native language feedback.
"""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DB_NAME", "kadaimate_test_db")
from backend.database import DB_NAME
assert DB_NAME != "kadaimate_db", f"SAFETY ABORT: Refusing to run tests against '{DB_NAME}'"

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

TEST_CASES = [
    # English
    {"lang": "en", "text": "5 kg rice sold for 250 rupees", "expected_action": "RECORD_SALE"},
    {"lang": "en", "text": "Check today's sales and revenue", "expected_action": "CHECK_REVENUE"},
    {"lang": "en", "text": "Add 10 packets milk to stock", "expected_action": "ADD_STOCK"},
    {"lang": "en", "text": "Check stock of sugar", "expected_action": "CHECK_STOCK"},
    {"lang": "en", "text": "Record 450 rupees electricity expense", "expected_action": "RECORD_EXPENSE"},
    {"lang": "en", "text": "Customer took 500 rupees udhar", "expected_action": "ADD_CUSTOMER_CREDIT"},

    # Tamil
    {"lang": "ta", "text": "2 கிலோ சர்க்கரை 90 ரூபாய்க்கு விற்றது", "expected_action": "RECORD_SALE"},
    {"lang": "ta", "text": "இன்றைய விற்பனை வசூல் எவ்வளவு", "expected_action": "CHECK_REVENUE"},
    {"lang": "ta", "text": "பத்து பாக்கெட் பால் ஸ்டாக்கில் சேர்", "expected_action": "ADD_STOCK"},
    {"lang": "ta", "text": "அரிசி இருப்பு எவ்வளவு இருக்கு", "expected_action": "CHECK_STOCK"},
    {"lang": "ta", "text": "கடை வாடகை 2000 ரூபாய் செலவு", "expected_action": "RECORD_EXPENSE"},
    {"lang": "ta", "text": "கார்த்திக் 350 ரூபாய் உதார் கடன்", "expected_action": "ADD_CUSTOMER_CREDIT"},

    # Hindi
    {"lang": "hi", "text": "5 किलो चावल 250 रुपये में बेचा", "expected_action": "RECORD_SALE"},
    {"lang": "hi", "text": "आज की कुल बिक्री और कमाई बताओ", "expected_action": "CHECK_REVENUE"},
    {"lang": "hi", "text": "दस पैकेट दूध स्टॉक में जोड़ो", "expected_action": "ADD_STOCK"},
    {"lang": "hi", "text": "चीनी का स्टॉक चेक करो", "expected_action": "CHECK_STOCK"},
    {"lang": "hi", "text": "दुकान का बिजली बिल 500 रुपये खर्च", "expected_action": "RECORD_EXPENSE"},
    {"lang": "hi", "text": "रमेश का 400 रुपये उधार लिखो", "expected_action": "ADD_CUSTOMER_CREDIT"},

    # Telugu
    {"lang": "te", "text": "5 కిలోల బియ్యం 250 రూపాయలకు అమ్మాను", "expected_action": "RECORD_SALE"},
    {"lang": "te", "text": "ఈ రోజు అమ్మకాలు ఎంత ఆదాయం", "expected_action": "CHECK_REVENUE"},
    {"lang": "te", "text": "పది ప్యాకెట్లు పాలు నిల్వ చేర్చు", "expected_action": "ADD_STOCK"},
    {"lang": "te", "text": "చక్కెర సరుకు ఎంత ఉంది స్టాక్", "expected_action": "CHECK_STOCK"},
    {"lang": "te", "text": "షాప్ అద్దె 1500 రూపాయలు ఖర్చు", "expected_action": "RECORD_EXPENSE"},
    {"lang": "te", "text": "సురేష్ 600 రూపాయలు అప్పు బాకీ", "expected_action": "ADD_CUSTOMER_CREDIT"},

    # Malayalam
    {"lang": "ml", "text": "5 കിലോ അരി 250 രൂപയ്ക്ക് വിറ്റു", "expected_action": "RECORD_SALE"},
    {"lang": "ml", "text": "ഇന്നത്തെ ആകെ വിൽപ്പന വരുമാനം എത്ര", "expected_action": "CHECK_REVENUE"},
    {"lang": "ml", "text": "പത്ത് പാക്കറ്റ് പാൽ സ്റ്റോക്കിൽ ചേർക്കൂ", "expected_action": "ADD_STOCK"},
    {"lang": "ml", "text": "പഞ്ചസാര സാധനം എത്രയുണ്ട് സ്റ്റോക്ക്", "expected_action": "CHECK_STOCK"},
    {"lang": "ml", "text": "കട വാടക 1200 രൂപ ചിലവ്", "expected_action": "RECORD_EXPENSE"},
    {"lang": "ml", "text": "മോഹൻ 300 രൂപ കടം ഉദ്ധാർ", "expected_action": "ADD_CUSTOMER_CREDIT"},

    # Kannada
    {"lang": "kn", "text": "5 ಕೆಜಿ ಅಕ್ಕಿ 250 ರೂಪಾಯಿಗೆ ಮಾರಾಟ", "expected_action": "RECORD_SALE"},
    {"lang": "kn", "text": "ಇಂದಿನ ಒಟ್ಟು ಮಾರಾಟ ಆದಾಯ ಎಷ್ಟು", "expected_action": "CHECK_REVENUE"},
    {"lang": "kn", "text": "ಹತ್ತು ಪ್ಯಾಕೆಟ್ ಹಾಲು ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಿ", "expected_action": "ADD_STOCK"},
    {"lang": "kn", "text": "ಸಕ್ಕರೆ ದಾಸ್ತಾನು ಎಷ್ಟಿದೆ", "expected_action": "CHECK_STOCK"},
    {"lang": "kn", "text": "ಅಂಗಡಿ ಬಾಡಿಗೆ 1800 ರೂಪಾಯಿ ಖರ್ಚು", "expected_action": "RECORD_EXPENSE"},
    {"lang": "kn", "text": "ರಾಜು 450 ರೂಪಾಯಿ ಉದ್ದರಿ ಸಾಲ", "expected_action": "ADD_CUSTOMER_CREDIT"},
]

def test_all_voice_cases():
    print("==================================================")
    print(f"KADAIMATE - 6 LANGUAGES RIGOROUS VOICE TESTING ({DB_NAME})")
    print("==================================================")

    # Confirm unauthenticated voice call is rejected
    unauth = client.post("/api/voice/process", json={"text": "5 kg rice sold for 250 rupees", "language": "en"})
    assert unauth.status_code == 401, f"Expected 401 for unauthenticated voice request, got {unauth.status_code}"

    # Register an isolated test user to obtain a valid HttpOnly session
    ts = int(time.time() * 1000)
    with patch("backend.routes.auth.send_welcome_email", return_value={"success": True}):
        reg = client.post(
            "/api/auth/register",
            json={
                "owner_name": "Voice Tester",
                "email": f"voice_multi_{ts}@example.com",
                "shop_name": "Voice Test Store",
                "phone": None,
                "password": "VoicePassword123!",
                "confirm_password": "VoicePassword123!",
                "preferred_language": "en",
            },
        )
    assert reg.status_code == 200, f"Test user registration failed: {reg.text}"

    passed = 0
    total = len(TEST_CASES)

    for idx, tc in enumerate(TEST_CASES, 1):
        res = client.post("/api/voice/process", json={"text": tc["text"], "language": tc["lang"]})
        assert res.status_code == 200, f"Failed HTTP call: {res.text}"
        data = res.json()

        act = data["detected_action"]
        reply = data["speech_reply"]
        assert act == tc["expected_action"], f"[{tc['lang'].upper()}] Expected {tc['expected_action']} but got {act} for '{tc['text']}'"
        assert len(reply) > 5, f"Spoken reply too short for '{tc['text']}'"

        passed += 1
        print(f"[{idx}/{total}] [{tc['lang'].upper()}] {tc['expected_action']} -> '{tc['text']}' | Reply: '{reply[:50]}...'")

    print(f"\nSUCCESS: All {passed}/{total} test cases across 6 languages verified flawlessly!")

if __name__ == "__main__":
    test_all_voice_cases()
