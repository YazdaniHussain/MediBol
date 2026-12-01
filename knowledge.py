"""
knowledge.py - the "memory" MediBol answers questions from.

We turn the confirmed prescription + today's dose status into short text
documents, e.g.
   "Metformin is for sugar. Dose: 1 tablet at 08:30 AM, after food, daily."
Questions like "what is this for / next tablet / did I take it" are answered
ONLY from the documents that search returns.
"""
import matching
import storage
import doses


def build_docs(meds, log, now):
    """Create the documents: one 'about' doc and one 'today' doc per medicine, plus 'next'."""
    docs = []
    rows = doses.today_doses(meds, log, now)
    for med in meds:
        food = {"before": "before food", "after": "after food"}.get(med.get("food"), "with or without food")
        freq = {"alternate": "every alternate day", "weekly": "once a week"}.get(med.get("frequency"), "every day")
        slot = storage.SLOT_NAMES[storage.slot_of(med)]
        text = (f"{med['name']} is for {med.get('purpose') or 'a condition your doctor noted'}. "
                f"Dose: {med.get('dose', '1 tablet')} at {med['time']} ({slot} jar), {food}, {freq}. "
                f"Course: from {med['start_date']} until {med.get('end_date') or 'the doctor says stop'}.")
        if med.get("notes"):
            text += f" Notes: {med['notes']}."
        if isinstance(med.get("tablets_left"), int):
            text += f" Tablets left in the jar: {med['tablets_left']}."
        docs.append({"id": f"about-{med['id']}", "text": text})

    for med, entry, st in rows:
        label = doses.STATES[st][0]
        text = f"Today ({now:%A %d %B}) {med['name']} ({med.get('purpose', '')}) at {med['time']}: {label}."
        if st == "skipped":
            text += f" Reason given: {entry['skip_reason']}."
        docs.append({"id": f"today-{med['id']}", "text": text})

    nxt, st = doses.next_dose(rows)
    if nxt:
        word = "is due now" if st in ("due", "missed") else "is next"
        docs.append({"id": "next", "text": f"Next tablet: {nxt['name']} ({nxt.get('purpose', '')}) {word}, "
                                           f"at {nxt['time']}, {nxt.get('dose', '1 tablet')}, {nxt.get('food', '')} food."})
    else:
        docs.append({"id": "next", "text": "Next tablet: all of today's medicines are done. Next dose is tomorrow."})
    return docs


def local_search(query, docs, top_k=3):
    """Simple keyword search, used when Moss is not available.

    Scores each document by shared whole words, with a bonus when the query
    and the document talk about the same condition (bp, sugar...)."""
    q = matching.tokens(query)
    q_tags = {tag for tag, words in matching.CONDITION_WORDS.items() if matching.has_any(q, words)}
    scored = []
    for d in docs:
        t = matching.tokens(d["text"])
        score = len(set(q) & set(t))
        score += 3 * sum(1 for tag in q_tags if tag in t)
        if d["id"] == "next" and matching.has_any(q, ["next", "agli", "agla", "अगली", "अगला", "baad", "ab"]):
            score += 5
        if d["id"].startswith("today-") and matching.has_any(q, ["did", "taken", "li", "liya", "ली", "kya", "क्या"]):
            score += 2
        scored.append((score, d))
    scored.sort(key=lambda s: -s[0])
    return [d["text"] for s, d in scored[:top_k] if s > 0] or [d["text"] for d in docs if d["id"] == "next"]


def search(query, meds, log, now):
    """Return (list_of_fact_texts, source_name)."""
    docs = build_docs(meds, log, now)
    return local_search(query, docs), "local"
