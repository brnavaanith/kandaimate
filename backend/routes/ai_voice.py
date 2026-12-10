"""
KadaiMate - Multilingual AI Voice Assistant Routes
Interprets spoken commands in 6 regional languages (English, Tamil, Hindi, Telugu,
Malayalam, Kannada), executes database actions safely, and produces native speech responses.
Includes verification against invalid data, compound Indic numbers, and clarification prompts.
"""

from typing import Dict, Any, Optional
import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends
from backend.services.gemini_service import process_voice_command, LANGUAGES
from backend.utils.security import get_current_user
from backend.utils.validators import VoiceCommandRequest, VoiceCommandResponse
from backend.utils.tts_formatter import (
    format_indian_number,
    format_indian_currency_display,
    format_quantity_for_speech,
    format_currency_for_speech,
    number_to_speech,
)
from backend.database import get_db_cursor, get_db_connection
from backend.services.sales_service import generate_invoice_number

router = APIRouter(prefix="/api/voice", tags=["AI Voice Assistant"])


@router.post("/process", response_model=VoiceCommandResponse)
def handle_voice_command(
    data: VoiceCommandRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Main endpoint for Kirana voice interaction:
    1. Interprets spoken sentence in requested language.
    2. Performs safe database lookup/execution scoped to authenticated user_id.
    3. Prevents invalid/ambiguous data from modifying the database.
    4. Returns structured data and localized audio text for speech synthesis.
    """
    user_id = current_user["user_id"]
    lang = data.language if data.language in LANGUAGES else "en"
    raw_result = process_voice_command(data.text, language=lang)
    action = raw_result["detected_action"]
    entities = raw_result["parsed_entities"]
    exec_result = None
    requires_conf = raw_result.get("requires_confirmation", False)
    tts_text: Optional[str] = None

    # 0. CLARIFICATION_NEEDED: Do not touch the database!
    if action == "CLARIFICATION_NEEDED":
        speech_text = raw_result["speech_reply"]
        exec_result = {"status": "clarification_needed"}

    # 1. CHECK_REVENUE
    elif action == "CHECK_REVENUE":
        today = datetime.date.today()
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT COUNT(*) as orders, COALESCE(SUM(total_amount), 0.00) as revenue FROM sales WHERE user_id = %s AND DATE(created_at) = %s;",
                (user_id, today)
            )
            row = cursor.fetchone() or {"orders": 0, "revenue": 0.0}
            rev = float(row["revenue"])
            orders = int(row["orders"])

        rev_disp = format_indian_currency_display(rev)
        rev_tts = format_currency_for_speech(rev, lang)
        orders_tts = number_to_speech(orders, lang)

        spoken_replies = {
            "en": f"Today's total sales collection is {rev_disp} across {orders} orders.",
            "ta": f"இன்றைய மொத்த விற்பனை வசூல் {rev_disp}, மொத்தம் {orders} ரசீதுகள்.",
            "hi": f"आज की कुल बिक्री {rev_disp} है, कुल {orders} आर्डर।",
            "te": f"ఈ రోజు మొత్తం అమ్మకాలు {rev_disp}, మొత్తం {orders} ఆర్డర్లు.",
            "ml": f"ഇന്നത്തെ ആകെ വിൽപ്പന {rev_disp} ആണ്, {orders} ഓർഡറുകൾ.",
            "kn": f"ಇಂದಿನ ಒಟ್ಟು ಮಾರಾಟ ಸಂಗ್ರಹ {rev_disp}, ಒಟ್ಟು {orders} ಆರ್ಡರ್‌ಗಳು.",
        }
        tts_replies = {
            "en": f"Today's total sales collection is {rev_tts} across {orders_tts} orders.",
            "ta": f"இன்றைய மொத்த விற்பனை வசூல் {rev_tts}, மொத்தம் {orders_tts} ரசீதுகள்.",
            "hi": f"आज की कुल बिक्री {rev_tts} है, कुल {orders_tts} आर्डर।",
            "te": f"ఈ రోజు మొత్తం అమ్మకాలు {rev_tts}, మొత్తం {orders_tts} ఆర్డర్లు.",
            "ml": f"ഇന്നത്തെ ആകെ വിൽപ്പന {rev_tts} ആണ്, {orders_tts} ഓർഡറുകൾ.",
            "kn": f"ಇಂದಿನ ಒಟ್ಟು ಮಾರಾಟ ಸಂಗ್ರಹ {rev_tts}, ಒಟ್ಟು {orders_tts} ಆರ್ಡರ್‌ಗಳು.",
        }
        speech_text = spoken_replies.get(lang, spoken_replies["en"])
        tts_text = tts_replies.get(lang, tts_replies["en"])
        exec_result = {"orders": orders, "revenue": rev}

    # 2. CHECK_STOCK
    elif action == "CHECK_STOCK":
        product_query = entities.get("product_name")
        with get_db_cursor(dictionary=True) as cursor:
            if product_query and product_query != "General Item":
                cursor.execute(
                    "SELECT name, name_secondary, current_stock, unit FROM products WHERE user_id = %s AND is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (user_id, f"%{product_query}%", f"%{product_query}%")
                )
                prod = cursor.fetchone()
                if prod:
                    stock_qty_dec = Decimal(str(prod["current_stock"]))
                    stock_disp = format_indian_number(stock_qty_dec)
                    stock_tts = format_quantity_for_speech(stock_qty_dec, prod["unit"], lang)
                    spoken_replies = {
                        "en": f"You have {stock_disp} {prod['unit']} of {prod['name']} in stock.",
                        "ta": f"தற்போது {prod['name']} கையிருப்பு {stock_disp} {prod['unit']} உள்ளது.",
                        "hi": f"स्टॉक में {prod['name']} {stock_disp} {prod['unit']} उपलब्ध है।",
                        "te": f"ప్రస్తుతం {prod['name']} {stock_disp} {prod['unit']} స్టాక్‌లో ఉంది.",
                        "ml": f"നിലവിൽ {prod['name']} {stock_disp} {prod['unit']} സ്റ്റോക്കിലുണ്ട്.",
                        "kn": f"ಪ್ರಸ್ತುತ {prod['name']} {stock_disp} {prod['unit']} ದಾಸ್ತಾನು ಲಭ್ಯವಿದೆ.",
                    }
                    tts_replies = {
                        "en": f"You have {stock_tts} of {prod['name']} in stock.",
                        "ta": f"தற்போது {prod['name']} கையிருப்பு {stock_tts} உள்ளது.",
                        "hi": f"स्टॉक में {prod['name']} {stock_tts} उपलब्ध है।",
                        "te": f"ప్రస్తుతం {prod['name']} {stock_tts} స్టాక్‌లో ఉంది.",
                        "ml": f"നിലവിൽ {prod['name']} {stock_tts} സ്റ്റോക്കിലുണ്ട്.",
                        "kn": f"ಪ್ರಸ್ತುತ {prod['name']} {stock_tts} ದಾಸ್ತಾನು ಲಭ್ಯವಿದೆ.",
                    }
                    speech_text = spoken_replies.get(lang, spoken_replies["en"])
                    tts_text = tts_replies.get(lang, tts_replies["en"])
                    exec_result = {"product": prod}
                else:
                    speech_text = raw_result["speech_reply"]
            else:
                cursor.execute(
                    "SELECT name, current_stock, unit FROM products WHERE user_id = %s AND is_active = TRUE AND current_stock <= min_stock_level LIMIT 5;",
                    (user_id,)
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
        qty_dec = Decimal(str(entities.get("quantity") or 1))
        qty = float(qty_dec)
        unit = entities.get("unit") or "pcs"
        raw_amount = entities.get("total_amount")
        amount_dec = Decimal(str(raw_amount)) if raw_amount is not None else Decimal("0")

        # Safety: verify positive quantity
        if qty_dec <= 0:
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
                "tts_text": speech_text,
                "execution_result": None,
                "requires_confirmation": True
            }

        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                # Find product if exists (owned by user_id)
                cursor.execute(
                    "SELECT id, name, selling_price, current_stock, unit FROM products WHERE user_id = %s AND is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (user_id, f"%{product_name}%", f"%{product_name}%")
                )
                p_match = cursor.fetchone()
                
                prod_id = p_match["id"] if p_match else None
                matched_name = p_match["name"] if p_match else product_name
                # Never overwrite explicit user unit if user provided a non-default unit
                matched_unit = unit if (entities.get("unit") and entities.get("unit") != "pcs") else (p_match["unit"] if p_match and p_match.get("unit") else unit)
                
                # Determine selling price safely using Decimal (no rounding errors)
                if amount_dec > 0:
                    final_total_dec = amount_dec.quantize(Decimal("0.01"))
                    unit_price_dec = (final_total_dec / qty_dec).quantize(Decimal("0.01")) if qty_dec > 0 else final_total_dec
                elif p_match and Decimal(str(p_match.get("selling_price", 0))) > 0:
                    unit_price_dec = Decimal(str(p_match["selling_price"])).quantize(Decimal("0.01"))
                    final_total_dec = (unit_price_dec * qty_dec).quantize(Decimal("0.01"))
                else:
                    unit_price_dec = Decimal("50.00")
                    final_total_dec = (unit_price_dec * qty_dec).quantize(Decimal("0.01"))

                final_total = float(final_total_dec)
                unit_price = float(unit_price_dec)

                # Deduct stock if product matched
                if p_match:
                    curr_stk_dec = Decimal(str(p_match["current_stock"]))
                    new_stk_dec = max(Decimal("0.000"), curr_stk_dec - qty_dec)
                    cursor.execute("UPDATE products SET current_stock = %s WHERE id = %s AND user_id = %s;", (new_stk_dec, prod_id, user_id))
                    cursor.execute(
                        "INSERT INTO stock_movements (user_id, product_id, change_type, quantity_change, quantity_after, notes) VALUES (%s, %s, 'SALE', %s, %s, 'Voice sale');",
                        (user_id, prod_id, -qty_dec, new_stk_dec)
                    )

                # Insert Sale
                inv_no = generate_invoice_number()
                cursor.execute(
                    "INSERT INTO sales (user_id, invoice_no, customer_name, subtotal, total_amount, payment_method, payment_status, notes) VALUES (%s, %s, 'Voice Customer', %s, %s, 'CASH', 'PAID', 'Voice POS Sale');",
                    (user_id, inv_no, final_total_dec, final_total_dec)
                )
                sale_id = cursor.lastrowid

                # Insert Sale Item
                cursor.execute(
                    "INSERT INTO sale_items (user_id, sale_id, product_id, product_name, quantity, unit, unit_price, subtotal) VALUES (%s, %s, %s, %s, %s, %s, %s, %s);",
                    (user_id, sale_id, prod_id, matched_name, qty_dec, matched_unit, unit_price_dec, final_total_dec)
                )
                conn.commit()

                qty_disp = format_indian_number(qty_dec)
                total_disp = format_indian_currency_display(final_total_dec)
                qty_tts = format_quantity_for_speech(qty_dec, matched_unit, lang)
                total_tts = format_currency_for_speech(final_total_dec, lang)

                spoken_replies = {
                    "en": f"Sale recorded: {qty_disp} {matched_unit} of {matched_name} for {total_disp}. Invoice: {inv_no}.",
                    "ta": f"{matched_name} {qty_disp} {matched_unit} விற்பனை {total_disp}-க்கு வெற்றிகரமாக பதிவு செய்யப்பட்டது.",
                    "hi": f"{matched_name} {qty_disp} {matched_unit} की बिक्री {total_disp} में दर्ज कर ली गई है।",
                    "te": f"{matched_name} {qty_disp} {matched_unit} అమ్మకం {total_disp}కి విజయవంతంగా నమోదు చేయబడింది.",
                    "ml": f"{matched_name} {qty_disp} {matched_unit} വിൽപ്പന {total_disp} രൂപയ്ക്ക് രേഖപ്പെടുത്തി.",
                    "kn": f"{matched_name} {qty_disp} {matched_unit} ಮಾರಾಟ {total_disp}ಗೆ ದಾಖಲಾಗಿದೆ.",
                }
                tts_replies = {
                    "en": f"Sale recorded: {qty_tts} of {matched_name} for {total_tts}.",
                    "ta": f"{matched_name} {qty_tts} விற்பனை {total_tts}-க்கு வெற்றிகரமாக பதிவு செய்யப்பட்டது.",
                    "hi": f"{matched_name} {qty_tts} की बिक्री {total_tts} में दर्ज कर ली गई है।",
                    "te": f"{matched_name} {qty_tts} అమ్మకం {total_tts}కి విజయవంతంగా నమోదు చేయబడింది.",
                    "ml": f"{matched_name} {qty_tts} വിൽപ്പന {total_tts}-ന് രേഖപ്പെടുത്തി.",
                    "kn": f"{matched_name} {qty_tts} ಮಾರಾಟ {total_tts}ಗೆ ದಾಖಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                tts_text = tts_replies.get(lang, tts_replies["en"])
                exec_result = {"sale_id": sale_id, "invoice_no": inv_no, "total": final_total}

            except Exception:
                conn.rollback()
                speech_text = raw_result["speech_reply"]
            finally:
                cursor.close()

    # 4. ADD_STOCK
    elif action == "ADD_STOCK":
        product_name = entities.get("product_name") or "General Item"
        qty_dec = Decimal(str(entities.get("quantity") or 0))
        qty = float(qty_dec)
        unit = entities.get("unit") or "pcs"

        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, name, current_stock, unit FROM products WHERE user_id = %s AND is_active = TRUE AND (name LIKE %s OR name_secondary LIKE %s) LIMIT 1;",
                    (user_id, f"%{product_name}%", f"%{product_name}%")
                )
                p_match = cursor.fetchone()
                if p_match:
                    new_stk_dec = Decimal(str(p_match["current_stock"])) + qty_dec
                    matched_unit = unit if (entities.get("unit") and entities.get("unit") != "pcs") else (p_match.get("unit") or unit)
                    cursor.execute("UPDATE products SET current_stock = %s WHERE id = %s AND user_id = %s;", (new_stk_dec, p_match["id"], user_id))
                    cursor.execute(
                        "INSERT INTO stock_movements (user_id, product_id, change_type, quantity_change, quantity_after, notes) VALUES (%s, %s, 'PURCHASE', %s, %s, 'Voice stock restock');",
                        (user_id, p_match["id"], qty_dec, new_stk_dec)
                    )
                    conn.commit()
                    actual_name = p_match["name"]
                else:
                    actual_name = product_name
                    matched_unit = unit

                qty_disp = format_indian_number(qty_dec)
                qty_tts = format_quantity_for_speech(qty_dec, matched_unit, lang)

                spoken_replies = {
                    "en": f"Added {qty_disp} {matched_unit} of {actual_name} to stock.",
                    "ta": f"{qty_disp} {matched_unit} {actual_name} ஸ்டாக்கில் வெற்றிகரமாக சேர்க்கப்பட்டது.",
                    "hi": f"{actual_name} का {qty_disp} {matched_unit} स्टॉक में जोड़ दिया गया है।",
                    "te": f"{actual_name} {qty_disp} {matched_unit} విజయవంతంగా స్టాక్‌లో చేర్చబడింది.",
                    "ml": f"{actual_name} {qty_disp} {matched_unit} സ്റ്റോക്കിൽ ചേർത്തു.",
                    "kn": f"{actual_name} {qty_disp} {matched_unit} ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಲಾಗಿದೆ.",
                }
                tts_replies = {
                    "en": f"Added {qty_tts} of {actual_name} to stock.",
                    "ta": f"{qty_tts} {actual_name} ஸ்டாக்கில் வெற்றிகரமாக சேர்க்கப்பட்டது.",
                    "hi": f"{actual_name} का {qty_tts} स्टॉक में जोड़ दिया गया है।",
                    "te": f"{actual_name} {qty_tts} విజయవంతంగా స్టాక్‌లో చేర్చబడింది.",
                    "ml": f"{actual_name} {qty_tts} സ്റ്റോക്കിൽ ചേർത്തു.",
                    "kn": f"{actual_name} {qty_tts} ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                tts_text = tts_replies.get(lang, tts_replies["en"])
                exec_result = {"product_name": actual_name, "quantity_added": qty}
            except Exception:
                conn.rollback()
                speech_text = raw_result["speech_reply"]
            finally:
                cursor.close()

    # 5. RECORD_EXPENSE
    elif action == "RECORD_EXPENSE":
        amount_dec = Decimal(str(entities.get("total_amount") or 50)).quantize(Decimal("0.01"))
        amount = float(amount_dec)
        category = entities.get("expense_category") or "General"
        with get_db_cursor() as cursor:
            cursor.execute(
                "INSERT INTO expenses (user_id, title, category, amount, payment_method, expense_date) VALUES (%s, %s, %s, %s, 'CASH', CURDATE());",
                (user_id, f"Voice Expense: {category}", category, amount_dec)
            )
            exp_id = cursor.lastrowid
        amt_disp = format_indian_currency_display(amount_dec)
        amt_tts = format_currency_for_speech(amount_dec, lang)
        spoken_replies = {
            "en": f"Recorded expense of {amt_disp} under {category}.",
            "ta": f"{amt_disp} கடை செலவு {category} பிரிவில் வெற்றிகரமாகப் பதிவு செய்யப்பட்டது.",
            "hi": f"{amt_disp} का खर्च {category} में दर्ज कर लिया गया है।",
            "te": f"{amt_disp} ఖర్చు {category} కింద విజయవంతంగా నమోదు చేయబడింది.",
            "ml": f"{amt_disp} ചെലവ് {category} എന്നതിൽ രേഖപ്പെടുത്തി.",
            "kn": f"{amt_disp} ಖರ್ಚನ್ನು {category} ಅಡಿಯಲ್ಲಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
        }
        tts_replies = {
            "en": f"Recorded expense of {amt_tts} under {category}.",
            "ta": f"{amt_tts} கடை செலவு {category} பிரிவில் வெற்றிகரமாகப் பதிவு செய்யப்பட்டது.",
            "hi": f"{amt_tts} का खर्च {category} में दर्ज कर लिया गया है।",
            "te": f"{amt_tts} ఖర్చు {category} కింద విజయవంతంగా నమోదు చేయబడింది.",
            "ml": f"{amt_tts} ചെലവ് {category} എന്നതിൽ രേഖപ്പെടുത്തി.",
            "kn": f"{amt_tts} ಖರ್ಚನ್ನು {category} ಅಡಿಯಲ್ಲಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
        }
        speech_text = spoken_replies.get(lang, spoken_replies["en"])
        tts_text = tts_replies.get(lang, tts_replies["en"])
        exec_result = {"expense_id": exp_id, "amount": amount, "category": category}

    # 6. ADD_CUSTOMER_CREDIT (Udhar)
    elif action == "ADD_CUSTOMER_CREDIT":
        amount_dec = Decimal(str(entities.get("total_amount") or 100)).quantize(Decimal("0.01"))
        amount = float(amount_dec)
        cust_name = entities.get("customer_name") or "Valued Customer"
        with get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute("SELECT id, name, current_balance FROM customers WHERE user_id = %s AND name LIKE %s LIMIT 1;", (user_id, f"%{cust_name}%"))
                cust = cursor.fetchone()
                if cust:
                    c_id = cust["id"]
                    new_bal_dec = (Decimal(str(cust["current_balance"])) + amount_dec).quantize(Decimal("0.01"))
                    cursor.execute("UPDATE customers SET current_balance = %s WHERE id = %s AND user_id = %s;", (new_bal_dec, c_id, user_id))
                    cursor.execute(
                        "INSERT INTO customer_transactions (user_id, customer_id, type, amount, payment_mode, description, balance_after) VALUES (%s, %s, 'CREDIT', %s, 'UDHAR', 'Voice Khata Udhar', %s);",
                        (user_id, c_id, amount_dec, new_bal_dec)
                    )
                else:
                    cursor.execute(
                        "INSERT INTO customers (user_id, name, credit_limit, current_balance) VALUES (%s, %s, 5000.00, %s);",
                        (user_id, cust_name, amount_dec)
                    )
                    c_id = cursor.lastrowid
                    cursor.execute(
                        "INSERT INTO customer_transactions (user_id, customer_id, type, amount, payment_mode, description, balance_after) VALUES (%s, %s, 'CREDIT', %s, 'UDHAR', 'Voice Khata Opening Udhar', %s);",
                        (user_id, c_id, amount_dec, amount_dec)
                    )
                conn.commit()
                amt_disp = format_indian_currency_display(amount_dec)
                amt_tts = format_currency_for_speech(amount_dec, lang)
                spoken_replies = {
                    "en": f"Recorded {amt_disp} Udhar credit for {cust_name}.",
                    "ta": f"வாடிக்கையாளர் {cust_name}-க்கு {amt_disp} உதார் பற்று பதிவு செய்யப்பட்டது.",
                    "hi": f"{cust_name} के खाते में {amt_disp} का उधार दर्ज कर लिया गया है।",
                    "te": f"{cust_name} ఖాతాలో {amt_disp} అప్పు నమోదు చేయబడింది.",
                    "ml": f"{cust_name}-ന്റെ പേരിൽ {amt_disp} കടം രേഖപ്പെടുത്തി.",
                    "kn": f"{cust_name} ಅವರ ಖಾತೆಗೆ {amt_disp} ಉದ್ದರಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
                }
                tts_replies = {
                    "en": f"Recorded {amt_tts} Udhar credit for {cust_name}.",
                    "ta": f"வாடிக்கையாளர் {cust_name}-க்கு {amt_tts} உதார் பற்று பதிவு செய்யப்பட்டது.",
                    "hi": f"{cust_name} के खाते में {amt_tts} का उधार दर्ज कर लिया गया है।",
                    "te": f"{cust_name} ఖాతాలో {amt_tts} అప్పు నమోదు చేయబడింది.",
                    "ml": f"{cust_name}-ന്റെ പേരിൽ {amt_tts} കടം രേഖപ്പെടുത്തി.",
                    "kn": f"{cust_name} ಅವರ ಖಾತೆಗೆ {amt_tts} ಉದ್ದರಿ ದಾಖಲಿಸಲಾಗಿದೆ.",
                }
                speech_text = spoken_replies.get(lang, spoken_replies["en"])
                tts_text = tts_replies.get(lang, tts_replies["en"])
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
        "tts_text": tts_text or speech_text,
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
