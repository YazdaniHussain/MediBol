"""
brain.py - the conversation pipeline. Mic and typed/dictated text both come here.

   text (any language)
     -> understand intent      (Groq LLM, or rule fallback if offline)
     -> act on it              (mark taken / record skip reason / SOS / answer question)
     -> reply in SAME language (+ English copy)
     -> safety check           (never advise skipping/stopping/changing medicine)
"""
import re

import ai
import i18n
import alerts
import doses
import knowledge
import matching
import storage

# ---------------------------------------------------------------- fallback templates
# Used when the LLM is offline. English + Hindi; other languages get English.
TEMPLATES = {
    "taken": {"en": "Wonderful, {addr}! I have noted {meds} as taken.",
              "hi": "बहुत बढ़िया {addr}! मैंने नोट कर लिया, {meds} ले ली गई है।"},
    "take_from_box": {"en": " Please also take it out of the box jar.",
                      "hi": " डिब्बे से भी गोली निकाल लीजिए।"},
    "which": {"en": "Which medicine did you take, {addr}? {options}",
              "hi": "{addr}, आपने कौन सी दवा ली? {options}"},
    "skip": {"en": "Okay {addr}, I have noted it and told your family. Please don't change your medicine on "
                   "your own; your doctor will decide. Take rest.",
             "hi": "ठीक है {addr}, मैंने परिवार को बता दिया है। दवा बदलने का फ़ैसला डॉक्टर ही करेंगे। आप आराम कीजिए।"},
    "sos": {"en": "Don't worry {addr}, I am alerting your family right now. Please sit down and stay calm.",
            "hi": "घबराइए मत {addr}, मैं अभी परिवार को खबर कर रही हूँ। आराम से बैठिए।"},
    "greeting": {"en": "Namaste {addr}! How are you feeling today? {next}",
                 "hi": "नमस्ते {addr}! आज आप कैसा महसूस कर रहे हैं? {next}"},
    "next": {"en": "Your next medicine is {name} at {time}.", "hi": "आपकी अगली दवा {name} है, {time} बजे।"},
    "unclear": {"en": "Sorry {addr}, I didn't quite get that. Did you take a medicine, or do you have a question?",
                "hi": "माफ़ कीजिए {addr}, मैं समझ नहीं पाई। क्या आपने दवा ली, या कुछ पूछना है?"},
    # --- spoken by the reminder engine and the box ---
    "remind": {"en": "{addr}, it is time for your {name} for {purpose}: {dose}, {food}. "
                     "Please take it from the {slot} jar.",
               "hi": "{addr}, आपकी {name} ({purpose}) की दवा का समय हो गया है: {dose}, {food}। "
                     "{slot} वाले डिब्बे से ले लीजिए।"},
    "repeat": {"en": "Gentle reminder, {addr}: your {name} for {purpose} is still waiting.",
               "hi": "{addr}, याद दिला रही हूँ, {name} ({purpose}) की दवा अभी बाकी है।"},
    "early": {"en": "Wait {addr}! This is your {slot} medicine, {name}, for {time}. Please don't take it now.",
              "hi": "रुकिए {addr}! यह आपकी {slot} की दवा है, {name}, {time} बजे वाली। अभी मत लीजिए।"},
    "already": {"en": "{addr}, you have already taken {name} today. Please put it back.",
                "hi": "{addr}, आप आज {name} पहले ही ले चुके हैं। इसे वापस रख दीजिए।"},
    "not_today": {"en": "Wait {addr}! {name} is not for today. Please put it back.",
                  "hi": "रुकिए {addr}! {name} आज की दवा नहीं है। इसे वापस रख दीजिए।"},
    "box_ack": {"en": "Good, {addr}! {name} is out of the box. Tell me once you have taken it.",
                "hi": "बढ़िया {addr}! {name} डिब्बे से निकाल ली। खा लें तो मुझे बता दीजिए।"},
}

# Words used inside the reminder templates.
FOOD_WORDS = {"en": {"before": "before food", "after": "after food", "any": "with or without food"},
              "hi": {"before": "खाने से पहले", "after": "खाने के बाद", "any": "कभी भी"}}
SLOT_WORDS = {"en": {"M": "morning", "A": "afternoon", "N": "night"},
              "hi": {"M": "सुबह", "A": "दोपहर", "N": "रात"}}


def med_words(med, lang):
    """Fill-in words for a medicine (food timing, jar name) in the patient's language."""
    lg = lang if lang in FOOD_WORDS else "en"
    food = FOOD_WORDS[lg].get(med.get("food"), "")
    slot = SLOT_WORDS[lg][storage.slot_of(med)]
    if lang not in FOOD_WORDS:                 # e.g. Telugu: use the translation files
        cat = i18n._catalog(lang)
        food = cat.get(food, food)
        slot_en = storage.SLOT_NAMES[storage.slot_of(med)]
        slot = cat.get(slot_en, slot)
    return {"name": med["name"], "purpose": med.get("purpose") or "your health",
            "dose": med.get("dose", "1 tablet"), "time": med["time"], "food": food, "slot": slot}


def tpl(key, lang, **kw):
    """Pick the template in the patient's language (Hindi/English) and fill it in.

    If no form of address is set, the {addr} slot is removed cleanly:
    'Wonderful, {addr}! I have...' -> 'Wonderful! I have...'."""
    table = TEMPLATES[key]
    # Hindi/English are written above; other languages come from the ready-made
    # translation files (i18n/<lang>.json) - instant and offline.
    text = table.get(lang) or i18n._catalog(lang).get(table["en"]) or table["en"]
    if not kw.get("addr"):
        text = re.sub(r"^\{addr\},\s*", "", text)      # "{addr}, it is time" -> "it is time"
        text = re.sub(r",\s*\{addr\}", "", text)        # "Wonderful, {addr}!" -> "Wonderful!"
        text = re.sub(r"\s+\{addr\},", ",", text)       # "Okay {addr}, I" -> "Okay, I"
        text = re.sub(r"\s*\{addr\}", "", text).strip() # "Namaste {addr}!" -> "Namaste!"
        text = text[:1].upper() + text[1:]
    return text.format(**kw)


_translation_cache = {}


def local(key, lang, **kw):
    """A template in the patient's language.

    Hindi/English come from the templates above. Any other language (Telugu,
    Tamil, Bengali...) is translated once by the LLM and cached, so a Telugu
    speaker never gets a Hindi or English reply. Offline -> English."""
    if lang in ("en", "hi") or TEMPLATES[key]["en"] in i18n._catalog(lang):
        return tpl(key, lang, **kw)            # ready-made translation: no AI call needed
    en = tpl(key, "en", **kw)
    if (en, lang) not in _translation_cache:
        try:
            _translation_cache[(en, lang)] = ai.translate(en, lang)
        except Exception:
            return en
    return _translation_cache[(en, lang)]


def say(key, lang, addr, med=None):
    """Reminder/box message for one medicine -> (text in patient's language, English text)."""
    en = tpl(key, "en", addr=addr, **(med_words(med, "en") if med else {}))
    if lang == "hi" or TEMPLATES[key]["en"] in i18n._catalog(lang):
        return tpl(key, lang, addr=addr, **(med_words(med, lang) if med else {})), en
    return local(key, lang, addr=addr, **(med_words(med, "en") if med else {})), en


def _pending(rows):
    """Medicines that are due or late right now (not yet confirmed)."""
    return [m for m, e, st in rows if st in ("due", "missed")]


def handle_message(text, meds, log, profile, history, now, lang_hint=None):
    """Main entry point. Returns a dict with the reply and what happened.

    `meds` and `log` are changed in place and saved here."""
    addr = profile.get("address_as", "")          # empty = no name, just respectful "you"
    who = profile.get("name") or "The patient"     # for family alerts
    rows = doses.today_doses(meds, log, now)
    by_id = {m["id"]: m for m in meds}

    # 1) Understand: LLM first, rules if the LLM is unavailable or fails.
    engine = "llm"
    try:
        if not ai.ai_available():
            raise RuntimeError("no key")
        result = ai.understand(text, meds, profile, history, lang_hint)
    except Exception:
        engine = "rules"
        result = matching.rule_understand(text, meds)
    lang = lang_hint or result.get("language") or matching.guess_language(text)
    if engine == "llm" and result.get("language"):
        lang = result["language"]          # the LLM sees the words, trust it for typed text
    if lang_hint == "en" and not matching.guess_language(text) == "hi" and lang != "en":
        lang = "en"                        # plain English speech/text -> answer in English
    intent = result.get("intent", "unclear")
    targets = [by_id[i] for i in result.get("medicine_ids", []) if i in by_id]
    reply, reply_en = result.get("reply"), result.get("reply_en")
    source = engine

    # 2) Act on the intent.
    if intent == "taken":
        if not targets:
            pending = _pending(rows)
            if matching.has_any(matching.tokens(text), ["all", "sab", "sabhi", "सब", "सारी"]):
                targets = pending
            elif len(pending) == 1:
                targets = pending                    # only one dose is due: that's the one
        if targets:
            for med in targets:
                doses.record_taken(med, log, "voice", now)
            names = ", ".join(m["name"] for m in targets)
            if engine == "rules" or not reply:
                reply = local("taken", lang, addr=addr, meds=names)
                reply_en = tpl("taken", "en", addr=addr, meds=names)
                # Second check still missing? Gently ask for the box too.
                if any(not storage.get_entry(log, now.date(), m["id"]).get("box_at") for m in targets):
                    reply += local("take_from_box", lang)
                    reply_en += tpl("take_from_box", "en")
        else:
            # Unsure which medicine -> ask one clarifying question.
            intent = "unclear"
            options = ", ".join(f"{m['name']} ({m.get('purpose', '')})" for m in (_pending(rows) or meds))
            reply = local("which", lang, addr=addr, options=options)
            reply_en = tpl("which", "en", addr=addr, options=options)

    elif intent == "skip":
        targets = targets or _pending(rows) or [m for m, e, st in rows if st == "upcoming"][:1]
        reason = result.get("skip_reason") or text
        for med in targets:
            doses.record_skip(med, log, reason, now)
        names = ", ".join(m["name"] for m in targets) or "medicine"
        alerts.notify_family("skip", f"{who} skipped {names}: \"{reason}\"", now)
        if engine == "rules" or not reply:
            reply, reply_en = local("skip", lang, addr=addr), tpl("skip", "en", addr=addr)

    elif intent == "sos":
        alerts.notify_family("sos", f"SOS from {who}: \"{text}\"", now)
        if engine == "rules" or not reply:
            reply, reply_en = local("sos", lang, addr=addr), tpl("sos", "en", addr=addr)

    elif intent == "question":
        # Answer ONLY from the retrieved prescription/status facts.
        # Search Moss with an English version of the question (Moss's search model works best in
        # English) plus each medicine the patient named, so the right medicine's facts are always found.
        named = targets or matching.find_meds(text, meds)
        queries = [result.get("search_query") or text] + [f"{m['name']} {m.get('purpose', '')}" for m in named]
        facts, source = knowledge.search(queries, meds, log, now)
        try:
            out = ai.answer_from_context(text, facts, profile, lang)
            reply, reply_en = out.get("reply"), out.get("reply_en")
        except Exception:
            reply = reply_en = " ".join(facts[:1])   # offline: read out the best fact

    elif intent in ("greeting", "smalltalk") and (engine == "rules" or not reply):
        nxt, _ = doses.next_dose(rows)
        nxt_txt = local("next", lang, name=nxt["name"], time=nxt["time"]) if nxt else ""
        reply = local("greeting", lang, addr=addr, next=nxt_txt)
        reply_en = tpl("greeting", "en", addr=addr,
                       next=tpl("next", "en", name=nxt["name"], time=nxt["time"]) if nxt else "")

    if not reply:
        reply, reply_en = local("unclear", lang, addr=addr), tpl("unclear", "en", addr=addr)

    # 3) Safety net: never let a reply advise skipping/stopping/changing medicine.
    if ai.is_unsafe(reply_en) or ai.is_unsafe(reply):
        reply, reply_en = local("skip", lang, addr=addr), tpl("skip", "en", addr=addr)

    storage.save_meds(meds)
    storage.save_log(log)
    knowledge.sync(meds, log, now)      # keep the Moss index up to date ("did I take it?")
    return {"reply": reply, "reply_en": reply_en or reply, "lang": lang, "intent": intent,
            "medicines": [m["name"] for m in targets], "engine": engine, "source": source}
