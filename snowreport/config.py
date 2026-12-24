"""Fixed facts from the report spec."""
from datetime import date

RECIPIENT = "(removed)"
TZ = "America/New_York"
ARRIVE, DEPART = date(2026, 12, 22), date(2026, 12, 29)
FIRST_RUN = date(2026, 12, 16)
LAT, LON = 46.209, -74.586
BASE_M, SUMMIT_M = 230, 875
TRAILS_TOTAL, LIFTS_TOTAL = 103, 15
SECTORS = ["Versant Sud", "Versant Nord", "Soleil", "Edge"]
EXPERT = {"black", "double_black"}

GREEN, AMBER, RED = "#2e7d32", "#f9a825", "#c62828"
GREY, NAVY, LIGHT_GREEN = "#9e9e9e", "#1f3a5f", "#a5d6a7"


def trip_day(d):
    """Dec 22 is day 1; days before it are negative (Dec 19 is -3)."""
    n = (d - ARRIVE).days
    return n if n < 0 else n + 1
