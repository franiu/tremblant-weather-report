"""Report page (spec section 5): eight sections, fixed order, light and dark themes."""
from datetime import date, timedelta
from html import escape

from .config import (AMBER, ARRIVE, DEPART, EXPERT, GREEN, LIGHT_GREEN,
                     LIFTS_TOTAL, NAVY, SECTORS, TRAILS_TOTAL, trip_day)
from .score import RAIN_MM, color

SECTION_IDS = ["header", "summary", "numbers", "forecast", "trails", "snowmaking", "plan", "footnote"]
PREFIX = {"black": "◆ ", "double_black": "◆◆ "}


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Tremblant ski report</title>
<meta name="claude:search" content="Daily ski conditions report for Mont Tremblant: a score for each day, open trails and lifts, forecast table, trail map by sector, snowmaking and a plan for the day. Read-only page with a navy header and green, amber and red score colours.">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#16191d);--ink:light-dark(#222,#eceff3);--soft:light-dark(#5a5f66,#a9b0b9);
--head:light-dark(#1f3a5f,#a9c6ee);--tile:light-dark(#f3f5f8,#23282f);--trip:light-dark(#e3f2fd,#1b2a38);
--track:light-dark(#dcdfe3,#343a42);--shut:light-dark(#e4e6e9,#2b3037);--shut-ink:light-dark(#5a5f66,#a9b0b9)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font-family:Arial,sans-serif}
main{max-width:720px;margin:0 auto}
@media(max-width:480px){th{font-size:10px!important;padding-inline:2px!important}td{padding-inline:2px!important}.rating{display:none}}
</style></head><body><main>{{body}}</main></body></html>
"""


def label(d):
    return f"{d:%a %b} {d.day}"


def num(x, unit="", signed=False):
    if x is None:
        return "n/a"
    s = f"{x:+.0f}" if signed else f"{x:.0f}"
    return ("0" if s in ("-0", "+0") else s).replace("-", "−") + unit


def icon(day):
    if day["rain_mm"] >= RAIN_MM:
        return "🌧️" if day["snow_cm"] < 1 else "🌨️🌧️"
    if day["snow_cm"] >= 1:
        return "🌨️"
    return "💨" if day["gust"] >= 60 else "🌤️"


def delta(new, old):
    if new is None or old is None:
        return "–"
    n = new - old
    return "=" if n == 0 else f"{'▲' if n > 0 else '▼'} {abs(n):g}"


def section(name, body, style="padding:12px 16px"):
    return f'<div data-section="{name}" style="{style}">{body}</div>'


def heading(text):
    return f'<div style="font-size:16px;font-weight:bold;color:var(--head);margin:0 0 8px">{text}</div>'


def bullets(items, limit):
    li = "".join(f'<li style="margin:0 0 4px">{escape(i)}</li>' for i in items[:limit])
    return f'<ul style="margin:0;padding-left:20px;font-size:14px;line-height:1.4">{li}</ul>'


def summary(status, days, prev):
    today = days[0]
    trip = [d for d in days if ARRIVE.isoformat() <= d["date"] <= DEPART.isoformat()]
    best, worst = max(d["score"] for d in trip), min(d["score"] for d in trip)
    name = lambda d: label(date.fromisoformat(d["date"]))
    at = lambda score: " and ".join([name(d) for d in trip if d["score"] == score][:2])
    if best == worst:
        trip_line = f"all remaining days about {best}%"
    else:
        trip_line = f"best {at(best)} ({best}%), worst {at(worst)} ({worst}%)"
    expert = sum(t["open"] and t["difficulty"] in EXPERT for t in status.get("trails") or [])
    blacks = f" ({expert} black)" if status.get("trails") else ""
    lines = [("🎿 Today:", f"{today['score']}%, {num(status['trails_open'])} trails open{blacks}, "
              f"{num(status.get('new_snow_24h_cm'))} cm new, high {num(today['high'])} °C"),
             ("📅 Your trip:", trip_line)]
    if prev:
        lines.append(("🔄 Since yesterday:" if prev["date"] == (date.fromisoformat(today["date"]) - timedelta(1)).isoformat()
                      else f"🔄 Since {label(date.fromisoformat(prev['date']))}:",
                      f"score {delta(today['score'], prev['today_score'])}, trails "
                      f"{delta(status['trails_open'], prev['trails_open'])}, lifts "
                      f"{delta(status['lifts_open'], prev['lifts_open'])}"))
    else:
        lines.append(("🔄 Since yesterday:", "first report, no comparison yet"))
    return "".join(f'<div style="font-size:15px;line-height:1.6"><b>{a}</b> {escape(b)}</div>' for a, b in lines)


def tiles(status):
    wind = status.get("summit_wind_kmh")
    data = [("New snow 24h", num(status.get("new_snow_24h_cm"), " cm")),
            ("Trails open", f"{num(status['trails_open'])}/{status.get('trails_total') or TRAILS_TOTAL}"),
            ("Lifts", f"{num(status['lifts_open'])}/{status.get('lifts_total') or LIFTS_TOTAL}"),
            ("Summit temp / wind", f"{num(status.get('summit_temp_c'), '°')} / {num(wind)}{' km/h' if wind is not None else ''}")]
    cells = "".join(f'<td width="25%" style="padding:8px 4px;text-align:center;background:var(--tile);border:2px solid var(--bg)">'
                    f'<div style="font-size:18px;font-weight:bold;color:var(--head)">{v}</div>'
                    f'<div style="font-size:12px;color:var(--soft)">{k}</div></td>' for k, v in data)
    return f'<table width="100%" cellspacing="0" cellpadding="0" style="table-layout:fixed"><tr>{cells}</tr></table>'


def forecast_table(days, prev):
    heads = ["Day", "Weather", "New snow", "Snowmaking", "Score", "Δ vs yesterday", "Confidence"]
    th = "".join(f'<th style="padding:6px 3px;font-size:12px;text-align:center;background:{NAVY};color:#fff">{h}</th>' for h in heads)
    old, rows = (prev or {}).get("daily_scores", {}), ""
    for x in days:
        d = date.fromisoformat(x["date"])
        tag = {ARRIVE: "Arrival", DEPART: "Departure"}.get(d, "")
        bg = "var(--trip)" if ARRIVE <= d <= DEPART else "var(--bg)"
        fg = "#222" if color(x["score"]) == AMBER else "#fff"
        td = 'style="padding:6px 3px;font-size:12px;text-align:center;border-bottom:1px solid var(--track)"'
        rows += (f'<tr style="background:{bg}"><td {td}><b>{label(d)}</b>{f"<br>{tag}" if tag else ""}</td>'
                 f'<td {td}>{icon(x)} {num(x["high"])}/{num(x["low"])}</td>'
                 f'<td {td}>{num(x["snow_cm"], " cm")}</td>'
                 f'<td {td}>{x["snowmaking_icon"]}<span class="rating"> {x["snowmaking"]}</span></td>'
                 f'<td style="padding:6px 3px;font-size:13px;font-weight:bold;text-align:center;background:{color(x["score"])};color:{fg}">{x["score"]}%</td>'
                 f'<td {td}>{delta(x["score"], old.get(x["date"]))}</td><td {td}>{x["confidence"]}</td></tr>')
    return f'<table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse"><tr>{th}</tr>{rows}</table>'


def trail_map(status):
    trails, out = status.get("trails") or [], ""
    if trails:
        extra = sorted({t["sector"] for t in trails} - set(SECTORS))
        groups = [(s, [t for t in trails if t["sector"] == s]) for s in SECTORS + extra]
        rows = [(s, sum(t["open"] for t in ts), len(ts), ts) for s, ts in groups if ts]
    else:
        rows = [(s["name"], s["open"], s["total"], []) for s in status.get("sectors") or
                [{"name": "All sectors", "open": status["trails_open"], "total": status["trails_total"]}]]
    for name, opened, total, ts in rows:
        pct = round(100 * opened / total) if total else 0
        chips = ""
        for t in sorted(ts, key=lambda t: (not t["open"], t["difficulty"] not in EXPERT, t["name"])):
            bg, fg = ("var(--shut)", "var(--shut-ink)") if not t["open"] else (LIGHT_GREEN, "#1b3d1d") if t.get("groomed") else (GREEN, "#fff")
            chips += (f'<span style="display:inline-block;background:{bg};color:{fg};font-size:12px;padding:2px 6px;'
                      f'margin:0 3px 3px 0;border-radius:8px">{PREFIX.get(t["difficulty"], "")}{escape(t["name"])}</span>')
        out += (f'<div style="margin:0 0 12px"><div style="font-size:14px"><b>{escape(name)}</b> {opened}/{total} open</div>'
                f'<div style="background:var(--track);height:8px;margin:4px 0 6px"><div style="background:{GREEN};height:8px;width:{pct}%"></div></div>{chips}</div>')
    return out


def render(today, status, days, notes, prev):
    score = days[0]["score"]
    fg = "#222" if color(score) == AMBER else "#fff"
    header = (f'<table width="100%" cellspacing="0" cellpadding="0"><tr><td style="color:#fff;font-size:18px;font-weight:bold">'
              f'Tremblant · {label(today)} · Trip day {trip_day(today)}</td><td align="right"><span style="display:inline-block;'
              f'background:{color(score)};color:{fg};font-size:28px;font-weight:bold;padding:8px 14px;border-radius:8px">{score}%</span></td></tr></table>')
    parts = [
        section("header", header, f"background:{NAVY};padding:16px"),
        section("summary", summary(status, days, prev)),
        section("numbers", tiles(status)),
        section("forecast", heading("Trip forecast") + forecast_table(days, prev)),
        section("trails", heading("Trail map") + trail_map(status)),
        section("snowmaking", heading("Snowmaking") + bullets(notes["snowmaking"], 2)),
        section("plan", heading("Plan your day") + bullets(notes["plan"], 3)),
        section("footnote", escape(" · ".join(notes["footnote"] + ["Score is an estimate"])),
                "padding:12px 16px;font-size:12px;color:var(--soft)"),
    ]
    body = "".join(parts)
    return PAGE.replace("{{body}}", body)
