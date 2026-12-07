#!/usr/bin/env python3
"""Scheduled sync of data/gigs.json with Dolans (Limerick) listings.

Dolans' website is Squarespace, which serves any page as JSON with ?format=json, so no browser
or key is needed. Dolans lists everything (comedy, pop, trad...) with no genre tags, so metal
shows are picked out by:
  * "presented by Bad Reputation" – Limerick's rock/metal promoter – minus EXCLUDE below, or
  * metal words / metal tribute targets in the title.
Ticket pages (Yapsody) give the price; "sold out" comes from Dolans' own title or the
"waiting list" notice on the ticket page (Yapsody's own availability flag is unreliable).

Same merge rules as the other syncs (see sync_ticketmaster.merge).
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import sync_ticketmaster as tm

LISTINGS = "https://www.dolans.ie/gigs-events-live-music-listings?format=json"
SITE = "https://www.dolans.ie"
UA = {"User-Agent": "Mozilla/5.0 (gig-tracker sync)"}
DUBLIN = ZoneInfo("Europe/Dublin")

METAL_WORDS = re.compile(
    r"\b(metal|doom|sludge|thrash|stoner|grind|death ?metal|black ?metal|metallica|sabbath|maiden|megadeth|"
    r"slayer|pantera|slipknot|motorhead|motörhead|thin (az )?lizzy|ac/?dc|judas priest|tool tribute)\b", re.I)
PROMOTER = re.compile(r"presented by bad reputation", re.I)
# Bad Reputation also promotes the odd non-metal act.
EXCLUDE = re.compile(r"\b(vnv nation)\b", re.I)


def get(url, as_json=False):
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            return json.loads(body) if as_json else body
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt + 1)


def fetch_listings():
    try:
        body = get(LISTINGS, as_json=True)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise SystemExit(f"Dolans listings unreachable or not JSON: {e}")
    items = body.get("upcoming") if isinstance(body, dict) else None
    if not isinstance(items, list) or (items and "startDate" not in items[0]):
        raise SystemExit("Dolans feed format changed (no 'upcoming' list with startDate) – nothing written.")
    return items


def is_metal(item):
    text = html.unescape(item.get("title") or "")
    body = re.sub(r"<[^>]+>", " ", html.unescape(item.get("body") or ""))
    if EXCLUDE.search(text):
        return False
    return bool(PROMOTER.search(text) or PROMOTER.search(body) or METAL_WORDS.search(text))


def split_title(title):
    """'Elder Druid + special guests Outback & Owl Crusher presented by Bad Reputation' -> (headliner, support, sold_out)."""
    t = html.unescape(title or "").strip()
    sold_out = bool(re.search(r"sold\s*out", t, re.I))
    t = re.sub(r"\s*[-–]?\s*sold\s*out!?", "", t, flags=re.I)
    t = re.sub(r"\s*[-–]?\s*(new date added|extra date added)!?", "", t, flags=re.I)
    t = PROMOTER.sub("", t).strip(" ,-–")
    support = None
    m = re.split(r"\s+\+\s+(?:special guests?|guests?|support from)?\s*", t, maxsplit=1, flags=re.I)
    if len(m) == 2:
        t, support = m[0].strip(), re.sub(r"\s+(&|and)\s+", ", ", m[1].strip(), flags=re.I) or None
    return t.strip(" ,"), support, sold_out


UNREADABLE = []  # ticket pages that couldn't be read this run (Yapsody may queue datacenter traffic)


def ticket_info(url):
    """(price in EUR or None, sold_out) from a Yapsody ticket page."""
    try:
        page = get(url)
    except Exception:
        UNREADABLE.append(url)
        return None, False
    if "ld+json" not in page:  # a waiting-room / queue page, not the event
        UNREADABLE.append(url)
        return None, False
    price = None
    for block in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for e in data if isinstance(data, list) else [data]:
            if "Event" in str(e.get("@type", "")):
                offers = e.get("offers") or []
                for o in offers if isinstance(offers, list) else [offers]:
                    try:
                        p = float(o.get("price"))
                    except (TypeError, ValueError):
                        continue
                    if o.get("priceCurrency") == "EUR" and p > 0:
                        price = p if price is None else min(price, p)
    sold_out = bool(re.search(r"join the waiting list", page, re.I))
    return price, sold_out


def item_to_fields(item, fetch_ticket=ticket_info):
    start = item.get("startDate")
    if not isinstance(start, (int, float)):
        return None
    date = datetime.fromtimestamp(start / 1000, tz=timezone.utc).astimezone(DUBLIN).date().isoformat()
    headliner, support, sold_out = split_title(item.get("title"))
    if not headliner:
        return None
    body = html.unescape(item.get("body") or "")
    links = re.findall(r'https?://[^"\'\s<>]*yapsody\.com/event/[^"\'\s<>]*', body)
    url = links[0] if links else (SITE + item["fullUrl"] if item.get("fullUrl") else None)
    price, page_sold_out = fetch_ticket(url) if links else (None, False)
    status = "Sold out" if (sold_out or page_sold_out) else ("On sale" if links else None)
    venue = (item.get("location") or {}).get("addressTitle") or "Dolans"
    return {
        "tmId": None,
        "date": date,
        "eventName": html.unescape(item.get("title") or ""),
        "headliner": headliner,
        "support": support,
        "attractions": [headliner] + (support.split(", ") if support else []),
        "venue": venue.strip(" ,"),
        "city": "Limerick",
        "url": url,
        "ticketLabel": "Dolans (Yapsody)" if links else "Dolans listing",
        "status": status,
        "released": None,
        "price": price,
        "genre": None,
        "notes": "Presented by Bad Reputation" if PROMOTER.search(item.get("title") or "") else None,
    }


def merge_dolans(data, items, today_d, fetch_ticket=ticket_info):
    picked = [i for i in items if is_metal(i)]
    fields = [f for f in (item_to_fields(i, fetch_ticket) for i in picked) if f]
    return tm.merge(data, fields, today_d), [f"{f['date']} {f['headliner']}" for f in fields]


def main():
    with open(tm.DATA, encoding="utf-8") as fh:
        data = json.load(fh)
    items = fetch_listings()
    print(f"Dolans listings: {len(items)} upcoming events.")
    report, picked = merge_dolans(data, items, datetime.now(DUBLIN).date())
    extra = [f"\n**Picked as metal/hard rock: {len(picked)}**"] + [f"- {x}" for x in picked]
    if UNREADABLE:
        extra += [f"\n**Ticket pages not readable from this server (no price / sold-out check): {len(UNREADABLE)}**"]
    tm.save_and_report(data, report, "Dolans (Limerick)", extra)


if __name__ == "__main__":
    sys.exit(main())
