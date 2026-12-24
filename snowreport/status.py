"""Turn the saved pages in data/raw/ into status and blog records."""
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import TZ

DIFFICULTY = {"Easy": "easy", "Difficult": "blue", "Very Difficult": "black", "Extreme Terrain": "double_black",
              "Terrain Park": "park"}
SECTOR = {"South Side": "Versant Sud", "North Side": "Versant Nord", "Versant Soleil": "Soleil", "The Edge": "Edge"}


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def official(feed):
    """Trail data from the resort's mountain report page, collected on the Mac (inbox/official.json).

    Raises when the data does not look as expected, so that wrong numbers are
    never reported as official.
    """
    trails, lifts = [], []
    for area in feed["MountainAreas"]:
        lifts += [{"name": x["Name"], "sector": area["Name"], "status": x["StatusEnglish"]} for x in area["Lifts"]]
        for t in area["Trails"] if area["Name"] in SECTOR else []:
            school = t["StatusEnglish"] == "open_ski_school_only"
            trails.append({"name": t["Name"] + (" (ski school only)" if school else ""), "sector": SECTOR[area["Name"]],
                           "difficulty": DIFFICULTY[t["Difficulty"]], "open": t["StatusEnglish"] == "open",
                           "groomed": t["Grooming"] != "No", "snowmaking": t["SnowMaking"] == "Yes"})
    snow, summit = feed["SnowReport"], feed["CurrentConditions"]["Summit"]
    opened = sum(t["open"] for t in trails)
    if len(trails) < 90 or len(lifts) < 10 or abs(opened - snow["TotalOpenTrails"]) > 5:
        raise ValueError(f"unexpected data: {len(trails)} trails, {opened} open vs {snow['TotalOpenTrails']} reported")
    captured = datetime.fromisoformat(feed["captured_at"]).astimezone(ZoneInfo(TZ))
    fresh = snow["BaseArea"]
    return {"mode": "official", "trails": trails, "lifts": lifts,
            "trails_open": snow["TotalOpenTrails"], "trails_total": snow["TotalTrails"],
            "lifts_open": snow["TotalOpenLifts"], "lifts_total": snow["TotalLifts"],
            "new_snow_24h_cm": number(fresh.get("Last24HoursCm")), "new_snow_48h_cm": number(fresh.get("Last48HoursCm")),
            "summit_temp_c": number(summit.get("TemperatureC")), "summit_wind_kmh": number(summit.get("WindStrengthKph")),
            "conditions": snow.get("BaseConditions"), "message": snow.get("Message", ""),
            "fetched": captured.date().isoformat(), "reported": f"{captured:%a %b %d %H:%M}"}


def opensnow(text):
    def pair(label):
        m = re.search(r"(\d+) of (\d+)\s+" + label, text)
        if not m:
            raise ValueError(f"OpenSnow page shows no '{label}' count")
        return int(m[1]), int(m[2])
    (to, tt), (lo, lt) = pair("Trails Open"), pair("Lifts Open")
    snow = re.search(r'(\d+(?:\.\d+)?)"\s+Last 24 Hours', text)
    reported = re.search(r"Resort Status:.*?\s+Reported at ([^\n]+)", text)
    return {"mode": "fallback", "trails": [], "trails_open": to, "trails_total": tt, "lifts_open": lo, "lifts_total": lt,
            "new_snow_24h_cm": round(float(snow[1]) * 2.54, 1) if snow else None,
            "summit_temp_c": None, "summit_wind_kmh": None,
            "reported": reported[1].strip() if reported else None}


def collect(raw, inbox):
    fetched = json.loads((raw / "meta.json").read_text())["fetched"]
    st = None
    try:
        st = official(json.loads(inbox.read_text()))
        if st["fetched"] != fetched:
            print(f"trail data from the Mac is from {st['reported']}, not today")
            st = None
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"no usable trail data from the Mac ({type(e).__name__}: {e})")
    if not st:
        if not (raw / "opensnow.txt").exists():
            raise SystemExit("OpenSnow was not saved either; rerun: node scripts/collect.js --opensnow")
        st = {**opensnow((raw / "opensnow.txt").read_text()), "fetched": fetched}
    text = (raw / "blog-post.txt").read_text()
    title = re.search(r"SNOW REPORT & WEEKEND FORECAST[^\n]*", text, re.I)
    if not title:
        raise SystemExit("blog post was not read")
    return st, {"title": title[0], "text": text, "fetched": fetched}
