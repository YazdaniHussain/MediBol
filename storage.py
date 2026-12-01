"""
storage.py - saving and loading MediBol data as small JSON files.

Three kinds of data:
  * medicines  (meds_data.json)  - the confirmed prescription / schedule
  * profile    (data/profile.json) - patient name, how to address them, language
  * dose log   (data/dose_log.json) - what happened to each dose on each day
  * events     (data/events.json)   - SOS presses, family alerts, warnings
"""
import json
import re
import uuid
from datetime import date, datetime, time, timedelta

import config

# ---------------------------------------------------------------- helpers

def _read_json(path, default):
    """Read a JSON file; return `default` if it is missing or broken."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path, data):
    """Write JSON safely: write a temp file first, then swap it in."""
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    import os
    os.replace(tmp, path)


# ---------------------------------------------------------------- time helpers

def parse_time(text):
    """Turn '08:00 AM', '9:30 pm', '21:00' or '8 am' into a time object."""
    t = str(text).strip().upper().replace(".", "")
    for fmt in ("%I:%M %p", "%I:%M%p", "%I %p", "%I%p", "%H:%M"):
        try:
            return datetime.strptime(t, fmt).time()
        except ValueError:
            pass
    return time(9, 0)  # safe default if the time cannot be read


def format_time(t):
    """time(21, 0) -> '09:00 PM' (the format the app shows everywhere)."""
    return t.strftime("%I:%M %p")


SLOT_NAMES = {"M": "Morning", "A": "Afternoon", "N": "Night"}


def slot_of(med):
    """Which box jar a medicine belongs to: M (before 12), A (before 5 pm) or N."""
    t = parse_time(med.get("time", "09:00 AM"))
    if t < time(12, 0):
        return "M"
    if t < time(17, 0):
        return "A"
    return "N"


# ---------------------------------------------------------------- medicines

# Words found in v1 medicine names like "Metformin (Sugar)" -> purpose tag.
_PURPOSE_FROM_NAME = re.compile(r"\(([^)]+)\)")


def _default_meds():
    """Demo prescription used the very first time the app runs."""
    today = date.today()
    end = str(today + timedelta(days=90))
    return [
        new_med("Thyronorm", "thyroid", "07:00 AM", "1 tablet", "before", end_date=end, tablets_left=20,
                notes="Empty stomach, 30 min before breakfast"),
        new_med("Metformin", "sugar", "08:30 AM", "1 tablet", "after", end_date=end, tablets_left=12),
        new_med("Amlodipine", "bp", "01:30 PM", "1 tablet", "after", end_date=end, tablets_left=3),
        new_med("Atorvastatin", "cholesterol", "09:00 PM", "1 tablet", "after", end_date=end, tablets_left=25),
    ]


def new_med(name, purpose="", time_str="09:00 AM", dose="1 tablet", food="after",
            frequency="daily", start_date=None, end_date="", tablets_left=None, notes=""):
    """Build one medicine record with every field the app uses."""
    return {
        "id": uuid.uuid4().hex[:8],
        "name": name.strip(),
        "purpose": purpose.strip(),
        "dose": dose,
        "time": format_time(parse_time(time_str)),
        "food": food,                 # before / after / any
        "frequency": frequency,       # daily / alternate / weekly
        "start_date": str(start_date or date.today()),
        "end_date": str(end_date or ""),
        "tablets_left": tablets_left,
        "notes": notes,
        "status": "Pending",          # kept for v1 compatibility (today's simple status)
    }


def _upgrade_med(m):
    """Fill in fields that v1 records (name/time/dates/status only) did not have."""
    m.setdefault("id", uuid.uuid4().hex[:8])
    if not m.get("purpose"):
        found = _PURPOSE_FROM_NAME.search(m.get("name", ""))
        m["purpose"] = found.group(1).strip().lower() if found else ""
    # "Metformin (Sugar)" -> name "Metformin", purpose "sugar"
    m["name"] = _PURPOSE_FROM_NAME.sub("", m.get("name", "")).strip() or m.get("name", "Medicine")
    m.setdefault("dose", "1 tablet")
    m.setdefault("food", "after")
    m.setdefault("frequency", "daily")
    m.setdefault("start_date", str(date.today()))
    m.setdefault("end_date", "")
    # v1 bug: end_date before start_date (e.g. 2024-12-31) made medicines "expired".
    if m["end_date"] and m["end_date"] < m["start_date"]:
        m["end_date"] = ""
    m.setdefault("tablets_left", None)
    m.setdefault("notes", "")
    m.setdefault("status", "Pending")
    m["time"] = format_time(parse_time(m.get("time", "09:00 AM")))
    return m


def load_meds():
    """Load the medicine list (old v1 files are upgraded automatically)."""
    meds = _read_json(config.MEDS_FILE, None)
    if meds is None:
        meds = _default_meds()
        save_meds(meds)
    return [_upgrade_med(m) for m in meds]


def save_meds(meds):
    _write_json(config.MEDS_FILE, meds)


def is_scheduled(med, day):
    """Does this medicine have a dose on `day`? Uses start/end date and frequency."""
    start = date.fromisoformat(med["start_date"])
    if day < start:
        return False
    if med.get("end_date") and day > date.fromisoformat(med["end_date"]):
        return False
    gap = (day - start).days
    freq = med.get("frequency", "daily")
    if freq == "alternate":
        return gap % 2 == 0
    if freq == "weekly":
        return gap % 7 == 0
    return True


# ---------------------------------------------------------------- profile

DEFAULT_PROFILE = {
    "name": "",                  # empty until the family fills the Profile tab
    "address_as": "",            # e.g. "Dadi ji", "Amma", "Sir"; empty = no name, just respectful "you"
    "language": "hi",            # preferred language for reminders (ISO code)
    "family_name": "Ravi",
    "family_contact": "",
}


def load_profile():
    p = _read_json(config.PROFILE_FILE, {})
    return {**DEFAULT_PROFILE, **p}


def save_profile(p):
    _write_json(config.PROFILE_FILE, p)


# ---------------------------------------------------------------- dose log

def load_log():
    return _read_json(config.LOG_FILE, {})


def save_log(log):
    _write_json(config.LOG_FILE, log)


def log_key(day, med_id):
    """Each dose is stored under 'YYYY-MM-DD|medicine-id'."""
    return f"{day.isoformat()}|{med_id}"


def get_entry(log, day, med_id):
    """Get (or create) the log entry for one medicine on one day."""
    return log.setdefault(log_key(day, med_id), {
        "voice_at": None, "box_at": None,       # the two independent checks
        "skip_reason": None, "skip_at": None,   # patient said why they skipped
        "reminders": [], "family_alert_at": None,
        "stock_counted": False,                 # tablet count already reduced?
    })


# ---------------------------------------------------------------- events

def load_events():
    return _read_json(config.EVENTS_FILE, [])


def add_event(kind, text, when, med_id=None):
    """Append an event (sos / family_alert / wrong_jar / reminder) for the family view."""
    events = load_events()
    events.append({"type": kind, "text": text, "at": when.isoformat(timespec="seconds"), "med_id": med_id})
    _write_json(config.EVENTS_FILE, events[-300:])  # keep the file small


def save_events(events):
    _write_json(config.EVENTS_FILE, events[-300:])
