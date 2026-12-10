"""
KadaiMate - Multilingual Number, Quantity & Currency Speech Formatter
Converts numeric values, Indian grouped numbers (thousands, lakhs, crores),
decimals, units, and rupee amounts into natural spoken text across 6 languages:
English (en), Tamil (ta), Hindi (hi), Telugu (te), Malayalam (ml), Kannada (kn).
"""

from decimal import Decimal, InvalidOperation
from typing import Dict, Tuple


def _to_decimal(value) -> Decimal:
    """Safely converts numeric input to Decimal without binary float artifacts."""
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def format_indian_number(value) -> str:
    """
    Formats a number using Indian numbering system grouping (e.g. 1,00,000; 10,000; 1,250).
    Strips unnecessary trailing .0 for whole numbers while preserving meaningful decimals.
    """
    d = _to_decimal(value).normalize()
    sign = "-" if d < 0 else ""
    d = abs(d)
    s = format(d, "f")
    if "." in s:
        int_part, dec_part = s.split(".", 1)
        dec_part = dec_part.rstrip("0")
    else:
        int_part, dec_part = s, ""

    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted_int = ",".join(groups) + "," + last3
    else:
        formatted_int = int_part

    if dec_part:
        return f"{sign}{formatted_int}.{dec_part}"
    return f"{sign}{formatted_int}"


def format_indian_currency_display(amount) -> str:
    """Formats currency for display with ₹ and Indian grouping (e.g. ₹1,250 or ₹45.50)."""
    d = _to_decimal(amount).quantize(Decimal("0.01"))
    s = format(abs(d), "f")
    int_part, dec_part = s.split(".", 1)
    grouped_int = format_indian_number(int_part)
    prefix = "-₹" if d < 0 else "₹"
    if dec_part == "00":
        return f"{prefix}{grouped_int}"
    return f"{prefix}{grouped_int}.{dec_part}"


# ---------------------------------------------------------------------------
# English Number-to-Words (Indian Scale: Thousand, Lakh, Crore)
# ---------------------------------------------------------------------------
_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen"
]
_EN_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"
]


def _int_to_words_en(n: int) -> str:
    if n == 0:
        return "zero"
    parts = []
    if n >= 10000000:
        crores, n = divmod(n, 10000000)
        parts.append(f"{_int_to_words_en(crores)} crore")
    if n >= 100000:
        lakhs, n = divmod(n, 100000)
        parts.append(f"{_int_to_words_en(lakhs)} lakh")
    if n >= 1000:
        thousands, n = divmod(n, 1000)
        parts.append(f"{_int_to_words_en(thousands)} thousand")
    if n >= 100:
        hundreds, n = divmod(n, 100)
        parts.append(f"{_EN_ONES[hundreds]} hundred")
    if n > 0:
        if n < 20:
            parts.append(_EN_ONES[n])
        else:
            tens, ones = divmod(n, 10)
            if ones:
                parts.append(f"{_EN_TENS[tens]} {_EN_ONES[ones]}")
            else:
                parts.append(_EN_TENS[tens])
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Multilingual Scale & Unit Dictionaries for Natural TTS
# ---------------------------------------------------------------------------
_LANG_SCALES: Dict[str, Dict[str, str]] = {
    "en": {"crore": "crore", "lakh": "lakh", "thousand": "thousand", "hundred": "hundred", "point": "point", "and": "and"},
    "ta": {"crore": "கோடி", "lakh": "லட்சம்", "thousand": "ஆயிரம்", "hundred": "நூறு", "point": "புள்ளி", "and": "மற்றும்"},
    "hi": {"crore": "करोड़", "lakh": "लाख", "thousand": "हज़ार", "hundred": "सौ", "point": "दशमलव", "and": "और"},
    "te": {"crore": "కోటి", "lakh": "లక్ష", "thousand": "వేల", "hundred": "వందల", "point": "పాయింట్", "and": "మరియు"},
    "ml": {"crore": "കോടി", "lakh": "ലക്ഷം", "thousand": "ആയിരം", "hundred": "നൂറ്", "point": "പോയിന്റ്", "and": ""},
    "kn": {"crore": "ಕೋಟಿ", "lakh": "ಲಕ್ಷ", "thousand": "ಸಾವಿರ", "hundred": "ನೂರು", "point": "ಪಾಯಿಂಟ್", "and": "ಮತ್ತು"},
}

_LANG_DIGITS: Dict[str, Tuple[str, ...]] = {
    "ta": ("பூஜ்ஜியம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது"),
    "hi": ("शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"),
    "te": ("సున్నా", "ఒకటి", "రెండు", "మూడు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది"),
    "ml": ("പൂജ്യം", "ഒന്ന്", "രണ്ട്", "മൂന്ന്", "നാല്", "അഞ്ച്", "ആറ്", "ഏഴ്", "എട്ട്", "ഒമ്പത്"),
    "kn": ("ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"),
}

_LANG_SPECIAL_NUMS: Dict[str, Dict[int, str]] = {
    "ta": {
        1: "ஒரு", 10: "பத்து", 100: "நூறு", 1000: "ஆயிரம்", 10000: "பத்தாயிரம்", 100000: "ஒரு லட்சம்"
    },
    "hi": {
        1: "एक", 10: "दस", 100: "सौ", 1000: "एक हज़ार", 10000: "दस हज़ार", 100000: "एक लाख"
    },
    "te": {
        1: "ఒక", 10: "పది", 100: "వంద", 1000: "ఒక వెయ్యి", 10000: "పది వేలు", 100000: "ఒక లక్ష"
    },
    "ml": {
        1: "ഒരു", 10: "പത്ത്", 100: "നൂറ്", 1000: "ആയിരം", 10000: "പതിനായിരം", 100000: "ഒരു ലക്ഷം"
    },
    "kn": {
        1: "ಒಂದು", 10: "ಹತ್ತು", 100: "ನೂರು", 1000: "ಒಂದು ಸಾವಿರ", 10000: "ಹತ್ತು ಸಾವಿರ", 100000: "ಒಂದು ಲಕ್ಷ"
    },
}

_UNIT_SPEECH: Dict[str, Dict[str, Tuple[str, str]]] = {
    # unit_code -> lang -> (singular, plural)
    "kg": {
        "en": ("kilogram", "kilograms"),
        "ta": ("கிலோ", "கிலோ"),
        "hi": ("किलो", "किलो"),
        "te": ("కిలో", "కిలోలు"),
        "ml": ("കിലോ", "കിലോ"),
        "kn": ("ಕೆಜಿ", "ಕೆಜಿ"),
    },
    "gm": {
        "en": ("gram", "grams"),
        "ta": ("கிராம்", "கிராம்"),
        "hi": ("ग्राम", "ग्राम"),
        "te": ("గ్రాము", "గ్రాములు"),
        "ml": ("ഗ്രാം", "ഗ്രാം"),
        "kn": ("ಗ್ರಾಂ", "ಗ್ರಾಂ"),
    },
    "ltr": {
        "en": ("litre", "litres"),
        "ta": ("லிட்டர்", "லிட்டர்"),
        "hi": ("लीटर", "लीटर"),
        "te": ("లీటర్", "లీటర్లు"),
        "ml": ("ലിറ്റർ", "ലിറ്റർ"),
        "kn": ("ಲೀಟರ್", "ಲೀಟರ್"),
    },
    "ml": {
        "en": ("millilitre", "millilitres"),
        "ta": ("மில்லிலிட்டர்", "மில்லிலிட்டர்"),
        "hi": ("मिलीलीटर", "मिलीलीटर"),
        "te": ("మిల్లీలీటర్", "మిల్లీలీటర్లు"),
        "ml": ("മില്ലിലിറ്റർ", "മില്ലിലിറ്റർ"),
        "kn": ("ಮಿಲಿಲೀಟರ್", "ಮಿಲಿಲೀಟರ್"),
    },
    "pcs": {
        "en": ("unit", "units"),
        "ta": ("எண்ணிக்கை", "எண்ணிக்கை"),
        "hi": ("पीस", "पीस"),
        "te": ("పీస్", "పీసులు"),
        "ml": ("എണ്ണം", "എണ്ണം"),
        "kn": ("ಪೀಸ್", "ಪೀಸ್‌ಗಳು"),
    },
    "packet": {
        "en": ("packet", "packets"),
        "ta": ("பாக்கெட்", "பாக்கெட்டுகள்"),
        "hi": ("पैकेट", "पैकेट"),
        "te": ("ప్యాకెట్", "ప్యాకెట్లు"),
        "ml": ("പാക്കറ്റ്", "പാക്കറ്റുകൾ"),
        "kn": ("ಪ್ಯಾಕೆಟ್", "ಪ್ಯಾಕೆಟ್‌ಗಳು"),
    },
    "box": {
        "en": ("box", "boxes"),
        "ta": ("பெட்டி", "பெட்டிகள்"),
        "hi": ("बॉक्स", "बॉक्स"),
        "te": ("పెట్టె", "పెట్టెలు"),
        "ml": ("പെട്ടി", "പെട്ടികൾ"),
        "kn": ("ಪೆಟ್ಟಿಗೆ", "ಪೆಟ್ಟಿಗೆಗಳು"),
    },
}

_CURRENCY_SPEECH: Dict[str, Tuple[str, str, str, str]] = {
    # lang -> (rupee_singular, rupee_plural, paise_singular, paise_plural)
    "en": ("rupee", "rupees", "paisa", "paise"),
    "ta": ("ரூபாய்", "ரூபாய்", "பைசா", "பைசா"),
    "hi": ("रुपया", "रुपये", "पैसा", "पैसे"),
    "te": ("రూపాయి", "రూపాయలు", "పైసా", "పైసలు"),
    "ml": ("രൂപ", "രൂപ", "പൈസ", "പൈസ"),
    "kn": ("ರೂಪಾಯಿ", "ರೂಪಾಯಿ", "ಪೈಸೆ", "ಪೈಸೆ"),
}

_FRACTION_WORDS: Dict[str, Dict[str, str]] = {
    "ta": {"0.5": "அரை", "1.5": "ஒன்றரை", "2.5": "இரண்டரை"},
    "hi": {"0.5": "आधा", "1.5": "डेढ़", "2.5": "ढाई"},
    "te": {"0.5": "అర", "1.5": "ఒకటిన్నర", "2.5": "రెండున్నర"},
    "ml": {"0.5": "അര", "1.5": "ഒന്നര", "2.5": "രണ്ടര"},
    "kn": {"0.5": "ಅರ್ಧ", "1.5": "ಒಂದೂವರೆ", "2.5": "ಎರಡೂವರೆ"},
}


def number_to_speech(value, lang: str = "en") -> str:
    """
    Converts a number (whole, decimal, or Indian-grouped) into natural spoken text.
    - English: full Indian scale words (e.g., 100000 -> 'one lakh', 1250 -> 'one thousand two hundred fifty').
    - Indic languages: uses natural scale words for exact round numbers (10,000 / 1,00,000),
      common Kirana fractions (0.5, 1.5, 2.5), and clean Indian-grouped digits / decimal words
      so native TTS engines pronounce them naturally rather than digit-by-digit.
    """
    d = _to_decimal(value).normalize()
    s = format(abs(d), "f")
    if "." in s:
        int_str, dec_str = s.split(".", 1)
        dec_str = dec_str.rstrip("0")
    else:
        int_str, dec_str = s, ""

    int_val = int(int_str)
    prefix = "minus " if d < 0 and lang == "en" else ("-" if d < 0 else "")

    if lang == "en":
        word = _int_to_words_en(int_val)
        if dec_str:
            dec_words = " ".join(_EN_ONES[int(ch)] for ch in dec_str)
            return f"{prefix}{word} point {dec_words}"
        return f"{prefix}{word}"

    # Indic languages
    norm_key = f"{int_str}.{dec_str}" if dec_str else int_str
    if norm_key in _FRACTION_WORDS.get(lang, {}):
        return f"{prefix}{_FRACTION_WORDS[lang][norm_key]}"

    if not dec_str and int_val in _LANG_SPECIAL_NUMS.get(lang, {}):
        return f"{prefix}{_LANG_SPECIAL_NUMS[lang][int_val]}"

    # For large round lakhs/crores in Indic languages (e.g. 200000 -> "2 லட்சம்")
    scales = _LANG_SCALES.get(lang, _LANG_SCALES["en"])
    if not dec_str and int_val >= 100000:
        if int_val % 10000000 == 0:
            return f"{prefix}{int_val // 10000000} {scales['crore']}"
        if int_val % 100000 == 0:
            return f"{prefix}{int_val // 100000} {scales['lakh']}"

    # Clean Indian-formatted number (without unnecessary trailing .0) for native TTS
    if dec_str:
        digits_map = _LANG_DIGITS.get(lang)
        if digits_map:
            dec_spoken = " ".join(digits_map[int(ch)] for ch in dec_str)
            return f"{prefix}{int_val} {scales['point']} {dec_spoken}"
        return f"{prefix}{int_val}.{dec_str}"
    return f"{prefix}{int_val}"


def format_quantity_for_speech(qty, unit: str, lang: str = "en") -> str:
    """
    Formats a quantity and unit for natural TTS pronunciation in the requested language.
    Examples:
      (2, 'kg', 'en') -> 'two kilograms'
      (500, 'gm', 'en') -> 'five hundred grams'
      (1.5, 'ltr', 'en') -> 'one point five litres'
      (10000, 'pcs', 'en') -> 'ten thousand units'
      (1.5, 'ltr', 'ta') -> 'ஒன்றரை லிட்டர்'
    """
    d = _to_decimal(qty).normalize()
    is_singular = d == Decimal("1")
    unit_map = _UNIT_SPEECH.get(unit, _UNIT_SPEECH["pcs"])
    singular_u, plural_u = unit_map.get(lang, unit_map["en"])
    unit_word = singular_u if is_singular else plural_u
    num_word = number_to_speech(d, lang)
    return f"{num_word} {unit_word}"


def format_currency_for_speech(amount, lang: str = "en") -> str:
    """
    Formats an Indian Rupee amount for natural TTS pronunciation.
    Examples:
      (1250, 'en') -> 'one thousand two hundred fifty rupees'
      (45.50, 'en') -> 'forty five rupees and fifty paise'
      (100000, 'en') -> 'one lakh rupees'
      (1250, 'hi') -> '1250 रुपये' (or natural words)
    """
    d = _to_decimal(amount).quantize(Decimal("0.01"))
    rupees = int(abs(d))
    paise = int((abs(d) - rupees) * 100)
    r_sing, r_plur, p_sing, p_plur = _CURRENCY_SPEECH.get(lang, _CURRENCY_SPEECH["en"])
    r_unit = r_sing if rupees == 1 else r_plur
    r_word = number_to_speech(rupees, lang)

    if paise > 0:
        p_unit = p_sing if paise == 1 else p_plur
        p_word = number_to_speech(paise, lang)
        joiner = _LANG_SCALES.get(lang, _LANG_SCALES["en"])["and"]
        if joiner:
            return f"{r_word} {r_unit} {joiner} {p_word} {p_unit}"
        return f"{r_word} {r_unit} {p_word} {p_unit}"

    return f"{r_word} {r_unit}"
