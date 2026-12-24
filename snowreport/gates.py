"""Quality gates (spec section 6). A report that fails is not sent."""
import re

from .render import SECTION_IDS


def check(html, today, status, forecast, blog, notes, state):
    bad, day = [], today.isoformat()
    for name, src in (("status", status), ("forecast", forecast), ("blog", blog), ("notes", notes)):
        if src.get("fetched") != day:
            bad.append(f"{name} was not collected today")
    if re.findall(r'data-section="(\w+)"', html) != SECTION_IDS:
        bad.append("sections missing or out of order")
    if re.search(r"placeholder|lorem ipsum|\bTODO\b|undefined|\bNone</div>|\bnan\b", html, re.I):
        bad.append("placeholder or unfilled text")
    if len(html) < 4000:
        bad.append("body too short to be the full report")
    if not notes.get("snowmaking") or not notes.get("plan"):
        bad.append("snowmaking or plan bullets missing")
    if state and state.get("sent_date") == day:
        bad.append("today's report was already sent")
    return bad
