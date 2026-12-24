from datetime import date

import pytest

from snowreport import forecast
from snowreport.config import trip_day
from snowreport.gates import check
from snowreport.render import render
from snowreport.score import color, score_days, snowmaking

TODAY = date(2026, 12, 24)


def day(d="2026-12-24", **kw):
    return {"date": d, "high": -5, "low": -12, "summit_high": -9, "summit_low": -16, "rain_mm": 0,
            "snow_cm": 0, "wind": 15, "gust": 25, "wet_bulb": -9, "sources": 2, **kw}


def status(**kw):
    trails = [{"name": f"Run <{i}>", "sector": s, "difficulty": "black" if i % 2 else "blue",
               "open": i < 3, "groomed": i == 0}
              for s in ("Versant Sud", "Versant Nord", "Soleil", "Edge") for i in range(6)]
    return {"mode": "official", "fetched": "2026-12-24", "trails": trails, "trails_open": 12, "trails_total": 24,
            "lifts_open": 8, "lifts_total": 15, "new_snow_24h_cm": 2, "summit_temp_c": -9, "summit_wind_kmh": 20, **kw}


NOTES = {"fetched": "2026-12-24", "snowmaking": ["a"], "plan": ["b"], "footnote": ["Sources: x"]}
FRESH = {"fetched": "2026-12-24"}


def week(**kw):
    return [day(f"2026-12-{n}", **kw) for n in range(24, 30)]


def test_trip_day():
    assert [trip_day(date(2026, 12, n)) for n in (19, 21, 22, 24, 29)] == [-3, -1, 1, 3, 8]


@pytest.mark.parametrize("wb,rain,want", [(-10, 0, "Excellent"), (-9.9, 0, "Good"), (-5, 0, "Good"),
                                           (-2.5, 0, "Marginal"), (-2.4, 0, "None"), (-12, 5, "None")])
def test_snowmaking_bands(wb, rain, want):
    assert snowmaking(day(wet_bulb=wb, rain_mm=rain))[0] == want


def test_rain_zeroes_thaw_factor_and_refreeze_lingers():
    a, b, c = score_days([day(rain_mm=8, high=5), day("2026-12-25"), day("2026-12-26")], status())
    assert a["factors"]["thaw"] == 0 and b["factors"]["thaw"] == 0.4 and c["factors"]["thaw"] == 1
    assert a["score"] < b["score"] < c["score"]


def test_powder_beats_dry_and_scores_are_multiples_of_five():
    dry, snowy = score_days(week(), status()), score_days(week(snow_cm=12), status())
    assert all(s["score"] > d["score"] for s, d in zip(snowy, dry))
    assert all(0 <= x["score"] <= 100 and x["score"] % 5 == 0 for x in dry + snowy)


def test_color_and_confidence():
    assert len({color(60), color(55), color(25)}) == 3 and color(30) == color(55)
    assert [d["confidence"] for d in score_days(week(), status())] == ["●●●"] * 3 + ["●●○"] * 3


def test_render_passes_gates_and_escapes():
    html = render(TODAY, status(), score_days(week(), status()), NOTES, None)
    assert check(html, TODAY, status(), FRESH, FRESH, NOTES, None) == []
    assert "Run &lt;1&gt;" in html and "Run <1>" not in html
    assert "Arrival" not in html and "Departure" in html


def test_gates_reject_stale_data():
    html = render(TODAY, status(), score_days(week(), status()), NOTES, None)
    old = {"fetched": "2026-12-23"}
    bad = check(html, TODAY, status(), old, old, NOTES, None)
    assert len(bad) == 2


def test_fallback_status_without_trail_list():
    s = status(trails=[], sectors=None, new_snow_24h_cm=None, summit_temp_c=None, summit_wind_kmh=None)
    html = render(TODAY, s, score_days(week(), s), NOTES, None)
    assert "All sectors" in html and "n/a" in html


def test_merge_averages_and_reports_disagreement():
    a, b = ({k: v for k, v in day(high=h).items() if k not in ("date", "sources")} for h in (-6, 0))
    days, notes = forecast.merge({"a": {"2026-12-26": a}, "b": {"2026-12-26": b}})
    assert days[0]["high"] == -3 and notes == ["Dec 26: -6 vs 0 °C high"]


def test_opensnow_parse():
    from snowreport.status import opensnow
    s = opensnow('0"\nLast 24 Hours \nResort Status: Open (25%)\nReported at Wed Dec 23 5:45am EST \n'
                 '26 of 103\nTrails Open\n10 of 15\nLifts Open\n')
    assert (s["trails_open"], s["trails_total"], s["lifts_open"], s["lifts_total"]) == (26, 103, 10, 15)
    assert s["new_snow_24h_cm"] == 0 and s["reported"] == "Wed Dec 23 5:45am EST"


def feed(n_open=26):
    def t(i, status="closed", difficulty="Easy"):
        return {"Name": f"T{i}", "StatusEnglish": status, "Difficulty": difficulty, "Grooming": "Bottom", "SnowMaking": "No"}
    south = [t(i, "open", "Very Difficult" if i < 2 else "Difficult") for i in range(25)] + [t(25, "open_ski_school_only")]
    return {"captured_at": "2026-12-24T11:50:00.000Z",
            "SnowReport": {"TotalOpenTrails": n_open, "TotalTrails": 103, "TotalOpenLifts": 10, "TotalLifts": 15,
                           "BaseArea": {"Last24HoursCm": "0", "Last48HoursCm": "10"}},
            "CurrentConditions": {"Summit": {"TemperatureC": "--", "WindStrengthKph": "--"}},
            "MountainAreas": [{"Name": "South Side", "Trails": south, "Lifts": [{"Name": f"L{i}", "StatusEnglish": "scheduled"} for i in range(15)]},
                              {"Name": "The Edge", "Trails": [t(i) for i in range(80)], "Lifts": []},
                              {"Name": "Alpine Touring & Snowshoeing", "Trails": [t(i) for i in range(15)], "Lifts": []}]}


def test_official_feed():
    from snowreport.status import official
    s = official(feed())
    assert (s["trails_open"], s["lifts_open"], s["fetched"], s["reported"]) == (26, 10, "2026-12-24", "Thu Dec 24 06:50")
    assert len(s["trails"]) == 106 and s["summit_temp_c"] is None and s["new_snow_48h_cm"] == 10
    assert s["trails"][25]["name"] == "T25 (ski school only)" and not s["trails"][25]["open"]
    html = render(TODAY, s, score_days(week(), s), NOTES, None)
    assert "26 trails open (2 black)" in html and "◆ T0" in html


def test_official_rejects_mismatched_totals():
    from snowreport.status import official
    with pytest.raises(ValueError):
        official(feed(n_open=60))


def test_environment_canada_highs_ignore_nights():
    def f(name, cls, v):
        return {"period": {"value": {"en": name}}, "temperatures": {"temperature": [{"class": {"en": cls}, "value": {"en": v}}]}}
    p = {"properties": {"forecastGroup": {"forecasts": [f("Thursday", "high", 13), f("Thursday night", "low", -4), f("Friday", "high", -4)]}}}
    assert forecast.official(p, TODAY)[0] == {"2026-12-24": {"high": 13}, "2026-12-25": {"high": -4}}


def test_forecast_retries_when_busy(monkeypatch):
    import io
    import urllib.error
    replies = [urllib.error.HTTPError("u", 429, "busy", {}, None), io.BytesIO(b'{"ok": 1}')]

    def fake(u, timeout):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(forecast.urllib.request, "urlopen", fake)
    assert forecast.get("u", waits=(0,)) == {"ok": 1}
    replies.append(urllib.error.HTTPError("u", 404, "gone", {}, None))
    with pytest.raises(urllib.error.HTTPError):
        forecast.get("u", waits=(0,))


def test_site_keeps_old_reports_and_updates_latest(tmp_path):
    from datetime import datetime
    from snowreport import site
    st = {"today_score": 15, "trails_open": 26, "trails_total": 103, "lifts_open": 10, "lifts_total": 15}
    page = "<title>x</title><main>{}</main>"
    a = site.add(tmp_path, page.format("first"), st, datetime(2026, 12, 23, 22, 35))
    b = site.add(tmp_path, page.format("second"), {**st, "today_score": 65}, datetime(2026, 12, 24, 8, 7))
    assert (a, b) == ("2026-12-23-2235", "2026-12-24-0807")
    assert "first" in (tmp_path / "reports" / a / "index.html").read_text()
    assert "second" in (tmp_path / "latest" / "index.html").read_text()
    index = (tmp_path / "index.html").read_text()
    assert index.index(b) < index.index(a) and "Thu Dec 24" in index and "65%" in index


def test_second_run_on_a_day_compares_with_yesterday():
    from snowreport.__main__ import earlier_day
    yesterday = {"date": "2026-12-23"}
    assert earlier_day(yesterday, TODAY) == yesterday
    assert earlier_day({"date": "2026-12-24", "previous": yesterday}, TODAY) == yesterday
    assert earlier_day({"date": "2026-12-24"}, TODAY) is None and earlier_day(None, TODAY) is None
