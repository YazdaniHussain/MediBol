"""
alerts.py - telling the family.

Every alert is saved as an event and shown on the Family Dashboard.
If FAMILY_ALERT_URL is set (for example a free https://ntfy.sh/<your-topic>
URL), the alert text is also POSTed there so it reaches a phone.
"""
import requests

import config
import storage


def notify_family(kind, text, now, med_id=None):
    """Save the alert for the dashboard and (optionally) push it to a phone."""
    storage.add_event(kind, text, now, med_id)
    if not config.FAMILY_ALERT_URL:
        return False
    try:
        requests.post(config.FAMILY_ALERT_URL, data=text.encode("utf-8"),
                      headers={"Title": "MediBol alert"}, timeout=5)
        return True
    except requests.RequestException:
        return False
