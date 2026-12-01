"""
box_bridge.py - connects the MediBol box (Arduino) to the app.

The box and the app never talk directly. They share two small JSON files:
   box_state.json     box -> app   list of TAKEN events (jar M/A/N emptied)
   box_commands.json  app -> box   list of DUE commands (light + beep a jar)

Run ONE of these in a second terminal:

  python box_bridge.py --port COM3          real Arduino over USB (pyserial)
  python box_bridge.py --simulate           Tinkercad demo: type the lines
                                            you see in Tinkercad's Serial Monitor
                                            (e.g. TAKEN:M); DUE commands from the
                                            app are printed for you to type into
                                            Tinkercad's Serial Monitor.
  python box_bridge.py --file box_inbox.txt Tinkercad demo: paste Serial Monitor
                                            lines into that text file instead.

The app also imports this file for its helper functions (read events, send DUE).
"""
import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime

import config

SLOTS = ("M", "A", "N")


# ---------------------------------------------------------------- shared file helpers

def _read(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)          # swap in one step so the reader never sees half a file


def read_state():
    """Everything the box has reported so far."""
    return _read(config.BOX_STATE_FILE, {"mode": None, "last_seen": None, "events": []})


def record_event(slot, mode="app"):
    """Save 'jar <slot> was emptied'. Used by the bridge and by the app's test buttons."""
    state = read_state()
    next_id = (state["events"][-1]["id"] + 1) if state["events"] else 1
    stamp = datetime.now().isoformat(timespec="seconds")
    state["events"] = (state["events"] + [{"id": next_id, "slot": slot, "at": stamp}])[-200:]
    state["last_seen"] = stamp
    state["mode"] = state.get("mode") or mode
    _write(config.BOX_STATE_FILE, state)
    return next_id


def mark_alive(mode):
    """Tell the app the bridge is running (shown in the Box link panel)."""
    state = read_state()
    state["mode"], state["last_seen"] = mode, datetime.now().isoformat(timespec="seconds")
    _write(config.BOX_STATE_FILE, state)


def new_events(after_id):
    """TAKEN events the app has not handled yet."""
    return [e for e in read_state()["events"] if e["id"] > after_id]


def latest_event_id():
    ev = read_state()["events"]
    return ev[-1]["id"] if ev else 0


def send_command(cmd):
    """App -> box: queue a command such as 'DUE:M'. The bridge delivers it."""
    data = _read(config.BOX_COMMANDS_FILE, {"commands": []})
    next_id = (data["commands"][-1]["id"] + 1) if data["commands"] else 1
    data["commands"] = (data["commands"] + [{"id": next_id, "cmd": cmd,
                                             "at": datetime.now().isoformat(timespec="seconds")}])[-100:]
    _write(config.BOX_COMMANDS_FILE, data)


def pending_commands(after_id):
    return [c for c in _read(config.BOX_COMMANDS_FILE, {"commands": []})["commands"] if c["id"] > after_id]


def parse_line(line):
    """'TAKEN:M' -> 'M'. Anything else (readings, OK, PONG) -> None."""
    line = line.strip().upper()
    if line.startswith("TAKEN:") and line[6:7] in SLOTS:
        return line[6]
    return None


# ---------------------------------------------------------------- bridge modes

def _command_loop(deliver, stop):
    """Forward new app commands to the box every second."""
    last = pending_commands(0)[-1]["id"] if pending_commands(0) else 0   # skip old commands
    while not stop.is_set():
        for c in pending_commands(last):
            deliver(c["cmd"])
            last = c["id"]
        time.sleep(1)


def run_serial(port, baud=9600):
    """Real Arduino over USB."""
    import serial  # pyserial
    ser = serial.Serial(port, baud, timeout=1)
    print(f"Connected to box on {port}. Ctrl+C to stop.")
    stop = threading.Event()
    threading.Thread(target=_command_loop, daemon=True,
                     args=(lambda cmd: (ser.write((cmd + "\n").encode()), print(f"-> box: {cmd}")), stop)).start()
    try:
        while True:
            line = ser.readline().decode(errors="ignore").strip()
            mark_alive(f"serial {port}")
            if not line:
                continue
            slot = parse_line(line)
            if slot:
                record_event(slot, f"serial {port}")
                print(f"<- box: {line}  (saved for the app)")
    except KeyboardInterrupt:
        stop.set()


def run_simulate():
    """Tinkercad demo: you are the USB cable. Type what Tinkercad prints."""
    print("Simulated box link. Type TAKEN:M / TAKEN:A / TAKEN:N (as shown in Tinkercad's Serial Monitor).")
    print("When the app sends DUE:x, type it into Tinkercad's Serial Monitor to light that jar. Ctrl+C to stop.")
    mark_alive("simulate")
    stop = threading.Event()
    threading.Thread(target=_command_loop, daemon=True,
                     args=(lambda cmd: print(f"\n>>> App says: type  {cmd}  in Tinkercad Serial Monitor"), stop)).start()
    try:
        for line in sys.stdin:
            slot = parse_line(line)
            mark_alive("simulate")
            if slot:
                record_event(slot, "simulate")
                print(f"Saved TAKEN:{slot} for the app.")
            elif line.strip() and not line.strip().upper().startswith(("MORNING", "OK", "PONG", "MEDIBOL")):
                print("Ignored (expected TAKEN:M, TAKEN:A or TAKEN:N).")
    except KeyboardInterrupt:
        pass
    stop.set()


def run_file(path):
    """Tinkercad demo: paste Serial Monitor output into a text file; we read new lines."""
    print(f"Watching {path}. Paste lines like TAKEN:M into it and save. Ctrl+C to stop.")
    open(path, "a").close()
    stop = threading.Event()
    threading.Thread(target=_command_loop, daemon=True,
                     args=(lambda cmd: print(f">>> App says: type  {cmd}  in Tinkercad Serial Monitor"), stop)).start()
    seen = sum(1 for _ in open(path, encoding="utf-8", errors="ignore"))   # ignore old lines
    try:
        while True:
            mark_alive("file")
            lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
            for line in lines[seen:]:
                slot = parse_line(line)
                if slot:
                    record_event(slot, "file")
                    print(f"Saved TAKEN:{slot} for the app.")
            seen = len(lines)
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="MediBol box <-> app bridge")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--port", help="serial port of a real Arduino, e.g. COM3 or /dev/ttyUSB0")
    g.add_argument("--simulate", action="store_true", help="type box messages by hand (Tinkercad demo)")
    g.add_argument("--file", help="read box messages pasted into this text file (Tinkercad demo)")
    args = ap.parse_args()
    if args.port:
        run_serial(args.port)
    elif args.simulate:
        run_simulate()
    else:
        run_file(args.file)
