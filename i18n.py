"""
i18n.py - shows the whole app in the language the user picks.

How it works:
  * Every piece of screen text in app.py is written as  t("English text").
  * t() looks the text up in  i18n/<language>.json  and returns the translation
    (or the English text if there is none yet).
  * The translation files are made ONCE, ahead of time, by running
        python i18n.py build          (all languages)
        python i18n.py build te hi    (only Telugu and Hindi)
    which asks the Groq LLM to translate every t("...") string it finds in app.py.
    So switching language in the app is instant, needs no internet and uses no AI quota.

Placeholders like {n} or {name} stay the same in every language and are filled in by t().
"""
import json
import re
import sys
import threading
import time
from pathlib import Path

import config

FOLDER = config.BASE_DIR / "i18n"
_catalogs = {}                 # language code -> {english: translated}
_local = threading.local()     # each browser session runs in its own thread


def set_language(code):
    """Called at the top of every app run with the language picked in the UI."""
    _local.lang = code or "en"


def current():
    return getattr(_local, "lang", "en")


def _catalog(code):
    if code not in _catalogs:
        try:
            _catalogs[code] = json.loads((FOLDER / f"{code}.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            _catalogs[code] = {}
    return _catalogs[code]


def t(text, **kw):
    """Translate `text` into the current language, then fill in {placeholders}."""
    lang = current()
    out = text if lang == "en" else (_catalog(lang).get(text) or text)
    try:
        return out.format(**kw) if kw else out
    except (KeyError, IndexError, ValueError):
        return text.format(**kw) if kw else text   # a broken translation never crashes the app


# ---------------------------------------------------------------- building the files

def collect_strings():
    """Every string to translate: all t("...") calls in app.py + labels defined in other files."""
    src = (config.BASE_DIR / "app.py").read_text(encoding="utf-8")
    # t("...") and t('...') - the second form is used inside f-strings.
    found = [m[1] for m in re.findall(r'''\bt\(\s*(["'])((?:(?!\1)[^\\]|\\.)*)\1''', src)]
    found = [s.replace('\\"', '"').replace("\\'", "'") for s in found]
    import doses
    import storage
    extra = [label for label, _ in doses.STATES.values()] + list(storage.SLOT_NAMES.values())
    extra += ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    # Spoken messages (reminders, wrong-jar warnings, SOS ...) so they are instant and offline too.
    import brain
    extra += [v["en"] for v in brain.TEMPLATES.values()] + ["with or without food"]
    return sorted(set(found + extra))


def _placeholders(s):
    return sorted(re.findall(r"\{[a-z_]*\}", s))


def build(langs, batch=45):
    """Translate missing strings for each language with the Groq LLM and save them."""
    import ai
    strings = collect_strings()
    FOLDER.mkdir(exist_ok=True)
    for code in langs:
        if code == "en":
            continue
        name = ai.LANG_NAMES.get(code, code)
        path = FOLDER / f"{code}.json"
        cat = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        todo = [s for s in strings if s not in cat]
        print(f"{name}: {len(todo)} strings to translate")
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            system = (f"You translate the user interface of a medicine-reminder app for elderly Indian patients "
                      f"into simple, natural, respectful {name} in its native script. Rules: keep every "
                      "{placeholder} exactly as it is; keep emojis, **bold** markers and `code` unchanged; keep "
                      "product names (MediBol, Moss, Wispr Flow, Groq, Tinkercad, Arduino), medicine names and "
                      "TAKEN:/DUE: commands in English. Short labels stay short. "
                      'The input is numbered. Return JSON {"1": "<translation of 1>", "2": "...", ...} '
                      "using the SAME numbers.")
            # Numbered, so the model never has to copy long English sentences back as JSON keys
            # (that made Groq reject the JSON with "json_validate_failed").
            numbered = {str(n + 1): s for n, s in enumerate(chunk)}
            out = {}
            for attempt in range(3):
                try:
                    out = ai._chat_json(system, json.dumps(numbered, ensure_ascii=False), kind="answer",
                                        temperature=0.2)
                    break
                except Exception as e:
                    msg = str(e)
                    print("  retry:", msg[:80])
                    if "rate_limit" in msg or "busy" in msg:
                        time.sleep(30)                 # wait for the per-minute limit to reset
            for num, tr in out.items():
                en = numbered.get(str(num))
                if en and isinstance(tr, str) and tr.strip() and _placeholders(en) == _placeholders(tr):
                    cat[en] = tr.strip()
            path.write_text(json.dumps(cat, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
            print(f"  {min(i + batch, len(todo))}/{len(todo)} done")
        missing = [s for s in strings if s not in cat]
        print(f"{name}: {len(strings) - len(missing)}/{len(strings)} translated")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        import ai
        build(sys.argv[2:] or list(ai.LANG_NAMES))
    else:
        print(__doc__)
