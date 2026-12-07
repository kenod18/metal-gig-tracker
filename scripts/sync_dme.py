#!/usr/bin/env python3
"""Scheduled sync of data/gigs.json with DME Promotions' own event feed.

DME (dme-promotions.com) promotes most mid-size rock/metal shows in Dublin and some in
Belfast. Its website loads listings from a public JSON endpoint, so no browser or API key
is needed. The feed is undocumented: if its shape changes, this script stops with an error
rather than writing anything.

Uses the same merge rules as the Ticketmaster sync (see sync_ticketmaster.merge):
  * existing gigs get status, release date, support acts and a direct ticket link filled in;
    hand-set "Few left" / "Sold out" are never downgraded to "On sale"
  * new DME shows are added only when the headliner is tagged Hard rock / Metal
  * DME's events carry their Ticketmaster Discovery ID, so both syncs match the same gig
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import sync_ticketmaster as tm

FEED = "https://www.dme-promotions.com/__api/search/events"
PROMOTER_ID = 33
PAGE_SIZE = 100
METAL_GENRE = "hard rock / metal"

# ticketStatus codes seen in the feed: 1 = tickets available, 3 = sold out.
SOLD_OUT = 3
AVAILABLE = 1


def fetch_all():
    docs, page = [], 1
    while True:
        q = {"PromoterIds": PROMOTER_ID, "PageSize": PAGE_SIZE, "Page": page, "IncludePostponed": "true",
             "IncludeCancelled": "true", "Url": "/whats-on", "culture": "en-GB"}
        req = urllib.request.Request(FEED + "?" + urllib.parse.urlencode(q),
                                     headers={"User-Agent": "Mozilla/5.0 (gig-tracker sync)", "Accept": "application/json"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = json.load(r)
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 3:
                    raise SystemExit(f"DME feed unreachable: {e}")
                time.sleep(2 ** attempt + 1)
        if not isinstance(body, dict) or not isinstance(body.get("documents"), list) or body.get("hasError"):
            raise SystemExit("DME feed format changed (no 'documents' list) – nothing written.")
        docs += body["documents"]
        if len(body["documents"]) < PAGE_SIZE or len(docs) >= int(body.get("total") or 0):
            return docs
        page += 1


def ticket_status(doc, now):
    """Our status for a DME event, plus any status code we don't recognise."""
    alert = " ".join(str(doc.get(k) or "") for k in ("alertText", "eventListingText")).lower()
    if "cancel" in alert:
        return "Cancelled", None
    if "postpon" in alert:
        return "Postponed", None
    tickets = [t for t in doc.get("tickets") or [] if t.get("isVisible", True)]
    general = [t for t in tickets if t.get("typeId") == 2] or tickets
    codes = {t.get("ticketStatus") for t in general} or {doc.get("allTicketStatus")}
    starts = [tm.parse_iso(t.get("validFromUtc") or "") for t in general]
    starts = [s for s in starts if s]
    if codes == {SOLD_OUT}:
        return "Sold out", None
    if starts and min(starts) > now:
        return "Not on sale yet", None
    if AVAILABLE in codes:
        return "On sale", None
    return None, codes


def doc_to_fields(doc, now):
    lineup = sorted(doc.get("lineup") or [], key=lambda a: (not a.get("isPrimary"), a.get("rank") or 99))
    names = [a["name"] for a in lineup if a.get("name")]
    venue = doc.get("venue") or {}
    date = (doc.get("eventDate") or "")[:10]
    if not names or not date or not venue.get("name") or doc.get("isDeleted"):
        return None, None
    status, unknown = ticket_status(doc, now)
    general = [t for t in doc.get("tickets") or [] if t.get("typeId") == 2] or doc.get("tickets") or []
    url = next((t.get("ticketUrl") for t in general if t.get("ticketUrl")), None)
    if url:
        url = url.split("?")[0]  # drop affiliate tracking parameters
    starts = [tm.parse_iso(t.get("validFromUtc") or "") for t in general]
    starts = [s for s in starts if s]
    headliner_genres = [g.lower() for g in (lineup[0].get("genres") or [])]
    door = doc.get("doorTime") or ""
    fields = {
        "tmId": doc.get("ticketmasterDiscoveryId") or None,
        "date": date,
        "eventName": doc.get("name") or names[0],
        "headliner": names[0],
        "support": ", ".join(names[1:]) or None,
        "attractions": names,
        "venue": venue["name"],
        "city": venue.get("city") or "",
        "url": url,
        "status": status,
        "released": min(starts).date().isoformat() if starts else None,
        "price": None,  # the feed's prices are 0 / in GBP; leave prices to people
        "genre": None,  # DME only tags "Hard rock / Metal" – too coarse for our genre column
        "notes": "; ".join(x for x in (f"Doors {door}" if re.match(r"^\d\d:\d\d$", door) else None, "DME Promotions") if x),
        "isMetal": METAL_GENRE in headliner_genres,
    }
    return fields, unknown


def merge_dme(data, docs, now, today_d):
    fields, unknown, skipped = [], [], []
    for doc in docs:
        f, codes = doc_to_fields(doc, now)
        if not f:
            continue
        if codes:
            unknown.append(f"{f['date']} {f['headliner']}: ticket status code(s) {sorted(codes, key=str)}")
        # Non-metal DME shows (pop, indie...) may update a gig we already list, but are never added.
        if not f["isMetal"] and tm.find_match(data["gigs"], f) is None:
            skipped.append(f"{f['date']} {f['headliner']}")
            continue
        fields.append(f)
    report = tm.merge(data, fields, today_d)
    return report, unknown, skipped


def main():
    with open(tm.DATA, encoding="utf-8") as fh:
        data = json.load(fh)
    docs = fetch_all()
    print(f"DME feed returned {len(docs)} events.")
    now = datetime.now(timezone.utc)
    report, unknown, skipped = merge_dme(data, docs, now, datetime.now(ZoneInfo("Europe/Dublin")).date())
    extra = []
    if unknown:
        extra += [f"\n**Unrecognised DME ticket status (left unchanged): {len(unknown)}**"] + [f"- {x}" for x in unknown]
    if skipped:
        extra += [f"\n**Not added – not tagged Hard rock / Metal: {len(skipped)}**"] + [f"- {x}" for x in skipped]
    tm.save_and_report(data, report, "DME Promotions", extra)


if __name__ == "__main__":
    sys.exit(main())
