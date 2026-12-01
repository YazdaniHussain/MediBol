"""
knowledge.py - the "memory" MediBol answers questions from.

Two kinds of facts:
  1. PRESCRIPTION facts (in Moss) - one document per confirmed medicine, e.g.
       "Metformin is for sugar. Dose: 1 tablet at 08:30 AM, after food, every day."
     These change only when the family edits the schedule, so Moss is re-synced
     rarely (a Moss sync takes ~10 s, a Moss search takes ~0.01 s).
  2. LIVE facts (from the dose log) - today's status ("taken at 09:10"),
     the next tablet, tablets left. They change every minute, so they are read
     straight from the log, which is always up to date and instant.

Moss finds WHICH medicine the patient is asking about; the live log says what
happened today. The LLM answers ONLY from these facts.

Search uses Moss (https://usemoss.dev) when MOSS_PROJECT_ID / MOSS_PROJECT_KEY
are set, and a simple local keyword search if Moss is not configured or fails.
"""
import asyncio
import hashlib
import json
import threading

import config
import doses
import matching
import storage


def build_docs(meds, log=None, now=None):
    """Prescription documents for Moss: one per medicine (static information only)."""
    docs = []
    for med in meds:
        food = {"before": "before food", "after": "after food"}.get(med.get("food"), "with or without food")
        freq = {"alternate": "every alternate day", "weekly": "once a week"}.get(med.get("frequency"), "every day")
        slot = storage.SLOT_NAMES[storage.slot_of(med)]
        text = (f"{med['name']} is for {med.get('purpose') or 'a condition your doctor noted'}. "
                f"Dose: {med.get('dose', '1 tablet')} at {med['time']} ({slot} jar), {food}, {freq}. "
                f"Course: from {med['start_date']} until {med.get('end_date') or 'the doctor says stop'}.")
        if med.get("notes"):
            text += f" Notes: {med['notes']}."
        docs.append({"id": f"about-{med['id']}", "text": text})
    return docs


def live_facts(meds, log, now):
    """Today's status for every medicine + the next tablet, read live from the dose log."""
    facts = []
    rows = doses.today_doses(meds, log, now)
    facts.append(f"Time now: {now:%I:%M %p, %A %d %B}.")
    for med, entry, st in rows:
        purpose = f" (for {med['purpose']})" if med.get("purpose") else ""
        text = f"Today {med['name']}{purpose}, scheduled for {med['time']}: status {doses.STATES[st][0]}."
        if entry.get("voice_at"):
            text += f" Patient said they took it at {entry['voice_at'][11:16]}."
        if entry.get("box_at"):
            text += f" Tablet removed from the box at {entry['box_at'][11:16]}."
        if st == "skipped":
            text += f" Reason given: {entry['skip_reason']}."
        if isinstance(med.get("tablets_left"), int):
            text += f" Tablets left in the jar: {med['tablets_left']}."
        facts.append(text)
    nxt, st = doses.next_dose(rows)
    if nxt:
        word = "is due now" if st in ("due", "missed") else "is next"
        nxt_for = f" (for {nxt['purpose']})" if nxt.get("purpose") else ""
        facts.append(f"Next tablet: {nxt['name']}{nxt_for} {word}, at {nxt['time']}, "
                     f"{nxt.get('dose', '1 tablet')}, {nxt.get('food', '')} food.")
    else:
        facts.append("Next tablet: all of today's medicines are done. Next dose is tomorrow.")
    return facts


def local_search(query, docs, top_k=3):
    """Simple keyword search, used when Moss is not available.

    Scores each document by shared whole words, with a bonus when the query
    and the document talk about the same condition (bp, sugar...)."""
    q = matching.tokens(query)
    q_tags = {tag for tag, words in matching.CONDITION_WORDS.items() if matching.has_any(q, words)}
    scored = []
    for d in docs:
        t = matching.tokens(d["text"])
        score = len(set(q) & set(t)) + 3 * sum(1 for tag in q_tags if tag in t)
        scored.append((score, d))
    scored.sort(key=lambda s: -s[0])
    return [d["text"] for s, d in scored[:top_k] if s > 0]


# ---------------------------------------------------------------- Moss (semantic search)

class MossMemory:
    """Keeps the prescription documents in a Moss index and searches them.

    The Moss Python SDK is async, while Streamlit is not. So we run one asyncio
    event loop in a background thread and send Moss calls to it. Syncing runs in
    the background so the app never freezes, and questions never wait for it."""

    def __init__(self):
        self.enabled = bool(config.MOSS_PROJECT_ID and config.MOSS_PROJECT_KEY)
        self.ready = False          # True once the index is created and loaded
        self.last_error = None
        self._client = None
        self._synced_hash = None
        self._job = None            # the sync currently running (a Future)
        if self.enabled:
            self._loop = asyncio.new_event_loop()
            threading.Thread(target=self._loop.run_forever, daemon=True).start()

    def _submit(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    async def _sync(self, docs):
        """Create the index the first time; afterwards upsert changed docs and drop old ones."""
        from moss import DocumentInfo, MossClient, MutationOptions
        if self._client is None:
            self._client = MossClient(config.MOSS_PROJECT_ID, config.MOSS_PROJECT_KEY)
        name = config.MOSS_INDEX_NAME
        infos = [DocumentInfo(id=d["id"], text=d["text"]) for d in docs]
        try:
            await self._client.get_index(name)
            exists = True
        except Exception:
            exists = False
        if exists:
            result = await self._client.add_docs(name, infos, MutationOptions(upsert=True))
            job_id = getattr(result, "job_id", None)
            if job_id:
                await self._client.wait_for_job(job_id, timeout_seconds=60)
            try:  # remove documents of medicines that were deleted
                keep = {d["id"] for d in docs}
                stale = [d.id for d in await self._client.get_docs(name) if d.id not in keep]
                if stale:
                    await self._client.delete_docs(name, stale)
            except Exception:
                pass
        else:
            await self._client.create_index(name, infos)   # default model: moss-minilm
        await self._client.load_index(name)                # load locally for fast queries
        self.ready = True

    def sync(self, docs, wait=0):
        """Push documents to Moss if they changed. `wait` = seconds to block for it."""
        if not self.enabled:
            return
        h = hashlib.md5(json.dumps(docs, sort_keys=True).encode()).hexdigest()
        if h != self._synced_hash and (self._job is None or self._job.done()):
            self._synced_hash = h
            self._job = self._submit(self._sync(docs))
            self._job.add_done_callback(self._on_done)
        if wait and self._job is not None and not self._job.done():
            try:
                self._job.result(timeout=wait)
            except Exception:
                pass

    def _on_done(self, fut):
        err = fut.exception()
        if err:
            self.last_error = str(err)[:200]
            self._synced_hash = None    # try again next time
        else:
            self.last_error = None

    def query(self, text, top_k=3):
        """Semantic + keyword (hybrid) search in Moss. Returns fact texts."""
        from moss import QueryOptions
        if not self.ready:
            raise RuntimeError(self.last_error or "Moss index not ready yet")
        if self._job is not None and not self._job.done():
            # An upload is running (app start / schedule edit). Never make the patient wait:
            # the caller uses the instant local search for this one question.
            raise RuntimeError("Moss is busy syncing")
        res = self._submit(self._client.query(config.MOSS_INDEX_NAME, text,
                                              QueryOptions(top_k=top_k, alpha=0.6))).result(timeout=3)
        return [d.text for d in res.docs]

    def status(self):
        if not self.enabled:
            return "off (no MOSS_PROJECT_ID / MOSS_PROJECT_KEY)"
        if self.ready:
            return "connected"
        return f"error: {self.last_error}" if self.last_error else "syncing…"


# One shared Moss connection for the whole app (modules are imported once per process).
memory = MossMemory()


def sync(meds, log, now):
    """Called after changes; Moss only re-uploads if the prescription itself changed."""
    memory.sync(build_docs(meds, log, now))


def _merge(lists, limit=8):
    """Join several result lists, dropping duplicates, keeping the best-ranked first."""
    out = []
    for lst in lists:
        for t in lst:
            if t not in out:
                out.append(t)
    return out[:limit]


def search(queries, meds, log, now, top_k=4):
    """Return (list_of_fact_texts, source_name).

    `queries` can be one string or a list: [English version of the question,
    'Metformin sugar', 'Amlodipine bp', ...]. Each is searched in Moss (local
    search as fallback) and results merged, then today's live facts are added."""
    if isinstance(queries, str):
        queries = [queries]
    queries = [q for q in queries if q and q.strip()]
    docs = build_docs(meds)
    found, source = [], "local"
    if memory.enabled:
        memory.sync(docs)                  # no waiting: only changes when the schedule changes
        try:
            found = _merge([memory.query(q, top_k=top_k) for q in queries])
            source = "moss" if found else "local"
        except Exception as e:
            memory.last_error = str(e)[:200]
    if not found:
        found = _merge([local_search(q, docs, top_k=top_k) for q in queries])
    return found + live_facts(meds, log, now), source
