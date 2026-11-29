"""Simulates ESP32 room sensors and posts readings to the backend every few seconds.

Usage:  python iot/simulator.py            (backend at http://localhost:8000)
        python iot/simulator.py --url http://<ip>:8000 --interval 5
"""
import argparse
import math
import random
import time
from datetime import datetime

import httpx

ROOMS = {"Living room": 70, "Kids room": 45, "Kitchen": 110, "Bedroom": 55}

p = argparse.ArgumentParser()
p.add_argument("--url", default="http://localhost:8000")
p.add_argument("--interval", type=float, default=5)
a = p.parse_args()

print(f"Posting simulated sensor readings to {a.url}/api/iot/readings  (Ctrl+C to stop)")
while True:
    h = datetime.now().hour + datetime.now().minute / 60
    for room, base in ROOMS.items():
        cooking = room == "Kitchen" and (7 <= h < 8.5 or 19 <= h < 21)
        pm25 = base * (1 + 0.25 * math.sin(h / 24 * 2 * math.pi)) * (3 if cooking else 1) * random.uniform(0.9, 1.1)
        reading = {"device": f"esp32-{room.split()[0].lower()}", "room": room, "pm25": round(pm25, 1),
                   "pm10": round(pm25 * 1.4, 1), "co2": round(random.uniform(600, 1400)),
                   "temp": round(random.uniform(20, 25), 1), "humidity": round(random.uniform(38, 58))}
        try:
            httpx.post(f"{a.url}/api/iot/readings", json=reading, timeout=5)
            print(datetime.now().strftime("%H:%M:%S"), reading)
        except Exception as e:
            print("Backend not reachable:", e)
    time.sleep(a.interval)
