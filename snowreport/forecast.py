"""Forecast: two weather models via Open-Meteo, plus Environment Canada's own forecast.

GEM is Environment Canada's model; ECMWF is the European one. Environment
Canada's published Mont-Tremblant forecast adds a third daytime high. Values
used for scoring are the mean; large differences are reported.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta

from .config import BASE_M, DEPART, LAT, LON, SUMMIT_M, TZ

EC_URL = "https://api.weather.gc.ca/collections/citypageweather-realtime/items/qc-167?f=json&lang=en"
EC = "Environment Canada forecast"
MODELS = {"gem_seamless": "Environment Canada GEM", "ecmwf_ifs025": "ECMWF"}
VARS = ["temperature_2m", "relative_humidity_2m", "rain", "showers",
        "snowfall", "wind_speed_10m", "wind_gusts_10m"]


def url(elevation, start, end):
    return "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "elevation": elevation,
        "hourly": ",".join(VARS), "models": ",".join(MODELS), "timezone": TZ,
        "start_date": start, "end_date": end}, safe=",")


def get(u, waits=(20, 60, 120)):
    """Fetch JSON, waiting and retrying when the service is busy or unreachable."""
    for wait in (*waits, None):
        try:
            with urllib.request.urlopen(u, timeout=30) as r:
                return json.load(r)
        except OSError as e:
            code = getattr(e, "code", None)
            if wait is None or (code and code != 429 and code < 500):
                raise
            print(f"forecast request failed ({e}); retrying in {wait} s")
            time.sleep(wait)


def wet_bulb(t, rh):
    """Stull (2011); below -20 °C wet-bulb is within a degree of air temperature."""
    from math import atan, sqrt
    if t < -20:
        return t
    rh = max(5, min(99, rh))
    return (t * atan(0.151977 * sqrt(rh + 8.313659)) + atan(t + rh) - atan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * atan(0.023101 * rh) - 4.686035)


def by_day(payload, model):
    h, out = payload["hourly"], defaultdict(lambda: defaultdict(list))
    for i, stamp in enumerate(h["time"]):
        for v in VARS:
            x = (h.get(f"{v}_{model}") or [None] * len(h["time"]))[i]
            if x is not None:
                out[stamp[:10]][v].append(x)
                if v == "temperature_2m" and 6 <= int(stamp[11:13]) <= 18:
                    out[stamp[:10]]["daytime"].append(x)
    return out


def summarise(village, summit, model):
    """One model's daily values. Days without full temperature data are left out."""
    v, s, out = by_day(village, model), by_day(summit, model), {}
    for d in v:
        t, st = v[d]["temperature_2m"], s[d]["temperature_2m"]
        if len(t) < 20 or len(st) < 20:
            continue
        mean = sum(t) / len(t)
        rh = v[d]["relative_humidity_2m"]
        wind, gust = s[d]["wind_speed_10m"], s[d]["wind_gusts_10m"]
        out[d] = {
            "high": max(v[d]["daytime"]), "low": min(t), "summit_high": max(s[d]["daytime"]), "summit_low": min(st),
            "rain_mm": sum(v[d]["rain"]) + sum(v[d]["showers"]),
            "snow_cm": sum(s[d]["snowfall"]),
            "wind": max(wind) if wind else None, "gust": max(gust or wind or [0]),
            "wet_bulb": wet_bulb(mean, sum(rh) / len(rh)) if rh else mean}
    return out


def merge(per_model):
    """Mean across models per day, plus a list of notable disagreements."""
    days, notes = [], []
    for d in sorted({d for m in per_model.values() for d in m}):
        got = {m: x[d] for m, x in per_model.items() if d in x}
        vals = [x for x in got.values() if "low" in x]
        if not vals:
            continue
        highs = [x["high"] for x in got.values()]
        day = {"date": d, "sources": len(vals)}
        for k in vals[0]:
            xs = highs if k == "high" else [x[k] for x in vals if x[k] is not None]
            day[k] = round(sum(xs) / len(xs), 1) if xs else None
        days.append(day)
        label = date.fromisoformat(d).strftime("%b %d")
        if len(vals) < 2:
            notes.append(f"{label}: one source only")
            continue
        for key, unit, limit in (("high", "°C high", 3), ("snow_cm", "cm snow", 5), ("rain_mm", "mm rain", 3)):
            lo, hi = (f(x[key] for x in (got.values() if key == "high" else vals)) for f in (min, max))
            if hi - lo >= limit:
                notes.append(f"{label}: {lo:.0f} vs {hi:.0f} {unit}")
    return days, notes


def official(payload, today):
    """Daytime highs by date, and active warnings, from Environment Canada."""
    p, highs = payload["properties"], {}
    week = {f"{today + timedelta(n):%A}": (today + timedelta(n)).isoformat() for n in range(7)}
    for f in p["forecastGroup"]["forecasts"]:
        name = f["period"]["value"]["en"]
        for t in f["temperatures"].get("temperature", []):
            if name in week and t["class"]["en"] == "high":
                highs[week[name]] = {"high": t["value"]["en"]}
    warnings = [w["description"]["en"].capitalize() for w in p.get("warnings") or [] if w.get("description")]
    return highs, warnings


def fetch(today):
    end = max(today, DEPART)
    v, s = get(url(BASE_M, today, end)), get(url(SUMMIT_M, today, end))
    per_model = {m: summarise(v, s, m) for m in MODELS}
    used, warnings = [MODELS[m] for m, x in per_model.items() if x], []
    try:
        highs, warnings = official(get(EC_URL), today)
        per_model[EC] = highs
        used.append(EC)
    except (OSError, KeyError, ValueError) as e:
        print(f"Environment Canada forecast unavailable: {e!r}")
    days, notes = merge(per_model)
    want = [(today + timedelta(n)).isoformat() for n in range((end - today).days + 1)]
    missing = [d for d in want if d not in {x["date"] for x in days}]
    if missing:
        raise RuntimeError(f"no forecast for {missing}")
    if len(used) < 2:
        notes.insert(0, "only one forecast source available")
    return {"days": days, "disagreements": notes, "sources": used, "warnings": warnings, "fetched": today.isoformat()}
