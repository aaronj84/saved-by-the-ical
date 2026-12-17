""""First Up" feed: each kid's first thing of the day, for planning mornings.

One short event per distinct first thing, with the kids who share it merged:

    F: CTEC 7:30
    SL: Brighton 7:45
    DR: 7:00 Pickup

A kid's first thing is the earliest of their class calendar and any carpool
run they're picked up on. Built from the same data as the site
(`site.collect`), so the two can't disagree.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from .ical import _event, _new_calendar, default_stamp
from .model import load_school
from .site import collect, first_up_config

LENGTH = dt.timedelta(minutes=15)


def _clock(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    return f"{(h + 11) % 12 + 1}:{m:02d}"


def first_things(data: dict, labels: dict[str, str]) -> dict[str, list[tuple[str, str, str, list[str]]]]:
    """{date: [(HH:MM, summary text, detail, [initials])]}, in time then kid order."""
    order = [k["initial"] for k in data["kids"]]
    out: dict[str, dict[tuple[str, str], dict]] = {}
    dates = set(data["carpool"])
    for k in data["kids"]:
        dates |= set(k["days"])
    for date in sorted(dates):
        groups: dict[tuple[str, str], dict] = {}
        for k in data["kids"]:
            kid = k["initial"]
            cands = []  # (time, text, detail)
            for start, end, title, _busy, school in k["days"].get(date, {}).get("items", []):
                cands.append((start, f"{labels.get(school, school)} {_clock(start)}", f"{title} {_clock(start)}–{_clock(end)}"))
            for start, _end, _short, title, _driver, stops in data["carpool"].get(date, []):
                if any(kid in kids for _t, _s, kids in stops):
                    cands.append((start, f"{_clock(start)} Pickup", title))
            if not cands:
                continue
            start, text, detail = min(cands)
            g = groups.setdefault((start, text), {"kids": [], "details": []})
            g["kids"].append(kid)
            if detail not in g["details"]:
                g["details"].append(detail)
        if groups:
            out[date] = [(start, text, " / ".join(g["details"]), sorted(g["kids"], key=order.index))
                         for (start, text), g in sorted(groups.items(),
                                                        key=lambda kv: (kv[0][0], order.index(kv[1]["kids"][0])))]
    return out


def build_first_up_feed(files: list[str], config: Path | None = None):
    fu = first_up_config(config)
    if not fu:
        return None
    data = collect(files, config)
    school = load_school(next(f for f in files if "/schools/" in str(f)))
    labels = {**{s["id"]: s["short"] for s in data["schools"]}, **(fu.get("labels") or {})}
    cal = _new_calendar(school, fu["name"], fu.get("description"))
    stamp = default_stamp(school)
    for date, items in first_things(data, labels).items():
        d = dt.date.fromisoformat(date)
        for start, text, detail, kids in items:
            h, m = map(int, start.split(":"))
            at = dt.datetime.combine(d, dt.time(h, m), tzinfo=school.timezone)
            summary = f"{''.join(kids)}: {text}"
            uid = hashlib.sha1(f"{date}|{text}".encode()).hexdigest()[:12]
            cal.add_component(_event(f"first-up-{date}-{uid}", summary, stamp,
                                     dtstart=at, dtend=at + LENGTH, description=detail,
                                     transp="TRANSPARENT"))
    cal.add_missing_timezones()
    return cal
