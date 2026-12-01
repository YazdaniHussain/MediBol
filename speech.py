"""
speech.py - turns MediBol's replies into voice with gTTS.

If gTTS cannot speak the patient's language, we fall back to an English
voice (the text reply on screen stays in the patient's language).
"""
import io

from gtts import gTTS
from gtts.lang import tts_langs

# Languages gTTS can speak (en, hi, bn, ta, te, mr, kn, ml, gu, pa, ur, ne ...).
try:
    SUPPORTED = set(tts_langs().keys())
except Exception:
    SUPPORTED = {"en", "hi"}


def speak(text, lang="en", text_en=None):
    """Return (mp3_bytes, voice_language) or (None, None) if speech failed.

    mp3 is kept in memory (no response.mp3 file littering the folder)."""
    if lang not in SUPPORTED:
        # Unsupported language: speak the English version instead.
        text, lang = (text_en or text), "en"
    try:
        buf = io.BytesIO()
        gTTS(text=text, lang=lang, slow=False).write_to_fp(buf)
        return buf.getvalue(), lang
    except Exception:
        return None, None  # no internet, etc. The text reply is still shown.
