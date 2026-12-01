"""
app.py - MediBol's screen (Streamlit).

Two views:
  👵 Grandparent view - big, simple: next medicine, jars, talk to MediBol, SOS
  👨‍👩‍👧 Family view     - dashboard, 7-day history, alerts, schedule, prescription photo

All the thinking lives in other files (brain.py, doses.py, knowledge.py ...);
this file only draws the screen and reacts to buttons.
"""
from datetime import date, datetime, timedelta
from html import escape

import pandas as pd
import streamlit as st

import ai              # Groq: Whisper speech-to-text, LLM, vision (key from env var)
import alerts          # family alerts (dashboard + optional phone push)
import box_bridge      # link to the Arduino box (TAKEN events in, DUE commands out)
import brain           # understand any language -> act -> reply in the same language
import config
import doses           # dose states, two-check rule, reminders, history
import knowledge       # Moss memory of the prescription
import speech          # gTTS voice
import storage         # JSON files

# ---------------------------------------------------------------- page setup
st.set_page_config(page_title="MediBol", page_icon="💊", layout="wide")

# Elder-friendly styling: big text, high contrast, large rounded cards, jar visuals.
st.markdown("""
<style>
.block-container {padding-top: 1.6rem; max-width: 1250px;}
.hero {background: linear-gradient(135deg,#0f766e,#115e59); color:#fff; border-radius:22px;
       padding:22px 28px; margin-bottom:14px;}
.hero h1 {color:#fff; font-size:2.3rem; margin:0;}
.hero p {color:#ccfbf1; font-size:1.15rem; margin:4px 0 0;}
.next-card {background:#fff; border-radius:22px; padding:22px 26px; border:3px solid #0f766e;
            box-shadow:0 6px 18px rgba(15,23,42,.08); margin-bottom:12px;}
.next-card .label {font-size:1rem; color:#475569; text-transform:uppercase; letter-spacing:.08em;}
.next-card .big {font-size:2.1rem; font-weight:800; color:#0f172a; line-height:1.2;}
.next-card .sub {font-size:1.3rem; color:#334155;}
.jar-card {background:#fff; border-radius:20px; padding:16px 12px 14px; text-align:center;
           box-shadow:0 4px 14px rgba(15,23,42,.08); border-top:7px solid var(--c); min-height:330px;}
.led {width:22px; height:22px; border-radius:50%; margin:0 auto 8px; background:var(--c);
      box-shadow:0 0 16px var(--c);}
.led.blink {animation: blink 1s infinite;}
@keyframes blink {50% {opacity:.25; box-shadow:none;}}
.jar {position:relative; width:84px; height:104px; margin:0 auto 10px; border:4px solid #94a3b8;
      border-top:none; border-radius:0 0 18px 18px; background:#f1f5f9; overflow:hidden;}
.jar .lid {position:absolute; top:0; left:-4px; right:-4px; height:14px; background:#475569;}
.jar .pills {position:absolute; bottom:0; left:0; right:0; background:
      radial-gradient(circle at 25% 40%,#fff 0 6px,transparent 7px) 0 0/22px 18px, var(--c); opacity:.85;}
.jar-name {font-size:1.45rem; font-weight:800; color:#0f172a;}
.jar-sub {font-size:1.05rem; color:#334155; margin:2px 0 8px;}
.pill-badge {display:inline-block; padding:5px 12px; border-radius:999px; font-weight:700; font-size:1rem;
             color:#fff; background:var(--c);}
.checks {font-size:1.05rem; margin-top:8px; color:#0f172a;}
.stock {font-size:.98rem; margin-top:6px; color:#475569;}
.stock.low {color:#b91c1c; font-weight:800;}
.metric-card {background:#fff; border-radius:18px; padding:14px 18px; border-left:8px solid var(--c);
              box-shadow:0 3px 10px rgba(15,23,42,.06);}
.metric-card .n {font-size:2.2rem; font-weight:800; color:#0f172a;}
.metric-card .t {font-size:1rem; color:#475569;}
.sos-banner {background:#b91c1c; color:#fff; padding:16px 20px; border-radius:16px; font-size:1.3rem;
             font-weight:700; margin-bottom:10px;}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------- session state
ss = st.session_state
if "meds" not in ss:
    ss.meds = storage.load_meds()          # confirmed prescription (v1 files auto-upgraded)
    ss.log = storage.load_log()            # what happened to every dose
    ss.profile = storage.load_profile()    # patient name, language
    ss.chat_history = []                   # conversation shown on screen
    ss.reply_audio = None                  # mp3 bytes waiting to be played
    ss.play_audio = False
    ss.last_processed_audio = None         # avoid processing the same recording twice
    ss.clock_offset_min = 0                # DEMO MODE: minutes we fast-forwarded
    ss.pending_rx = None                   # prescription rows waiting for family confirmation
    ss.warning = None                      # last wrong-jar warning shown on screen
    ss.box_last_id = box_bridge.latest_event_id()   # only react to box events from now on
    knowledge.sync(ss.meds, ss.log, datetime.now())   # push the prescription to Moss


def now():
    """Current time, plus the demo fast-forward offset."""
    return datetime.now() + timedelta(minutes=ss.clock_offset_min)


def addr():
    """How MediBol addresses the patient. Empty = no name, just respectful 'you'."""
    return ss.profile.get("address_as", "")


def pname():
    """Patient's name for family alerts ('The patient' if not set)."""
    return ss.profile.get("name") or "The patient"


def save_all():
    """Save medicines + log to disk and refresh the Moss index."""
    storage.save_meds(ss.meds)
    storage.save_log(ss.log)
    knowledge.sync(ss.meds, ss.log, now())


def speak_to_patient(text, text_en, lang=None, icon="🔔"):
    """Show a MediBol message in the chat and queue it to be spoken aloud."""
    lang = lang or ss.profile.get("language", "en")
    ss.chat_history.append({"role": "assistant", "content": f"{icon} {text}"})
    audio, _ = speech.speak(text, lang, text_en)
    if audio:
        ss.reply_audio, ss.play_audio = audio, True


# ---------------------------------------------------------------- actions

def process_text(text, lang_hint=None, icon="⌨️"):
    """One patient message (dictated with Wispr Flow, typed, or spoken into the mic)."""
    ss.chat_history.append({"role": "user", "content": f"{icon} {text}"})
    # history without the message we just added (the LLM gets it separately)
    result = brain.handle_message(text, ss.meds, ss.log, ss.profile, ss.chat_history[:-1], now(), lang_hint)
    note = f"{result['intent']} · {result['engine']}" + (" · answered from Moss" if result["source"] == "moss" else
                                                        " · local search" if result["source"] == "local" else "")
    ss.chat_history.append({"role": "assistant", "content": result["reply"], "note": note})
    audio, _ = speech.speak(result["reply"], result["lang"], result["reply_en"])
    if audio:
        ss.reply_audio, ss.play_audio = audio, True
    st.rerun()


def take_from_jar(med):
    """Virtual box: the patient lifts a tablet out of a jar (= weight drops on the real box)."""
    kind = doses.wrong_jar_kind(med, ss.log, now())
    lang = ss.profile.get("language", "en")
    if kind:
        # Wrong jar / wrong time: warn in the patient's language, do NOT record a dose.
        text, en = brain.say(kind, lang, addr(), med)
        ss.warning = text
        alerts.notify_family("wrong_jar", f"{pname()} opened the {med['name']} jar: {en}", now(), med["id"])
        speak_to_patient(text, en, icon="⚠️")
    else:
        doses.record_taken(med, ss.log, "box", now())
        ss.warning = None
        save_all()
        if not storage.get_entry(ss.log, now().date(), med["id"]).get("voice_at"):
            text, en = brain.say("box_ack", lang, addr(), med)
            speak_to_patient(text, en, icon="📦")


def handle_box_event(slot):
    """The real box (or the bridge) says jar M/A/N was emptied.

    A jar can hold several medicines for that time of day. Every one that is
    fine to take now gets its box check; if none is, warn about the wrong jar."""
    in_jar = [m for m, e, s in doses.today_doses(ss.meds, ss.log, now()) if storage.slot_of(m) == slot]
    in_jar = in_jar or [m for m in ss.meds if storage.slot_of(m) == slot]
    ok = [m for m in in_jar if doses.wrong_jar_kind(m, ss.log, now()) is None]
    for med in ok or in_jar[:1]:
        take_from_jar(med)          # records the box check, or speaks the wrong-jar warning


def press_sos():
    alerts.notify_family("sos", f"🆘 SOS pressed by {pname()} at {now():%I:%M %p}", now())
    text, en = brain.tpl("sos", ss.profile.get("language", "en"), addr=addr()), brain.tpl("sos", "en", addr=addr())
    speak_to_patient(text, en, icon="🆘")


# ---------------------------------------------------------------- reminder engine
@st.fragment(run_every="15s")
def reminder_tick():
    """Runs every 15 s: read the box, speak due reminders, repeat after 10 min, alert family after 30 min."""
    # 1) Box -> app: tablets removed from the real/Tinkercad box since last check.
    events = box_bridge.new_events(ss.box_last_id)
    for ev in events:
        handle_box_event(ev["slot"])
        ss.box_last_id = ev["id"]

    # 2) Reminders and family alerts.
    actions = doses.check_reminders(ss.meds, ss.log, now())
    if not actions and not events:
        return
    lang = ss.profile.get("language", "en")
    spoken, spoken_en = [], []
    for a in actions:
        med = a["med"]
        if a["type"] == "remind":
            text, en = brain.say("repeat" if a["repeat"] else "remind", lang, addr(), med)
            spoken.append(text)
            spoken_en.append(en)
            if not a["repeat"]:
                box_bridge.send_command(f"DUE:{storage.slot_of(med)}")   # light + beep that jar
        else:
            alerts.notify_family("family_alert", f"⏰ {pname()} has not taken {med['name']} "
                                 f"({med['time']}) - {config.FAMILY_ALERT_MIN}+ min late.", now(), med["id"])
    storage.save_log(ss.log)
    if spoken:
        speak_to_patient(" ".join(spoken), " ".join(spoken_en))
    st.rerun()   # redraw the whole page (jars, dashboard) and play the reminder


# ---------------------------------------------------------------- UI pieces

def html(block):
    """Draw raw HTML. Lines are un-indented first (indented lines would show as code)."""
    st.markdown("".join(line.strip() for line in block.splitlines()), unsafe_allow_html=True)


def jar_html(med, entry, state):
    """A jar picture with an LED whose colour shows the dose state."""
    label, color = doses.STATES[state]
    n = med.get("tablets_left")
    fill = 15 if not isinstance(n, int) else max(4, min(100, n * 100 // 30))
    stock = ""
    if isinstance(n, int):
        low = doses.is_low_stock(med)
        stock = f'<div class="stock {"low" if low else ""}">{"⚠️ " if low else ""}{n} tablets left' \
                f'{" - refill soon!" if low else ""}</div>'
    tick = lambda ok: "✅" if ok else "⬜"
    food = {"before": "before food", "after": "after food"}.get(med.get("food"), "any time")
    skip = f'<div class="stock">Reason: “{entry["skip_reason"]}”</div>' if state == "skipped" else ""
    return f"""
    <div class="jar-card" style="--c:{color}">
      <div class="led {'blink' if state in ('due', 'missed') else ''}"></div>
      <div class="jar"><div class="lid"></div><div class="pills" style="height:{fill}%"></div></div>
      <div class="jar-name">{med['name']}</div>
      <div class="jar-sub">for {med.get('purpose') or '—'}<br>⏰ {med['time']} · {med.get('dose', '')}<br>🍽️ {food}</div>
      <span class="pill-badge">{label}</span>
      <div class="checks">🗣️ Voice {tick(entry.get('voice_at'))} &nbsp; 📦 Box {tick(entry.get('box_at'))}</div>
      {stock}{skip}
    </div>"""


def show_chat():
    for msg in ss.chat_history[-4:]:          # last 2 exchanges keep the top panel short
        with st.chat_message(msg["role"]):
            st.markdown(f"<span style='font-size:1.3rem'>{escape(msg['content'])}</span>", unsafe_allow_html=True)
            if msg.get("note"):
                st.caption(msg["note"])


def grandparent_view(rows):
    # Bigger buttons and text for elders. The mic and SOS are big round buttons
    # (styled via the keyed containers "mic_box" / "sos_box").
    st.markdown("""<style>
    .stButton button{min-height:3.3rem;font-size:1.2rem;font-weight:700;border-radius:14px}
    [data-testid='stChatInput'] textarea{font-size:1.3rem}
    .st-key-mic_box, .st-key-sos_box {display:flex; flex-direction:column; align-items:center; text-align:center}
    .st-key-mic_box [data-testid='stAudioInput'] {height:auto !important; border:none; background:transparent}
    .st-key-mic_box [data-testid='stAudioInput'] > div {height:auto !important; overflow:visible !important;
        flex-direction:column; align-items:center; gap:6px; border:none; background:transparent; padding:6px}
    .st-key-mic_box [data-testid='stElementToolbar'] {display:none}
    .st-key-mic_box [data-testid='stAudioInputActionButton'] {width:130px !important; height:130px !important;
        min-width:130px; border-radius:50% !important; background:#dc2626 !important; color:#fff !important;
        box-shadow:0 10px 28px rgba(220,38,38,.45); border:6px solid #fecaca !important}
    .st-key-mic_box [data-testid='stAudioInputActionButton'] svg {width:60px !important; height:60px !important}
    .st-key-mic_box [data-testid='stAudioInputActionButton']:hover {transform:scale(1.04)}
    .st-key-sos_box button {width:130px !important; height:130px; border-radius:50% !important;
        background:#991b1b !important; border:6px solid #fecaca !important; color:#fff !important;
        box-shadow:0 10px 28px rgba(153,27,27,.4)}
    .st-key-sos_box button p {font-size:1.8rem !important; font-weight:800}
    .tap-label {font-size:1.35rem; font-weight:800; color:#0f172a; margin-top:6px}
    </style>""", unsafe_allow_html=True)

    # ---- 1) TALK: at the very top, because talking is the main way to use MediBol.
    with st.container(border=True):
        mic_col, chat_col, sos_col = st.columns([1.1, 2.8, 1.1], vertical_alignment="center")
        with mic_col:
            with st.container(key="mic_box"):
                # Tap the big round mic, speak, tap again to stop. Groq Whisper transcribes.
                audio_value = st.audio_input("Tap to speak", label_visibility="collapsed")
                html('<div class="tap-label">🎤 Tap to speak<br>बोलने के लिए दबाएँ</div>')
                # Language picker: Auto lets Whisper detect; picking one forces it
                # (useful when Whisper confuses similar languages, e.g. Telugu vs Hindi).
                codes = ["auto"] + list(ai.LANG_NAMES)
                speak_lang = st.selectbox("I am speaking", codes, key="speak_lang",
                                          format_func=lambda c: "🌐 Auto language" if c == "auto" else ai.LANG_NAMES[c])
        with chat_col:
            if ss.chat_history:
                show_chat()
            else:
                html('<div style="font-size:1.35rem;color:#334155;padding:8px 4px">Namaste 🙏 Tap the red mic '
                     'and tell me, in any language, when you take a medicine - or ask me anything about '
                     'your medicines.<br><span style="color:#64748b">e.g. "Maine BP ki goli le li" · '
                     '"షుగర్ టాబ్లెట్ ఎప్పుడు?" · "What is Metformin for?"</span></div>')
            # Wispr Flow dictation box (no Wispr API - Wispr Flow types at the keyboard level).
            dictated = st.chat_input("…or type / dictate with Wispr Flow here")
        with sos_col:
            with st.container(key="sos_box"):
                if st.button("🆘 SOS", key="sos"):
                    press_sos()
                    st.rerun()
                html('<div class="tap-label">Need help?<br>मदद चाहिए?</div>')

    if dictated:
        process_text(dictated, icon="🎙️")
    if audio_value:
        h = hash(audio_value.getvalue())
        if h != ss.last_processed_audio:
            ss.last_processed_audio = h
            with st.spinner("Listening… सुन रही हूँ…"):
                try:
                    text, lang = ai.transcribe(audio_value.getvalue(), None if speak_lang == "auto" else speak_lang)
                except Exception as e:
                    text, lang = None, None
                    st.error(f"Could not transcribe: {e}")
            if text:
                process_text(text, lang_hint=lang, icon="🎤")
            elif not ai.ai_available():
                st.warning("The mic needs GROQ_API_KEY. Please type in the box instead.")

    if ss.warning:
        st.error(f"⚠️ {ss.warning}")

    # ---- 2) NEXT MEDICINE card
    nxt, nst = doses.next_dose(rows)
    if nxt:
        word = {"due": "Take now", "missed": "Late - please take now"}.get(nst, "Next medicine")
        html(f"""<div class="next-card"><div class="label">{word} · अगली दवा</div>
            <div class="big">💊 {nxt['name']} <span style="font-weight:500">{'for ' + nxt['purpose'] if nxt.get('purpose') else ''}</span></div>
            <div class="sub">⏰ {nxt['time']} · {nxt.get('dose', '')} ·
            {brain.FOOD_WORDS['en'].get(nxt.get('food'), '')}</div></div>""")
    elif rows:
        st.success("🎉 All of today's medicines are done. आज की सारी दवाइयाँ हो गईं!")

    # ---- 3) JARS: one per medicine scheduled today (the Virtual Box).
    st.markdown("### Today's Medicines · आज की दवाइयाँ")
    if not rows:
        st.info("No medicines scheduled today.")
    for start in range(0, len(rows), 4):
        cols = st.columns(4)
        for col, (med, entry, state) in zip(cols, rows[start:start + 4]):
            with col:
                html(jar_html(med, entry, state))
                if st.button("📦 Take tablet · गोली निकालें", key=f"take_{med['id']}", width="stretch"):
                    take_from_jar(med)
                    st.rerun()


def metric(col, n, text, color):
    col.markdown(f'<div class="metric-card" style="--c:{color}"><div class="n">{n}</div>'
                 f'<div class="t">{text}</div></div>', unsafe_allow_html=True)


def family_view(rows):
    # SOS banner until acknowledged.
    events = storage.load_events()
    open_sos = [e for e in events if e["type"] == "sos" and not e.get("ack")]
    if open_sos:
        st.markdown(f'<div class="sos-banner">🆘 {open_sos[-1]["text"]}</div>', unsafe_allow_html=True)
        if st.button("I have called / checked - acknowledge SOS"):
            for e in events:
                if e["type"] == "sos":
                    e["ack"] = True
            storage.save_events(events)
            st.rerun()

    counts = {k: 0 for k in ("taken", "pending", "missed", "skipped", "partial")}
    for _, _, s in rows:
        key = {"taken": "taken", "missed": "missed", "skipped": "skipped", "voice_only": "partial",
               "box_only": "partial"}.get(s, "pending")
        counts[key] += 1
    c = st.columns(5)
    metric(c[0], counts["taken"], "Taken (voice + box)", "#16a34a")
    metric(c[1], counts["partial"], "Partial (one check)", "#d97706")
    metric(c[2], counts["pending"], "Pending / upcoming", "#64748b")
    metric(c[3], counts["missed"], "Missed", "#991b1b")
    metric(c[4], counts["skipped"], "Skipped (reason)", "#7c3aed")

    low = [m for m in ss.meds if doses.is_low_stock(m)]
    if low:
        st.warning("💊 Low stock: " + ", ".join(f"{m['name']} ({m['tablets_left']} left)" for m in low))

    tabs = st.tabs(["📋 Today", "📅 7-day history", "🔔 Alerts", "💊 Schedule", "📷 Prescription photo",
                    "👤 Profile", "📦 Box link"])

    with tabs[0]:
        table = [{
            "Medicine": m["name"], "For": m.get("purpose", ""), "Time": m["time"],
            "Status": doses.STATES[s][0],
            "Voice ✓": (e.get("voice_at") or "")[11:16], "Box ✓": (e.get("box_at") or "")[11:16],
            "Skip reason": e.get("skip_reason") or "", "Reminders": len(e.get("reminders", [])),
            "Family alerted": (e.get("family_alert_at") or "")[11:16],
        } for m, e, s in rows]
        st.dataframe(pd.DataFrame(table), width="stretch", hide_index=True)
        st.caption("A dose counts as **Taken** only when BOTH checks agree: the patient confirmed by voice "
                   "AND the box/jar saw the tablet removed. Skip reasons are for the doctor - MediBol never "
                   "advises skipping or changing medicine.")

    with tabs[1]:
        st.dataframe(pd.DataFrame(doses.history(ss.meds, ss.log, now())), width="stretch", hide_index=True)
        st.caption("✅ taken · 🟡 one check only · ⏭️ skipped · ❌ missed · — not scheduled")

    with tabs[2]:
        icons = {"sos": "🆘", "family_alert": "⏰", "skip": "⏭️", "wrong_jar": "⚠️"}
        if not events:
            st.info("No alerts yet.")
        for e in reversed(events[-30:]):
            st.write(f"{icons.get(e['type'], '•')} **{e['at'][5:16].replace('T', ' ')}** - {e['text']}")
        st.caption("Set FAMILY_ALERT_URL (e.g. an ntfy.sh topic) to also get these on your phone."
                   if not config.FAMILY_ALERT_URL else "Alerts are also pushed to your phone.")

    with tabs[3]:
        schedule_editor()

    with tabs[4]:
        prescription_upload()

    with tabs[5]:
        profile_form()

    with tabs[6]:
        box_panel()


def box_panel():
    """Status of the physical box link + buttons to test it without hardware."""
    state = box_bridge.read_state()
    st.markdown("#### 📦 Smart box link")
    if state.get("last_seen"):
        age = (datetime.now() - datetime.fromisoformat(state["last_seen"])).total_seconds()
        st.write(f"Bridge mode: **{state.get('mode')}** · last heard **{int(age)} s ago**"
                 + (" 🟢" if age < 30 else " ⚪ (bridge not running?)"))
    else:
        st.info("No box connected yet. Run `python box_bridge.py --simulate` (Tinkercad) or "
                "`python box_bridge.py --port COM3` (real Arduino). The Virtual Box jars in the "
                "Grandparent view work without any hardware.")
    jars = {s: [m["name"] for m in ss.meds if storage.slot_of(m) == s] for s in box_bridge.SLOTS}
    st.write(" · ".join(f"**{storage.SLOT_NAMES[s]} jar ({s})**: {', '.join(v) or 'empty'}" for s, v in jars.items()))
    c = st.columns(3)
    for col, s in zip(c, box_bridge.SLOTS):
        if col.button(f"Simulate TAKEN:{s}", key=f"sim_{s}", width="stretch"):
            box_bridge.record_event(s, "app test button")
            st.rerun()
        if col.button(f"Send DUE:{s} to box", key=f"due_{s}", width="stretch"):
            box_bridge.send_command(f"DUE:{s}")
            st.toast(f"Queued DUE:{s} for the box")
    if state.get("events"):
        st.caption("Recent box events: " + ", ".join(f"TAKEN:{e['slot']} at {e['at'][11:16]}"
                                                      for e in state["events"][-6:]))


def schedule_editor():
    """Family edits the schedule. Every field from the plan: dose, purpose, food, frequency, dates, stock."""
    st.markdown("#### ⚙️ Manage Medicine Schedule")
    fields = ["id", "name", "purpose", "dose", "time", "food", "frequency", "start_date", "end_date",
              "tablets_left", "notes"]
    df = pd.DataFrame([{k: m.get(k) for k in fields} for m in ss.meds], columns=fields)
    # Dates as real dates so the table shows a date picker ("" becomes empty).
    df["start_date"] = pd.to_datetime(df["start_date"], errors="coerce").dt.date
    df["end_date"] = pd.to_datetime(df["end_date"], errors="coerce").dt.date
    edited = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, key="sched",
                            column_config={
                                "id": st.column_config.TextColumn("id", disabled=True, width="small"),
                                "time": st.column_config.TextColumn("Time (e.g. 08:00 AM)"),
                                "food": st.column_config.SelectboxColumn("Food", options=["before", "after", "any"]),
                                "frequency": st.column_config.SelectboxColumn(
                                    "Frequency", options=["daily", "alternate", "weekly"]),
                                "start_date": st.column_config.DateColumn("Start"),
                                "end_date": st.column_config.DateColumn("End (blank = ongoing)"),
                                "tablets_left": st.column_config.NumberColumn("Tablets in jar", min_value=0, step=1),
                            })
    if st.button("💾 Save schedule", type="primary"):
        old = {m["id"]: m for m in ss.meds}
        new_meds = []
        for r in edited.to_dict("records"):
            if not r.get("name") or pd.isna(r.get("name")):
                continue
            med = old.get(r.get("id")) or storage.new_med(r["name"])
            for k in ("name", "purpose", "dose", "food", "frequency", "notes"):
                med[k] = "" if r.get(k) is None or pd.isna(r.get(k)) else str(r[k])
            med["time"] = storage.format_time(storage.parse_time(r.get("time") or "09:00 AM"))
            med["start_date"] = str(r["start_date"]) if not pd.isna(r.get("start_date")) else str(date.today())
            med["end_date"] = str(r["end_date"]) if r.get("end_date") and not pd.isna(r.get("end_date")) else ""
            med["tablets_left"] = int(r["tablets_left"]) if not pd.isna(r.get("tablets_left")) else None
            new_meds.append(med)
        ss.meds[:] = new_meds
        save_all()
        st.success("Schedule saved and synced to MediBol's memory.")
        st.rerun()


def prescription_upload():
    """Photo -> Groq vision -> editable table -> saved ONLY after a family member confirms."""
    st.markdown("#### 📷 Add medicines from a prescription photo")
    photo = st.file_uploader("Upload a clear photo of the prescription", type=["jpg", "jpeg", "png", "webp"])
    if photo and st.button("🔍 Read prescription"):
        with st.spinner("Reading the prescription…"):
            try:
                found = ai.extract_prescription(photo.getvalue(), photo.type or "image/jpeg")
                ss.pending_rx = pd.DataFrame([{
                    "name": f.get("name", ""), "purpose": f.get("purpose", ""), "dose": f.get("dose") or "1 tablet",
                    "time": f.get("time") or "09:00 AM", "food": f.get("food") if f.get("food") in
                    ("before", "after", "any") else "after", "frequency": f.get("frequency") if f.get("frequency") in
                    ("daily", "alternate", "weekly") else "daily",
                    "days": int(f["days"]) if str(f.get("days") or "").isdigit() else None,
                    "tablets_left": None, "notes": f.get("notes", "")} for f in found])
                if not found:
                    st.warning("No medicines found. Try a clearer photo, or add them in the Schedule tab.")
            except Exception as e:
                st.error(f"Could not read the photo: {e}")

    if ss.pending_rx is not None and len(ss.pending_rx):
        st.info("Please check every row against the paper prescription. Fix anything wrong before saving.")
        edited = st.data_editor(ss.pending_rx, num_rows="dynamic", width="stretch", key="rx_edit",
                                column_config={
                                    "food": st.column_config.SelectboxColumn(options=["before", "after", "any"]),
                                    "frequency": st.column_config.SelectboxColumn(
                                        options=["daily", "alternate", "weekly"]),
                                    "days": st.column_config.NumberColumn("Days (blank = ongoing)", min_value=1),
                                    "tablets_left": st.column_config.NumberColumn("Tablets in jar", min_value=0)})
        ok = st.checkbox("I am a family member and I have checked these medicines against the prescription.")
        c1, c2 = st.columns(2)
        if c1.button("✅ Confirm & save", type="primary", disabled=not ok):
            for r in edited.to_dict("records"):
                if not r.get("name"):
                    continue
                days = r.get("days")
                end = str(date.today() + timedelta(days=int(days))) if days and not pd.isna(days) else ""
                stock = int(r["tablets_left"]) if r.get("tablets_left") is not None and not pd.isna(
                    r["tablets_left"]) else None
                ss.meds.append(storage.new_med(r["name"], r.get("purpose") or "", r.get("time") or "09:00 AM",
                                               r.get("dose") or "1 tablet", r.get("food") or "after",
                                               r.get("frequency") or "daily", end_date=end, tablets_left=stock,
                                               notes=r.get("notes") or ""))
            ss.pending_rx = None
            save_all()
            st.success("Saved! MediBol's memory (Moss) now knows these medicines.")
            st.rerun()
        if c2.button("Discard"):
            ss.pending_rx = None
            st.rerun()


def profile_form():
    """Works for anyone on daily medicines - not only grandparents."""
    p = ss.profile
    with st.form("profile"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Patient name", p["name"])
        address_as = c2.text_input("How should MediBol address them? (e.g. Dadi ji, Amma, Sir)", p["address_as"])
        codes = list(ai.LANG_NAMES)
        language = c1.selectbox("Preferred language for reminders", codes, index=codes.index(p["language"])
                                if p["language"] in codes else 0, format_func=lambda c: ai.LANG_NAMES[c])
        family = c2.text_input("Family member name", p.get("family_name", ""))
        contact = c1.text_input("Family contact (shown on SOS)", p.get("family_contact", ""))
        if st.form_submit_button("Save profile", type="primary"):
            p.update(name=name, address_as=address_as, language=language, family_name=family,
                     family_contact=contact)
            storage.save_profile(p)
            st.success("Profile saved.")


# ---------------------------------------------------------------- sidebar: demo + status
with st.sidebar:
    st.header("⏩ Demo mode")
    st.caption("Fast-forward the clock to show reminders, repeats and family alerts.")
    st.markdown(f"**Clock:** {now():%a %d %b, %I:%M %p}" + (" *(demo)*" if ss.clock_offset_min else ""))
    b1, b2, b3 = st.columns(3)
    if b1.button("+10m"):
        ss.clock_offset_min += 10
        st.rerun()
    if b2.button("+30m"):
        ss.clock_offset_min += 30
        st.rerun()
    if b3.button("+1h"):
        ss.clock_offset_min += 60
        st.rerun()
    if st.button("⏭️ Jump to next dose", width="stretch"):
        upcoming = [doses.due_at(m, now().date()) for m, e, s in doses.today_doses(ss.meds, ss.log, now())
                    if s == "upcoming"]
        if upcoming:
            ss.clock_offset_min += int((min(upcoming) - now()).total_seconds() // 60) + 1
        st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("Real time"):
        ss.clock_offset_min = 0
        st.rerun()
    if c2.button("Reset today"):
        # Clear today's dose records so the demo can start fresh (history of other days kept).
        today_prefix = now().date().isoformat()
        for k in [k for k in ss.log if k.startswith(today_prefix)]:
            del ss.log[k]
        storage.save_log(ss.log)
        ss.chat_history, ss.warning = [], None
        st.rerun()

    st.divider()
    st.header("👨‍👩‍👧 Family Dashboard")
    for med, entry, state in doses.today_doses(ss.meds, ss.log, now()):
        label = doses.STATES[state][0]
        if state == "taken":
            st.success(f"{label}: {med['name']}")
        elif state in ("voice_only", "box_only"):
            st.warning(f"{med['name']}: {label}")
        elif state == "skipped":
            st.info(f"Skipped: {med['name']} - “{entry['skip_reason']}”")
        elif state in ("due", "missed"):
            st.error(f"{label}: {med['name']} at {med['time']}")
        else:
            st.write(f"Upcoming: {med['name']} at {med['time']}")

    st.divider()
    st.caption(f"🧠 AI (Groq): {ai.status()}")
    st.caption(f"🔎 Moss memory: {knowledge.memory.status()}")

# ---------------------------------------------------------------- main page
html(f"""<div class="hero"><h1>💊 MediBol</h1>
<p>Voice-first medicine companion · बोलिए, अपनी भाषा में · Namaste 🙏 · {now():%I:%M %p}</p></div>""")

view = st.segmented_control("View", ["👵 Grandparent view", "👨‍👩‍👧 Family view"], default="👵 Grandparent view",
                            label_visibility="collapsed", key="view") or "👵 Grandparent view"

reminder_tick()                       # check reminders on every run and every 15 s
rows = doses.today_doses(ss.meds, ss.log, now())

if view.startswith("👵"):
    grandparent_view(rows)
else:
    family_view(rows)

# Play any queued voice (reply, reminder or warning) once.
if ss.play_audio and ss.reply_audio:
    st.audio(ss.reply_audio, format="audio/mp3", autoplay=True)
    ss.play_audio = False
