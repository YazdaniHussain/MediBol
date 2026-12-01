# MediBol 💊 Voice-first medicine companion and smart box
**Scaler x Wispr Flow Build for Bharat - Round 2** · Team: **Dietcode** · Theme: voice-first, native-language tools for India

### 🔴 Live demo: **[medibol.streamlit.app](https://medibol.streamlit.app)**
Deployed on Streamlit Community Cloud. Allow the microphone when the browser asks, then tap the red mic.

> *"Maine BP ki goli le li."* · *"நான் சர்க்கரை மாத்திரை சாப்பிட்டேன்."* · *"Agli goli kab hai?"*
> Patients speak to MediBol in their own language, and MediBol answers in that same language.

## The problem

Crores of Indians take medicines every day: elders with BP, sugar and thyroid, and also
people recovering from surgery or on long courses. Doses get missed or doubled. Children
who live in other cities worry. Most reminder apps expect the user to type, read English
and operate small buttons, which leaves out the people who need help most.

## The solution

MediBol combines **a voice companion and a smart pill box**. Two independent checks
confirm each dose:

1. **Voice:** the patient says (or dictates with **Wispr Flow**) *"I took my sugar tablet"* in any
   language. MediBol understands it, notes it, and replies warmly in the same language, out loud.
2. **Box:** the weight sensor in the jar sees the tablet being removed.

A dose counts as **Taken ✔✔ only when both checks agree**. If only one happened,
the family sees a partial state such as *"Said taken · box not opened"*.

## Demo

**Try it live:** [https://medibol.streamlit.app](https://medibol.streamlit.app). It is deployed on Streamlit Community Cloud from this repo's `main`
branch and updates automatically on every push. If it has been idle it may take about 30 s to wake up.

Both recordings are stored in this repository.

| Recording | What it shows | Open |
|---|---|---|
| **MediBol app** (1 min 45 s) | Voice in Indian languages, whole-app language switch, two-check doses, family dashboard | [`medibol_demo.mp4`](medibol_demo.mp4) · [view on GitHub](https://github.com/YazdaniHussain/MediBol/blob/main/medibol_demo.mp4) |
| **Smart box in Tinkercad** | Arduino jars, LEDs and buzzer reacting to the weight sensors | [`Hardware/medibol-2.mp4`](Hardware/medibol-2.mp4) · [view on GitHub](https://github.com/YazdaniHussain/MediBol/blob/main/Hardware/medibol-2.mp4) |

GitHub doesn't play videos stored in a repo inside the README itself. Click a link to open the file
page, then use **View raw** or **Download** if the player doesn't start. The app recording was
compressed (H.264, CRF 28) from a 77 MB screen capture to 5 MB; the full-size original is kept out of git.

## Features

**Any language in, same language out**
- Groq Whisper auto-detects the spoken language. Choosing a language in the picker at the top forces
  it, which helps when similar-sounding languages get confused. A Groq LLM works out the intent (taken /
  question / skip with a reason / SOS / greeting) and writes the reply in the patient's language and script.
- Models: Groq `whisper-large-v3` (speech; the turbo model mistook Telugu for Hindi in our tests), `openai/gpt-oss-120b` (understanding), `openai/gpt-oss-20b` (writing answers), `qwen/qwen3.8-27b` (vision).
  If Groq retires a model, MediBol automatically switches to a backup, and the sidebar shows the AI status.
- Mixed-language speech works ("నేను BP tablet తీసుకున్నాను"). Replies keep the patient's script:
  Devanagari gets Devanagari, Hinglish gets Hinglish.
- Hinglish, Hindi, Tamil, Telugu, Bengali, Marathi, Kannada, Malayalam, Gujarati, Punjabi, Urdu and more.
- Voice replies come from gTTS in the detected language. If gTTS can't speak that language, the
  text reply stays in the patient's language and an English voice reads it.
- Whole-word matching, with condition words in many scripts: "bp", "बीपी", "பிபி" and "বিপি" all
  map to the BP medicine. (Version 1 matched `"li"` inside "like", and the first medicine always won.)
- Warm and respectful. It never assumes a name or relation: it uses a polite "you" in the patient's own
  language unless the family sets a form of address ("Dadi ji", "Amma", "Sir") in Profile. It
  handles greetings and small talk, and asks one gentle clarifying question when unsure.
- **Safety rule:** MediBol never advises skipping, stopping or changing a medicine. Skip reasons
  ("I feel dizzy") are recorded, shown to the family, and the patient is told the doctor decides.
  A final safety check replaces any reply that sounds like dosing advice.

**The whole app in your language**
- One language picker at the top, with each language written in its own script (తెలుగు, हिन्दी, தமிழ், বাংলা …).
  It switches every screen text in both views: buttons, cards, statuses, tables, weekday names and the
  family dashboard. It also sets the mic's language and the language of spoken reminders and warnings.
- Translations are generated once by the LLM (`python i18n.py build`) and saved as `i18n/<lang>.json`
  in the repo. Switching is instant, works offline and uses no AI quota. Key medical words in Telugu
  and Hindi were checked and corrected by hand (e.g. "Due now" means *take* now, not *give* now).
- `t("English text")` in the code looks up the chosen language. Anything missing falls back to English.

**Reminders that speak**
- At due time, a spoken reminder plays in the patient's language and the box gets `DUE:x`
  (LED and beep). The reminder repeats after 10 min, and the family is alerted after 30 min.
- **Wrong-jar warning**, e.g. *"Wait! This is your night medicine."* The dose is not counted.

**Family dashboard**
- Today's doses as taken / partial / pending / missed / skipped (with the reason), a 7-day history,
  an alerts feed, and low stock (3 or fewer tablets).
- **SOS** button for the patient. "Bachao" / "help" by voice also triggers SOS. The alert stays on
  the dashboard until a family member acknowledges it. It can also be pushed to a phone via ntfy.sh.

**Setup in two minutes**
- **Prescription photo:** a Groq vision model extracts the medicines into an editable table, and
  nothing is saved until a family member ticks "I have checked" and confirms.
- Schedule fields: dose, purpose, before or after food, daily / alternate days / weekly,
  start and end dates, and tablets per jar.
- Patient profile: name, how to address them, preferred language. MediBol works for anyone
  on daily medicines, not only grandparents.

**Made for elders and for demos**
- **Grandparent view:** a **big round red mic at the top** (tap, speak, tap again), a big round
  **SOS** button beside it, then a large "next medicine" card and jar pictures with LED colours.
- **Family view:** the dashboard and setup screens.
- **Demo mode:** fast-forward the clock (+10 min / +30 min / +1 hr / jump to next dose) to show
  reminders, repeats and family alerts in seconds.

## How Wispr Flow is used

Right under the conversation there is a **"type / dictate with Wispr Flow" box** (`st.chat_input`)
built for [Wispr Flow](https://wisprflow.ai). The patient or a family member clicks the box, holds
the Wispr Flow dictation hotkey and speaks in any language. Wispr Flow types clean text into the box,
and that text goes through exactly the same pipeline as the microphone.

- Wispr Flow works at the keyboard level on the user's computer. **MediBol does not call a Wispr
  Flow API, and we do not claim one.** We designed the input flow around dictation.
- For elders who don't use a computer keyboard, the **big round mic** at the top records audio in the
  app, and Groq Whisper transcribes it and detects the language. Both inputs give the same result.

## How Moss is used

[Moss](https://usemoss.dev) is the app's **memory of the confirmed prescription**.

- After the family confirms the prescription, MediBol indexes one document per medicine in a Moss
  index (`DocumentInfo`): name, purpose, dose, time, food timing, frequency, course dates and notes.
- Questions such as **"What is this for?"**, **"When is my next tablet?"** and **"Did I take my BP
  tablet?"** are answered only from retrieved facts. **Moss finds which medicine is being asked about**
  (`client.query(...)`, hybrid search over the loaded index, about 10 ms). **Today's status** (taken at
  09:10, next tablet, tablets left) is added live from the dose log. The LLM uses those facts and nothing else.
- Why the split: a Moss upload takes about 10 s while a Moss search takes about 10 ms. The prescription
  changes rarely, so Moss is re-synced only when the family edits it (upsert with `add_docs`, then
  `load_index`). Today's status changes every minute, so it is read live, and patients never wait for an upload.
- Moss's search model works best in English. So the LLM rewrites each question as a short English
  search ("sugar tablet Metformin time"), and Moss is also searched for every medicine the patient
  named. This lets a Telugu question about "షుగర్ టాబ్లెట్" find Metformin.
- If Moss is not configured or fails, a local keyword search over the same documents takes over.
  The chat shows which source answered ("answered from Moss" or "local search").
- The Moss Python SDK is async, so MediBol runs it on a background event loop and the UI never freezes.

## Architecture

```mermaid
flowchart LR
    subgraph Patient
      W[Wispr Flow dictation<br/>Speak or dictate box]
      M[Mic fallback]
      J[Virtual jars /<br/>Take tablet]
      S[SOS button]
    end
    M -->|audio| WH[Groq Whisper<br/>STT + language]
    W -->|text| B
    WH -->|text + lang| B[brain.py<br/>intent + reply in same language<br/>+ safety guard]
    B <-->|intent JSON| LLM[Groq LLM]
    B -->|questions| K[knowledge.py]
    K <-->|query / upsert| MOSS[(Moss index<br/>confirmed prescription<br/>+ today's status)]
    B --> D[doses.py<br/>two-check rule<br/>reminders · history]
    J --> D
    D --> TTS[gTTS voice reply<br/>patient's language]
    D --> F[Family dashboard<br/>alerts · 7-day history]
    S --> F
    F -.->|optional| P[Phone push<br/>ntfy.sh]
    RX[Prescription photo] --> V[Groq vision] --> C[Family confirms table] --> D
    subgraph Box[Smart box - Arduino / Tinkercad]
      HW[3 weight sensors<br/>3 LEDs · buzzer]
    end
    HW -->|TAKEN:M| BR[box_bridge.py] -->|box_state.json| D
    D -->|DUE:M| BR -->|serial| HW
```

| File | What it does |
|---|---|
| `app.py` | Streamlit screens: Grandparent / Family view, demo clock, reminder loop |
| `brain.py` | Conversation pipeline: understand → act → reply in the same language → safety check |
| `ai.py` | Groq: Whisper STT, LLM intent / answers / translation, vision for prescriptions |
| `matching.py` | Offline whole-word matching, multilingual condition words, rule-based intents |
| `knowledge.py` | Builds prescription documents, Moss index and search, local fallback |
| `doses.py` | Dose states, two-check rule, reminders (10 / 30 min), wrong jar, 7-day history |
| `storage.py` | JSON storage, schedule rules (frequency and dates), upgrades version-1 data |
| `speech.py` | gTTS voice output with English fallback |
| `i18n.py` | Whole-app translation: `t()` lookup + `python i18n.py build` to generate `i18n/*.json` |
| `alerts.py` | Family alerts (dashboard + optional phone push) |
| `box_bridge.py` | Arduino ↔ app link: serial, simulate or file mode |
| `Hardware/` | Arduino sketch, wiring, protocol, Tinkercad steps ([Hardware/README.md](Hardware/README.md)) |

## The box link

The Arduino sketch prints `TAKEN:M/A/N` when a jar's weight drops and accepts `DUE:M/A/N` to light
that jar and beep. `box_bridge.py` passes these messages between the box and the app through two
small JSON files. The app checks for box events every 15 s and combines them with voice
confirmations. See [Hardware/README.md](Hardware/README.md) for the wiring and the Tinkercad demo.
With no hardware, use the **Virtual Box** jars in the app.

## How to run

**Hosted:** https://medibol.streamlit.app needs no setup. It runs on Streamlit Community Cloud, and the API keys are kept in
the app's private *Secrets* settings, never in this repo.

**Locally:**

```bash
pip install -r requirements.txt
cp .env.example .env          # then fill in your keys (never commit .env)
streamlit run app.py
```

| Env variable | Needed for | Where to get it |
|---|---|---|
| `GROQ_API_KEY` | Mic transcription, AI replies in any language, prescription photo | [console.groq.com](https://console.groq.com) |
| `MOSS_PROJECT_ID`, `MOSS_PROJECT_KEY` | Moss memory (question answering) | [portal.usemoss.dev](https://portal.usemoss.dev) |
| `FAMILY_ALERT_URL` *(optional)* | Phone push for alerts, e.g. `https://ntfy.sh/<secret-topic>` | [ntfy.sh](https://ntfy.sh) |

The app also runs **with no keys at all**. It switches to rule-based understanding (Hindi / Hinglish /
English templates) and local search, so the demo never breaks.

Box link (optional, in a second terminal):
```bash
python box_bridge.py --simulate        # Tinkercad demo (you relay TAKEN / DUE lines)
python box_bridge.py --port COM3       # real Arduino over USB
```

**Two-minute demo script:** in Family view → Profile, choose a language. In Grandparent view,
click **Jump to next dose** to hear the reminder. Click **Take tablet** on the jar (box check),
then dictate *"Maine thyroid ki goli le li"* (voice check), and the dose turns **Taken ✔✔**. Tap the
night jar early to hear the wrong-jar warning. Say *"BP ki goli nahi lungi, chakkar aa raha hai"*,
then press **+30 min**, open **Family view**, and show the skip reason, family alert, SOS and 7-day history.

## Speed

A typical message takes **about 1 s** to answer, plus the voice reply. The main speed-ups:
- Low reasoning effort on `gpt-oss`.
- Whisper turbo when the speaking language is chosen.
- Moss is never waited on.
- Two models share the work: `gpt-oss-120b` understands, `gpt-oss-20b` writes the answer.

On Groq's free plan each model has its own limit of 8,000 tokens per minute. If one model hits its limit,
MediBol switches to another model at once instead of waiting.

## Honest limits

- **Live demo:** all visitors share one demo patient schedule, which resets when the cloud app
  restarts. The Arduino/Tinkercad bridge runs only on a local machine; on the live site, use the
  **📦 Take tablet** jars (the Virtual Box) for the box check.

- Wispr Flow is used as the dictation layer on the user's machine. There is no server-side API integration.
- The reminder "push" is the app speaking on the open device. Browsers may block autoplay until
  the page has been clicked once. Phone alerts require `FAMILY_ALERT_URL`.
- Without a Groq key, understanding falls back to rules that cover Hindi, Hinglish, English and
  common condition words in other scripts. Other languages get English template replies.
- Screen translations were machine-generated. Telugu and Hindi were spot-checked by hand, the others
  should be reviewed by a native speaker. Streamlit's own built-in texts (e.g. "Browse files" in the
  uploader) and medicine data entered by the family stay as typed.
- Hand-written prescriptions can be misread by the vision model. That is why the family must review and confirm.
- The hardware is simulated in Tinkercad (potentiometers instead of load cells). Tinkercad can't
  reach the PC's serial port, so the demo relays lines through `box_bridge.py --simulate`.
- The box knows a tablet was removed, not swallowed. The voice check covers this, and neither check replaces a caregiver.
- Data is stored in local JSON files on one device, with no accounts or encryption yet.
- MediBol is a reminder and logging aid, **not a medical device**, and it never gives medical advice.

## Roadmap

- **ESP32 with Wi-Fi**: the box talks to the app directly, with no bridge or PC
- **Real load cells + HX711**, calibrated per tablet weight
- **Battery backup** and an **RTC** so the box keeps reminding during power or network cuts
- WhatsApp / IVR calls to family, and a pharmacy refill link for low stock
- Multi-patient households and a doctor view of skip reasons

## What's new in this version

| Version 1 (Round 2 submission) | This version |
|---|---|
| Hindi / English only, keyword guess | **Any language in, same language out** (Whisper + Groq LLM) |
| `"li"` matched inside "like"; the first medicine always won | Whole-word matching, every medicine mentioned, multilingual "bp / sugar / thyroid" |
| Only "taken" was understood | Taken, questions, skip with reason, SOS, greetings and small talk, clarifying questions |
| No safety rules | Never advises skipping or changing medicine, and a safety guard checks every reply |
| Small microphone widget only | **Big round mic at the top** + **Wispr Flow dictation box** (same pipeline) |
| No knowledge of the prescription | **Moss** index of the confirmed prescription finds the medicine; today's status comes from the live dose log; answers use only these facts |
| Typed schedule: name and time | Prescription **photo → vision → family-confirmed table**; dose, purpose, food, frequency, stock |
| Status never reset; "Missed" shown before the due time | Daily dose log, real states, **7-day history** |
| No reminders | Spoken reminders in the patient's language, repeat at 10 min, family alert at 30 min, wrong-jar warning |
| Box and app separate | **Serial protocol** (`TAKEN` / `DUE`), `box_bridge.py`, **two-check confirmation**, Virtual Box |
| One plain page | Grandparent / Family views, jar visuals with LED colours, SOS, demo fast-forward |
| English screen only | **Whole app in 14 languages** (English + 13 Indian) from one picker: screen, mic and spoken reminders (`i18n/`) |
| Fixed form of address | No assumed name or relation; a polite "you" in the patient's language unless the family sets one |
| — | Replies in about **1 s** (Moss never blocks, two Groq models share the free-plan limits) |
| — | Automatic Groq model fallback when a model is retired or rate-limited; real AI status in the sidebar |
| API key pasted in the code | Env vars, `.env.example`, `.gitignore` |
