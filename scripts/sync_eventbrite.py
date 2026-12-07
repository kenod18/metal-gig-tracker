#!/usr/bin/env python3
"""Scheduled sync of data/gigs.json with Eventbrite, via its official API.

Needs the EVENTBRITE_TOKEN environment variable (your Eventbrite *private token*).
Eventbrite's API no longer searches by city, so this follows the promoters listed in
eventbrite_organizers.json – the people behind most small Belfast/Dublin/Cork metal shows.

Per event it gives: sold out / on sale / not on sale yet (with date) / cancelled, the
cheapest ticket (euro prices only), venue and a ticket link. Non-metal events from those
promoters (club nights, talks, markets, punk-only bills) are skipped and listed in the
run summary. Same merge rules as the other syncs (see sync_ticketmaster.merge).
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import sync_ticketmaster as tm

API = "https://www.eventbriteapi.com/v3"
ORGANIZERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eventbrite_organizers.json")

METAL = re.compile(r"\b(metal|doom|sludge|thrash|stoner|grind|riff|blackened|blackgaze|deathcore|metalcore|hardcore fest|"
                   r"metallica|sabbath|maiden|megadeth|slayer|pantera|slipknot|mot[oö]rhead|tool tribute|"
                   r"rage against the machine|ratm|linkin park|guns n'? ?roses|gnr|ac/?dc|judas priest|ozzy|"
                   r"system of a down|korn|limp bizkit|rammstein|thin lizzy|whitesnake|def leppard|bon jovi|"
                   r"alice cooper|kiss tribute|deftones|disturbed|avenged sevenfold)\b", re.I)
CITIES = ["Belfast", "Dublin", "Cork", "Limerick", "Galway", "Derry", "Waterford", "Kilkenny", "Swords",
          "Drogheda", "Dundalk", "Sligo", "Athlone", "Lisburn", "Newry", "Bangor", "Portrush", "Wexford", "Kildare"]
NOT_A_GIG = re.compile(r"\b(market|quiz|talk(ing)?|podcast|club ?night|nite|karaoke|hardcoreoke|burlesque|"
                       r"workshop|brunch)\b", re.I)
POSTPONED = re.compile(r"new date (coming soon|tba|tbc)|postponed|rescheduled", re.I)


def api_get(path, token, params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit("Eventbrite rejected the token (use the *private token* from your API keys page).")
            if e.code == 404:
                return None  # organiser deleted / id wrong – reported by the caller
            if e.code not in (429, 500, 502, 503) or attempt == 3:
                try:
                    detail = json.load(e)
                    detail = f"{detail.get('error')}: {detail.get('error_description')}"
                except Exception:
                    detail = ""
                raise SystemExit(f"Eventbrite API error {e.code} on {path} {detail}".strip())
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 3:
                raise SystemExit(f"Eventbrite API unreachable: {e}")
        time.sleep(2 ** attempt + 1)


def organizer_events(org_id, token):
    """All upcoming events of one organiser (live, plus cancelled ones so we can flag them)."""
    events = []
    for status in ("live", "canceled"):
        params = {"status": status, "order_by": "start_asc", "only_public": "true",
                  "expand": "venue,ticket_availability,subcategory"}
        while True:
            try:
                body = api_get(f"/organizers/{org_id}/events/", token, params)
            except SystemExit:
                if status == "canceled":  # optional extra; never let it sink the run
                    break
                raise
            if body is None:
                return None if status == "live" else events
            if not isinstance(body.get("events"), list):
                raise SystemExit("Eventbrite response format changed (no 'events' list) – nothing written.")
            events += body["events"]
            page = body.get("pagination") or {}
            if not page.get("has_more_items") or not page.get("continuation"):
                break
            params["continuation"] = page["continuation"]
    return events


def clean_name(name):
    """'TRIVAX - FIRE OVER EIRÉ TOUR - VOODOO BELFAST' -> 'TRIVAX'; 'A / B / C @ Kino' -> ('A', 'B, C')."""
    n = re.split(r"\s+(?:@|at)\s+(?=[A-Z0-9])|\s+[-–|]\s+|\s+with support from\s+", name.strip(), maxsplit=1, flags=re.I)[0]
    n = re.sub(r"\s+\d{1,2}/\d{1,2}/\d{2,4}$", "", n).strip()
    acts = [a.strip() for a in re.split(r"\s+/\s+", n) if a.strip()]
    m = re.search(r"with support from\s+(.+?)(?:\s+[-–@|]|$)", name, re.I)
    support = ", ".join(acts[1:]) or (re.sub(r"\s+(&|and)\s+", ", ", m.group(1)) if m else None)
    return acts[0] if acts else name.strip(), support or None


def event_status(ev, now):
    if ev.get("status") == "canceled":
        return "Cancelled"
    if POSTPONED.search((ev.get("name") or {}).get("text") or ""):
        return "Postponed"
    ta = ev.get("ticket_availability") or {}
    if ta.get("is_sold_out"):
        return "Sold out"
    start_sales = tm.parse_iso(((ta.get("start_sales_date") or {}).get("utc")) or "")
    if start_sales and start_sales > now:
        return "Not on sale yet"
    if ta.get("has_available_tickets"):
        return "On sale"
    return None


def venue_city(venue):
    """Eventbrite's city field is unreliable ('Kino', 'Duboin', 'Dublin 8'): look through the whole address."""
    addr = venue.get("address") or {}
    text = " ".join(str(addr.get(k) or "") for k in ("city", "localized_address_display", "localized_area_display",
                                                       "region", "address_1", "address_2")) + " " + (venue.get("name") or "")
    for c in CITIES:
        if re.search(rf"\b{c}\b", text, re.I):
            return c
    return re.sub(r"\s*\d+$", "", addr.get("city") or "").strip()


def event_to_fields(ev, now, known_acts=frozenset()):
    name = ((ev.get("name") or {}).get("text") or "").strip()
    local = ((ev.get("start") or {}).get("local") or "")[:10]
    venue = ev.get("venue") or {}
    if not name or not local:
        return None, "no name/date"
    summary = ev.get("summary") or ""
    sub = ((ev.get("subcategory") or {}).get("name") or "")
    if NOT_A_GIG.search(name):
        return None, "not a gig"
    headliner, support = clean_name(name)
    # Promoters' genre tags are hit and miss (Trivax is tagged "Electronic"), so an act we already
    # list counts as metal too.
    known = tm.core(headliner) in known_acts or tm.norm(headliner) in known_acts
    if not (known or METAL.search(name) or METAL.search(summary) or re.search(r"metal", sub, re.I)):
        return None, f"not tagged metal ({sub or 'no genre'})"
    city = venue_city(venue)
    ta = ev.get("ticket_availability") or {}
    low = ta.get("minimum_ticket_price") or {}
    price = None
    try:
        if low.get("currency") == "EUR" and float(low.get("major_value")) > 0:
            price = round(float(low["major_value"]), 2)
    except (TypeError, ValueError):
        pass
    gbp = low.get("display") if low.get("currency") == "GBP" else None
    start_sales = tm.parse_iso(((ta.get("start_sales_date") or {}).get("utc")) or "")
    return {
        "tmId": None,
        "date": local,
        "eventName": name,
        "headliner": headliner,
        "support": support,
        "attractions": [headliner] + (support.split(", ") if support else []),
        "venue": venue.get("name") or "",
        "city": city,
        "url": (ev.get("url") or "").split("?")[0] or None,
        "ticketLabel": "Eventbrite",
        "status": event_status(ev, now),
        "released": start_sales.date().isoformat() if start_sales else None,
        "price": price,
        "genre": None,
        "notes": f"From {gbp}" if gbp else None,
        "postponedNoDate": bool(POSTPONED.search(name)),
    }, None


def merge_eventbrite(data, events, now, today_d):
    fields, skipped = [], []
    known_acts = set()
    for g in data["gigs"]:
        known_acts |= {tm.core(g["headliner"]), tm.norm(g["headliner"])}
    known_acts.discard("")
    for ev in events:
        f, why = event_to_fields(ev, now, frozenset(known_acts))
        if not f:
            skipped.append(f"{((ev.get('start') or {}).get('local') or '')[:10]} {((ev.get('name') or {}).get('text') or '')} – {why}")
            continue
        # A "new date coming soon" listing keeps a placeholder date: update a gig we have, never add one.
        if f["postponedNoDate"] and tm.find_match(data["gigs"], f) is None:
            skipped.append(f"{f['date']} {f['eventName']} – postponed, no new date yet")
            continue
        fields.append(f)
    return tm.merge(data, fields, today_d), skipped


def main():
    token = os.environ.get("EVENTBRITE_TOKEN", "").strip()
    if not token:
        raise SystemExit("EVENTBRITE_TOKEN is not set. Add it under the repo's Settings > Secrets > Actions.")
    with open(ORGANIZERS, encoding="utf-8") as fh:
        organizers = json.load(fh)["organizers"]
    with open(tm.DATA, encoding="utf-8") as fh:
        data = json.load(fh)
    events, missing = {}, []
    for org in organizers:
        evs = organizer_events(org["id"], token)
        if evs is None:
            missing.append(f"{org['name']} ({org['id']})")
            continue
        for ev in evs:
            events[ev.get("id")] = ev
    print(f"Eventbrite: {len(events)} upcoming events from {len(organizers) - len(missing)} organisers.")
    now = datetime.now(timezone.utc)
    report, skipped = merge_eventbrite(data, list(events.values()), now, datetime.now(ZoneInfo("Europe/Dublin")).date())
    extra = []
    if skipped:
        extra += [f"\n**Skipped: {len(skipped)}**"] + [f"- {x}" for x in skipped]
    if missing:
        extra += [f"\n**Organisers not found (check eventbrite_organizers.json): {len(missing)}**"] + [f"- {x}" for x in missing]
    tm.save_and_report(data, report, "Eventbrite", extra)


if __name__ == "__main__":
    sys.exit(main())
