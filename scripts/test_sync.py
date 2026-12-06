"""Offline tests for the merge logic in sync_ticketmaster.py (no API key needed)."""
import json
import os
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_ticketmaster as s  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 1)


def tm_event(id_, name, d, venue, city, attractions=(), code="onsale", sale="2026-06-01T09:00:00Z",
             prices=None, genre="Metal", sub="Heavy Metal"):
    return {
        "id": id_, "name": name, "url": f"https://www.ticketmaster.ie/event/{id_}",
        "dates": {"start": {"localDate": d}, "status": {"code": code}},
        "sales": {"public": {"startDateTime": sale}},
        "priceRanges": prices or [],
        "classifications": [{"genre": {"name": genre}, "subGenre": {"name": sub}}],
        "_embedded": {"venues": [{"name": venue, "city": {"name": city}}],
                      "attractions": [{"name": a} for a in attractions]},
    }


def base_data():
    return {"updated": "2026-11-20", "sources": [], "gigs": [
        {"date": "2027-03-14", "headliner": "Anthrax", "venue": "3Arena", "city": "Dublin", "priceFrom": 70.7,
         "status": "Not on sale yet", "ticketsReleased": "2026-11-27",
         "tickets": {"label": "Ticketmaster search", "url": "https://www.ticketmaster.ie/search?q=Anthrax"},
         "setlist": None, "support": "Kerry King", "genre": "Thrash", "venueSize": "Arena", "notes": "hand note"},
        {"date": "2026-12-02", "headliner": "The Darkness", "venue": "Savoy", "city": "Cork", "priceFrom": None,
         "status": "Few left", "ticketsReleased": None,
         "tickets": {"label": "MCD", "url": "https://www.mcd.ie/artists/the-darkness"},
         "setlist": None, "support": None, "genre": "Hard rock", "venueSize": "Theatre/Hall", "notes": None},
        {"date": "2026-08-01", "headliner": "Old Gig", "venue": "Opium", "city": "Dublin", "priceFrom": None,
         "status": "Unknown", "ticketsReleased": None, "tickets": None, "setlist": None, "support": None,
         "genre": None, "venueSize": None, "notes": None},
    ]}


def run(data, events):
    fields = [f for f in (s.event_to_fields(e, NOW) for e in events) if f]
    return s.merge(data, fields, TODAY)


class MergeTests(unittest.TestCase):
    def test_updates_existing_and_keeps_hand_fields(self):
        data = base_data()
        rep = run(data, [tm_event("A1", "Anthrax", "2027-03-14", "3Arena", "Dublin", ["Anthrax", "Kerry King"],
                                  sub="Thrash Metal")])
        g = next(g for g in data["gigs"] if g["headliner"] == "Anthrax")
        self.assertEqual(g["status"], "On sale")
        self.assertEqual(g["statusChanged"], "2026-12-01")
        self.assertEqual(g["tmId"], "A1")
        self.assertEqual(g["tickets"]["label"], "Buy (Ticketmaster)")
        self.assertEqual(g["notes"], "hand note")
        self.assertEqual(g["support"], "Kerry King")
        self.assertEqual(rep["added"], [])

    def test_manual_few_left_not_overwritten_and_curated_link_kept(self):
        data = base_data()
        run(data, [tm_event("D1", "The Darkness", "2026-12-02", "Cork Savoy", "Cork", ["The Darkness"],
                            prices=[{"currency": "EUR", "min": 45.5}])])
        g = next(g for g in data["gigs"] if g["headliner"] == "The Darkness")
        self.assertEqual(g["status"], "Few left")
        self.assertEqual(g["tickets"]["label"], "MCD")
        self.assertEqual(g["priceFrom"], 45.5)

    def test_adds_new_gig_with_genre_and_venue_size(self):
        data = base_data()
        rep = run(data, [tm_event("N1", "Gojira", "2027-05-01", "3Arena", "Dublin", ["Gojira", "Mastodon"],
                                  sale="2027-01-10T10:00:00Z", prices=[{"currency": "EUR", "min": 65}],
                                  sub="Progressive Metal")])
        g = next(g for g in data["gigs"] if g["headliner"] == "Gojira")
        self.assertEqual(len(rep["added"]), 1)
        self.assertEqual(g["status"], "Not on sale yet")
        self.assertEqual(g["support"], "Mastodon")
        self.assertEqual(g["genre"], "Prog")
        self.assertEqual(g["venueSize"], "Arena")
        self.assertEqual(g["added"], "2026-12-01")
        self.assertEqual(g["priceFrom"], 65.0)

    def test_skips_addons_past_and_duplicates(self):
        data = base_data()
        rep = run(data, [
            tm_event("V1", "Gojira - VIP Package", "2027-05-01", "3Arena", "Dublin", ["Gojira"]),
            tm_event("P1", "Some Band", "2026-11-01", "Opium", "Dublin", ["Some Band"]),
            tm_event("G1", "Gojira", "2027-05-01", "3Arena", "Dublin", ["Gojira"]),
            tm_event("G2", "Gojira", "2027-05-01", "3Arena", "Dublin", ["Gojira"]),
        ])
        self.assertEqual(len(rep["added"]), 1)

    def test_keeps_tribute_acts_and_labels_them(self):
        data = base_data()
        rep = run(data, [tm_event("T1", "Iron Maiden Tribute Night", "2027-02-01", "Opium", "Dublin", ["Maiden UK"])])
        self.assertEqual(len(rep["added"]), 1)
        g = next(g for g in data["gigs"] if g.get("tmId") == "T1")
        self.assertEqual(g["headliner"], "Maiden UK (tribute)")
        self.assertEqual(g["notes"], "Tribute act")
        self.assertIsNone(g["setlist"])

    def test_prunes_old_and_sorts(self):
        data = base_data()
        rep = run(data, [])
        self.assertEqual(rep["pruned"], ["2026-08-01 Old Gig"])
        dates = [g["date"] for g in data["gigs"]]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(data["updated"], "2026-12-01")

    def test_cancelled_existing_is_flagged(self):
        data = base_data()
        run(data, [tm_event("A1", "Anthrax", "2027-03-14", "3Arena", "Dublin", ["Anthrax"], code="cancelled")])
        g = next(g for g in data["gigs"] if g["headliner"] == "Anthrax")
        self.assertEqual(g["status"], "Cancelled")

    def test_unknown_status_stays_blank(self):
        data = base_data()
        data["gigs"][0]["status"] = "Unknown"  # legacy value on Anthrax
        run(data, [
            tm_event("O1", "Some Band", "2027-02-01", "Opium", "Dublin", ["Some Band"], code="offsale"),
            tm_event("A1", "Anthrax", "2027-03-14", "3Arena", "Dublin", ["Anthrax"], code="offsale",
                     sale=None),
        ])
        new = next(g for g in data["gigs"] if g["headliner"] == "Some Band")
        self.assertIsNone(new["status"])
        anthrax = next(g for g in data["gigs"] if g["headliner"] == "Anthrax")
        self.assertIsNone(anthrax["status"])

    def test_dump_round_trips_real_file(self):
        with open(s.DATA, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(json.loads(s.dump(data)), data)


if __name__ == "__main__":
    unittest.main()
