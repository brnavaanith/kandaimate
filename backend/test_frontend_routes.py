import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def test_frontend_serving():
    print("Testing frontend static and root mounting...")
    
    # 1. Root index.html
    res = client.get("/")
    assert res.status_code == 200, f"Root failed: {res.status_code}"
    assert "KadaiMate" in res.text
    print("-> PASS: / serves index.html with KadaiMate title.")

    # 2. CSS variables
    res_css = client.get("/static/css/variables.css")
    assert res_css.status_code == 200
    assert "--color-primary-dark: #14251F;" in res_css.text
    print("-> PASS: /static/css/variables.css serves brand tokens.")

    # 3. i18n script
    res_i18n = client.get("/static/js/i18n.js")
    assert res_i18n.status_code == 200
    assert "தமிழ்" in res_i18n.text
    assert "हिन्दी" in res_i18n.text
    assert "తెలుగు" in res_i18n.text
    assert "മലയാളം" in res_i18n.text
    assert "ಕನ್ನಡ" in res_i18n.text
    print("-> PASS: /static/js/i18n.js serves 6-language dictionary.")

    # 4. App and API scripts
    res_api = client.get("/static/js/api.js")
    assert res_api.status_code == 200
    res_voice = client.get("/static/js/voice.js")
    assert res_voice.status_code == 200
    res_app = client.get("/static/js/app.js")
    assert res_app.status_code == 200
    print("-> PASS: All JS modules serve cleanly.")

    print("\nALL FRONTEND ASSET CHECKS PASSED!")

if __name__ == "__main__":
    test_frontend_serving()
