"""Send a sample alert exactly like the bracelet does (POST /v1/events with the device key).

Usage:
  DEVICE_KEY=... python scripts/simulate_bracelet.py http://localhost:8000 real_fall
Scenarios: real_fall, fall_got_up, fall_cancelled, sos, hr_high, spo2_low, battery_low
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.main import SCENARIOS  # noqa: E402

base, scenario = sys.argv[1].rstrip("/"), sys.argv[2]
body = json.dumps({"device_id": os.environ.get("DEVICE_ID", "tapaid-001"), **SCENARIOS[scenario]}).encode()
req = urllib.request.Request(f"{base}/v1/events", data=body, method="POST", headers={
    "Content-Type": "application/json", "X-Device-Key": os.environ["DEVICE_KEY"]})
with urllib.request.urlopen(req, timeout=15) as res:
    print(res.status, res.read().decode())
