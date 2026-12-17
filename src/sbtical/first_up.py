""""First & Last" feed: when each kid's day starts and ends, for planning.

One short event per distinct first / last thing, with the kids who share it merged:

    DR 7:00 Pickup
    F 7:30 CTEC
    SL 7:45 Brighton
    ...
    SL 2:30 Brighton out
    DRMB 3:10 Pickup (Aaron)

First: the earliest of a kid's first class and a morning carpool pickup.
Last: their afternoon carpool pickup, or else when their last class ends.
Built from the same data as the site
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


AFTERNOON = "12:00"  # carpool runs from here on are pickups at the end of the day


def first_things(data: dict, labels: dict[str, str]) -> dict[str, list[tuple[str, str, str, list[str]]]]:
    """{date: [(HH:MM, summary text, detail, [initials])]}, in time then kid order.

    Per kid and day, two entries:
    - first: the earlier of their first class and a carpool pickup ("Pickup", "Brighton")
    - last: their afternoon carpool pickup if they're on one ("Pickup (Aaron)"),
      else when their last class ends ("Brighton out")
    The feed's event names put initials and time in front: "SL 7:45 Brighton".
    Kids with the same entry are merged.
    """
    order = [k["initial"] for k in data["kids"]]
    out: dict[str, list] = {}
    dates = set(data["carpool"])
    for k in data["kids"]:
        dates |= set(k["days"])
    for date in sorted(dates):
        groups: dict[tuple[str, str], dict] = {}

        def add(entry, kid):
            start, text, detail = entry
            g = groups.setdefault((start, text), {"kids": [], "details": []})
            if kid not in g["kids"]:
                g["kids"].append(kid)
            if detail not in g["details"]:
                g["details"].append(detail)

        for k in data["kids"]:
            kid = k["initial"]
            items = k["days"].get(date, {}).get("items", [])
            runs = [r for r in data["carpool"].get(date, [])
                    if any(kid in kids for _t, _s, kids in r[5])]
            firsts = [(st, f"{labels.get(sc, sc)}", f"{title} {_clock(st)}–{_clock(en)}")
                      for st, en, title, _b, sc in items]
            firsts += [(r[0], "Pickup", r[3]) for r in runs if r[0] < AFTERNOON]
            if not firsts:
                continue
            add(min(firsts), kid)
            pm = [r for r in runs if r[0] >= AFTERNOON]
            if pm:
                r = max(pm)
                add((r[0], "Pickup" + (f" ({r[4]})" if r[4] else ""), r[3]), kid)
            elif busy := [x for x in items if x[3]] or items:  # not a lunch after the last class
                st, en, title, _b, sc = max(busy, key=lambda x: x[1])
                add((en, f"{labels.get(sc, sc)} out", f"{title} {_clock(st)}–{_clock(en)}"), kid)
        if groups:
            out[date] = [(start, text, " / ".join(g["details"]), sorted(g["kids"], key=order.index))
                         for (start, text), g in sorted(groups.items(),
                                                        key=lambda kv: (kv[0][0], min(order.index(x) for x in kv[1]["kids"])))]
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
            summary = f"{''.join(kids)} {_clock(start)} {text}"
            uid = hashlib.sha1(f"{date}|{start}|{text}".encode()).hexdigest()[:12]  # unique per event
            cal.add_component(_event(f"first-up-{date}-{uid}", summary, stamp,
                                     dtstart=at, dtend=at + LENGTH, description=detail,
                                     transp="TRANSPARENT"))
    cal.add_missing_timezones()
    return cal
