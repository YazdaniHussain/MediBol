"""
ai.py - everything that talks to Groq (speech-to-text, LLM, vision).

Every function has a safe fallback: if there is no GROQ_API_KEY or the call
fails, the app keeps working with the rule-based logic in matching.py.
"""
import base64
import json
import re

import config

try:
    from groq import Groq
    client = Groq(api_key=config.GROQ_API_KEY) if config.GROQ_API_KEY else None
except Exception:  # groq not installed or bad key format
    client = None


def ai_available():
    return client is not None


# Whisper returns the language as a word ("hindi"); we need ISO codes ("hi").
WHISPER_LANG_TO_CODE = {
    "english": "en", "hindi": "hi", "bengali": "bn", "tamil": "ta", "telugu": "te", "marathi": "mr",
    "kannada": "kn", "malayalam": "ml", "gujarati": "gu", "punjabi": "pa", "urdu": "ur", "nepali": "ne",
    "assamese": "as", "oriya": "or", "odia": "or", "sanskrit": "sa", "sindhi": "sd",
}

LANG_NAMES = {
    "en": "English", "hi": "Hindi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu", "mr": "Marathi",
    "kn": "Kannada", "ml": "Malayalam", "gu": "Gujarati", "pa": "Punjabi", "ur": "Urdu", "ne": "Nepali",
    "as": "Assamese", "or": "Odia",
}


# ---------------------------------------------------------------- speech to text

def transcribe(audio_bytes):
    """Mic audio -> (text, language_code). Whisper detects the language itself."""
    if not client:
        return None, None
    result = client.audio.transcriptions.create(
        file=("speech.wav", audio_bytes),
        model=config.GROQ_STT_MODEL,
        response_format="verbose_json",   # verbose_json also gives us the language
    )
    lang_word = (getattr(result, "language", "") or "").lower()
    code = WHISPER_LANG_TO_CODE.get(lang_word, lang_word[:2] if len(lang_word) == 2 else None)
    return result.text.strip(), code


# ---------------------------------------------------------------- LLM helpers

def _chat_json(system, user, model=None, temperature=0.3):
    """Ask the LLM and force a JSON object back."""
    resp = client.chat.completions.create(
        model=model or config.GROQ_CHAT_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
        temperature=temperature,
    )
    return _parse_json(resp.choices[0].message.content)


def _parse_json(text):
    """Read JSON even if the model wrapped it in extra text or ```json fences."""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        m = re.search(r"\{.*\}", text or "", re.S)
        return json.loads(m.group(0)) if m else {}


# The personality and the safety rules, shared by every conversational call.
PERSONA = """You are MediBol, a warm, caring medicine companion for an Indian patient on daily medicines
(often an elder). Speak like a kind family member: short (1-3 sentences), simple words, respectful.
Address the patient as "{address_as}". Always reply in the SAME language and script the patient used
(Hinglish in Latin letters -> reply in Hinglish; Tamil script -> Tamil script, and so on).

SAFETY RULES (never break these):
- NEVER advise skipping, stopping, reducing, doubling or changing any medicine or dose.
- If the patient wants to skip or feels unwell, acknowledge kindly, say you have told the family,
  and that the doctor decides about the medicine. Never diagnose.
- For emergencies (chest pain, fall, breathlessness) tell them help is being called and stay calm."""


def understand(text, meds, profile, history, lang_hint=None):
    """Turn what the patient said (any language) into a structured intent + reply.

    Returns a dict: intent, medicine_ids, skip_reason, language, reply, reply_en."""
    med_lines = "\n".join(
        f'- id={m["id"]}: {m["name"]} (for {m.get("purpose") or "unknown"}), at {m["time"]}' for m in meds
    )
    recent = "\n".join(f'{h["role"]}: {h["content"]}' for h in history[-6:])
    system = PERSONA.format(address_as=profile.get("address_as", "ji")) + """

Classify the patient's latest message. Return ONLY a JSON object:
{
 "intent": "taken" | "question" | "skip" | "sos" | "greeting" | "smalltalk" | "unclear",
 "medicine_ids": [ids of medicines they mean; map words like bp/sugar/thyroid in ANY language
                  to the medicine whose purpose matches; [] if none named],
 "skip_reason": "their reason in their words, or null",
 "language": "ISO 639-1 code of the patient's language, e.g. hi, ta, te, bn, en",
 "reply": "your short reply in the patient's language",
 "reply_en": "the same reply in English"
}
Rules: "taken" = they say they took medicine(s). "skip" = they did not / will not take it, or feel
unwell (dizzy, fine, vomiting) as a reason. "question" = asking about medicines (what for, next
tablet, did I take it) - for questions keep reply empty, it is answered separately.
If unsure which medicine or what they mean, intent "unclear" and ask ONE gentle clarifying question."""
    user = (f"Medicines:\n{med_lines}\n\nRecent chat:\n{recent}\n\n"
            f"Speech language detected: {lang_hint or 'unknown'}\nPatient says: {text}")
    out = _chat_json(system, user)
    out.setdefault("intent", "unclear")
    out["medicine_ids"] = [i for i in out.get("medicine_ids") or [] if any(m["id"] == i for m in meds)]
    return out


def answer_from_context(question, context_docs, profile, lang):
    """Answer a medicine question using ONLY the retrieved (Moss) documents."""
    ctx = "\n".join(f"- {d}" for d in context_docs) or "(nothing found)"
    system = PERSONA.format(address_as=profile.get("address_as", "ji")) + f"""

Answer the question using ONLY the facts below. If the answer is not in them, say kindly that you
do not know and the family/doctor can help. Do not invent doses, times or purposes.
Reply in language code "{lang}". Return JSON: {{"reply": "...", "reply_en": "..."}}

FACTS:
{ctx}"""
    return _chat_json(system, question, temperature=0.2)


def translate(text_en, lang):
    """Translate a short English message (e.g. a reminder) into `lang`."""
    if lang == "en" or not client:
        return text_en
    out = _chat_json(
        "Translate the user's message into natural, warm, simple spoken "
        f"{LANG_NAMES.get(lang, lang)} (native script). Keep medicine names as they are. "
        'Return JSON {"text": "..."}', text_en, temperature=0.2)
    return out.get("text") or text_en


# ---------------------------------------------------------------- safety guard

# A last line of defence: if a reply ever sounds like advice to skip/stop/change
# a medicine, we replace it with a fixed safe message.
_UNSAFE = re.compile(
    r"\b(you (can|may|could|should) (skip|stop|reduce|double|halve|change)|"
    r"(ok|okay|fine|alright) to (skip|stop|miss)|no need to take|don'?t take|do not take|stop taking|"
    r"take (two|2|double|an extra))\b", re.I)

SAFE_SKIP_EN = ("I have noted this and told your family. Please don't change your medicine on your own; "
                "your doctor will decide. Shall I call someone for you?")


def is_unsafe(reply_en):
    return bool(_UNSAFE.search(reply_en or ""))


# ---------------------------------------------------------------- prescription photo

def extract_prescription(image_bytes, mime="image/jpeg"):
    """Read a prescription photo with a Groq vision model -> list of medicine dicts."""
    if not client:
        raise RuntimeError("GROQ_API_KEY is not set")
    b64 = base64.b64encode(image_bytes).decode()
    prompt = """Read this medical prescription. List every medicine. Return ONLY JSON:
{"medicines": [{"name": "...", "purpose": "what it treats if written or obvious, else ''",
 "dose": "e.g. 1 tablet", "time": "HH:MM AM/PM (one row per time of day; 1-0-1 means morning and night)",
 "food": "before|after|any", "frequency": "daily|alternate|weekly", "days": number or null,
 "notes": "anything else"}]}
If something is unreadable, use '' - never guess a medicine name."""
    resp = client.chat.completions.create(
        model=config.GROQ_VISION_MODEL,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    return _parse_json(resp.choices[0].message.content).get("medicines", [])
