import streamlit as st
import time
import os
import json
from datetime import datetime, date

import ai            # Groq: Whisper speech-to-text + LLM (key comes from env var GROQ_API_KEY)
import brain         # understands any language, replies in the same language, safety rules
import doses         # dose states (taken / pending / missed / skipped)
import speech        # gTTS voice replies
import storage       # JSON files for medicines, log, profile

# --- PAGE CONFIG ---
st.set_page_config(page_title="MediBol", page_icon="💊", layout="wide")

st.markdown("""
    <style>
    div[data-testid="column"] {
        background-color: white;
        padding: 20px;
        border-radius: 15px;
        box-shadow: 0 4px 10px rgba(0,0,0,0.05);
        text-align: center;
        border-top: 5px solid #4CAF50;
    }
    </style>
""", unsafe_allow_html=True)

# --- 1. GROQ WHISPER SETUP ---
# The API key is read from the GROQ_API_KEY environment variable (see .env.example).
# Never paste keys into the code.
if not ai.ai_available():
    st.warning("GROQ_API_KEY is not set: voice input and AI replies are off; typed rule-based replies still work.")

# --- 2. DATA PERSISTENCE (JSON Storage, see storage.py) ---
# storage.load_meds() also upgrades v1 records (adds purpose, dose, food, ...).
load_data = storage.load_meds
save_data = storage.save_meds

# Initialize Session State
if 'meds' not in st.session_state:
    st.session_state.meds = load_data()
if 'log' not in st.session_state:
    st.session_state.log = storage.load_log()
if 'profile' not in st.session_state:
    st.session_state.profile = storage.load_profile()
if 'reply_audio' not in st.session_state:
    st.session_state.reply_audio = None
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'last_processed_audio' not in st.session_state:
    st.session_state.last_processed_audio = None
if 'play_audio' not in st.session_state:
    st.session_state.play_audio = False

# --- 3. UI: DYNAMIC INPUT ---
st.title("💊 MediBol")
st.subheader("Voice First Medicine Box for Grandparents")

with st.expander("⚙️ Manage Medicine Schedule (Add Dates)"):
    with st.form("add_medicine_form", clear_on_submit=True):
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1: new_med_name = st.text_input("Medicine Name")
        with col5: new_med_purpose = st.text_input("Purpose (e.g. BP, sugar)")
        with col2: new_med_time = st.text_input("Time (e.g., 10:00 AM)")
        with col3: start_date = st.date_input("Start Date")
        with col4: end_date = st.date_input("End Date")
        
        submitted = st.form_submit_button("Add Medicine")
        if submitted and new_med_name and new_med_time:
            st.session_state.meds.append(storage.new_med(
                new_med_name, new_med_purpose, new_med_time,
                start_date=start_date, end_date=end_date))
            save_data(st.session_state.meds)
            st.success(f"Added {new_med_name}!")
            time.sleep(1)
            st.rerun()

# --- 4. DISPLAY JARS ---
st.markdown("### Today's Medicines")
if st.session_state.meds:
    cols = st.columns(len(st.session_state.meds))
    for i, med in enumerate(st.session_state.meds):
        with cols[i]:
            st.markdown(f"#### {med['name']}")
            st.write(f"⏰ {med['time']} · {med.get('purpose', '')}")
            st.caption(f"{med['start_date']} to {med['end_date'] or 'ongoing'}")
            entry = storage.get_entry(st.session_state.log, date.today(), med['id'])
            state = doses.state_of(med, entry, datetime.now())
            label = doses.STATES[state][0]
            if state in ("taken", "voice_only", "box_only"):
                st.success(f"🟢 {label}")
            elif state == "skipped":
                st.info(f"⏭️ {label}: {entry['skip_reason']}")
            elif state == "upcoming":
                st.write(f"⚪ {label}")
            else:
                st.error(f"🔴 {label}")
else:
    st.info("No medicines scheduled.")

st.divider()

# --- 5. VOICE INPUT & CHAT ---
# Both inputs (Wispr Flow dictation and the mic) go through the SAME pipeline.
def process_text(text, lang_hint=None, icon="⌨️"):
    """Send one patient message through brain.py and prepare the spoken reply."""
    st.session_state.chat_history.append({"role": "user", "content": f"{icon} {text}"})
    result = brain.handle_message(text, st.session_state.meds, st.session_state.log,
                                  st.session_state.profile, st.session_state.chat_history,
                                  datetime.now(), lang_hint=lang_hint)
    st.session_state.chat_history.append({"role": "assistant", "content": result["reply"]})
    st.session_state.reply_audio, _ = speech.speak(result["reply"], result["lang"], result["reply_en"])
    st.session_state.play_audio = True
    st.rerun()

st.markdown("### 🎤 Speak to MediBol")
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

# PRIMARY input: a text box built for Wispr Flow. Click it, hold your Wispr Flow
# dictation hotkey and speak in any language; Wispr Flow types the words here.
# (We do not call any Wispr Flow API - it works at the keyboard level.)
dictated = st.chat_input("🎙️ Speak or dictate with Wispr Flow… (or type) e.g. 'Maine BP ki goli le li'")
if dictated:
    process_text(dictated, icon="🎙️")

# FALLBACK input: record with the mic, transcribed by Groq Whisper.
audio_value = st.audio_input("No Wispr Flow? Click the mic and speak (e.g., 'Maine BP ki goli le li')")

if audio_value:
    current_audio_hash = hash(audio_value.getvalue())
    if current_audio_hash != st.session_state.last_processed_audio:
        st.session_state.last_processed_audio = current_audio_hash
        with st.spinner("Listening..."):
            # Whisper auto-detects the language (Hindi, Tamil, Bengali, ...).
            try:
                transcribed_text, detected_lang = ai.transcribe(audio_value.getvalue())
            except Exception as e:
                transcribed_text, detected_lang = None, None
                st.error(f"Could not transcribe: {e}")
        if transcribed_text:
            process_text(transcribed_text, lang_hint=detected_lang, icon="🎤")

if st.session_state.play_audio:
    if st.session_state.reply_audio:
        st.audio(st.session_state.reply_audio, format="audio/mp3", autoplay=True)
    st.session_state.play_audio = False

# --- 6. FAMILY DASHBOARD ---
with st.sidebar:
    st.header("👨‍👩‍👧 Family Dashboard")
    import knowledge
    st.caption(f"Moss memory: {knowledge.memory.status()}")
    # Real states for today (v1 called everything "Missed", even before its time).
    for med, entry, state in doses.today_doses(st.session_state.meds, st.session_state.log, datetime.now()):
        label = doses.STATES[state][0]
        if state in ("taken", "voice_only", "box_only"):
            st.success(f"{label}: {med['name']}")
        elif state == "skipped":
            st.info(f"Skipped: {med['name']} - \"{entry['skip_reason']}\"")
        elif state in ("due", "missed"):
            st.warning(f"{label}: {med['name']} at {med['time']}")
        else:
            st.write(f"Upcoming: {med['name']} at {med['time']}")
