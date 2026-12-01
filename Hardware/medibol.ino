/*
  MediBol smart box - Arduino Uno (works in Tinkercad Circuits)

  3 jars: Morning (M), Afternoon (A), Night (N).
  Each jar has a weight sensor (a potentiometer in Tinkercad, a load cell + HX711
  in real life), an LED, and they share one piezo buzzer.

  SERIAL PROTOCOL (9600 baud, one message per line)
    Box -> App :  TAKEN:M   (or A / N) the jar's weight dropped = tablet removed
                  PONG       reply to PING
                  Morning: 812 | Afternoon: 300 | Night: 900   (readings, every 2 s)
    App -> Box :  DUE:M      light that jar's LED and beep until the tablet is removed
                  OFF:M      cancel a due jar
                  PING       check the link

  TWO MODES
    * Stand-alone (no DUE received yet): like version 1 - an LED is ON while its
      jar has medicine, and the buzzer beeps while any jar has medicine.
    * Linked (after the first DUE): only DUE jars light up and beep, so the
      patient knows exactly WHICH jar to open.
*/

const int morningSensor = A0;
const int afternoonSensor = A1;
const int nightSensor = A2;

const int morningLED = 2;
const int afternoonLED = 3;
const int nightLED = 4;

const int speaker = 8;

const int threshold = 500;              // above 500 = medicine present

// Arrays so the same code handles all 3 jars (index 0 = M, 1 = A, 2 = N).
const int sensors[3] = {morningSensor, afternoonSensor, nightSensor};
const int leds[3]    = {morningLED, afternoonLED, nightLED};
const char slots[3]  = {'M', 'A', 'N'};

bool present[3];                        // medicine in the jar right now?
bool due[3] = {false, false, false};    // app said this jar is due
bool linked = false;                    // true after the first DUE command

unsigned long previousMillis = 0;       // buzzer on/off timing (no delay())
bool beepState = false;
unsigned long lastPrint = 0;            // readings are printed every 2 s
unsigned long changedAt[3] = {0, 0, 0}; // debounce: weight must stay changed
String inputLine = "";                  // characters received from the app

void setup() {
  for (int i = 0; i < 3; i++) {
    pinMode(leds[i], OUTPUT);
    present[i] = analogRead(sensors[i]) > threshold;  // starting state
  }
  pinMode(speaker, OUTPUT);
  Serial.begin(9600);
  Serial.println("MEDIBOL READY");
}

// Turn 'M' / 'A' / 'N' into 0 / 1 / 2 (or -1 if unknown).
int slotIndex(char c) {
  for (int i = 0; i < 3; i++) if (slots[i] == c) return i;
  return -1;
}

// Handle one complete line from the app (or typed in the Serial Monitor).
void handleCommand(String cmd) {
  cmd.trim();
  cmd.toUpperCase();
  if (cmd == "PING") { Serial.println("PONG"); return; }
  if (cmd.startsWith("DUE:") && cmd.length() >= 5) {
    int i = slotIndex(cmd.charAt(4));
    if (i >= 0) { due[i] = true; linked = true; Serial.print("OK DUE:"); Serial.println(slots[i]); }
  } else if (cmd.startsWith("OFF:") && cmd.length() >= 5) {
    int i = slotIndex(cmd.charAt(4));
    if (i >= 0) { due[i] = false; Serial.print("OK OFF:"); Serial.println(slots[i]); }
  }
}

// Read characters without blocking; run the command at the end of a line.
void readSerial() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (inputLine.length() > 0) handleCommand(inputLine);
      inputLine = "";
    } else {
      inputLine += c;
    }
  }
}

void loop() {
  readSerial();
  unsigned long now = millis();
  int weights[3];
  bool needBeep = false;

  for (int i = 0; i < 3; i++) {
    weights[i] = analogRead(sensors[i]);
    bool isPresent = weights[i] > threshold;

    // Weight changed? Wait 300 ms to be sure it is not a wobble (debounce).
    if (isPresent != present[i]) {
      if (changedAt[i] == 0) changedAt[i] = now;
      if (now - changedAt[i] > 300) {
        if (present[i] && !isPresent) {        // weight DROPPED = tablet taken out
          Serial.print("TAKEN:");
          Serial.println(slots[i]);
          due[i] = false;                       // this jar is done
        }
        present[i] = isPresent;
        changedAt[i] = 0;
      }
    } else {
      changedAt[i] = 0;
    }

    // LED + buzzer rules for the current mode.
    bool ledOn = linked ? (due[i] && present[i]) : present[i];
    digitalWrite(leds[i], ledOn ? HIGH : LOW);
    if (ledOn) needBeep = true;
  }

  // Beep on/off every 700 ms using millis(), so the loop never freezes.
  if (needBeep) {
    if (now - previousMillis >= 700) {
      previousMillis = now;
      beepState = !beepState;
      if (beepState) tone(speaker, 1000);
      else noTone(speaker);
    }
  } else {
    noTone(speaker);
    beepState = false;
  }

  // Sensor readings every 2 s (version 1 printed every loop and flooded the monitor).
  if (now - lastPrint >= 2000) {
    lastPrint = now;
    Serial.print("Morning: ");
    Serial.print(weights[0]);
    Serial.print(" | Afternoon: ");
    Serial.print(weights[1]);
    Serial.print(" | Night: ");
    Serial.println(weights[2]);
  }
  
}