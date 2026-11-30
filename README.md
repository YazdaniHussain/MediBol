# MediBol - Voice First Smart Medicine Box 💊
**Team:** Dietcode | **HackWithHyderabad 4.0 - Round 2**

## The Problem
Grandparents forget their daily medications. Kids in other cities worry. Current apps require typing and English, which isn't natural for seniors.

## The Solution
MediBol is a dual-verification system: 
1. **Software (Voice AI):** A Streamlit web app using Groq Whisper (STT) and gTTS (TTS) that lets grandparents confirm they took their medicine in Hindi, English, or Hinglish.
2. **Hardware (Weight Sensors):** A Tinkercad simulation using Arduino, HX711 (simulated by potentiometers), and a Piezo speaker. 

**How they work together:** The software asks the user to speak. But to prevent mistakes or lying, the physical box uses weight sensors. If the weight doesn't drop, the LED stays on and the speaker alarms until the medicine is physically removed.

## How to Run the Software
1. `pip install -r requirements.txt`
2. Get a free API key from [Groq Console](https://console.groq.com/).
3. Paste the key into `app.py` at `GROQ_API_KEY = "YOUR_KEY"`.
4. Run: `streamlit run app.py`

## How to Run the Hardware Simulation
1. Go to Tinkercad Circuits.
2. Build the circuit as described (Potentiometers as weight sensors, Piezo as speaker).
3. Paste the code from `tinkercad_hardware.cpp` into the Arduino text editor.
4. Start Simulation. Drag the slider down to simulate the pill being taken.