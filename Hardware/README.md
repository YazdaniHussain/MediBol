MediBol – Smart Medicine Box for Grandparents

Project Overview

MediBol is a smart medicine box designed to help elderly people manage their daily medication.

It contains three separate compartments:

- Morning
- Afternoon
- Night

Each compartment has an individual simulated weight sensor and LED indicator. A shared piezo speaker provides an audible alert whenever medicine remains in any compartment.

The project demonstrates how IoT-based hardware can help improve medication management for grandparents.

Problem Statement

Elderly people sometimes forget whether they have taken their prescribed medicines. This can lead to missed doses or confusion about medication schedules.

MediBol aims to provide a simple hardware-based solution that indicates whether medicine remains in each compartment.

Objectives

- Provide three separate medicine compartments.
- Monitor medicine presence using simulated weight sensors.
- Display medicine status using individual LEDs.
- Generate an audible alert when medicine remains.
- Stop the alert when all three compartments are detected as empty.

Hardware Components

Component| Quantity
Arduino Uno R3| 1
Breadboard| 1
Potentiometers (simulated weight sensors)| 3
LEDs| 3
220-ohm Resistors| 3
Piezo Speaker| 1
Jumper Wires| As required

Pin Configuration

Component| Arduino Pin
Morning Sensor| A0
Afternoon Sensor| A1
Night Sensor| A2
Morning LED| D2
Afternoon LED| D3
Night LED| D4
Piezo Speaker| D8

Working Principle

MediBol uses three potentiometers to simulate weight sensors.

Each potentiometer produces an analog value between 0 and 1023.

A threshold value of 500 determines whether medicine is present.

- If the sensor value is greater than 500, medicine is considered present and its corresponding LED turns ON.
- If the sensor value is 500 or below, medicine is considered taken and its corresponding LED turns OFF.
- The piezo speaker produces intermittent beeps whenever at least one compartment contains medicine.
- When all three compartments are detected as empty, the speaker stops.

Technology Used

- Arduino Uno
- Arduino C++ Programming
- Tinkercad Circuits
- Analog Sensor Simulation
- LED Indicators
- Piezo Speaker

Simulation Instructions

1. Open the MediBol circuit in Tinkercad.
2. Start the simulation.
3. Adjust the three potentiometers to simulate medicine presence.
4. Set sensor readings above 500 to indicate medicine is present.
5. Set sensor readings to 500 or below to simulate medicine being taken.
6. Observe the corresponding LED indicators.
7. Observe the piezo speaker response.
8. Open the Serial Monitor at 9600 baud to view sensor readings.

Expected Output

Medicine Status| LED Status| Speaker
Morning present| Morning LED ON| Beeping
Afternoon present| Afternoon LED ON| Beeping
Night present| Night LED ON| Beeping
All medicines taken| All LEDs OFF| Stopped

Future Improvements

- Replace potentiometers with actual load cells and HX711 weight sensor modules.
- Add an RTC module for scheduled medicine reminders.
- Integrate a display for showing medication schedules.
- Add mobile notifications for missed medication.
- Introduce IoT connectivity for remote monitoring by family members.
- Add a rechargeable battery system.

Limitations

This project currently uses potentiometers to simulate weight sensors in Tinkercad. It detects medicine presence based on simulated analog readings.

It does not independently verify whether a person has swallowed a medicine.

Conclusion

MediBol demonstrates a simple smart medicine management system using Arduino, simulated weight sensors, LEDs, and a piezo speaker.

The project aims to reduce confusion around daily medication and provide an accessible solution for elderly people.

---

Project Name: MediBol
Project Category: IoT / Healthcare Technology
Simulation Platform: Tinkercad Circuits
Controller: Arduino Uno R3