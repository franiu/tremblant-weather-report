"""Scoring model (spec section 4). Same formula every day.

Each factor is 0..1. The spec fixes the weights and guidance; the curves
below are this implementation's reading of that guidance.
"""
from .config import AMBER, EXPERT, GREEN, RED, SECTORS

WEIGHTS = {"snow": 35, "terrain": 25, "weather": 20, "thaw": 20}
RAIN_MM = 0.5  # less than this is treated as a trace


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def is_thaw(day):
    return day["rain_mm"] >= RAIN_MM or day["high"] > 2


def snowmaking(day):
    wb = day["wet_bulb"]
    if day["rain_mm"] >= RAIN_MM or wb > -2.5:
        return "None", "🔴"
    if wb <= -10:
        return "Excellent", "🟢"
    if wb <= -5:
        return "Good", "🟢"
    return "Marginal", "🟡"


def terrain_today(status):
    """70 % share of black/double-black trails open, 30 % share of sectors open."""
    trails = status.get("trails") or []
    if not trails:
        return clamp(status["trails_open"] / status["trails_total"])
    expert = [t for t in trails if t["difficulty"] in EXPERT]
    share = sum(t["open"] for t in expert) / len(expert) if expert else 0
    sectors = {t["sector"] for t in trails if t["open"]}
    return clamp(0.7 * share + 0.3 * len(sectors & set(SECTORS)) / len(SECTORS))


def weather_comfort(day):
    t = (day["high"] + day["summit_high"]) / 2
    if t > -3:
        temp = 1 - (t + 3) / 8       # 0 at +5
    elif t < -12:
        temp = 1 - (-12 - t) / 16    # 0 at -28
    else:
        temp = 1
    wind = 1 - clamp((day["gust"] - 40) / 50)  # lift holds get likely above 40 km/h
    return clamp(temp) * wind * (0.85 if day["snow_cm"] >= 10 else 1)


def score_days(days, status):
    """Add score, confidence, snowmaking and factors to each day, in order."""
    surface, terrain, prev_thaw = 0.5, terrain_today(status), False
    recent = status.get("new_snow_48h_cm") or status.get("new_snow_24h_cm") or 0
    if status.get("surface") == "icy":
        surface, prev_thaw = 0.2, True
    surface += min(recent / 20, 1) * 0.4
    out = []
    for i, day in enumerate(days):
        rating, icon = snowmaking(day)
        thaw = is_thaw(day)
        if thaw:
            surface = 0.2 if day["rain_mm"] >= RAIN_MM else min(surface, 0.4)
        else:
            surface += min(day["snow_cm"] / 15, 1) * 0.5
            if i:
                if day["snow_cm"] < 2 and surface > 0.55:
                    surface -= 0.1   # fresh snow gets skied off
                elif surface < 0.55:
                    surface += {"Excellent": .15, "Good": .1, "Marginal": .05}.get(rating, 0)
                terrain += {"Excellent": .03, "Good": .02}.get(rating, 0) + min(day["snow_cm"], 20) / 400
        surface, terrain = clamp(surface), clamp(terrain)
        if thaw:
            risk = 0.0
        elif prev_thaw:
            risk = 0.4               # refreeze after thaw
        else:
            risk = 0.7 if day["high"] > 0 else 1.0
        f = {"snow": surface, "terrain": terrain, "weather": weather_comfort(day), "thaw": risk}
        total = sum(WEIGHTS[k] * f[k] for k in WEIGHTS)
        out.append({**day, "score": int(5 * round(total / 5)), "factors": f,
                    "snowmaking": rating, "snowmaking_icon": icon,
                    "confidence": "●●●" if i <= 2 else "●●○" if i <= 5 else "●○○"})
        prev_thaw = thaw
    return out


def color(score):
    return GREEN if score >= 60 else AMBER if score >= 30 else RED
