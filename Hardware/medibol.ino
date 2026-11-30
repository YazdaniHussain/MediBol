const int morningSensor = A0;
const int afternoonSensor = A1;
const int nightSensor = A2;

const int morningLED = 2;
const int afternoonLED = 3;
const int nightLED = 4;

const int speaker = 8;

const int threshold = 500;

unsigned long previousMillis = 0;
bool beepState = false;

void setup() {
  pinMode(morningLED, OUTPUT);
  pinMode(afternoonLED, OUTPUT);
  pinMode(nightLED, OUTPUT);
  pinMode(speaker, OUTPUT);

  Serial.begin(9600);
}

void loop() {
  int morningWeight = analogRead(morningSensor);
  int afternoonWeight = analogRead(afternoonSensor);
  int nightWeight = analogRead(nightSensor);

  bool morningPresent = morningWeight > threshold;
  bool afternoonPresent = afternoonWeight > threshold;
  bool nightPresent = nightWeight > threshold;

  digitalWrite(morningLED, morningPresent ? HIGH : LOW);
  digitalWrite(afternoonLED, afternoonPresent ? HIGH : LOW);
  digitalWrite(nightLED, nightPresent ? HIGH : LOW);

  bool medicinePresent =
    morningPresent || afternoonPresent || nightPresent;

  if (medicinePresent) {
    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= 700) {
      previousMillis = currentMillis;
      beepState = !beepState;

      if (beepState) {
        tone(speaker, 1000);
      } else {
        noTone(speaker);
      }
    }
  } else {
    noTone(speaker);
    beepState = false;
  }

  Serial.print("Morning: ");
  Serial.print(morningWeight);

  Serial.print(" | Afternoon: ");
  Serial.print(afternoonWeight);

  Serial.print(" | Night: ");
  Serial.println(nightWeight);
}