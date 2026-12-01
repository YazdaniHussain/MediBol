"""
matching.py - offline understanding (works with no internet / no API key).

Fixes two v1 bugs:
  1. v1 used `word in text`, so "li" matched inside "like" and "metformin" inside
     longer words. Here we split the sentence into whole words (tokens) and
     compare whole words only.
  2. v1 stopped at the first medicine. Here we return EVERY medicine mentioned.

It also maps condition words ("bp", "sugar", "thyroid") in many Indian
languages to the medicine whose purpose matches.
"""
import re

# ---------------------------------------------------------------- tokens

# Split on spaces and punctuation (including the Hindi full stop "।").
_SPLIT = re.compile(r"[\s,.!?;:'\"()\[\]{}\-/।॥؟]+")


def tokens(text):
    """'Maine BP ki goli le li!' -> ['maine', 'bp', 'ki', 'goli', 'le', 'li']"""
    return [t for t in _SPLIT.split(str(text).lower()) if t]


def has_word(text_tokens, phrase):
    """True if `phrase` (one or more whole words) appears in the token list."""
    p = tokens(phrase)
    if not p:
        return False
    n = len(p)
    return any(text_tokens[i:i + n] == p for i in range(len(text_tokens) - n + 1))


def has_any(text_tokens, phrases):
    return any(has_word(text_tokens, p) for p in phrases)


# ---------------------------------------------------------------- conditions

# Canonical tag -> words people use for it (English, Hinglish, and native scripts).
CONDITION_WORDS = {
    "bp": ["bp", "b p", "blood pressure", "pressure", "hypertension", "बीपी", "बी पी", "रक्तचाप", "प्रेशर",
           "ब्लड प्रेशर", "பிபி", "இரத்த அழுத்தம்", "ரத்த அழுத்தம்", "బీపీ", "రక్తపోటు", "বিপি", "প্রেসার",
           "রক্তচাপ", "બીપી", "ಬಿಪಿ", "ರಕ್ತದೊತ್ತಡ", "ബിപി", "രക്തസമ്മർദ്ദം", "ਬੀਪੀ", "بی پی", "بلڈ پریشر"],
    "sugar": ["sugar", "diabetes", "diabetic", "shugar", "madhumeh", "शुगर", "सुगर", "मधुमेह", "डायबिटीज",
              "चीनी", "சர்க்கரை", "சுகர்", "நீரிழிவு", "షుగర్", "చక్కెర", "మధుమేహం", "সুগার", "ডায়াবেটিস",
              "সুগারের", "સુગર", "ડાયાબિટીસ", "ಶುಗರ್", "ಸಕ್ಕರೆ", "ಮಧುಮೇಹ", "ഷുഗർ", "പ്രമേഹം",
              "ਸ਼ੂਗਰ", "شوگر", "ذیابیطس"],
    "thyroid": ["thyroid", "thairoid", "थायरॉइड", "थायराइड", "थायरोइड", "थाइरोइड", "தைராய்டு", "థైరాయిడ్",
                "থাইরয়েড", "થાઇરોઇડ", "ಥೈರಾಯ್ಡ್", "തൈറോയ്ഡ്", "ਥਾਇਰਾਇਡ", "تھائیرائیڈ"],
    "cholesterol": ["cholesterol", "कोलेस्ट्रॉल", "कोलेस्ट्रोल", "கொலஸ்ட்ரால்", "కొలెస్ట్రాల్", "কোলেস্টেরল"],
    "heart": ["heart", "dil", "दिल", "हृदय", "இதயம்", "గుండె", "হার্ট"],
    "pain": ["pain", "fever", "bukhar", "dard", "बुखार", "दर्द", "காய்ச்சல்", "வலி", "జ్వరం", "నొప్పి", "জ্বর", "ব্যথা"],
}


def purpose_tag(purpose):
    """Turn a free-text purpose ('High BP', 'Diabetes') into a tag ('bp', 'sugar')."""
    t = tokens(purpose)
    for tag, words in CONDITION_WORDS.items():
        if has_any(t, words):
            return tag
    return " ".join(t)


def find_meds(text, meds):
    """Return ALL medicines mentioned by name or by condition (whole words only)."""
    t = tokens(text)
    found = []
    for med in meds:
        # 1) by name: any name word of 3+ letters, e.g. "metformin", "dolo"
        name_words = [w for w in tokens(med["name"]) if len(w) >= 3 and not w.isdigit()]
        by_name = any(w in t for w in name_words)
        # 2) by condition: "bp" in any language -> medicine whose purpose is bp
        tag = purpose_tag(med.get("purpose", ""))
        by_purpose = tag in CONDITION_WORDS and has_any(t, CONDITION_WORDS[tag])
        if by_name or by_purpose:
            found.append(med)
    return found


# ---------------------------------------------------------------- language from script

_SCRIPTS = [  # (unicode range, language code)
    (r"[ऀ-ॿ]", "hi"), (r"[ঀ-৿]", "bn"), (r"[਀-੿]", "pa"),
    (r"[઀-૿]", "gu"), (r"[଀-୿]", "or"), (r"[஀-௿]", "ta"),
    (r"[ఀ-౿]", "te"), (r"[ಀ-೿]", "kn"), (r"[ഀ-ൿ]", "ml"),
    (r"[؀-ۿ]", "ur"),
]
_HINGLISH = ["maine", "mene", "goli", "wali", "wala", "aaj", "subah", "raat", "dawa", "dawai", "liya", "le", "li", "kha", "khali", "nahi", "hai",
             "ki", "ka", "kya", "kab", "ji", "theek", "haan", "bachao", "chakkar", "mujhe", "mera", "meri"]


def guess_language(text):
    """Guess the language from the alphabet used. Latin-script Hinglish counts as Hindi."""
    for pattern, code in _SCRIPTS:
        if re.search(pattern, text):
            return code
    t = tokens(text)
    if sum(1 for w in _HINGLISH if w in t) >= 2:
        return "hi"
    return "en"


# ---------------------------------------------------------------- intent (rule fallback)

SOS_WORDS = ["help", "emergency", "sos", "ambulance", "bachao", "madad", "बचाओ", "मदद", "chest pain",
             "सीने में दर्द", "fell down", "gir gaya", "gir gayi", "गिर गया", "गिर गई", "saans", "सांस",
             "காப்பாற்று", "உதவி", "సహాయం", "বাঁচাও"]
SKIP_WORDS = ["skip", "skipped", "nahi li", "nahi le", "nahi lunga", "nahi lungi", "nahin", "नहीं ली",
              "नहीं लूंगा", "नहीं लूंगी", "नहीं", "dizzy", "chakkar", "चक्कर", "feel fine", "feeling fine",
              "theek hoon", "ठीक हूँ", "ठीक हूं", "vomit", "ulti", "उल्टी", "don't want", "dont want",
              "won't take", "not taking", "didn't take", "didnt take"]
TAKEN_WORDS = ["took", "taken", "take it", "had", "done", "li", "le li", "liya", "le liya", "kha li",
               "khali", "kha liya", "khayi", "ली", "ले ली", "लिया", "ले लिया", "खा ली", "खा लिया", "खाई",
               "eduthen", "எடுத்தேன்", "சாப்பிட்டேன்", "వేసుకున్నాను", "తీసుకున్నాను", "খেয়েছি", "নিয়েছি"]
QUESTION_WORDS = ["what", "when", "which", "why", "how", "next", "did i", "have i", "kya", "kab", "kaun", "kaunsi", "kitni",
                  "kyun", "क्या", "कब", "कौन", "कौनसी", "कितनी", "क्यों", "என்ன", "எப்போது", "ఏమిటి", "ఎప్పుడు",
                  "কি", "কখন"]
GREETING_WORDS = ["hi", "hello", "hey", "namaste", "namaskar", "ram ram", "good morning", "good evening",
                  "नमस्ते", "नमस्कार", "राम राम", "वणक्कम", "வணக்கம்", "నమస్కారం", "নমস্কার", "kaise ho", "कैसे हो"]


def rule_understand(text, meds):
    """Rule-based intent detection used when the LLM is unavailable.

    Order matters: SOS first (safety), short greetings, then skip (because 'nahi li' also contains
    'li'), then question, then taken, then greeting."""
    t = tokens(text)
    found = find_meds(text, meds)
    if has_any(t, SOS_WORDS):
        intent = "sos"
    elif has_any(t, GREETING_WORDS) and len(t) <= 4:
        intent = "greeting"      # short "Namaste!" / "kaise ho?"
    elif has_any(t, SKIP_WORDS):
        intent = "skip"
    elif "?" in text or has_any(t, QUESTION_WORDS):
        intent = "question"
    elif has_any(t, TAKEN_WORDS):
        intent = "taken"
    elif has_any(t, GREETING_WORDS):
        intent = "greeting"
    else:
        intent = "unclear"
    return {
        "intent": intent,
        "medicine_ids": [m["id"] for m in found],
        "skip_reason": text if intent == "skip" else None,
        "language": guess_language(text),
        "reply": None,      # the caller writes a template reply
        "reply_en": None,
    }
