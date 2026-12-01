"""
config.py - one place for settings.

All secrets come from environment variables (or a local .env file that is
git-ignored). Nothing secret is ever written in the code.
"""
import os
from pathlib import Path

# Load a .env file if python-dotenv is installed (it is in requirements.txt).
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Folder of this project, so files are found no matter where we run from.
BASE_DIR = Path(__file__).resolve().parent

# --- API keys (read from env, never hard-coded) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
MOSS_PROJECT_ID = os.getenv("MOSS_PROJECT_ID", "").strip()
MOSS_PROJECT_KEY = os.getenv("MOSS_PROJECT_KEY", "").strip()
MOSS_INDEX_NAME = os.getenv("MOSS_INDEX_NAME", "medibol-prescription")

# Optional: a URL that receives a POST with the alert text (e.g. an ntfy.sh topic).
FAMILY_ALERT_URL = os.getenv("FAMILY_ALERT_URL", "").strip()

# --- Groq model names (env vars so they can be changed without code edits) ---
# Full whisper-large-v3: in our tests the faster "turbo" model mistook Telugu speech for
# Hindi/Tamil; the full model detected Telugu correctly. Turbo stays as a backup.
GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3")
GROQ_STT_BACKUPS = ["whisper-large-v3", "whisper-large-v3-turbo"]
# (Groq retires models from time to time; ai.py automatically tries the backups below.)
GROQ_CHAT_MODEL = os.getenv("GROQ_CHAT_MODEL", "openai/gpt-oss-120b")
# Writing the answer is easier than understanding, so a smaller, faster model does it.
# Bonus: on Groq's free plan each model has its OWN limit (8,000 tokens/minute),
# so splitting the work between two models doubles how much MediBol can do per minute.
GROQ_ANSWER_MODEL = os.getenv("GROQ_ANSWER_MODEL", "openai/gpt-oss-20b")
GROQ_CHAT_BACKUPS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
GROQ_VISION_BACKUPS = ["qwen/qwen3.8-27b"]

# --- Data files (all git-ignored; they hold personal health data) ---
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
MEDS_FILE = BASE_DIR / "meds_data.json"          # kept from v1 so old data still loads
PROFILE_FILE = DATA_DIR / "profile.json"
LOG_FILE = DATA_DIR / "dose_log.json"
EVENTS_FILE = DATA_DIR / "events.json"            # SOS, family alerts, wrong-jar warnings
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(exist_ok=True)

# --- Box link files (written by box_bridge.py, read by the app) ---
BOX_STATE_FILE = BASE_DIR / "box_state.json"       # box -> app (TAKEN events)
BOX_COMMANDS_FILE = BASE_DIR / "box_commands.json" # app -> box (DUE commands)

# --- Reminder timings, in minutes ---
REPEAT_REMINDER_MIN = 10   # speak the reminder again after 10 minutes
FAMILY_ALERT_MIN = 30      # alert the family after 30 minutes
LOW_STOCK_AT = 3           # warn when 3 or fewer tablets are left
EARLY_WINDOW_MIN = 60      # taking a tablet up to 60 min early is fine
