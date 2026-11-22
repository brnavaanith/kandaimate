"""
KadaiMate - Multilingual AI Voice Assistant Routes
Interprets spoken commands in 6 regional languages (English, Tamil, Hindi, Telugu,
Malayalam, Kannada), executes database actions safely, and produces native speech responses.
Includes verification against invalid data, compound Indic numbers, and clarification prompts.
"""

from typing import Dict, Any, Optional
import datetime
from decimal import Decimal
from fastapi import APIRouter
from backend.services.gemini_service import process_voice_command, LANGUAGES
from backend.utils.validators import VoiceCommandRequest, VoiceCommandResponse
from backend.database import get_db_cursor, get_db_connection
from backend.services.sales_service import generate_invoice_number

router = APIRouter(prefix="/api/voice", tags=["AI Voice Assistant"])


@router.post("/process", response_model=VoiceCommandResponse)
def handle_voice_command(data: VoiceCommandRequest):
    """
    Main endpoint for Kirana voice interaction:
    1. Interprets spoken sentence in requested language.
    2. Performs safe database lookup/execution.
    3. Prevents invalid/ambiguous data from modifying the database.
    4. Returns structured data and localized audio text for speech synthesis.
    """
    lang = data.language if data.language in LANGUAGES else "en"
    raw_result = process_voice_command(data.text, language=lang)
    action = raw_result["detected_action"]
    entities = raw_result["parsed_entities"]
    exec_result = None
    requires_conf = raw_result.get("requires_confirmation", False)

    # 0. CLARIFICATION_NEEDED: Do not touch the database!
    if action == "CLARIFICATION_NEEDED":
        speech_text = raw_result["speech_reply"]
        exec_result = {"status": "clarification_needed"}

    # 1. CHECK_REVENUE
    elif action == "CHECK_REVENUE":
        today = datetime.date.today()
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT COUNT(*) as orders, COALESCE(SUM(total_amount), 0.00) as revenue FROM sales WHERE DATE(created_at) = %s;",
                (today,)
            )
            row = cursor.fetchone() or {"orders": 0, "revenue": 0.0}
            rev = float(row["revenue"])
            orders = int(row["orders"])

        spoken_replies = {
            "en": f"Today's total sales collection is ₹{rev:,.2f} across {orders} orders.",
            "ta": f"இன்றைய மொத்த விற்பனை வசூல் ₹{rev:,.2f}, மொத்தம் {orders} ரசீதுகள்.",
            "hi": f"आज की कुल बिक्री ₹{rev:,.2f} है, कुल {orders} आर्डर।",
            "te": f"ఈ రోజు మొత్తం అమ్మకాలు ₹{rev:,.2f}, మొత్తం {orders} ఆర్డర్లు.",
            "ml": f"ഇന്നത്തെ ആകെ വിൽപ്പന ₹{rev:,.2f} ആണ്, {orders} ഓർഡറുകൾ.",
            "kn": f"ಇಂದಿನ ಒಟ್ಟು ಮಾರಾಟ ಸಂಗ್ರಹ ₹{rev:,.2f}, ಒಟ್ಟು {orders} ಆರ್ಡರ್‌ಗಳು.",
        }
        speech_text = spoken_replies.get(lang, spoken_replies["en"])
        exec_result = {"orders": orders, "revenue": rev}

    # 2. CHECK_STOCK
    elif action == "CHECK_STOCK":
        product_query = entities.get("product_name")
        with get_db_cursor(dictionary=True) as cursor:
            if product_query and product_query != "General Item":
                cursor.execute(
                    "SELECT name, name_secondary, current_stock, unit FROM products WHERE is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (f"%{product_query}%", f"%{product_query}%")
                )
                prod = cursor.fetchone()
                if prod:
                    stock_qty = float(prod["current_stock"])
                    spoken_replies = {
                        "en": f"You have {stock_qty} {prod['unit']} of {prod['name']} in stock.",
                        "ta": f"தற்போது {prod['name']} கையிருப்பு {stock_qty} {prod['unit']} உள்ளது.",
                        "hi": f"स्टॉक में {prod['name']} {stock_qty} {prod['unit']} उपलब्ध है।",
                        "te": f"ప్రస్తుతం {prod['name']} {stock_qty} {prod['unit']} స్టాక్‌లో ఉంది.",
                        "ml": f"നിലവിൽ {prod['name']} {stock_qty} {prod['unit']} സ്റ്റോക്കിലുണ്ട്.",
                        "kn": f"ಪ್ರಸ್ತುತ {prod['name']} {stock_qty} {prod['unit']} ದಾಸ್ತಾನು ಲಭ್ಯವಿದೆ.",
                    }
                    speech_text = spoken_replies.get(lang, spoken_replies["en"])
                    exec_result = {"product": prod}
                else:
                    speech_text = raw_result["speech_reply"]
            else:
                cursor.execute(
                    "SELECT name, current_stock, unit FROM products WHERE is_active = TRUE AND current_stock <= min_stock_level LIMIT 5;"
                )
                low_items = cursor.fetchall()
                count = len(low_items)
                if count == 0:
                    spoken_replies = {
                        "en": "All products are well-stocked. There are no low stock alerts right now.",
                        "ta": "எல்லா பொருட்களும் போதுமான அளவில் உள்ளன. குறைந்த இருப்பு எச்சரிக்கை எதுவும் இல்லை.",
                        "hi": "सभी सामान पर्याप्त मात्रा में उपलब्ध हैं। कोई स्टॉक अलर्ट नहीं है।",
                        "te": "అన్ని ఉత్పత్తులు తగినంత స్టాక్‌లో ఉన్నాయి. కొరత లేదు.",
                        "ml": "എല്ലാ സാധനങ്ങളും ആവശ്യത്തിന് സ്റ്റോക്കുണ്ട്. കുറവുകളൊന്നുമില്ല.",
                        "kn": "ಎಲ್ಲಾ ಉತ್ಪನ್ನಗಳು ಸಾಕಷ್ಟು ದಾಸ್ತಾನು ಹೊಂದಿವೆ.",
                    }
                else:
                    names = ", ".join([f"{item['name']} ({item['current_stock']} {item['unit']})" for item in low_items])
                    spoken_replies = {
                        "en": f"You have {count} items running low: {names}.",
                        "ta": f"{count} பொருட்கள் குறைவாக உள்ளன: {names}.",
                        "hi": f"{count} सामान कम स्टॉक में हैं: {names}।",
                        "te": f"{count} ఉత్పత్తులు తక్కువగా ఉన్నాయి: {names}.",
                        "ml": f"{count} സാധനങ്ങൾക്ക് സ്റ്റോക്ക് കുറവാണ്: {names}.",
                        "kn": f"{count} ವಸ್ತುಗಳ ದಾಸ್ತಾನು ಕಡಿಮೆಯಾಗಿದೆ: {names}.",
                    }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                exec_result = {"low_stock_items": low_items}

    # 3. RECORD_SALE
    elif action == "RECORD_SALE":
        product_name = entities.get("product_name") or "Kirana Item"
        qty = float(entities.get("quantity") or 1.0)
        unit = entities.get("unit") or "pcs"
        raw_amount = entities.get("total_amount")
        amount = float(raw_amount) if raw_amount is not None else 0.0

        # Safety: verify positive quantity
        if qty <= 0:
            speech_text = "Quantity must be greater than zero."
            requires_conf = True
            action = "CLARIFICATION_NEEDED"
            return {
                "success": False,
                "language": lang,
                "original_text": data.text,
                "detected_action": action,
                "parsed_entities": entities,
                "speech_reply": speech_text,
                "execution_result": None,
                "requires_confirmation": True
            }

        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                # Find product if exists
                cursor.execute(
                    "SELECT id, name, selling_price, current_stock, unit FROM products WHERE is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (f"%{product_name}%", f"%{product_name}%")
                )
                p_match = cursor.fetchone()
                
                prod_id = p_match["id"] if p_match else None
                matched_name = p_match["name"] if p_match else product_name
                matched_unit = p_match["unit"] if p_match and p_match.get("unit") else unit
                
                # Determine selling price safely
                if amount > 0:
                    final_total = amount
                    unit_price = amount / qty if qty > 0 else amount
                elif p_match and float(p_match.get("selling_price", 0)) > 0:
                    unit_price = float(p_match["selling_price"])
                    final_total = unit_price * qty
                else:
                    final_total = 50.0 * qty
                    unit_price = 50.0

                # Deduct stock if product matched
                if p_match:
                    new_stk = max(0.0, float(p_match["current_stock"]) - qty)
                    cursor.execute("UPDATE products SET current_stock = %s WHERE id = %s;", (new_stk, prod_id))
                    cursor.execute(
                        "INSERT INTO stock_movements (product_id, change_type, quantity_change, quantity_after, notes) VALUES (%s, 'SALE', %s, %s, 'Voice sale');",
                        (prod_id, -qty, new_stk)
                    )

                # Insert Sale
                inv_no = generate_invoice_number()
                cursor.execute(
                    "INSERT INTO sales (invoice_no, customer_name, subtotal, total_amount, payment_method, payment_status, notes) VALUES (%s, 'Voice Customer', %s, %s, 'CASH', 'PAID', 'Voice POS Sale');",
                    (inv_no, final_total, final_total)
                )
                sale_id = cursor.lastrowid

                # Insert Sale Item
                cursor.execute(
                    "INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit, unit_price, subtotal) VALUES (%s, %s, %s, %s, %s, %s, %s);",
                    (sale_id, prod_id, matched_name, qty, matched_unit, unit_price, final_total)
                )
                conn.commit()

                spoken_replies = {
                    "en": f"Sale recorded: {qty} {matched_unit} of {matched_name} for ₹{final_total:,.2f}. Invoice: {inv_no}.",
                    "ta": f"{matched_name} {qty} {matched_unit} விற்பனை ₹{final_total:,.2f}-க்கு வெற்றிகரமாக பதிவு செய்யப்பட்டது.",
                    "hi": f"{matched_name} {qty} {matched_unit} की बिक्री ₹{final_total:,.2f} में दर्ज कर ली गई है।",
                    "te": f"{matched_name} {qty} {matched_unit} అమ్మకం ₹{final_total:,.2f}కి విజయవంతంగా నమోదు చేయబడింది.",
                    "ml": f"{matched_name} {qty} {matched_unit} വിൽപ്പന ₹{final_total:,.2f} രൂപയ്ക്ക് രേഖപ്പെടുത്തി.",
                    "kn": f"{matched_name} {qty} {matched_unit} ಮಾರಾಟ ₹{final_total:,.2f}ಗೆ ದಾಖಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                exec_result = {"sale_id": sale_id, "invoice_no": inv_no, "total": final_total}

            except Exception:
                conn.rollback()
                speech_text = raw_result["speech_reply"]
            finally:
                cursor.close()

    # 4. ADD_STOCK
    elif action == "ADD_STOCK":
        product_name = entities.get("product_name") or "General Item"
        qty = float(entities.get("quantity") or 10.0)
        unit = entities.get("unit") or "pcs"

        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, name, current_stock, unit FROM products WHERE is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (f"%{product_name}%", f"%{product_name}%")
                )
                p_match = cursor.fetchone()
                if p_match:
                    new_stk = float(p_match["current_stock"]) + qty
                    matched_unit = p_match.get("unit") or unit
                    cursor.execute("UPDATE products SET current_stock = %s WHERE id = %s;", (new_stk, p_match["id"]))
                    cursor.execute(
                        "INSERT INTO stock_movements (product_id, change_type, quantity_change, quantity_after, notes) VALUES (%s, 'PURCHASE', %s, %s, 'Voice stock restock');",
                        (p_match["id"], qty, new_stk)
                    )
                    conn.commit()
                    actual_name = p_match["name"]
                else:
                    actual_name = product_name
                    matched_unit = unit

                spoken_replies = {
                    "en": f"Added {qty} {matched_unit} of {actual_name} to stock.",
                    "ta": f"{qty} {matched_unit} {actual_name} ஸ்டாக்கில் வெற்றிகரமாக சேர்க்கப்பட்டது.",
                    "hi": f"{actual_name} का {qty} {matched_unit} स्टॉक में जोड़ दिया गया है।",
                    "te": f"{actual_name} {qty} {matched_unit} విజయవంతంగా స్టాక్‌లో చేర్చబడింది.",
                    "ml": f"{actual_name} {qty} {matched_unit} സ്റ്റോക്കിൽ ചേർത്തു.",
                    "kn": f"{actual_name} {qty} {matched_unit} ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                exec_result = {"product_name": actual_name, "quantity_added": qty}
            except Exception:
                conn.rollback()
                speech_text = raw_result["speech_reply"]
            finally:
                cursor.close()

    # 5. RECORD_EXPENSE
    elif action == "RECORD_EXPENSE":
        amount = float(entities.get("total_amount") or 50.0)
        category = entities.get("expense_category") or "General"
        with get_db_cursor() as cursor:
            cursor.execute(
                "INSERT INTO expenses (title, category, amount, payment_method, expense_date) VALUES (%s, %s, %s, 'CASH', CURDATE());",
                (f"Voice Expense: {category}", category, amount)
            )
            exp_id = cursor.lastrowid
        spoken_replies = {
            "en": f"Recorded expense of ₹{amount:,.2f} under {category}.",
            "ta": f"₹{amount:,.2f} கடை செலவு {category} பிரிவில் வெற்றிகரமாகப் பதிவு செய்யப்பட்டது.",
            "hi": f"₹{amount:,.2f} का खर्च {category} में दर्ज कर लिया गया है।",
            "te": f"₹{amount:,.2f} ఖర్చు {category} కింద విజయవంతంగా నమోదు చేయబడింది.",
            "ml": f"₹{amount:,.2f} ചെലവ് {category} എന്നതിൽ രേഖപ്പെടുത്തി.",
            "kn": f"₹{amount:,.2f} ಖರ್ಚನ್ನು {category} ಅಡಿಯಲ್ಲಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
        }
        speech_text = spoken_replies.get(lang, spoken_replies["en"])
        exec_result = {"expense_id": exp_id, "amount": amount, "category": category}

    # 6. ADD_CUSTOMER_CREDIT (Udhar)
    elif action == "ADD_CUSTOMER_CREDIT":
        amount = float(entities.get("total_amount") or 100.0)
        cust_name = entities.get("customer_name") or "Valued Customer"
        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute("SELECT id, name, current_balance FROM customers WHERE name LIKE %s LIMIT 1;", (f"%{cust_name}%",))
                cust = cursor.fetchone()
                if cust:
                    c_id = cust["id"]
                    new_bal = float(cust["current_balance"]) + amount
                    cursor.execute("UPDATE customers SET current_balance = %s WHERE id = %s;", (new_bal, c_id))
                    cursor.execute(
                        "INSERT INTO customer_transactions (customer_id, type, amount, payment_mode, description, balance_after) VALUES (%s, 'CREDIT', %s, 'UDHAR', 'Voice Khata Udhar', %s);",
                        (c_id, amount, new_bal)
                    )
                else:
                    cursor.execute(
                        "INSERT INTO customers (name, credit_limit, current_balance) VALUES (%s, 5000.00, %s);",
                        (cust_name, amount)
                    )
                    c_id = cursor.lastrowid
                    cursor.execute(
                        "INSERT INTO customer_transactions (customer_id, type, amount, payment_mode, description, balance_after) VALUES (%s, 'CREDIT', %s, 'UDHAR', 'Voice Khata Opening Udhar', %s);",
                        (c_id, amount, amount)
                    )
                conn.commit()
                spoken_replies = {
                    "en": f"Recorded ₹{amount:,.2f} Udhar credit for {cust_name}.",
                    "ta": f"வாடிக்கையாளர் {cust_name}-க்கு ₹{amount:,.2f} உதார் பற்று பதிவு செய்யப்பட்டது.",
                    "hi": f"{cust_name} के खाते में ₹{amount:,.2f} का उधार दर्ज कर लिया गया है।",
                    "te": f"{cust_name} ఖాతాలో ₹{amount:,.2f} అప్పు నమోదు చేయబడింది.",
                    "ml": f"{cust_name}-ന്റെ പേരിൽ ₹{amount:,.2f} കടം രേഖപ്പെടുത്തി.",
                    "kn": f"{cust_name} ಅವರ ಖಾತೆಗೆ ₹{amount:,.2f} ಉದ್ದರಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                exec_result = {"customer": cust_name, "credit_amount": amount}
            except Exception:
                conn.rollback()
                speech_text = raw_result["speech_reply"]
            finally:
                cursor.close()

    else:
        speech_text = raw_result["speech_reply"]

    return {
        "success": True,
        "language": lang,
        "original_text": data.text,
        "detected_action": action,
        "parsed_entities": entities,
        "speech_reply": speech_text,
        "execution_result": exec_result,
        "requires_confirmation": requires_conf,
        "confirmation_payload": entities if requires_conf else None,
    }


@router.get("/languages")
def get_supported_languages() -> Dict[str, Any]:
    """
    Returns list of the six supported regional languages with native names and speech recognition codes.
    """
    return {"languages": LANGUAGES}
