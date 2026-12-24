"""Turn the saved pages in data/raw/ into status and blog records."""
import json
import re

DIFFICULTY = {"easy": "easy", "intermediate": "blue", "advanced intermediate": "black", "expert": "double_black"}


def is_open(x):
    return str(x.get("StatusEnglish") or x.get("Status") or "").strip().lower() == "open"


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def official(responses):
    """The data feed behind the official mountain report page.

    Raises when the feed does not look as expected, so that wrong numbers are
    never reported as official.
    """
    feed = next(r["body"] for r in responses if "mtnpowder.com" in r["url"])
    resort = feed["Resorts"][0] if "Resorts" in feed else feed
    trails, lifts = [], []
    for area in resort["MountainAreas"]:
        for t in area.get("Trails") or []:
            trails.append({"name": t["Name"], "sector": area["Name"],
                           "difficulty": DIFFICULTY[(t.get("DifficultyEnglish") or t["Difficulty"]).lower()],
                           "open": is_open(t), "groomed": str(t.get("Grooming", "")).lower() == "yes",
                           "snowmaking": str(t.get("SnowMaking", "")).lower() == "yes"})
        lifts += [{"name": x["Name"], "sector": area["Name"], "open": is_open(x)} for x in area.get("Lifts") or []]
    if len(trails) < 50 or len(lifts) < 8:
        raise ValueError(f"implausible feed: {len(trails)} trails, {len(lifts)} lifts")
    snow, summit = resort["SnowReport"], resort.get("CurrentConditions", {}).get("Summit", {})
    fresh = snow.get("BaseArea") or {}
    return {"mode": "official", "trails": trails, "lifts": lifts,
            "trails_open": sum(t["open"] for t in trails), "trails_total": len(trails),
            "lifts_open": sum(x["open"] for x in lifts), "lifts_total": len(lifts),
            "new_snow_24h_cm": number(fresh.get("Last24HoursCm")), "new_snow_48h_cm": number(fresh.get("Last48HoursCm")),
            "summit_temp_c": number(summit.get("TemperatureC")), "summit_wind_kmh": number(summit.get("WindStrengthKph"))}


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


def collect(raw):
    fetched = json.loads((raw / "meta.json").read_text())["fetched"]
    try:
        st = official(json.loads((raw / "report.json").read_text()))
    except (OSError, StopIteration, KeyError, IndexError, TypeError, ValueError) as e:
        print(f"official report not usable ({type(e).__name__}: {e}); using OpenSnow")
        if not (raw / "opensnow.txt").exists():
            raise SystemExit("no OpenSnow page saved either; rerun: node scripts/collect.js --opensnow")
        st = opensnow((raw / "opensnow.txt").read_text())
    text = (raw / "blog-post.txt").read_text()
    title = re.search(r"SNOW REPORT & WEEKEND FORECAST[^\n]*", text, re.I)
    if not title:
        raise SystemExit("blog post was not read")
    return {**st, "fetched": fetched}, {"title": title[0], "text": text, "fetched": fetched}
