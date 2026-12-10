"""
KadaiMate - Multilingual AI Voice Assistant Service
Translates natural spoken Kirana queries into validated structured JSON actions.
Supports six languages: Tamil (தமிழ்), Hindi (हिन्दी), English, Telugu (తెలుగు),
Malayalam (മലയാളം), Kannada (ಕನ್ನಡ).
Uses Google Gemini API with robust offline/heuristic fallback.
"""

import os
import json
import re
from decimal import Decimal
from typing import Dict, Any, Optional, List, Tuple
from dotenv import load_dotenv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Language configurations with native names and speech recognition locales
LANGUAGES = {
    "en": {"name": "English", "code": "en-IN", "native": "English"},
    "ta": {"name": "Tamil", "code": "ta-IN", "native": "தமிழ்"},
    "hi": {"name": "Hindi", "code": "hi-IN", "native": "हिन्दी"},
    "te": {"name": "Telugu", "code": "te-IN", "native": "తెలుగు"},
    "ml": {"name": "Malayalam", "code": "ml-IN", "native": "മലയാളം"},
    "kn": {"name": "Kannada", "code": "kn-IN", "native": "ಕನ್ನಡ"},
}

# Currency indicators across all 6 languages
CURRENCY_WORDS = {
    # English
    "rupee", "rupees", "rs", "inr", "₹", "bucks",
    # Tamil
    "ரூபாய்", "ரூபாய்க்கு", "ரூ", "ரூபா", "விலைக்கு",
    # Hindi
    "रुपये", "रुपया", "रुपए", "रु", "रु.",
    # Telugu
    "రూపాయలు", "రూపాయలకు", "రూపాయి", "రూ",
    # Malayalam
    "രൂപ", "രൂപയ്ക്ക്", "രൂപക്ക്",
    # Kannada
    "ರೂಪಾಯಿ", "ರೂಪಾಯಿಗೆ", "ರೂ"
}

# Unit mappings across all 6 languages
UNIT_WORDS = {
    "kg": [
        "kg", "kgs", "kilo", "kilos", "kilogram", "kilograms",
        "கிலோ", "கிலோவுக்கு",
        "किलो", "किग्रा", "किलोग्राम",
        "కిలో", "కిలోలు", "కిలోల", "కిలోలకు",
        "കിലോ", "കിലോയ്ക്ക്",
        "ಕೆಜಿ", "ಕೆ.ಜಿ", "ಕಿಲೋ"
    ],
    "gm": [
        "gm", "gms", "gram", "grams", "g",
        "கிராம்", "கிராம்கள்",
        "ग्राम", "ग्रा",
        "గ్రాములు", "గ్రాము", "గ్రా",
        "ഗ്രാം", "ഗ്രാമുകൾ",
        "ಗ್ರಾಂ", "ಗ್ರಾಂಗಳು"
    ],
    "ltr": [
        "ltr", "liter", "liters", "litre", "litres", "l",
        "லிட்டர்", "லிட்டருக்கு", "லி",
        "लीटर", "ली",
        "లీటర్", "లీటర్లు",
        "ലിറ്റർ", "ലീറ്റർ",
        "ಲೀಟರ್"
    ],
    "ml": [
        "ml", "milliliter", "milliliters", "millilitre", "millilitres",
        "மில்லி", "மில்லிலிட்டர்", "மி.லி",
        "मिली", "मिलीलीटर", "एमएल",
        "మిల్లీ", "మిల్లీలీటర్", "ఎంఎల్",
        "മില്ലി", "മില്ലിലിറ്റർ", "എംഎൽ",
        "ಮಿಲಿ", "ಮಿಲಿಲೀಟರ್", "ಎಂಎಲ್"
    ],
    "packet": [
        "packet", "packets", "pkt", "pkts", "pack", "packs",
        "பாக்கெட்", "பாக்கெட்டுகள்", "பேக்கட்",
        "पैकेट", "पैक",
        "ప్యాకెట్", "ప్యాకెట్లు",
        "പാക്കറ്റ്", "പാക്കറ്റുകൾ",
        "ಪ್ಯಾಕೆಟ್", "ಪ್ಯಾಕೆಟ್‌ಗಳು", "ಪ್ಯಾಕೆಟ್ಗಳು"
    ],
    "pcs": [
        "pcs", "pc", "piece", "pieces", "unit", "units",
        "எண்ணிக்கை", "பீஸ்", "பீஸ்கள்",
        "पीस", "नग",
        "నగలు", "పీస్", "పీసులు",
        "പീസ്", "എണ്ണം",
        "ಪೀಸ್", "ಖಂಡ", "ಪೀಸ್‌ಗಳು"
    ],
    "box": [
        "box", "boxes",
        "பெட்டி", "டப்பா",
        "डिब्बा", "बॉक्स",
        "పెట్టె",
        "പെട്ടി",
        "ಪೆಟ್ಟಿಗೆ"
    ]
}

# Single & compound spoken number words across all 6 languages
SINGLE_NUMBER_WORDS = {
    # Fractions & Kirana quantities
    "half": 0.5, "quarter": 0.25, "three quarters": 0.75,
    "அரை": 0.5, "கால்": 0.25, "முக்கால்": 0.75, "ஒன்றரை": 1.5, "இரண்டரை": 2.5, "மூன்றரை": 3.5,
    "ஆधा": 0.5, "आधा": 0.5, "पाव": 0.25, "पौना": 0.75, "डेढ़": 1.5, "ढाई": 2.5, "साढ़े": 0.5,
    "అర": 0.5, "పావు": 0.25, "ముప్పావు": 0.75, "ఒకటిన్నర": 1.5, "రెండున్నర": 2.5, "మూడున్నర": 3.5,
    "അര": 0.5, "കാൽ": 0.25, "മുക്കാൽ": 0.75, "ഒന്നര": 1.5, "രണ്ടര": 2.5, "മൂന്നര": 3.5,
    "ಅರ್ಧ": 0.5, "ಕಾಲು": 0.25, "ಮುಕ್ಕಾಲು": 0.75, "ಒಂದೂವರೆ": 1.5, "ಎರಡೂವರೆ": 2.5, "ಮೂರಾವರೆ": 3.5,

    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    "hundred": 100, "two hundred": 200, "two hundred fifty": 250, "five hundred": 500,
    "thousand": 1000, "one thousand five hundred": 1500, "two thousand": 2000, "lakh": 100000, "crore": 10000000,

    # Tamil
    "ஒன்று": 1, "ஒன்னு": 1, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "இரு": 2,
    "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5,
    "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10, "பதினைந்து": 15, "பதினஞ்சு": 15,
    "இருபது": 20, "இருபத்தைந்து": 25, "முப்பது": 30, "நாற்பது": 40, "ஐம்பது": 50,
    "நூறு": 100, "இருநூறு": 200, "இருநூற்று ஐம்பது": 250, "இருநூற்றைம்பது": 250, "ஐநூறு": 500,
    "ஆயிரம்": 1000, "ஆயிரத்து ஐநூறு": 1500, "இரண்டாயிரம்": 2000, "ஐயாயிரம்": 5000, "பத்தாயிரம்": 10000,
    "லட்சம்": 100000, "கோடி": 10000000,

    # Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "पंद्रह": 15, "बीस": 20, "पच्चीस": 25,
    "तीस": 30, "चालीस": 40, "पचास": 50, "सौ": 100, "दो सौ": 200, "ढाई सौ": 250,
    "दो सौ पचास": 250, "पाँच सौ": 500, "पांच सौ": 500, "हजार": 1000, "हज़ार": 1000,
    "पंद्रह सौ": 1500, "डेढ़ हजार": 1500, "दो हजार": 2000, "दो हज़ार": 2000,
    "पांच हजार": 5000, "दस हजार": 10000, "लाख": 100000, "करोड़": 10000000,

    # Telugu
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7,
    "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "ఇరవై": 20, "ఇరవై ఐదు": 25, "యాభై": 50,
    "వంద": 100, "రెండు వందలు": 200, "రెండు వందల యాభై": 250, "ఐదు వందలు": 500,
    "వెయ్యి": 1000, "రెండు వేలు": 2000, "లక్ష": 100000, "కోటి": 10000000,

    # Malayalam
    "ഒന്ന്": 1, "ഒരു": 1, "രണ്ട്": 2, "മൂന്ന്": 3, "നാല്": 4, "അഞ്ച്": 5, "ആറ്": 6,
    "ഏഴ്": 7, "എട്ട്": 8, "ഒമ്പത്": 9, "പത്ത്": 10, "ഇരുപത്": 20, "ഇരുപത്തഞ്ച്": 25,
    "അമ്പത്": 50, "നൂറ്": 100, "ഇരുന്നൂറ്": 200, "ഇരുന്നൂറ്റി അമ്പത്": 250, "അഞ്ഞൂറ്": 500,
    "ആയിരം": 1000, "ആയിരത്തി അഞ്ഞൂറ്": 1500, "രണ്ടായിരം": 2000, "ലക്ഷം": 100000, "കോടി": 10000000,

    # Kannada
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7,
    "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10, "ಇಪ್ಪತ್ತು": 20, "ಇಪ್ಪತ್ತೈದು": 25, "ಐವತ್ತು": 50,
    "ನೂರು": 100, "ಇನ್ನೂರು": 200, "ಇನ್ನೂರ ಐವತ್ತು": 250, "ಐನೂರು": 500,
    "ಸಾವಿರ": 1000, "ಎರಡು ಸಾವಿರ": 2000, "ಲಕ್ಷ": 100000, "ಕೋಟಿ": 10000000,
}

# Multiplier scales
MULT_WORDS = {
    "crore": 10000000, "crores": 10000000, "கோடி": 10000000, "करोड़": 10000000, "కోటి": 10000000, "കോടി": 10000000, "ಕೋಟಿ": 10000000,
    "lakh": 100000, "lakhs": 100000, "லட்சம்": 100000, "लाख": 100000, "లక్ష": 100000, "ലക്ഷം": 100000, "ಲಕ್ಷ": 100000,
    "thousand": 1000, "thousands": 1000, "ஆயிரம்": 1000, "ஆயிரத்து": 1000, "हजार": 1000, "हज़ार": 1000, "వెయ్యి": 1000, "వేలు": 1000, "వేల": 1000, "ആയിരം": 1000, "ಸಾವಿರ": 1000,
    "hundred": 100, "hundreds": 100, "நூறு": 100, "सौ": 100, "వంద": 100, "వందల": 100, "നൂറ്": 100, "ನೂರು": 100,
}

# Common kirana store items across 6 languages
KIRANA_ITEMS = [
    # English
    {"canon": "Rice", "terms": ["rice", "basmati", "boiled rice"]},
    {"canon": "Sugar", "terms": ["sugar", "white sugar"]},
    {"canon": "Milk", "terms": ["milk", "dairy milk", "curd"]},
    {"canon": "Oil", "terms": ["oil", "cooking oil", "sunflower oil", "groundnut oil"]},
    {"canon": "Atta", "terms": ["atta", "wheat flour", "flour", "maida"]},
    {"canon": "Dal", "terms": ["dal", "toor dal", "moong dal", "urad dal", "lentils"]},
    {"canon": "Tea", "terms": ["tea", "tea powder", "chai"]},
    {"canon": "Soap", "terms": ["soap", "detergent", "washing powder"]},
    {"canon": "Biscuits", "terms": ["biscuit", "biscuits", "cookies"]},
    {"canon": "Eggs", "terms": ["egg", "eggs"]},
    # Tamil
    {"canon": "Rice", "terms": ["அரிசி", "சாப்பாடு அரிசி", "பொன்னி", "சாப்பாட்டு அரிசி", "பச்சரிசி", "புழுங்கல் அரிசி", "பாஸ்மதி", "சீரக சம்பா"]},
    {"canon": "Sugar", "terms": ["சர்க்கரை", "சீனி", "நாட்டுச்சர்க்கரை", "வெல்லம்", "கல்கண்டு"]},
    {"canon": "Milk", "terms": ["பால்", "தயிர்", "பால் பாக்கெட்", "மோர்", "நெய்", "வெண்ணெய்"]},
    {"canon": "Oil", "terms": ["எண்ணெய்", "நல்லெண்ணெய்", "கடலை எண்ணெய்", "தேங்காய் எண்ணெய்", "ரீஃபைண்ட்", "சூரியகாந்தி எண்ணெய்"]},
    {"canon": "Atta", "terms": ["ஆட்டா", "கோதுமை", "மாவு", "மைதா", "ரவை", "கடலை மாவு"]},
    {"canon": "Dal", "terms": ["பருப்பு", "துவரம் பருப்பு", "பாசிப்பருப்பு", "உளுந்து", "கடலைப்பருப்பு", "சுண்டல்"]},
    {"canon": "Tea", "terms": ["டீ", "டீ தூள்", "தேயிலை", "காபி", "காபி தூள்"]},
    {"canon": "Soap", "terms": ["சோப்", "சோப்பு", "துணி சோப்பு", "சர்ப்", "டிடர்ஜென்ட்"]},
    {"canon": "Biscuits", "terms": ["பிஸ்கட்", "ரஸ்க்", "சிப்ஸ்"]},
    {"canon": "Eggs", "terms": ["முட்டை", "கோழி முட்டை"]},
    # Hindi
    {"canon": "Rice", "terms": ["चावल", "बासमती चावल", "कोलम", "सेला", "भात"]},
    {"canon": "Sugar", "terms": ["चीनी", "शक्कर", "गुड़", "बुरा", "खांड"]},
    {"canon": "Milk", "terms": ["दूध", "दही", "मिल्क", "घी", "छाछ", "मक्खन", "पनीर"]},
    {"canon": "Oil", "terms": ["तेल", "सरसों का तेल", "रिफाइंड तेल", "मीठा तेल", "सोयाबीन तेल"]},
    {"canon": "Atta", "terms": ["आटा", "गेहूं का आटा", "मैदा", "सूजी", "रवा", "बेसन"]},
    {"canon": "Dal", "terms": ["दाल", "अरहर दाल", "मूंग दाल", "चना दाल", "उड़द दाल", "मसूर दाल"]},
    {"canon": "Tea", "terms": ["चाय", "चायपत्ती", "कॉफी"]},
    {"canon": "Soap", "terms": ["साबुन", "डिटर्जेंट", "सर्फ"]},
    {"canon": "Biscuits", "terms": ["बिस्कुट", "बिस्कुट पैकेट", "नमकीन", "टोस्ट"]},
    {"canon": "Eggs", "terms": ["अंडा", "अंडे"]},
    # Telugu
    {"canon": "Rice", "terms": ["బియ్యం", "అన్నం", "బాస్మతి", "సోనా మసూరి", "వడ్లు"]},
    {"canon": "Sugar", "terms": ["చక్కెర", "పంచదార", "బెల్లం"]},
    {"canon": "Milk", "terms": ["పాలు", "పెరుగు", "మజ్జిగ", "నెయ్యి", "వెన్న"]},
    {"canon": "Oil", "terms": ["నూనె", "వంట నూనె", "వేరుశనగ నూనె", "నువ్వుల నూనె"]},
    {"canon": "Atta", "terms": ["పిండి", "గోధుమ పిండి", "మైదా", "రవ్వ", "శనగపిండి"]},
    {"canon": "Dal", "terms": ["పప్పు", "కందిపప్పు", "పెసరపప్పు", "శనగపప్పు", "మినప్పప్పు"]},
    {"canon": "Tea", "terms": ["టీ", "టీ పొడి", "చాయ్", "కాఫీ"]},
    {"canon": "Soap", "terms": ["సబ్బు", "సబ్బులు", "సర్ఫ్", "డిటర్జెంట్"]},
    {"canon": "Biscuits", "terms": ["బిస్కెట్లు", "బిస్కెట్", "స్నాక్స్"]},
    {"canon": "Eggs", "terms": ["గుడ్లు", "గుడ్డు", "కోడిగుడ్లు"]},
    # Malayalam
    {"canon": "Rice", "terms": ["അരി", "മട്ടയരി", "പൊന്നി", "പച്ചരി", "പുഴുക്കലരി"]},
    {"canon": "Sugar", "terms": ["പഞ്ചസാര", "ശർക്കര", "കരിപ്പെട്ടി"]},
    {"canon": "Milk", "terms": ["പാൽ", "തൈര്", "മോര്", "നെയ്യ്", "വെണ്ണ"]},
    {"canon": "Oil", "terms": ["എണ്ണ", "വെളിച്ചെണ്ണ", "പാമോലിൻ"]},
    {"canon": "Atta", "terms": ["ആട്ട", "ഗോതമ്പ് മാവ്", "മൈദ", "റവ", "അരിപ്പൊടി"]},
    {"canon": "Dal", "terms": ["പരിപ്പ്", "ചെറുപയർ", "തുവരപ്പരിപ്പ്", "കടല", "ഉഴുന്ന്"]},
    {"canon": "Tea", "terms": ["ചായ", "ചായപ്പൊടി", "കാപ്പി"]},
    {"canon": "Soap", "terms": ["സോപ്പ്", "സോപ്പ് പൊടി", "ഡിറ്റർജന്റ്"]},
    {"canon": "Biscuits", "terms": ["ബിസ്‌ക്കറ്റ്"]},
    {"canon": "Eggs", "terms": ["മുട്ട", "കോഴിമുട്ട"]},
    # Kannada
    {"canon": "Rice", "terms": ["ಅಕ್ಕಿ", "ಅಕ್ಕಿಯನ್ನು", "ಅನ್ನ", "ಸೋನಾ ಮಸೂರಿ", "ಬಾಸ್ಮತಿ"]},
    {"canon": "Sugar", "terms": ["ಸಕ್ಕರೆ", "ಬೆಲ್ಲ"]},
    {"canon": "Milk", "terms": ["ಹಾಲು", "ಮೊಸರು", "ಮಜ್ಜಿಗೆ", "ತುಪ್ಪ", "ಬೆಣ್ಣೆ"]},
    {"canon": "Oil", "terms": ["ಎಣ್ಣೆ", "ಅಡುಗೆ ಎಣ್ಣೆ", "ಕಡಲೆಕಾಯಿ ಎಣ್ಣೆ", "ಕೊಬ್ಬರಿ ಎಣ್ಣೆ"]},
    {"canon": "Atta", "terms": ["ಹಿಟ್ಟು", "ಗೋಧಿ ಹಿಟ್ಟು", "ಮೈದಾ", "ರವೆ", "ಕಡಲೆ ಹಿಟ್ಟು"]},
    {"canon": "Dal", "terms": ["ಬೇಳೆ", "ತೊಗರಿ ಬೇಳೆ", "ಕಡಲೆ ಬೇಳೆ", "ಹೆಸರು ಬೇಳೆ", "ಉದ್ದಿನ ಬೇಳೆ"]},
    {"canon": "Tea", "terms": ["ಚಹಾ", "ಟೀ ಪುಡಿ", "ಕಾಫಿ"]},
    {"canon": "Soap", "terms": ["ಸೋಪು", "ಸಾಬೂನು", "ಸರ್ಫ್", "ಡಿಟರ್ಜೆಂಟ್"]},
    {"canon": "Biscuits", "terms": ["ಬಿಸ್ಕತ್ತು", "ಬಿಸ್ಕಿಟ್"]},
    {"canon": "Eggs", "terms": ["ಮೊಟ್ಟೆ", "ಕೋಳಿ ಮೊಟ್ಟೆ"]},
]


SYSTEM_PROMPT = """
You are KadaiMate AI, an intelligent, vernacular voice assistant built specifically for Indian Kirana shopkeepers.
You understand retail store voice commands in six languages:
- English
- Tamil (தமிழ்)
- Hindi (हिन्दी)
- Telugu (తెలుగు)
- Malayalam (മലയാളം)
- Kannada (ಕನ್ನಡ)

Your job is to parse the shopkeeper's voice input and output ONLY a valid JSON object with the following schema:
{
  "action": "RECORD_SALE" | "ADD_STOCK" | "CHECK_STOCK" | "RECORD_EXPENSE" | "CHECK_REVENUE" | "ADD_CUSTOMER_CREDIT" | "CUSTOMER_PAYMENT" | "CLARIFICATION_NEEDED" | "UNKNOWN",
  "entities": {
    "product_name": string or null,
    "quantity": number or null,
    "unit": "kg" | "gm" | "ltr" | "ml" | "pcs" | "packet" or null,
    "unit_price": number or null,
    "total_amount": number or null,
    "customer_name": string or null,
    "payment_method": "CASH" | "UPI" | "CARD" | "UDHAR" or null,
    "expense_category": string or null,
    "notes": string or null
  },
  "requires_confirmation": boolean,
  "reply_text": string
}

Critical Instructions:
1. `reply_text` MUST be spoken natively in the EXACT language used by the user. Do not switch to English if the user spoke Tamil, Hindi, Telugu, Malayalam, or Kannada.
2. Distinguish Quantity from Price accurately: numbers followed by rupees/₹/ரூபாய்/रुपये/etc. are prices/amounts. Numbers followed by kg/packets/litres/pieces/etc. are quantities.
3. Handle natural Kirana sentence orders where price comes before quantity or vice versa (e.g. "for 250 rupees 5 kg rice sold" vs "5 kg rice sold for 250 rupees").
4. If a command is missing essential numbers for a financial transaction (e.g. "Sold rice" with no quantity and no price), set action to "CLARIFICATION_NEEDED" and ask the shopkeeper politely in their language.
5. In your confirmation reply_text, ALWAYS repeat the product name, the exact quantity with unit, and the total amount.
6. Quantities can be fractional (e.g. 1.5 kg, half kilo = 0.5 kg).
7. Output STRICT JSON only without Markdown blocks.
"""


def _normalize_kirana_text(text: str) -> str:
    """
    Cleans and standardizes input text:
    - Normalizes currency markers (₹, Rs., INR) with word boundaries so words like 'liters' are untouched.
    - Removes Indian and international comma grouping (1,00,000 -> 100000; 25,000 -> 25000).
    - Separates glued numbers from units across Latin and all Indic scripts (Devanagari through Malayalam).
    """
    t = text
    # Currency symbols to canonical markers (avoiding partial matches inside words like 'liters')
    t = re.sub(r"[₹]|\brs\.?(?=\s|\d|$)|\binr\b", " rupees ", t, flags=re.IGNORECASE)
    # Handle Indian & international grouped numbers like 1,00,000 or 25,000 -> 100000 / 25000
    t = re.sub(r"(?<=\d),(?=\d{2,3}(?:,|\b|\.))", "", t)
    # Separate glued digits and letters: e.g. 5kg -> 5 kg, 5किलो -> 5 किलो, 250rs -> 250 rs
    t = re.sub(r"(\d+(?:\.\d+)?)([a-zA-Z\u0900-\u0DFF]+)", r"\1 \2", t)
    return t


def _extract_numbers_with_context(text: str) -> List[Dict[str, Any]]:
    """
    High-precision multilingual number and context extractor.
    Identifies:
    - Number values (from digits, compound words, Indic scales, or fractions)
    - Context type: 'currency' (amount/price), 'unit' (quantity with unit), or 'standalone'
    - Specific canonical unit ('kg', 'gm', 'ltr', 'ml', 'packet', 'pcs', 'box')
    """
    norm = _normalize_kirana_text(text)
    low_text = norm.lower()

    # 1. Replace multi-word number phrases (e.g. 'two hundred fifty', 'two thousand')
    for phrase, val in sorted(SINGLE_NUMBER_WORDS.items(), key=lambda x: -len(x[0])):
        if " " in phrase and phrase in low_text:
            low_text = low_text.replace(phrase, f" {val} ")

    # 1b. Replace single number words when followed by a multiplier word (e.g. "ten thousand", "one lakh", "पांच हजार")
    mult_alt = "|".join(re.escape(m) for m in sorted(MULT_WORDS.keys(), key=lambda x: -len(x)))
    for word, val in sorted(SINGLE_NUMBER_WORDS.items(), key=lambda x: -len(x[0])):
        if " " not in word:
            if word.isascii():
                pat = rf"\b{re.escape(word)}\b(?=\s+(?:{mult_alt}))"
            else:
                pat = rf"(?<!\S){re.escape(word)}(?=\s+(?:{mult_alt}))"
            low_text = re.sub(pat, f" {val} ", low_text)

    # 2. Multipliers like "1.5 lakh" or "2 हजार" or "10 thousand"
    for mword, mval in sorted(MULT_WORDS.items(), key=lambda x: -len(x[0])):
        pattern = rf"(\d+(?:\.\d+)?)\s+{re.escape(mword)}"
        def _mult_rep(match, mv=mval):
            base_n = float(match.group(1))
            res = base_n * mv
            # Preserve integer representation when exact
            if res.is_integer():
                return f" {int(res)} "
            return f" {res} "
        low_text = re.sub(pattern, _mult_rep, low_text)

    # 3. Token-by-token evaluation
    words = low_text.split()
    entities_found = []

    def get_unit_from_word(w: str) -> Optional[str]:
        clean_w = w.strip(".,!?")
        for u_canon, u_list in UNIT_WORDS.items():
            if clean_w in u_list:
                return u_canon
        return None

    def is_curr_word(w: str) -> bool:
        clean_w = w.strip(".,!?")
        return clean_w in CURRENCY_WORDS

    i = 0
    while i < len(words):
        w = words[i].strip(".,!?")
        val = None

        if re.match(r"^\d+(?:\.\d+)?$", w):
            val = float(w)
        elif w in SINGLE_NUMBER_WORDS:
            val = float(SINGLE_NUMBER_WORDS[w])

        if val is not None:
            ctx_type = "standalone"
            unit_val = None

            # Lookahead up to 3 words for unit or currency
            for dist in range(1, 4):
                if i + dist < len(words):
                    next_w = words[i + dist].strip(".,!?")
                    u = get_unit_from_word(next_w)
                    if u:
                        ctx_type = "unit"
                        unit_val = u
                        break
                    elif is_curr_word(next_w):
                        ctx_type = "currency"
                        break

            # Lookbehind up to 2 words if still standalone
            if ctx_type == "standalone":
                for dist in range(1, 3):
                    if i - dist >= 0:
                        prev_w = words[i - dist].strip(".,!?")
                        u = get_unit_from_word(prev_w)
                        if u:
                            ctx_type = "unit"
                            unit_val = u
                            break
                        elif is_curr_word(prev_w):
                            ctx_type = "currency"
                            break

            entities_found.append({"val": val, "type": ctx_type, "unit": unit_val})
        i += 1

    return entities_found


def _extract_product_name(text_lower: str) -> Optional[str]:
    """
    Matches known Kirana grocery commodities across all supported regional languages.
    Returns canonical product name or None if no match.
    """
    for item in KIRANA_ITEMS:
        for term in item["terms"]:
            if term.lower() in text_lower:
                return item["canon"]
    return None


def _parse_with_gemini(text: str, language: str) -> Optional[Dict[str, Any]]:
    """
    Calls the Google Gemini API using google-genai SDK to parse intent into structured JSON.
    """
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        return None

    try:
        from google import genai
        client = genai.Client(api_key=GEMINI_API_KEY)
        
        prompt = f"""
Language: {LANGUAGES.get(language, {}).get('name', 'English')} (Native: {LANGUAGES.get(language, {}).get('native', 'English')})
User input: "{text}"

Parse this input according to the system instructions. Output JSON ONLY.
"""
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={"system_instruction": SYSTEM_PROMPT, "temperature": 0.1}
        )
        
        raw_text = response.text.strip()
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]
            
        data = json.loads(raw_text.strip())
        return data
    except Exception:
        return None


def _rule_based_fallback(text: str, language: str) -> Dict[str, Any]:
    """
    High-accuracy, order-independent rule parser supporting Indian Kirana voice patterns across
    Tamil, Hindi, English, Telugu, Malayalam, and Kannada.
    Properly isolates quantities, units, prices, handles compound numbers, and detects ambiguities.
    """
    t = text.lower().strip()
    product_name = _extract_product_name(t)
    num_entities = _extract_numbers_with_context(text)

    # Separate identified quantity from currency amounts
    qty = None
    unit = None
    amount = None

    for item in num_entities:
        if item["type"] == "currency" and amount is None:
            amount = item["val"]
        elif item["type"] == "unit" and qty is None:
            qty = item["val"]
            unit = item["unit"]

    # Fill unassigned standalone numbers
    for item in num_entities:
        if item["type"] == "standalone":
            if qty is None and amount is not None:
                qty = item["val"]
            elif amount is None and qty is not None:
                amount = item["val"]
            elif qty is None and amount is None:
                # If only one number without unit/currency:
                # If small (<= 20) and product is present, usually quantity
                if item["val"] <= 20 and product_name:
                    qty = item["val"]
                else:
                    amount = item["val"]

    # Detect unit from text if not already attached to quantity
    if unit is None:
        for u_canon, u_list in UNIT_WORDS.items():
            if any(term in t for term in u_list):
                unit = u_canon
                break
    if unit is None:
        unit = "pcs"

    # Default fallback quantities if appropriate
    default_product = product_name or "General Item"

    # Detect per-unit pricing ("2 packets at ₹45 each", "10 items at ₹12 each")
    per_unit_markers = [
        "each", "per ", "apiece", "@",
        "ஒவ்வொன்றும்", "வீதம்",
        "प्रत्येक", "प्रति ", "हर एक",
        "ఒక్కొక్కటి", "చొప్పున",
        "ഒന്നിന്", "വീതം",
        "ಪ್ರತಿ ", "ಒಂದಕ್ಕೆ",
    ]
    is_per_unit = any(m in t for m in per_unit_markers)
    computed_unit_price = None
    if is_per_unit and qty is not None and amount is not None:
        unit_price_dec = Decimal(str(amount)).quantize(Decimal("0.01"))
        qty_dec = Decimal(str(qty))
        computed_unit_price = float(unit_price_dec)
        amount = float((qty_dec * unit_price_dec).quantize(Decimal("0.01")))

    # =========================================================================
    # 0. Quantity Correction Commands ("Correct the quantity from 5 to 8")
    # =========================================================================
    correction_keywords = [
        "correct", "change quantity", "update quantity", "make it", "instead of",
        "மாற்று", "திருத்து", "லிருந்து",
        "बदलो", "सही करो", "कर दो",
        "మార్చు", "సవరించు",
        "തിരുത്തുക", "മാറ്റുക",
        "ಬದಲಿಸಿ", "ಸರಿಪಡಿಸಿ",
    ]
    if any(k in t for k in correction_keywords):
        if not num_entities:
            clarifications = {
                "en": "Please specify the new quantity you would like to set.",
                "ta": "மாற்ற வேண்டிய புதிய அளவைத் தெளிவாகக் கூறவும்.",
                "hi": "कृपया नई सही मात्रा बताएं।",
                "te": "దయచేసి కొత్త సరైన పరిమాణాన్ని తెలపండి.",
                "ml": "ദയവായി പുതിയ ശരിയായ അളവ് വ്യക്തമാക്കുക.",
                "kn": "ದಯವಿಟ್ಟು ಹೊಸ ಸರಿಯಾದ ಪ್ರಮಾಣವನ್ನು ತಿಳಿಸಿ.",
            }
            return {
                "action": "CLARIFICATION_NEEDED",
                "entities": {"product_name": product_name},
                "requires_confirmation": True,
                "reply_text": clarifications.get(language, clarifications["en"]),
            }
        new_qty = num_entities[-1]["val"]
        prev_qty = num_entities[0]["val"] if len(num_entities) >= 2 else None
        corr_unit = unit if unit != "pcs" or any(u in t for u in UNIT_WORDS["pcs"]) else None
        replies = {
            "en": f"Quantity updated to {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + ".",
            "ta": f"அளவு {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + " ஆக மாற்றப்பட்டது.",
            "hi": f"मात्रा बदलकर {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + " कर दी गई है।",
            "te": f"పరిమాణం {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + "కి మార్చబడింది.",
            "ml": f"അളവ് {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + " ആയി തിരുത്തി.",
            "kn": f"ಪ್ರಮಾಣವನ್ನು {new_qty:g}" + (f" {corr_unit}" if corr_unit else "") + "ಗೆ ಬದಲಾಯಿಸಲಾಗಿದೆ.",
        }
        return {
            "action": "CORRECT_QUANTITY",
            "entities": {
                "product_name": product_name,
                "quantity": new_qty,
                "previous_quantity": prev_qty,
                "unit": corr_unit,
            },
            "requires_confirmation": True,
            "reply_text": replies.get(language, replies["en"]),
        }

    # =========================================================================
    # 1. Revenue / Collection / Today's Sales Check
    # =========================================================================
    is_revenue = any(k in t for k in [
        "revenue", "today sales", "collection", "income", "daily sales", "summary", "how much sale", "earnings",
        "வருமானம்", "இன்றைய விற்பனை", "கலெக்ஷன்", "எவ்வளவு விற்பனை", "கல்லா", "கல்லா கலெக்ஷன்", "இன்னைக்கு வரவு", "விற்பனை நிலவரம்",
        "कमाई", "कलेक्शन", "आज की बिक्री", "दैनिक बिक्री", "कितनी बिक्री हुई", "दुकान की कमाई", "गल्ला", "आज का गल्ला", "दुकान में कितना आया",
        "ఆదాయం", "కలెక్షన్", "ఈ రోజు అమ్మకాలు", "ఎంత అమ్మకం", "గల్లా", "ఈ రోజు గల్లా", "వ్యాపారం ఎంత అయింది",
        "വരുമാനം", "കലക്ഷൻ", "ഇന്നത്തെ വിൽപ്പന", "ആകെ വിൽപ്പന", "എത്രയായി", "കല്ല", "ഇന്നത്തെ വരവ്", "ബിസിനസ്സ് എത്രയായി",
        "ಆದಾಯ", "ಕಲೆಕ್ಷನ್", "ಇಂದಿನ ಮಾರಾಟ", "ಎಷ್ಟು ಮಾರಾಟ", "ಗಳಿಕೆ", "ಗಲ್ಲಾ", "ಇಂದಿನ ಗಲ್ಲಾ", "ವ್ಯಾಪಾರ ಎಷ್ಟಾಗಿದೆ"
    ]) or (
        ("today" in t or "day" in t) and ("sale" in t or "revenue" in t)
    )
    if is_revenue:
        replies = {
            "en": "Checking today's sales and revenue for you.",
            "ta": "இன்றைய விற்பனை மற்றும் வருமான விவரங்களை எடுக்கிறேன்.",
            "hi": "आज की कुल बिक्री और कमाई की जांच की जा रही है।",
            "te": "ఈ రోజు అమ్మకాలు మరియు ఆదాయ వివరాలు చూస్తున్నాను.",
            "ml": "ഇന്നത്തെ വിൽപ്പനയും വരുമാനവും പരിശോധിക്കുന്നു.",
            "kn": "ಇಂದಿನ ಮಾರಾಟ ಮತ್ತು ಆದಾಯ ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "CHECK_REVENUE",
            "entities": {},
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # 2. Add Stock (Restock)
    # =========================================================================
    is_add_stock = any(k in t for k in [
        "add stock", "stock add", "restock", "purchase stock",
        "ஸ்டாக்கில் சேர்", "சரக்கு சேர்", "ஸ்டாக் சேர்", "ஸ்டாக்கில்", "சரக்கு வந்துச்சு", "சரக்கு ஏற்று", "ஸ்டாக் ஏற்று", "சரக்கு போடு",
        "स्टॉक में जोड़ो", "नया माल आया", "स्टॉक जोड़ो", "माल चढ़ाओ", "नया स्टॉक", "स्टॉक में डालो", "माल आया",
        "నిల్వ చేర్చు", "స్టాక్ లో జోడించు", "స్టాక్ చేర్చు", "స్టాక్‌లో చేర్చు", "కొత్త సరుకు వచ్చింది", "సరుకు నిల్వ", "స్టాక్ వేయి",
        "സ്റ്റോക്കിൽ ചേർക്കൂ", "പുതിയ സാധനം ചേർക്കൂ", "സ്റ്റോക്ക് ചേർക്കുക", "സാധനം കയറ്റുക", "സ്റ്റോക്കിൽ ഇടുക", "പുതിയ സ്റ്റോക്ക്",
        "ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಿ", "ದಾಸ್ತಾನು ಸೇರಿಸಿ", "ಸ್ಟಾಕ್ ಸೇರಿಸಿ", "ಹೊಸ ಸರಕು ಬಂತು", "ದಾಸ್ತಾನು ಹಾಕಿ", "ಸ್ಟಾಕ್‌ಗೆ ಸೇರಿಸಿ"
    ]) or (
        ("add" in t or "added" in t) and "stock" in t
    ) or (
        ("ஸ்டாக்" in t or "சரக்கு" in t) and ("சேர்" in t or "போடு" in t)
    ) or (
        ("स्टॉक" in t or "माल" in t) and ("जोड़ो" in t or "डालो" in t or "मिलाओ" in t)
    ) or (
        ("నిల్వ" in t or "స్టాక్" in t) and ("చేర్చు" in t or "జోడించు" in t)
    ) or (
        ("സ്റ്റോക്ക്" in t or "സാധനം" in t) and ("ചേർ" in t or "കൂട്ടുക" in t)
    ) or (
        ("ದಾಸ್ತಾನು" in t or "ದಾಸ್ತಾನಿಗೆ" in t or "ಸ್ಟಾಕ್" in t) and ("ಸೇರಿಸಿ" in t or "ಹಾಕಿ" in t)
    )

    if is_add_stock:
        # Check if quantity is missing -> ask for confirmation rather than silently guessing
        actual_qty = qty if qty is not None else (amount if not any(c in t for c in CURRENCY_WORDS) else None)
        if actual_qty is None:
            clarifications = {
                "en": f"Please specify the exact quantity to add for {default_product}.",
                "ta": f"{default_product} எவ்வளவு அளவு ஸ்டாக்கில் சேர்க்க வேண்டும் என்பதைக் கூறவும்.",
                "hi": f"कृपया बताएं कि {default_product} की कितनी मात्रा स्टॉक में जोड़नी है।",
                "te": f"{default_product} ఎంత పరిమాణం స్టాక్‌లో చేర్చాలో తెలపండి.",
                "ml": f"{default_product} എത്ര അളവ് സ്റ്റോക്കിൽ ചേർക്കണമെന്ന് വ്യക്തമാക്കുക.",
                "kn": f"{default_product} ಎಷ್ಟು ಪ್ರಮಾಣವನ್ನು ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಬೇಕು ಎಂದು ತಿಳಿಸಿ.",
            }
            return {
                "action": "CLARIFICATION_NEEDED",
                "entities": {"product_name": default_product, "unit": unit},
                "requires_confirmation": True,
                "reply_text": clarifications.get(language, clarifications["en"])
            }

        replies = {
            "en": f"Adding {actual_qty} {unit} of {default_product} to inventory.",
            "ta": f"{actual_qty} {unit} {default_product} ஸ்டாக்கில் வெற்றிகரமாக சேர்க்கப்படுகிறது.",
            "hi": f"{actual_qty} {unit} {default_product} स्टॉक में जोड़ा जा रहा है।",
            "te": f"{actual_qty} {unit} {default_product} స్టాక్ లో చేర్చబడుతోంది.",
            "ml": f"{actual_qty} {unit} {default_product} സ്റ്റോക്കിൽ ചേർക്കുന്നു.",
            "kn": f"{actual_qty} {unit} {default_product} ದಾಸ್ತಾನಿಗೆ ಸೇರಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "ADD_STOCK",
            "entities": {
                "product_name": default_product,
                "quantity": actual_qty,
                "unit": unit,
                "unit_price": computed_unit_price,
                "total_amount": amount,
            },
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # 3. Stock Check
    # =========================================================================
    is_check_stock = any(k in t for k in [
        "check stock", "how much stock", "available stock", "inventory", "stock status",
        "இருப்பு", "சரக்கு எவ்வளவு",
        "स्टॉक चेक", "सामान कितना है", "माल कितना बचा",
        "సరుకు ఎంత ఉంది", "స్టాక్ చెక్",
        "സാധനം എത്രയുണ്ട്", "സ്റ്റോക്ക് പരിശോധിക്കുക",
        "ದಾಸ್ತಾನು ಎಷ್ಟಿದೆ", "ದಾಸ್ತಾನು ಪರಿಶೀಲಿಸಿ"
    ]) or (
        "stock" in t and ("check" in t or "how" in t or "status" in t or "much" in t or "available" in t or "of" in t)
    ) or (
        "ஸ்டாக்" in t and ("எவ்வளவு" in t or "சரிபார்" in t or "காட்டு" in t)
    ) or (
        "स्टॉक" in t and ("चेक" in t or "कितना" in t or "दिखाओ" in t or "बताओ" in t)
    ) or (
        ("స్టాక్" in t or "నిల్వ" in t) and ("ఎంత" in t or "చెక్" in t or "చూడు" in t)
    ) or (
        "സ്റ്റോക്ക്" in t and ("എത്ര" in t or "പരിശോധിക്കുക" in t or "നോക്കൂ" in t)
    ) or (
        ("ದಾಸ್ತಾನು" in t or "ಸ್ಟಾಕ್" in t) and ("ಎಷ್ಟಿದೆ" in t or "ಪರಿಶೀಲಿಸಿ" in t or "ತೋರಿಸಿ" in t)
    )

    if is_check_stock:
        replies = {
            "en": f"Checking current inventory stock for {default_product}.",
            "ta": f"{default_product} தற்போதைய கையிருப்பு விவரங்களை சரிபார்க்கிறேன்.",
            "hi": f"{default_product} के वर्तमान स्टॉक की जानकारी जांची जा रही है।",
            "te": f"{default_product} ప్రస్తుత స్టాక్ వివరాలు చూస్తున్నాను.",
            "ml": f"{default_product} നിലവിലെ സ്റ്റോക്ക് വിവരങ്ങൾ പരിശോധിക്കുന്നു.",
            "kn": f"{default_product} ಪ್ರಸ್ತುತ ದಾಸ್ತಾನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "CHECK_STOCK",
            "entities": {"product_name": default_product},
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # 4. Sale Recording
    # =========================================================================
    sale_keywords = [
        "sold", "sell", "sale", "bill",
        "விற்றது", "விற்பனை", "விற்றேன்", "வித்தேன்", "வித்தது", "வித்துட்டேன்", "குடுத்தேன்", "சேல்ஸ்", "பில் போடு", "பில் பண்ணு",
        "बेचा", "बेचो", "बिक्री", "बेची", "बेच दिया", "बिका", "सेल किया", "बिल बनाओ", "बिल काटो", "दिया",
        "అమ్మాను", "అమ్మకం", "విక్రయ", "బిల్లు", "అమ్మేసాను", "అమ్మిన", "సేల్ చేశాను", "బిల్లు వేయి", "బిల్ చెయ్",
        "വിറ്റു", "വിൽക്കുക", "ബിൽ ചെയ്യുക", "വിറ്റുപോയി", "വിൽപന", "വിറ്റുകിട്ടി", "കൊടുത്തു", "ബിൽ ഇടുക",
        "ಮಾರಾಟ", "ಮಾರಿದೆ", "ಮಾರಿದ್ದೇನೆ", "ಮಾರಾಟವಾಯಿತು", "ಕೊಟ್ಟೆ", "ಬಿಲ್ ಮಾಡಿ", "ಸೇಲ್ ಆಯ್ತು"
    ]
    if any(k in t for k in sale_keywords):
        # Ambiguity check: if quantity is absent (even if amount is present, or both absent)
        if qty is None:
            clarifications = {
                "en": f"Please specify the quantity and selling price for {default_product}.",
                "ta": f"{default_product} விற்பனைக்கான அளவு மற்றும் விலையைத் தெளிவாகக் கூறவும்.",
                "hi": f"{default_product} की बिक्री के लिए मात्रा और कीमत बताएं।",
                "te": f"{default_product} అమ్మకానికి పరిమాణం మరియు ధరను తెలపండి.",
                "ml": f"{default_product} വിൽപ്പനയുടെ അളവും വിലയും വ്യക്തമാക്കുക.",
                "kn": f"{default_product} ಮಾರಾಟದ ಪ್ರಮಾಣ ಮತ್ತು ಬೆಲೆಯನ್ನು ತಿಳಿಸಿ.",
            }
            return {
                "action": "CLARIFICATION_NEEDED",
                "entities": {"product_name": default_product, "total_amount": amount},
                "requires_confirmation": True,
                "reply_text": clarifications.get(language, clarifications["en"])
            }

        final_qty = qty
        final_amount = amount

        price_phrase = f" for ₹{final_amount}" if final_amount else ""
        replies = {
            "en": f"Recording sale of {final_qty} {unit} {default_product}{price_phrase}.",
            "ta": f"{final_qty} {unit} {default_product} விற்பனை பதிவு செய்யப்படுகிறது.",
            "hi": f"{final_qty} {unit} {default_product} की बिक्री दर्ज की जा रही है।",
            "te": f"{final_qty} {unit} {default_product} అమ్మకం నమోదు చేయబడుతోంది.",
            "ml": f"{final_qty} {unit} {default_product} വിൽപ്പന രേഖപ്പെടുത്തുന്നു.",
            "kn": f"{final_qty} {unit} {default_product} ಮಾರಾಟ ದಾಖಲಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "RECORD_SALE",
            "entities": {
                "product_name": default_product,
                "quantity": final_qty,
                "unit": unit,
                "unit_price": computed_unit_price,
                "total_amount": final_amount,
                "payment_method": "CASH"
            },
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # 5. Customer Credit / Udhar
    # =========================================================================
    udhar_keywords = [
        "udhar", "credit", "khata", "due",
        "கடன்", "பற்று", "உதார்", "காதா", "பாக்கி", "உதார் கடன்",
        "उधार", "खाता", "बकाया", "बाकी", "उधारी",
        "అప్పు", "బాకీ", "ఉధార్", "ఖాతా", "అరువు",
        "കടം", "ബാക്കി", "ഉദ്ധാർ", "ഖാത", "കടമായി",
        "ಉದ್ದರಿ", "ಸಾಲ", "ಖಾತೆ", "ಬಾಕಿ", "ಉದ್ರಿ"
    ]
    if any(k in t for k in udhar_keywords):
        credit_amount = amount or qty or (num_entities[0]["val"] if num_entities else None)
        if credit_amount is None:
            clarifications = {
                "en": "Please specify the customer name and credit amount for Udhar.",
                "ta": "உதார் கடனுக்கான வாடிக்கையாளர் பெயர் மற்றும் தொகையை தெளிவாகக் கூறவும்.",
                "hi": "कृपया उधार के लिए ग्राहक का नाम और राशि बताएं।",
                "te": "దయచేసి కస్టమర్ పేరు మరియు అప్పు మొత్తాన్ని తెలపండి.",
                "ml": "ഉപഭോക്താവിന്റെ പേരും കടം തുകയും വ്യക്തമാക്കുക.",
                "kn": "ದಯವಿಟ್ಟು ಗ್ರಾಹಕರ ಹೆಸರು ಮತ್ತು ಉದ್ದರಿ ಮೊತ್ತವನ್ನು ತಿಳಿಸಿ.",
            }
            return {
                "action": "CLARIFICATION_NEEDED",
                "entities": {},
                "requires_confirmation": True,
                "reply_text": clarifications.get(language, clarifications["en"])
            }

        replies = {
            "en": f"Recording ₹{credit_amount:,.2f} customer credit in Khata.",
            "ta": f"₹{credit_amount:,.2f} வாடிக்கையாளர் உதார் பற்று பதிவு செய்யப்படுகிறது.",
            "hi": f"₹{credit_amount:,.2f} का ग्राहक उधार खाते में दर्ज किया जा रहा है।",
            "te": f"₹{credit_amount:,.2f} కస్టమర్ అప్పు ఖాతాలో నమోదు చేయబడుతోంది.",
            "ml": f"₹{credit_amount:,.2f} ഉപഭോക്തൃ കടം രേഖപ്പെടുത്തുന്നു.",
            "kn": f"₹{credit_amount:,.2f} ಗ್ರಾಹಕರ ಉದ್ದರಿ ದಾಖಲಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "ADD_CUSTOMER_CREDIT",
            "entities": {
                "total_amount": credit_amount,
                "customer_name": "Valued Customer",
                "payment_method": "UDHAR"
            },
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # 6. Expense Recording
    # =========================================================================
    expense_keywords = [
        "expense", "spent", "rent", "current bill", "electricity", "salary",
        "செலவு", "வாடகை", "மின்சார கட்டணம்", "சம்பளம்", "கரண்ட் பில்", "கடை செலவு", "மின்சார",
        "खर्च", "किराया", "बिजली बिल", "वेतन", "दुकान खर्च", "करंट बिल", "सैलरी",
        "ఖర్చు", "అద్దె", "కరెంట్ బిల్లు", "జీతం", "షాప్ ఖర్చు", "షాపు అద్దె",
        "ചെലവ്", "വാടക", "കറന്റ് ബിൽ", "ശമ്പളം", "കടച്ചെലവ്", "ഷോപ്പ് വാടക",
        "ಖರ್ಚು", "ಬಾಡಿಗೆ", "ಕರೆಂಟ್ ಬಿಲ್", "ಸಂಬಳ", "ಅಂಗಡಿ ಖರ್ಚು", "ಅಂಗಡಿ ಬಾಡಿಗೆ"
    ]
    if any(k in t for k in expense_keywords):
        exp_amount = amount or qty or (num_entities[0]["val"] if num_entities else None)
        if exp_amount is None:
            clarifications = {
                "en": "Please specify the expense amount and category.",
                "ta": "செலவுத் தொகை மற்றும் எதற்காக செலவிடப்பட்டது என்பதைக் கூறவும்.",
                "hi": "कृपया खर्च की राशि और किसलिए खर्च हुआ, बताएं।",
                "te": "దయచేసి ఖర్చు మొత్తం మరియు దేనికోసమో చెప్పండి.",
                "ml": "ചെലവായ തുകയും അത് എന്തിനാണെന്നും വ്യക്തമാക്കുക.",
                "kn": "ದಯವಿಟ್ಟು ಖರ್ಚಿನ ಮೊತ್ತ ಮತ್ತು ಕಾರಣವನ್ನು ತಿಳಿಸಿ.",
            }
            return {
                "action": "CLARIFICATION_NEEDED",
                "entities": {},
                "requires_confirmation": True,
                "reply_text": clarifications.get(language, clarifications["en"])
            }

        category = "General"
        if any(w in t for w in ["electricity", "current", "மின்சார", "बिजली", "కరెంట్", "കറന്റ്", "ಕರೆಂಟ್"]):
            category = "Electricity"
        elif any(w in t for w in ["rent", "வாடகை", "किराया", "అద్దె", "വാടക", "ಬಾಡಿಗೆ"]):
            category = "Rent"
        elif any(w in t for w in ["salary", "சம்பளம்", "वेतन", "జీతం", "ശമ്പളം", "ಸಂಬಳ"]):
            category = "Salary"

        replies = {
            "en": f"Recording shop expense of ₹{exp_amount:,.2f} under {category}.",
            "ta": f"₹{exp_amount:,.2f} கடை செலவு {category} பிரிவில் பதிவு செய்யப்படுகிறது.",
            "hi": f"₹{exp_amount:,.2f} का दुकान खर्च {category} में दर्ज किया जा रहा है।",
            "te": f"₹{exp_amount:,.2f} దుకాణం ఖర్చు {category} కింద నమోదు చేయబడుతోంది.",
            "ml": f"₹{exp_amount:,.2f} കടച്ചെലവ് {category} എന്നതിൽ രേഖപ്പെടുത്തുന്നു.",
            "kn": f"₹{exp_amount:,.2f} ಅಂಗಡಿ ಖರ್ಚು {category} ಅಡಿಯಲ್ಲಿ ದಾಖಲಿಸಲಾಗುತ್ತಿದೆ.",
        }
        return {
            "action": "RECORD_EXPENSE",
            "entities": {
                "total_amount": exp_amount,
                "expense_category": category,
                "payment_method": "CASH"
            },
            "requires_confirmation": False,
            "reply_text": replies.get(language, replies["en"])
        }

    # =========================================================================
    # Default Unknown Fallback
    # =========================================================================
    fallbacks = {
        "en": f"Understood: '{text}'. Try saying '5 kg rice sold for 250 rupees' or 'Check today's revenue'.",
        "ta": f"புரிந்துகொண்டது: '{text}'. '5 கிலோ அரிசி 250 ரூபாய்க்கு விற்றேன்' அல்லது 'இன்றைய விற்பனை எவ்வளவு' என்று கூறிப்பாருங்கள்.",
        "hi": f"सुना गया: '{text}'। आप कह सकते हैं '5 किलो चावल 250 रुपये में बेचा' या 'आज की कुल कमाई बताओ'।",
        "te": f"వినబడింది: '{text}'. '5 కిలోల బియ్యం 250 రూపాయలకు అమ్మాను' లేదా 'ఈ రోజు అమ్మకాలు ఎంత' అని చెప్పండి.",
        "ml": f"കേട്ടു: '{text}'. '5 കിലോ അരി 250 രൂപയ്ക്ക് വിറ്റു' അല്ലെങ്കിൽ 'ഇന്നത്തെ ആകെ വിൽപ്പന എത്ര' എന്ന് പറയുക.",
        "kn": f"ಕೇಳಿಸಿದೆ: '{text}'. '5 ಕೆಜಿ ಅಕ್ಕಿ 250 ರೂಪಾಯಿಗೆ ಮಾರಾಟ' ಅಥವಾ 'ಇಂದಿನ ಮಾರಾಟ ಎಷ್ಟು' ಎಂದು ಹೇಳಿ.",
    }

    return {
        "action": "UNKNOWN",
        "entities": {},
        "requires_confirmation": False,
        "reply_text": fallbacks.get(language, fallbacks["en"])
    }


def process_voice_command(text: str, language: str = "en") -> Dict[str, Any]:
    """
    Main entrypoint: parses spoken input in one of the 6 languages.
    Uses Gemini API if available, with intelligent multilingual heuristic fallback.
    """
    lang = language if language in LANGUAGES else "en"
    parsed = _parse_with_gemini(text, lang)
    if not parsed or not isinstance(parsed, dict) or "action" not in parsed:
        parsed = _rule_based_fallback(text, lang)

    return {
        "success": True,
        "language": lang,
        "original_text": text,
        "detected_action": parsed.get("action", "UNKNOWN"),
        "parsed_entities": parsed.get("entities", {}),
        "requires_confirmation": parsed.get("requires_confirmation", False),
        "speech_reply": parsed.get("reply_text", "Command processed."),
    }
