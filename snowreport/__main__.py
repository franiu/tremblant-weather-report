"""python3 -m snowreport {forecast|status|build|published}

forecast  fetch the forecast into data/forecast.json
status    inbox/official.json (from the Mac) or OpenSnow, plus the blog -> data/status.json and data/blog.json
build     data/*.json -> data/index.html, if all gates pass
published add today's report to the site in docs/ and record it in state/latest.json
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import forecast, site, status
from .config import DEPART, FIRST_RUN, TZ
from .gates import check
from .render import render
from .score import score_days

ROOT = Path(__file__).resolve().parent.parent
DATA, STATE = ROOT / "data", ROOT / "state" / "latest.json"


def load(p):
    return json.loads(p.read_text()) if p.exists() else None


def save(p, x):
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(x, ensure_ascii=False, indent=2) + "\n")


def earlier_day(state, today):
    """The last report from before today, so a second run on one day still compares with yesterday."""
    if state and state["date"] == today.isoformat():
        return state.get("previous")
    return state


def footnote(st, fc, blog):
    out = [f"Forecast: {', '.join(fc['sources'])}", f"Blog: {blog.get('title', '').capitalize()}"]
    if st["mode"] == "official":
        out.append(f"Status: tremblant.ca mountain report, read {st['reported']}"
                   + ("; no summit readings published" if st["summit_temp_c"] is None else ""))
    else:
        out.append("Status: OpenSnow (fallback), resort figures reported " + (st.get("reported") or "at an unknown time")
                   + "; no trail list or summit readings; snow converted from inches")
    if fc["warnings"]:
        out.append("Environment Canada: " + ", ".join(fc["warnings"]))
    out.append("Sources disagree: " + "; ".join(fc["disagreements"]) if fc["disagreements"] else "Sources agree")
    return out


def build(today):
    st, fc, blog, notes = (load(DATA / f"{n}.json") or {} for n in ("status", "forecast", "blog", "notes"))
    state = earlier_day(load(STATE), today)
    missing = [n for n, x in (("status", st), ("forecast", fc), ("notes", notes)) if not x]
    if missing:
        sys.exit(f"missing input: {', '.join(missing)}")
    days = score_days([d for d in fc["days"] if d["date"] >= today.isoformat()], st)
    if not days or days[0]["date"] != today.isoformat():
        sys.exit("forecast has no entry for today")
    notes["footnote"] = footnote(st, fc, blog)
    html = render(today, st, days, notes, state)
    problems = check(html, today, st, fc, blog, notes, state)
    if problems:
        sys.exit("NOT PUBLISHABLE: " + "; ".join(problems))
    (DATA / "index.html").write_text(html)
    save(DATA / "pending_state.json", {
        "date": today.isoformat(), "today_score": days[0]["score"],
        "daily_scores": {d["date"]: d["score"] for d in days},
        "trails_open": st["trails_open"], "trails_total": st["trails_total"],
        "lifts_open": st["lifts_open"], "lifts_total": st["lifts_total"],
        "new_snow_24h_cm": st.get("new_snow_24h_cm"), "source_mode": st["mode"]})
    print(f"Tremblant ski report – {today:%b} {today.day}: {days[0]['score']}%")


def main():
    today = datetime.now(ZoneInfo(TZ)).date()
    if not FIRST_RUN <= today <= DEPART:
        print("outside the Dec 16-29 run window; nothing to do")
        return
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "forecast":
        save(DATA / "forecast.json", forecast.fetch(today))
    elif cmd == "status":
        st, blog = status.collect(DATA / "raw", ROOT / "inbox" / "official.json")
        save(DATA / "status.json", st)
        save(DATA / "blog.json", blog)
        print(st["mode"], f"{st['trails_open']}/{st['trails_total']} trails, {st['lifts_open']}/{st['lifts_total']} lifts;", blog["title"])
    elif cmd == "build":
        build(today)
    elif cmd == "published":
        pending = load(DATA / "pending_state.json")
        if not pending or pending["date"] != today.isoformat():
            sys.exit("no report built today")
        stamp = site.add(ROOT / "docs", (DATA / "index.html").read_text(), pending, datetime.now(ZoneInfo(TZ)))
        previous = {k: v for k, v in (earlier_day(load(STATE), today) or {}).items() if k != "previous"}
        save(STATE, {**pending, "published_date": today.isoformat(), "previous": previous or None})
        print(f"Saved docs/reports/{stamp}/ and docs/latest/.\n"
              "Next (RUNBOOK.md steps 6-8): commit docs/ and state/latest.json together, push, check the "
              "GitHub Pages deployment, then send one notification with the link to the latest report.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
