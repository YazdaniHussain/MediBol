import streamlit as st
from gtts import gTTS
import time
import os
import re
import json
from datetime import datetime, date
from groq import Groq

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
# PASTE YOUR GROQ API KEY HERE
GROQ_API_KEY = "ANY_AI_TOOL_API_KEY"
client = Groq(api_key=GROQ_API_KEY)

def transcribe_audio(audio_bytes):
    with open("temp_audio.wav", "wb") as f:
        f.write(audio_bytes.getvalue())
    try:
        with open("temp_audio.wav", "rb") as file:
            transcription = client.audio.transcriptions.create(
                file=("temp_audio.wav", file.read()),
                model="whisper-large-v3-turbo",
            )
        return transcription.text
    finally:
        if os.path.exists("temp_audio.wav"):
            os.remove("temp_audio.wav")

# --- 2. DATA PERSISTENCE (JSON Storage) ---
DATA_FILE = "meds_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return [
        {"name": "Metformin (Sugar)", "time": "08:00 AM", "start_date": str(date.today()), "end_date": "2024-12-31", "status": "Pending"},
        {"name": "Amlodipine (BP)", "time": "09:00 AM", "start_date": str(date.today()), "end_date": "2024-12-31", "status": "Pending"},
        {"name": "Thyronorm (Thyroid)", "time": "07:00 AM", "start_date": str(date.today()), "end_date": "2024-12-31", "status": "Pending"}
    ]

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f)

# Initialize Session State
if 'meds' not in st.session_state:
    st.session_state.meds = load_data()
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
        col1, col2, col3, col4 = st.columns(4)
        with col1: new_med_name = st.text_input("Medicine Name")
        with col2: new_med_time = st.text_input("Time (e.g., 10:00 AM)")
        with col3: start_date = st.date_input("Start Date")
        with col4: end_date = st.date_input("End Date")
        
        submitted = st.form_submit_button("Add Medicine")
        if submitted and new_med_name and new_med_time:
            st.session_state.meds.append({
                "name": new_med_name, "time": new_med_time, 
                "start_date": str(start_date), "end_date": str(end_date), 
                "status": "Pending"
            })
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
            st.write(f"⏰ {med['time']}")
            st.caption(f"{med['start_date']} to {med['end_date']}")
            if med['status'] == "Pending":
                st.error("🔴 Pending")
            else:
                st.success("🟢 Taken")
else:
    st.info("No medicines scheduled.")

st.divider()

# --- 5. VOICE INPUT & CHAT ---
st.markdown("### 🎤 Speak to MediBol")
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

audio_value = st.audio_input("Click the mic and speak (e.g., 'Maine BP ki goli le li')")

if audio_value:
    current_audio_hash = hash(audio_value.getvalue())
    if current_audio_hash != st.session_state.last_processed_audio:
        st.session_state.last_processed_audio = current_audio_hash
        with st.spinner("Listening..."):
            transcribed_text = transcribe_audio(audio_value)
            
            if transcribed_text:
                st.session_state.chat_history.append({"role": "user", "content": f"🎤 {transcribed_text}"})
                text = transcribed_text.lower()
                reply, lang_code = "", "en"
                is_hindi = bool(re.search(r'[\u0900-\u097F]', transcribed_text)) or any(w in text for w in ["maine", "li", "liya", "goli", "dawa"])

                updated = False
                for med in st.session_state.meds:
                    if any(word in text for word in med['name'].lower().split()) or (is_hindi and any(word in text for word in ["बीपी", "शुगर", "थायरॉइड", "bp", "sugar", "thyroid"])):
                        med['status'] = "Taken"
                        updated = True
                        if is_hindi:
                            lang_code = 'hi'
                            reply = f"बहुत बढ़िया! {med['name']} की गोली ले ली गई है।"
                        else:
                            reply = f"Great! {med['name']} marked as taken."
                        break
                
                if not updated:
                    reply = "क्षमा करें, मुझे समझ नहीं आया।" if is_hindi else "I didn't catch that. Try again."
                    if is_hindi: lang_code = 'hi'

                if updated:
                    save_data(st.session_state.meds)

                st.session_state.chat_history.append({"role": "assistant", "content": reply})
                tts = gTTS(text=reply, lang=lang_code, slow=False)
                tts.save("response.mp3")
                st.session_state.play_audio = True
                st.rerun()

if st.session_state.play_audio:
    try:
        st.audio("response.mp3", format="audio/mp3", autoplay=True)
        st.session_state.play_audio = False 
    except: pass

# --- 6. FAMILY DASHBOARD ---
with st.sidebar:
    st.header("👨‍👩‍👧 Family Dashboard")
    for med in st.session_state.meds:
        if med['status'] == "Pending":
            st.warning(f"Missed: {med['name']} at {med['time']}")
        else:
            st.success(f"Confirmed: {med['name']}")
