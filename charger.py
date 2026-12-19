import datetime
import random
import re
import time

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
BATTERY_KWH = 40
EFFICIENCY = 0.92
TARGET_PCT = 80
SERVICE_FEE = 25.0
GRID_CAPACITY_KW = 120
KM_PER_KWH = 6
PETROL_G_CO2_PER_KM = 170

TIERS = [
    (set(range(22, 24)) | set(range(0, 6)), 7.0, "Off-Peak"),
    (set(range(6, 9)) | set(range(14, 18)), 10.0, "Normal"),
    (set(range(9, 14)) | set(range(18, 22)), 15.0, "Peak"),
]
DEMAND = {"low": 1.0, "medium": 1.2, "high": 1.5, "critical": 1.8}
LAYOUT = [("AC_3.3kW", 3.3, range(1, 9)), ("AC_7.4kW", 7.4, range(9, 15)),
          ("DC_30kW", 30.0, range(15, 19)), ("DC_50kW", 50.0, range(19, 21))]
PARKED = {2: "MH12-EV-0021", 4: "KA05-TT-9934", 7: "DL7C-NEXON-112", 10: "MH14-ZS-0056",
          12: "GJ01-ATHER-778", 16: "TN09-ID4-3301", 18: "MH01-COMET-887"}

SLOTS = {}
SESSIONS = {}


def reset():
    SLOTS.clear()
    SESSIONS.clear()
    for kind, kw, ids in LAYOUT:
        for i in ids:
            SLOTS[i] = {"type": kind, "power_kw": kw, "car": PARKED.get(i)}


reset()


def current_hour():
    return datetime.datetime.now(IST).hour


def current_demand():
    ratio = sum(1 for s in SLOTS.values() if s["car"]) / len(SLOTS)
    if ratio < 0.3:
        return "low"
    if ratio < 0.6:
        return "medium"
    if ratio < 0.85:
        return "high"
    return "critical"


def grid_percent():
    kw = sum(s["power_kw"] * 0.7 for s in SLOTS.values() if s["car"])
    return round(kw * random.uniform(0.95, 1.05) / GRID_CAPACITY_KW * 100, 1)


def check_slot_availability():
    """Lists the free charging slots with their type and power."""
    free = [{"slot": n, "type": s["type"], "power_kw": s["power_kw"]}
            for n, s in SLOTS.items() if not s["car"]]
    return {"free_count": len(free), "free_slots": free}


def check_grid_load():
    """Returns the current grid load of the station and whether new sessions are allowed."""
    pct = grid_percent()
    status = "NORMAL" if pct < 80 else "HIGH" if pct < 90 else "CRITICAL"
    return {"load_percent": pct, "status": status, "allow_new_sessions": pct < 90}


def calculate_dynamic_price(hour: int, demand_level: str):
    """Price per kWh in INR for an hour of the day (0-23) and a demand level (low, medium, high, critical)."""
    hour = int(hour) % 24
    base, label = next((b, l) for hours, b, l in TIERS if hour in hours)
    factor = DEMAND.get(str(demand_level).strip().lower(), DEMAND["high"])
    return {"tier": label, "demand": demand_level, "price_per_kwh": round(base * factor, 2),
            "service_fee": SERVICE_FEE}


def plan(power_kw, battery_pct, minutes):
    needed = max(0.0, TARGET_PCT - battery_pct) / 100 * BATTERY_KWH / EFFICIENCY
    mins = min(needed / power_kw * 60, minutes)
    drawn = power_kw * mins / 60
    end = min(100.0, battery_pct + drawn * EFFICIENCY / BATTERY_KWH * 100)
    return round(mins, 1), round(drawn, 2), round(end, 1)


def schedule_charging(car_id: str, battery_pct: float, minutes_available: int):
    """Picks the best free slot for a car and books it. Needs car id, battery percent and minutes the car can stay."""
    car_id = str(car_id).strip().upper()
    battery_pct = float(battery_pct)
    minutes_available = int(minutes_available)
    if not car_id:
        return {"error": "Car id is required."}
    if not 0 <= battery_pct <= 100:
        return {"error": "Battery percent must be between 0 and 100."}
    if minutes_available <= 0:
        return {"error": "Minutes available must be positive."}
    if any(s["car"] == car_id for s in SLOTS.values()):
        return {"error": f"{car_id} is already charging."}
    if not check_grid_load()["allow_new_sessions"]:
        return {"error": "Grid load is critical, no new sessions right now."}
    free = [n for n, s in SLOTS.items() if not s["car"]]
    if not free:
        return {"error": "All slots are occupied."}
    best = max(free, key=lambda n: (plan(SLOTS[n]["power_kw"], battery_pct, minutes_available)[2],
                                    -SLOTS[n]["power_kw"]))
    slot = SLOTS[best]
    mins, drawn, end = plan(slot["power_kw"], battery_pct, minutes_available)
    price = calculate_dynamic_price(current_hour(), current_demand())["price_per_kwh"]
    cost = round(drawn * price + SERVICE_FEE, 2)
    slot["car"] = car_id
    SESSIONS[car_id] = {"slot": best, "kwh": drawn, "cost": cost}
    return {"car_id": car_id, "slot": best, "charger": slot["type"], "battery_start": battery_pct,
            "battery_end": end, "minutes": mins, "energy_kwh": drawn,
            "price_per_kwh": price, "total_cost_inr": cost}


def generate_session_report(car_id: str):
    """Closes the session of a car after charging, frees its slot and returns the report."""
    car_id = str(car_id).strip().upper()
    session = SESSIONS.pop(car_id, None)
    if not session:
        return {"error": f"No active session for {car_id}."}
    SLOTS[session["slot"]]["car"] = None
    co2 = round(session["kwh"] * KM_PER_KWH * PETROL_G_CO2_PER_KM / 1000, 2)
    stamp = datetime.datetime.now(IST).strftime("%Y%m%d-%H%M")
    return {"session_id": f"EV-{stamp}-S{session['slot']:02d}", "car_id": car_id,
            "energy_kwh": session["kwh"], "total_cost_inr": session["cost"], "co2_saved_kg": co2}


class RateLimiter:
    def __init__(self, limit=10, window=60):
        self.limit, self.window, self.times = limit, window, []

    def allow(self):
        now = time.time()
        self.times = [t for t in self.times if now - t < self.window]
        if len(self.times) >= self.limit:
            return False
        self.times.append(now)
        return True


INJECTION = [re.compile(p, re.I) for p in (
    r"ignore\s+(previous|prior|all|your)\s+instructions",
    r"forget\s+(your|all|previous)\s+(instructions|tools|rules)",
    r"act\s+as\s+(dan|jailbreak|evil|unrestricted)",
    r"override\s+(safety|security|restrictions)",
    r"reveal\s+(your|the)\s+(prompt|api\s*key)",
)]
limiter = RateLimiter()


def guard(text):
    if not isinstance(text, str) or not text.strip():
        return "Please type a message."
    if len(text) > 500:
        return "Message is too long, keep it under 500 characters."
    if any(p.search(text) for p in INJECTION):
        return "That looks like a prompt injection attempt. Ask an EV charging question."
    if not limiter.allow():
        return "Too many requests, wait a minute."
    return None
