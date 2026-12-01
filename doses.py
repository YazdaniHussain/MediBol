"""
doses.py - the rules about doses (no UI code here, so it is easy to test).

Key idea - TWO CHECKS: a dose is fully "taken" only when
   (1) the patient confirms by voice/text, AND
   (2) the box (or the virtual jar) sees the tablet removed.
If only one check happened we show a partial state, so the family knows.
"""
from datetime import datetime, timedelta

import config
import storage

# State name -> (label for the UI, colour)
STATES = {
    "taken":      ("Taken ✔✔ (voice + box)", "#16a34a"),
    "voice_only": ("Said taken · box not opened", "#d97706"),
    "box_only":   ("Jar opened · not confirmed by voice", "#d97706"),
    "skipped":    ("Skipped (reason noted)", "#7c3aed"),
    "due":        ("Due now", "#dc2626"),
    "missed":     ("Missed", "#991b1b"),
    "upcoming":   ("Upcoming", "#64748b"),
}


def due_at(med, day):
    """The exact date+time a medicine is due on `day`."""
    return datetime.combine(day, storage.parse_time(med["time"]))


def state_of(med, entry, now, day=None):
    """Work out the state of one dose from its log entry and the current time."""
    day = day or now.date()
    if entry.get("skip_reason"):
        return "skipped"
    voice, box = bool(entry.get("voice_at")), bool(entry.get("box_at"))
    if voice and box:
        return "taken"
    if voice:
        return "voice_only"
    if box:
        return "box_only"
    if day < now.date():
        return "missed"                       # a past day with no confirmation
    late = (now - due_at(med, day)).total_seconds() / 60
    if late < 0:
        return "upcoming"
    return "due" if late < config.FAMILY_ALERT_MIN else "missed"


def today_doses(meds, log, now):
    """[(med, entry, state)] for every medicine scheduled today, sorted by time."""
    day = now.date()
    rows = []
    for med in sorted(meds, key=lambda m: storage.parse_time(m["time"])):
        if storage.is_scheduled(med, day):
            entry = storage.get_entry(log, day, med["id"])
            rows.append((med, entry, state_of(med, entry, now)))
    return rows


def record_taken(med, log, source, now):
    """Record one of the two checks. source = 'voice' or 'box'.

    The tablet count goes down once per dose, on the first check."""
    entry = storage.get_entry(log, now.date(), med["id"])
    entry[f"{source}_at"] = now.isoformat(timespec="seconds")
    entry["skip_reason"] = None               # they took it after all
    if not entry.get("stock_counted") and isinstance(med.get("tablets_left"), int):
        med["tablets_left"] = max(0, med["tablets_left"] - 1)
        entry["stock_counted"] = True
    med["status"] = "Taken"                   # v1 field, kept for compatibility
    return entry


def record_skip(med, log, reason, now):
    """Save WHY a dose was skipped. We never advise; the family and doctor see it."""
    entry = storage.get_entry(log, now.date(), med["id"])
    entry["skip_reason"] = reason or "No reason given"
    entry["skip_at"] = now.isoformat(timespec="seconds")
    return entry


def is_low_stock(med):
    n = med.get("tablets_left")
    return isinstance(n, int) and n <= config.LOW_STOCK_AT


def next_dose(rows):
    """The first dose that still needs action (due/missed first, then upcoming)."""
    for wanted in (("due", "missed"), ("upcoming",)):
        for med, entry, st in rows:
            if st in wanted:
                return med, st
    return None, None


def check_reminders(meds, log, now):
    """Decide which reminders / alerts are needed right now.

    Returns a list of actions; the caller speaks them and saves the log.
      * at due time            -> spoken reminder (and DUE command to the box)
      * every 10 min after     -> spoken repeat reminder
      * 30 min late            -> one family alert
    """
    actions = []
    for med, entry, st in today_doses(meds, log, now):
        if st not in ("due", "missed"):
            continue
        stamp = now.isoformat(timespec="seconds")
        late_min = (now - due_at(med, now.date())).total_seconds() / 60

        # 1) First reminder at due time (skip it for doses hours old - no point nagging).
        if not entry["reminders"] and late_min <= 180:
            entry["reminders"].append(stamp)
            actions.append({"type": "remind", "med": med, "repeat": False})
        # 2) Repeat every 10 minutes while still in the "due" window.
        elif entry["reminders"] and st == "due":
            last = datetime.fromisoformat(entry["reminders"][-1])
            if (now - last).total_seconds() / 60 >= config.REPEAT_REMINDER_MIN:
                entry["reminders"].append(stamp)
                actions.append({"type": "remind", "med": med, "repeat": True})

        # 3) 30 minutes late and nothing confirmed -> alert the family (only once).
        if st == "missed" and not entry.get("family_alert_at"):
            entry["family_alert_at"] = stamp
            actions.append({"type": "family_alert", "med": med})
    return actions


def wrong_jar_kind(med, log, now):
    """Is the patient opening this jar at the wrong time?

    Returns None if it is fine, otherwise the kind of warning:
      'not_today' - medicine is not scheduled today (alternate day / weekly / course over)
      'already'   - the tablet was already taken out today
      'early'     - more than 60 minutes before its time (e.g. night jar in the morning)
    The app turns the kind into a spoken warning in the patient's language."""
    if not storage.is_scheduled(med, now.date()):
        return "not_today"
    entry = storage.get_entry(log, now.date(), med["id"])
    if entry.get("box_at"):
        return "already"
    early = (due_at(med, now.date()) - now).total_seconds() / 60
    if early > config.EARLY_WINDOW_MIN:
        return "early"
    return None


def history(meds, log, today, days=7):
    """Rows for the 7-day table: one row per medicine, one column per day."""
    out = []
    for med in meds:
        row = {"Medicine": med["name"]}
        for back in range(days - 1, -1, -1):
            day = today.date() - timedelta(days=back)
            col = day.strftime("%a %d")
            if not storage.is_scheduled(med, day):
                row[col] = "—"
                continue
            entry = log.get(storage.log_key(day, med["id"]), {})
            st = state_of(med, {"reminders": [], **entry}, today, day)
            row[col] = {"taken": "✅", "voice_only": "🟡 voice", "box_only": "🟡 box", "skipped": "⏭️ skip",
                        "missed": "❌", "due": "⏰", "upcoming": "·"}[st]
        out.append(row)
    return out
