"""Static site in docs/ for GitHub Pages.

docs/index.html                      list of all reports, newest first
docs/latest/index.html               always the newest report
docs/reports/YYYY-MM-DD-HHMM/        one permanent page per report (New York time)
docs/reports.json                    the entries the list is built from
"""
import json
from datetime import datetime

from .config import trip_day
from .render import PAGE, label
from .score import AMBER, color

NAV = '<nav style="max-width:720px;margin:0 auto;padding:4px 16px 24px;font-size:15px">{}</nav>'
LINK = '<a style="color:var(--head);display:inline-block;padding:12px 16px 12px 0" href="{}">{}</a>'
NOINDEX = '<meta name="robots" content="noindex">'


def with_nav(html, links):
    nav = NAV.format("".join(LINK.format(h, t) for h, t in links))
    return html.replace("</main>", "</main>" + nav, 1).replace("</title>", "</title>\n" + NOINDEX, 1)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def index(entries):
    rows = ""
    for e in entries:
        t = datetime.strptime(e["id"], "%Y-%m-%d-%H%M")
        fg = "#222" if color(e["score"]) == AMBER else "#fff"
        rows += (f'<a href="reports/{e["id"]}/" style="display:flex;align-items:center;gap:14px;padding:12px 16px;'
                 f'border-bottom:1px solid var(--track);color:var(--ink);text-decoration:none">'
                 f'<b style="background:{color(e["score"])};color:{fg};border-radius:8px;padding:8px 0;width:58px;text-align:center;flex:none">{e["score"]}%</b>'
                 f'<span><b>{label(t)}</b>, {t:%H:%M}, trip day {trip_day(t.date())}<br>'
                 f'<span style="font-size:14px;color:var(--soft)">{e["trails_open"]}/{e["trails_total"]} trails, '
                 f'{e["lifts_open"]}/{e["lifts_total"]} lifts</span></span></a>')
    head = ('<div style="background:#1f3a5f;color:#fff;padding:18px 16px"><h1 style="font-size:22px;margin:0">Tremblant ski reports</h1></div>'
            '<a href="latest/" style="display:block;padding:16px;font-size:17px;font-weight:bold;color:var(--head)">Open the latest report</a>')
    page = PAGE.replace("{{body}}", head + rows).replace("<title>Tremblant ski report</title>", "<title>Tremblant ski reports</title>\n" + NOINDEX)
    a = page.index('<meta name="claude:search"')
    return page[:a] + page[page.index("\n", a) + 1:]


def add(docs, html, state, now):
    """Save one report under its timestamp, refresh latest/ and the list. Returns its id."""
    manifest = docs / "reports.json"
    entries = json.loads(manifest.read_text()) if manifest.exists() else []
    stamp = now.strftime("%Y-%m-%d-%H%M")
    entry = {"id": stamp, "score": state["today_score"],
             **{k: state[k] for k in ("trails_open", "trails_total", "lifts_open", "lifts_total")}}
    entries = sorted([e for e in entries if e["id"] != stamp] + [entry], key=lambda e: e["id"], reverse=True)
    write(docs / "reports" / stamp / "index.html", with_nav(html, [("../../latest/", "Latest report"), ("../../", "All reports")]))
    write(docs / "latest" / "index.html", with_nav(html, [("../", "All reports"), (f"../reports/{stamp}/", "Permanent link")]))
    write(docs / "index.html", index(entries))
    write(manifest, json.dumps(entries, indent=1) + "\n")
    write(docs / ".nojekyll", "")
    return stamp
