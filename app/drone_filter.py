"""Keeps only drone / FPV parts and hides everything else (solar controllers, Arduino boards, ...)."""
import os, re, json

def _rx(terms, extra=""):
    body = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    if extra:
        body += "|" + extra
    return re.compile(r"(?<![a-z0-9])(?:" + body + r")(?![a-z0-9])")

# words that clearly mean "drone"; they also override the exclusion list
STRONG = ["drone", "drones", "uav", "fpv", "quadcopter", "quadcopters", "quadrotor", "multirotor", "multicopter",
          "hexacopter", "octocopter", "vtol", "betaflight", "inav", "ardupilot", "pixhawk", "px4",
          "flight controller", "flight controllers", "elrs", "expresslrs", "crossfire", "tiny whoop", "cinewhoop",
          "whoop", "cinelog"]

# drone-specific parts and brands
PARTS = ["esc", "escs", "4in1", "4-in-1", "aio", "brushless", "propeller", "propellers", "props", "vtx",
         "tattu", "gens ace", "gensace", "ovonic", "cnhl", "mamba", "speedybee", "foxeer", "caddx", "runcam",
         "iflight", "geprc", "betafpv", "emax", "t-motor", "tmotor", "hobbywing", "axisflying", "happymodel",
         "hglrc", "diatone", "flywoo", "rushfpv", "racerstar", "sunnysky", "readytosky", "walksnail", "dji",
         "avata", "skyzone", "fatshark", "eachine", "frsky", "radiomaster", "tbs", "holybro", "cuav", "siyi",
         "skydroid", "radiolink", "jiyi", "crsf", "sbus", "canopy", "5.8ghz", "5.8g", "lumenier"]
PARTS_EXTRA = r"\d{3,5}\s?kv|f405|f411|f722|f745|f765|h743|g473"

# things that are NOT drone parts (solar, Arduino, generic electronics ...)
EXCLUDE = ["solar", "mppt", "arduino", "raspberry", "esp32", "esp8266", "nodemcu", "microcontroller",
           "development board", "dev board", "breadboard", "multimeter", "soldering", "power bank", "inverter",
           "relay", "lcd", "stepper", "3d printer", "led strip", "smart home", "robot", "robotic",
           "line follower", "gear motor", "geared", "dc motor", "ultrasonic", "buzzer", "charge controller",
           "charger controller", "tp4056", "bms", "18650", "battery holder", "battery box", "power supply",
           "smps", "adapter", "transformer", "buck", "boost converter", "step down", "step-down", "step up",
           "step-up", "bluetooth", "wifi module", "jumper wire", "jumper wires"]

STRONG_RE, PARTS_RE, EXCLUDE_RE = _rx(STRONG), _rx(PARTS, PARTS_EXTRA), _rx(EXCLUDE)
LIPO_RE = _rx(["lipo", "li-po", "lithium polymer", "li-ion"])
CELLS_RE = re.compile(r"(?<![a-z0-9])(?:[2-8]s\d?p?|\d{2,3}c|7\.4v|11\.1v|14\.8v|22\.2v)(?![a-z0-9])")

_trusted = None
def trusted_names():
    """Stores marked "drone_only": true in stores.json (drone specialists: only obviously unrelated items are hidden)."""
    global _trusted
    if _trusted is None:
        try:
            path = os.path.join(os.path.dirname(__file__), "..", "stores.json")
            with open(path, encoding="utf-8") as f:
                _trusted = {s["name"] for s in json.load(f)["stores"] if s.get("drone_only")}
        except Exception:
            _trusted = set()
    return _trusted

def has_drone_context(q):
    q = q.lower()
    return bool(STRONG_RE.search(q) or PARTS_RE.search(q))

def is_drone_part(title, meta="", trusted=False):
    t = (title or "").lower()
    text = t + " " + (meta or "").lower()
    strong = STRONG_RE.search(text)
    if not strong and EXCLUDE_RE.search(t):
        return False
    if trusted or strong or PARTS_RE.search(text):
        return True
    return bool(LIPO_RE.search(t) and CELLS_RE.search(t))   # multi-cell LiPo = drone/RC battery; 3.7V hobby cells are not