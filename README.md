# KadaiMate (கடைMate)

> **Voice-First, Multilingual Kirana & Retail Management SaaS Platform**

KadaiMate is a modern, AI-powered business management platform designed specifically for Indian Kirana shopkeepers and independent retail merchants. It empowers small store owners to run their complete daily operations—inventory, voice-driven billing, customer khata (credit ledger), expense tracking, and analytics—using their own native regional language.

---

## Key Features

- **Multilingual Voice-First Assistant**:
  - Hands-free, speech-driven actions for recording sales, checking stock, adding expenses, and logging customer credit.
  - Native language understanding for **6 languages**: Tamil, Hindi, English, Telugu, Malayalam, and Kannada.
  - Natural Kirana vocabulary, regional numbering, units (*kg, grams, litres, packets, pieces*), fractions (*डेढ़, ഒന്നര, ஒன்றரை, etc.*), and order-independent quantity/price disambiguation.
  - Clarification prompts for ambiguous inputs to prevent unintended database updates.
- **Inventory & Stock Management**:
  - Real-time stock tracking with category filters, low-stock threshold alerts, and instant stock updates.
- **Billing & Point of Sale (POS)**:
  - Fast barcode/voice-assisted checkout with automatic inventory decrementing and receipt generation.
- **Customer Khata (Credit Ledger)**:
  - Digital Udhar/Credit tracking with per-customer transaction history, balance calculation, and payment settlement.
- **Expense Tracking & Cash Flow**:
  - Categorized expense logging (rent, utilities, wholesale, maintenance) to monitor profit margins.
- **Business Analytics & Reports**:
  - Real-time dashboard with sales metrics, revenue charts, top-selling items, and exportable business reports.
- **Secure Authentication**:
  - Multi-identifier login (Email, Username, or Phone number) with PBKDF2 password hashing and JWT sessions.
  - Instant direct registration with automatic branded welcome email.
  - Time-limited (15-min) secure single-use password reset workflow.

---

## Technology Stack

- **Backend**: Python 3.10+, FastAPI, Uvicorn, Pydantic
- **Database**: MySQL 8.0+ with connection pooling (`mysql-connector-python`)
- **AI & NLP**: Google Gemini API, Web Speech API (SpeechRecognition & SpeechSynthesis)
- **Frontend**: HTML5, Modern CSS3 (Custom design system, Forest Green & Warm Ivory palette), Vanilla JavaScript (ES6+ modular architecture)
- **Email Service**: Background SMTP transactional email dispatcher with fallback simulation mode

---

## Project Structure

```
kadaimate/
├── backend/
│   ├── main.py                  # FastAPI application entrypoint & static mounting
│   ├── database.py              # MySQL connection pool & cursor context managers
│   ├── schema.sql               # Relational database schema & initial seed data
│   ├── routes/
│   │   ├── auth.py              # User authentication, registration, password reset
│   │   ├── products.py          # Inventory & product CRUD
│   │   ├── sales.py             # POS billing & sales transaction processing
│   │   ├── expenses.py          # Business expense tracking
│   │   ├── customers.py         # Customer Khata & credit transactions
│   │   ├── analytics.py         # Metrics, sales performance, category breakdown
│   │   └── ai_voice.py          # Multilingual voice command processing
│   ├── services/
│   │   ├── gemini_service.py    # Intent parsing, multilingual regex/AI pipeline
│   │   └── email_service.py     # Transactional email service (Welcome & Reset)
│   └── utils/
│       ├── auth_helpers.py      # JWT creation, decoding & PBKDF2 hashing
│       └── validators.py        # Pydantic request & response schemas
├── frontend/
│   ├── index.html               # Main single-page web app & dashboard
│   ├── css/
│   │   └── main.css             # Responsive styling & design system
│   └── js/
│       ├── api.js               # Centralized fetch client & auth token interceptor
│       ├── app.js               # App router, UI controller, CRUD event handlers
│       └── voice.js             # Web Speech integration & mic waveform animator
├── .env.example                 # Template for environment configuration
├── .gitignore                   # Excludes secrets, venv, and cache files
├── requirements.txt             # Python dependencies
└── README.md                    # Project documentation
```

---

## Getting Started

### 1. Prerequisites
- Python 3.10 or higher
- MySQL Server 8.0 or higher
- Google Gemini API Key

### 2. Database Setup
Create the MySQL database and execute the schema:
```sql
CREATE DATABASE kadaimate_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
Import `backend/schema.sql` into `kadaimate_db` using MySQL Workbench or the MySQL CLI:
```bash
mysql -u root -p kadaimate_db < backend/schema.sql
```

### 3. Environment Configuration
Copy the template configuration file:
```bash
cp .env.example .env
```
Update `.env` with your database credentials and API key:
```ini
DB_HOST=localhost
DB_PORT=3306
DB_USER=kadaimate_app
DB_PASSWORD=your_password
DB_NAME=kadaimate_db

GEMINI_API_KEY=your_gemini_api_key
JWT_SECRET=your_jwt_secret_key

# Optional SMTP Settings (defaults to simulation logging if unset)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password
SMTP_FROM_EMAIL=noreply@kadaimate.com
SMTP_FROM_NAME="KadaiMate Support"
SMTP_USE_TLS=true
FRONTEND_URL=http://localhost:8000
```

### 4. Install Dependencies
```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 5. Run the Application
```bash
uvicorn backend.main:app --reload --port 8000
```

Open your browser to:
- **Application**: [http://localhost:8000](http://localhost:8000)
- **Interactive API Docs (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)

### 6. Default Demo Credentials
- **Username / Email**: `demo` or `demo@kadaimate.com`
- **Password**: `demo123`
*(Or register a new account on the landing page for direct instant login)*

---

## License
MIT License. Built for Indian Kirana shopkeepers and small retail merchants.
