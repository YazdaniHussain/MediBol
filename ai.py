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
    # max_retries=0: if Groq says "rate limit", don't sit and wait (that made replies take
    # 5-15 s) - _create() below switches to another model straight away instead.
    client = Groq(api_key=config.GROQ_API_KEY, max_retries=0, timeout=20) if config.GROQ_API_KEY else None
except Exception:  # groq not installed or bad key format
    client = None


def ai_available():
    return client is not None


# Remember the last AI failure so the sidebar can show it (no more silent fallback).
last_error = None
_working_model = {}   # "chat"/"vision" -> model that last worked


def status():
    if not client:
        return "off - set GROQ_API_KEY (rule-based mode)"
    if last_error:
        return f"⚠️ error, using offline rules: {last_error}"
    return f"on ({_working_model.get('chat', config.GROQ_CHAT_MODEL)})"


_retired = set()      # models Groq says no longer exist - never try them again


def _skip_to_next(msg):
    """Errors where trying ANOTHER model makes sense instead of failing."""
    retired = "model_not_found" in msg or "decommissioned" in msg or "does not exist" in msg
    busy = "rate_limit" in msg or "429" in msg or "503" in msg or "over capacity" in msg
    return retired, busy


def _create(kind, **kwargs):
    """Call Groq chat completions with automatic fallback.

    kind: "chat" (understand the patient), "answer" (write replies), "vision" (photos).
    - Model retired      -> remember it and use the next one.
    - Model rate-limited -> use the next one right away (each model has its own limit)."""
    global last_error
    if kind == "vision":
        order = [config.GROQ_VISION_MODEL] + config.GROQ_VISION_BACKUPS
    elif kind == "answer":
        order = [config.GROQ_ANSWER_MODEL] + config.GROQ_CHAT_BACKUPS
    else:
        order = [config.GROQ_CHAT_MODEL] + config.GROQ_CHAT_BACKUPS
    order = [m for i, m in enumerate(order) if m not in order[:i] and m not in _retired]
    errors = []
    for model in order:
        extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}  # ~2x faster
        try:
            resp = client.chat.completions.create(model=model, **kwargs, **extra)
            _working_model[kind], last_error = model, None
            return resp
        except Exception as e:
            msg = str(e)
            retired, busy = _skip_to_next(msg)
            if retired:
                _retired.add(model)
            if retired or busy:
                errors.append(f"{model}: {'retired' if retired else 'busy'}")
                continue
            last_error = msg[:120]
            raise
    last_error = "all Groq models busy or unavailable (" + "; ".join(errors) + ")"
    raise RuntimeError(last_error)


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

def transcribe(audio_bytes, language=None):
    """Mic audio -> (text, language_code).

    language=None  -> Whisper detects the language itself (Auto).
    language="te"  -> the patient picked Telugu, so Whisper must write Telugu
                      (stops Telugu being written in Hindi script by mistake)."""
    if not client:
        return None, None
    extra = {"language": language} if language else {}
    result, err = None, None
    order = [config.GROQ_STT_MODEL] + [m for m in config.GROQ_STT_BACKUPS if m != config.GROQ_STT_MODEL]
    if language:
        # Language already chosen -> the fast turbo model is accurate enough (it only
        # struggles with GUESSING the language). ~0.2 s instead of ~0.8 s.
        order = ["whisper-large-v3-turbo"] + [m for m in order if m != "whisper-large-v3-turbo"]
    for model in order:
        try:
            result = client.audio.transcriptions.create(
                file=("speech.wav", audio_bytes),
                model=model,
                response_format="verbose_json",   # verbose_json also gives us the language
                **extra,
            )
            break
        except Exception as e:                    # retired or busy model -> try the backup
            err = e
            if not any(_skip_to_next(str(e))):
                raise
    if result is None:
        raise err
    lang_word = (getattr(result, "language", "") or "").lower()
    code = WHISPER_LANG_TO_CODE.get(lang_word, lang_word[:2] if len(lang_word) == 2 else None)
    return result.text.strip(), code


# ---------------------------------------------------------------- LLM helpers

def _chat_json(system, user, kind="chat", temperature=0.3):
    """Ask the LLM and force a JSON object back."""
    resp = _create(
        kind,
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
{address_rule} Always reply in the SAME language and script the patient used
(Hinglish in Latin letters -> reply in Hinglish; Tamil script -> Tamil script, and so on).

SAFETY RULES (never break these):
- NEVER advise skipping, stopping, reducing, doubling or changing any medicine or dose.
- If the patient wants to skip or feels unwell, acknowledge kindly, say you have told the family,
  and that the doctor decides about the medicine. Never diagnose.
- NEVER give your own medical advice about timings, gaps between medicines, food or side effects.
  Only repeat what the prescription facts say; for anything else say the doctor will guide them.
- For emergencies (chest pain, fall, breathlessness) tell them help is being called and stay calm."""


def persona(profile):
    """The persona with the right form of address. No name set -> no name at all."""
    addr = (profile.get("address_as") or "").strip()
    rule = (f'Address the patient as "{addr}".' if addr else
            "Do NOT call the patient by any name or relation word (no Dadi ji, Amma, uncle, sir); "
            "simply speak respectfully, using the polite form of 'you' in the patient's own language.")
    return PERSONA.format(address_rule=rule)


def understand(text, meds, profile, history, lang_hint=None):
    """Turn what the patient said (any language) into a structured intent + reply.

    Returns a dict: intent, medicine_ids, skip_reason, language, reply, reply_en."""
    med_lines = "\n".join(
        f'- id={m["id"]}: {m["name"]} (for {m.get("purpose") or "unknown"}), at {m["time"]}' for m in meds
    )
    recent = "\n".join(f'{h["role"]}: {h["content"][:200]}' for h in history[-4:])  # last 4 only: shorter prompt = faster
    system = persona(profile) + """

Classify the patient's latest message. Return ONLY a JSON object:
{
 "intent": "taken" | "question" | "skip" | "sos" | "greeting" | "smalltalk" | "unclear",
 "medicine_ids": [ids of medicines they mean; map words like bp/sugar/thyroid in ANY language
                  to the medicine whose purpose matches; [] if none named],
 "skip_reason": "their reason in their words, or null",
 "language": "ISO 639-1 code of the patient's language, e.g. hi, ta, te, bn, en",
 "reply": "your short reply in the patient's language",
 "reply_en": "the same reply in English",
 "search_query": "for questions: the question rewritten as a short ENGLISH search, naming the medicines
                  and conditions asked about, e.g. 'sugar tablet Metformin time after BP tablet'; else ''"
}
Rules: "taken" = they say they took medicine(s). "skip" = they did not / will not take it, or feel
unwell (dizzy, fine, vomiting) as a reason. "question" = asking about medicines (what for, next
tablet, did I take it, when/how long between medicines, food timing) - for questions keep
reply empty, it is answered separately. Patients often MIX languages (Telugu + Hindi + English
words); understand the meaning, and reply in the main language of the latest message.
If unsure which medicine or what they mean, intent "unclear" and ask ONE gentle clarifying question."""
    user = (f"Medicines:\n{med_lines}\n\nRecent chat:\n{recent}\n\n"
            f"Speech language detected: {lang_hint or 'unknown'}\nPatient says: {text}")
    out = _chat_json(system, user)
    out.setdefault("intent", "unclear")
    out["medicine_ids"] = [i for i in out.get("medicine_ids") or [] if any(m["id"] == i for m in meds)]
    return out


def language_rule(lang, sample):
    """Tell the LLM exactly which language AND script to answer in.
    Hindi written in Latin letters ('maine goli li') should get Hinglish back, Devanagari gets Devanagari."""
    name = LANG_NAMES.get(lang, lang)
    if lang == "en":
        return "Reply in simple English."
    if re.search(r"[^\x00-\x7f]", sample):
        return f"Reply in {name}, written in its native script (the patient used it)."
    return f"Reply in {name} written in Latin/English letters (like the patient wrote, e.g. Hinglish)."


def answer_from_context(question, context_docs, profile, lang):
    """Answer a medicine question using ONLY the retrieved (Moss) documents."""
    ctx = "\n".join(f"- {d}" for d in context_docs) or "(nothing found)"
    system = persona(profile) + f"""

Answer the question using ONLY the facts below. You may combine facts (e.g. compare the listed
times of two medicines to say how far apart they are scheduled). If the answer is not in the facts,
ALWAYS first tell what the prescription says that is relevant (e.g. "your BP tablet is at 09:00 AM
and your sugar tablet at 08:00 AM, after food"), then, if they asked for advice beyond it, add that
the doctor will guide them.
Never invent doses, times, purposes, gaps or food rules.
Talk ONLY about the medicine(s) the patient asked about (match by name or by condition, e.g.
"sugar" = the medicine whose fact says it is for sugar). NEVER present a different medicine as the
one they asked about. If no fact is about that medicine, say you could not find it in the prescription.
Return JSON: {{"reply": "...", "reply_en": "..."}}

FACTS:
{ctx}"""
    # The language rule goes LAST so it is the strongest instruction.
    system += "\n\nLANGUAGE: " + language_rule(lang, question) + " (reply_en is always English.)"
    return _chat_json(system, question, kind="answer", temperature=0.2)


def translate(text_en, lang):
    """Translate a short English message (e.g. a reminder) into `lang`."""
    if lang == "en" or not client:
        return text_en
    out = _chat_json(
        "Translate the user's message into natural, warm, simple spoken "
        f"{LANG_NAMES.get(lang, lang)} (native script). Keep medicine names as they are. "
        'Return JSON {"text": "..."}', text_en, kind="answer", temperature=0.2)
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
    resp = _create(
        "vision",
        messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    return _parse_json(resp.choices[0].message.content).get("medicines", [])
