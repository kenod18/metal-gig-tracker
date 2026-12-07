#!/usr/bin/env python3
"""Scheduled sync of data/gigs.json with the Ticketmaster Discovery API.

gigs.json is the master list. This script only adds and fills in:
  * new metal / hard rock gigs in Ireland and Belfast are added (marked with "added")
  * for gigs already in the list: ticket status, release date, a missing price and
    a generic "search" ticket link are updated from Ticketmaster
  * hand-written fields (notes, support, genre, venue size, curated links) are kept
  * "Few left" / "Sold out" set by hand are never overwritten by "On sale"
  * gigs more than 60 days in the past are pruned

Needs the TICKETMASTER_API_KEY environment variable (free key from developer.ticketmaster.com).
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

API = "https://app.ticketmaster.com/discovery/v2/events.json"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "gigs.json")
PAGE_SIZE = 200
PRUNE_AFTER_DAYS = 60

QUERIES = [
    {"countryCode": "IE", "classificationName": "metal"},
    {"countryCode": "IE", "classificationName": "hard rock"},
    {"countryCode": "GB", "city": "Belfast", "classificationName": "metal"},
    {"countryCode": "GB", "city": "Belfast", "classificationName": "hard rock"},
]

# Add-ons and other listings that aren't a real gig. Tribute acts are kept (the user wants them).
SKIP = re.compile(
    r"\b(vip|parking|packages?|upgrades?|hospitality|merch|meet\s*(?:&|and)?\s*greet|"
    r"locker|cloakroom|soundcheck|experience)\b",
    re.I,
)

GENRE_RULES = [
    (r"metalcore|deathcore|hardcore", "Metalcore/Deathcore"),
    (r"thrash", "Thrash"),
    (r"death|black metal|grind", "Death/Black/Grind"),
    (r"prog", "Prog"),
    (r"doom|stoner|sludge", "Doom/Stoner"),
    (r"folk|power|symphonic|pirate", "Folk/Power"),
    (r"\bnu\b|nu-metal|industrial|alternative", "Alt/Nu/Industrial"),
    (r"hard rock", "Hard rock"),
    (r"metal", "Heavy metal"),
    (r"rock", "Hard rock"),
]


# ---------------------------------------------------------------- helpers

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"^the\s+", "", s.strip())
    return re.sub(r"[^a-z0-9]+", "", s)


def parse_iso(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def setlist_link(name):
    return {"label": "Search setlist.fm",
            "url": "https://www.setlist.fm/search?query=" + urllib.parse.quote_plus(name)}


# ---------------------------------------------------------------- Ticketmaster

def fetch_query(params, key):
    events, page = [], 0
    while True:
        q = dict(params, apikey=key, size=PAGE_SIZE, page=page, sort="date,asc", locale="*")
        url = API + "?" + urllib.parse.urlencode(q)
        for attempt in range(5):
            try:
                with urllib.request.urlopen(url, timeout=30) as r:
                    body = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503) and attempt < 4:
                    time.sleep(2 ** attempt + 1)
                    continue
                raise SystemExit(f"Ticketmaster API error {e.code} for query {params}")
        events += body.get("_embedded", {}).get("events", [])
        total_pages = body.get("page", {}).get("totalPages", 0)
        page += 1
        # The API refuses to page past the 1000th result.
        if page >= total_pages or page * PAGE_SIZE >= 1000:
            return events
        time.sleep(0.25)


def event_to_fields(ev, now):
    """Pull what we need out of one Ticketmaster event, or None to skip it."""
    d = ev.get("dates", {}).get("start", {}).get("localDate")
    name = ev.get("name") or ""
    venues = ev.get("_embedded", {}).get("venues") or []
    if not d or not venues or SKIP.search(name):
        return None
    attractions = [a["name"] for a in ev.get("_embedded", {}).get("attractions", []) if a.get("name")]
    headliner = attractions[0] if attractions else name
    if SKIP.search(headliner):
        return None
    v = venues[0]

    code = ev.get("dates", {}).get("status", {}).get("code", "")
    public = ev.get("sales", {}).get("public", {})
    sale_start = None if public.get("startTBD") else parse_iso(public.get("startDateTime") or "")
    if sale_start and sale_start.year < 2000:  # Ticketmaster placeholder
        sale_start = None

    if code == "cancelled":
        status = "Cancelled"
    elif code == "postponed":
        status = "Postponed"
    elif sale_start and sale_start > now:
        status = "Not on sale yet"
    elif code in ("onsale", "rescheduled"):
        status = "On sale"
    else:
        status = None  # offsale etc.: no opinion

    price = None
    for pr in ev.get("priceRanges") or []:
        if pr.get("currency") == "EUR" and isinstance(pr.get("min"), (int, float)) and pr["min"] > 0:
            price = round(float(pr["min"]), 2) if price is None else min(price, round(float(pr["min"]), 2))

    genre_text = " ".join(
        (c.get(k) or {}).get("name", "")
        for c in ev.get("classifications") or []
        for k in ("genre", "subGenre")
    ).lower()
    genre = next((g for pat, g in GENRE_RULES if re.search(pat, genre_text)), None)

    return {
        "tmId": ev.get("id"),
        "date": d,
        "eventName": name,
        "headliner": headliner,
        "support": ", ".join(attractions[1:]) or None,
        "attractions": attractions,
        "venue": v.get("name") or "",
        "city": (v.get("city") or {}).get("name") or "",
        "url": ev.get("url"),
        "status": status,
        "released": sale_start.date().isoformat() if sale_start else None,
        "price": price,
        "genre": genre,
    }


def dedupe(fields):
    """Collapse duplicate listings (same gig in two queries, extra VIP-ish listings)."""
    best = {}
    for f in fields:
        k = (f["date"], norm(f["venue"]), norm(f["headliner"]))
        cur = best.get(k)
        if cur is None or len(f["eventName"]) < len(cur["eventName"]):
            best[k] = f
    return list(best.values())


# ---------------------------------------------------------------- merge

def core(name):
    """The act's own name, without "(Metallica tribute)", ", Tribute to...", " - tour name" etc."""
    return norm(re.split(r"\s*[(,:|!]|\s+[-–]\s+|\s+presented by\s+|\s+\+\s+", name or "", maxsplit=1, flags=re.I)[0])


def find_match(gigs, f):
    for g in gigs:
        if f.get("tmId") and g.get("tmId") == f["tmId"]:
            return g
    # Headliner and event title only: matching on support acts could pair the wrong gigs.
    names = [n for n in (norm(f["headliner"]), norm(f["eventName"])) if len(n) >= 3]
    cores = {c for c in (core(f["headliner"]), core(f["eventName"])) if len(c) >= 4}
    for g in gigs:
        if g.get("date") != f["date"] or norm(g.get("city")) != norm(f["city"]):
            continue
        h = norm(g.get("headliner"))
        if h and (any(h in n or n in h for n in names) or core(g.get("headliner")) in cores):
            return g
    # Same date, city and venue: also accept any billed act named in our headliner,
    # e.g. "Whitechapel & Sylosis" listed elsewhere as "Sylosis & Whitechapel".
    acts = [n for n in (norm(a) for a in f["attractions"]) if len(n) >= 4]
    v = norm(f["venue"])
    for g in gigs:
        if g.get("date") != f["date"] or norm(g.get("city")) != norm(f["city"]):
            continue
        gv, h = norm(g.get("venue")), norm(g.get("headliner"))
        if v and gv and (v in gv or gv in v) and any(a in h for a in acts):
            return g
    return None


def update_existing(g, f, today):
    changed = []
    if f.get("tmId") and g.get("tmId") != f["tmId"]:
        g["tmId"] = f["tmId"]
    new = f["status"]
    old = g.get("status")
    if old == "Unknown":  # legacy value: blank means unknown
        g["status"] = old = None
    keep_manual = old in ("Few left", "Sold out") and new == "On sale"
    if new and new != old and not keep_manual:
        g["status"] = new
        g["statusChanged"] = today
        changed.append(f"status {old or 'blank'} -> {new}")
    if not g.get("ticketsReleased") and f["released"]:
        g["ticketsReleased"] = f["released"]
        changed.append("release date")
    if not g.get("support") and f["support"]:
        g["support"] = f["support"]
        changed.append("support acts")
    if g.get("priceFrom") is None and f["price"] is not None:
        g["priceFrom"] = f["price"]
        changed.append(f"price €{f['price']:.2f}")
    link = g.get("tickets") or {}
    if f["url"] and (not link or "search" in (link.get("label") or "").lower()):
        g["tickets"] = {"label": f.get("ticketLabel") or "Buy (Ticketmaster)", "url": f["url"]}
        changed.append("ticket link")
    return changed


def new_gig(f, today, venue_sizes):
    tribute = bool(re.search(r"\btribute\b", f["eventName"] + " " + f["headliner"], re.I))
    headliner = f["headliner"]
    if tribute and "tribute" not in headliner.lower():
        headliner += " (tribute)"
    return {
        "date": f["date"],
        "headliner": headliner,
        "venue": f["venue"],
        "city": f["city"],
        "priceFrom": f["price"],
        "status": f["status"],  # None (blank) when Ticketmaster doesn't say
        "ticketsReleased": f["released"],
        "tickets": {"label": f.get("ticketLabel") or "Buy (Ticketmaster)", "url": f["url"]} if f["url"] else None,
        "setlist": None if tribute else setlist_link(f["headliner"]),
        "support": f["support"],
        "genre": f["genre"],
        "venueSize": venue_sizes.get(norm(f["venue"])),
        "notes": "; ".join(x for x in ("Tribute act" if tribute else None, f.get("notes")) if x) or None,
        "tmId": f.get("tmId"),
        "added": today,
    }


def merge(data, fields, today_d):
    today = today_d.isoformat()
    gigs = data["gigs"]
    venue_sizes = {norm(g["venue"]): g["venueSize"] for g in gigs if g.get("venueSize")}
    report = {"added": [], "updated": [], "pruned": []}

    for f in dedupe(fields):
        g = find_match(gigs, f)
        if g is not None:
            changes = update_existing(g, f, today)
            if changes:
                report["updated"].append(f"{g['date']} {g['headliner']} ({g['city']}): " + ", ".join(changes))
        elif f["date"] >= today and f["status"] not in ("Cancelled",):
            g = new_gig(f, today, venue_sizes)
            gigs.append(g)
            report["added"].append(f"{g['date']} {g['headliner']} – {g['venue']}, {g['city']}")

    cutoff = (today_d - timedelta(days=PRUNE_AFTER_DAYS)).isoformat()
    report["pruned"] = [f"{g['date']} {g['headliner']}" for g in gigs if g["date"] < cutoff]
    data["gigs"] = sorted((g for g in gigs if g["date"] >= cutoff), key=lambda g: (g["date"], g["headliner"].lower()))
    data["updated"] = today
    return report


# ---------------------------------------------------------------- file I/O

def dump(data):
    gigs = ",\n".join("    " + json.dumps(g, ensure_ascii=False) for g in data["gigs"])
    sources = ",\n".join("    " + json.dumps(s, ensure_ascii=False) for s in data.get("sources", []))
    return (
        "{\n"
        f'  "updated": {json.dumps(data["updated"])},\n'
        f'  "gigs": [\n{gigs}\n  ],\n'
        f'  "sources": [\n{sources}\n  ]\n'
        "}\n"
    )


def main():
    key = os.environ.get("TICKETMASTER_API_KEY", "").strip()
    if not key:
        raise SystemExit("TICKETMASTER_API_KEY is not set. Add it under the repo's Settings > Secrets > Actions.")

    with open(DATA, encoding="utf-8") as fh:
        data = json.load(fh)

    now = datetime.now(timezone.utc)
    events = {}
    for q in QUERIES:
        for ev in fetch_query(q, key):
            events[ev.get("id")] = ev
    fields = [f for f in (event_to_fields(ev, now) for ev in events.values()) if f]
    print(f"Ticketmaster returned {len(events)} events, {len(fields)} usable.")

    report = merge(data, fields, datetime.now(ZoneInfo("Europe/Dublin")).date())
    save_and_report(data, report, "Ticketmaster")


def save_and_report(data, report, source, extra_lines=()):
    with open(DATA, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dump(data))

    lines = [f"## {source} sync – {data['updated']}", f"{len(data['gigs'])} gigs in list."]
    for title, key_ in (("Added", "added"), ("Updated", "updated"), ("Pruned (past)", "pruned")):
        lines.append(f"\n**{title}: {len(report[key_])}**")
        lines += [f"- {x}" for x in report[key_]]
    lines += list(extra_lines)
    summary = "\n".join(lines)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(summary + "\n")


if __name__ == "__main__":
    sys.exit(main())
