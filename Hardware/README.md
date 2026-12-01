# MediBol Box – Hardware (Arduino Uno / Tinkercad)

The MediBol box has three jars: **Morning (M)**, **Afternoon (A)** and **Night (N)**.
Each jar has its own weight sensor and LED, and they share one piezo buzzer.
When the app says a jar is due, its LED lights up and the buzzer beeps until the
tablet is lifted out. The box then reports `TAKEN:<jar>` back to the app. This is
the **second check** that a dose was taken; the first check is the patient's voice.

In Tinkercad, each load cell is simulated by a **potentiometer**. A reading above
500 means there is medicine in the jar, and 500 or below means the jar is empty.

Demo video: [`medibol-2.mp4`](medibol-2.mp4)

## Components

| Component | Quantity |
|---|---|
| Arduino Uno R3 | 1 |
| Breadboard | 1 |
| Potentiometers (simulated weight sensors) | 3 |
| LEDs | 3 |
| 220 Ω resistors | 3 |
| Piezo speaker | 1 |
| Jumper wires | as needed |

## Wiring

| Part | Part pin | Arduino pin |
|---|---|---|
| Morning potentiometer | wiper (middle) | **A0** |
| Afternoon potentiometer | wiper (middle) | **A1** |
| Night potentiometer | wiper (middle) | **A2** |
| All 3 potentiometers | outer pins | **5V** and **GND** |
| Morning LED | anode (+, long leg) via 220 Ω | **D2** |
| Afternoon LED | anode via 220 Ω | **D3** |
| Night LED | anode via 220 Ω | **D4** |
| All 3 LEDs | cathode (−, short leg) | **GND** |
| Piezo | + | **D8** |
| Piezo | − | **GND** |

## Serial protocol (9600 baud, one message per line)

| Direction | Message | Meaning |
|---|---|---|
| Box → App | `TAKEN:M` / `TAKEN:A` / `TAKEN:N` | That jar's weight dropped (tablet removed) |
| Box → App | `Morning: 812 \| Afternoon: 300 \| Night: 900` | Sensor readings, every 2 s |
| Box → App | `MEDIBOL READY`, `OK DUE:M`, `PONG` | Start-up and acknowledgements |
| App → Box | `DUE:M` / `DUE:A` / `DUE:N` | Light that jar's LED and beep |
| App → Box | `OFF:M` / `OFF:A` / `OFF:N` | Cancel a due jar |
| App → Box | `PING` | Link check (box answers `PONG`) |

**Two modes in the sketch**
- **Stand-alone mode** (the same as version 1, before any `DUE` arrives): an LED is ON while its
  jar has medicine, and the buzzer beeps while any jar has medicine.
- **Linked mode** (after the first `DUE`): only the due jars light up and beep, so the patient
  knows exactly which jar to open. Lifting the tablet sends `TAKEN:x` and stops the beep.

The buzzer is timed with `millis()` (a 700 ms on/off cycle) instead of `delay()`, so the box
keeps reading sensors and Serial input while it beeps. A weight change has to last 300 ms
before it counts, so a small wobble does not send a false `TAKEN`.

## Run it in Tinkercad

1. Open [Tinkercad Circuits](https://www.tinkercad.com/circuits) and build the wiring above,
   or open the saved MediBol circuit.
2. Click **Code**, choose **Text**, delete the default code, and paste in all of
   [`medibol.ino`](medibol.ino). [`../tinkercad_hardware.cpp`](../tinkercad_hardware.cpp) is an identical copy.
3. Click **Start Simulation**, then open the **Serial Monitor** at the bottom of the code panel.
4. Turn all three potentiometers to the right (above 500). This fills the jars, and the
   LEDs and buzzer behave as in version 1.
5. Type `DUE:M` in the Serial Monitor box and press **Send**. Only the Morning LED blinks
   and the buzzer beeps.
6. Turn the Morning potentiometer down. The monitor prints `TAKEN:M` and the beeping stops.

### Connecting Tinkercad to the app (demo)

Tinkercad runs in the browser, so it cannot open a USB port on your computer. **You act as
the cable**:

```bash
python box_bridge.py --simulate
```

- When the app sends a reminder, the bridge prints `>>> App says: type DUE:M in Tinkercad Serial Monitor`.
  Type it into Tinkercad.
- When Tinkercad prints `TAKEN:M`, type `TAKEN:M` into the bridge terminal. The app marks the
  box check within about 15 seconds.
- Alternatively, run `python box_bridge.py --file box_inbox.txt` and paste Serial Monitor lines into that file.
- With no bridge running at all, use the **Virtual Box** jars in the app's Grandparent view,
  or the **Simulate TAKEN** buttons in Family view → Box link.

### Real Arduino

Upload `medibol.ino` with the Arduino IDE, close the IDE's Serial Monitor (only one program
can use the port), then run:

```bash
python box_bridge.py --port COM3        # Windows (check Device Manager for the port)
python box_bridge.py --port /dev/ttyUSB0  # Linux / macOS (/dev/tty.usbmodem…)
```

## Limitations

- Potentiometers stand in for load cells. A real box needs load cells with an HX711 amplifier.
- The box knows that a tablet was removed, not that it was swallowed. That is why MediBol also
  asks for voice confirmation, and only counts a dose as **Taken** when both checks agree.
- The box needs the bridge running on a computer. The ESP32 Wi-Fi version on the roadmap removes this.

## Roadmap

- ESP32 with Wi-Fi so the box talks to the app directly
- Real load cells with an HX711 amplifier, per-tablet weight calibration
- RTC module so the box keeps reminding even when the app is offline
- Battery backup
