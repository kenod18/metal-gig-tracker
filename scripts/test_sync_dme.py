"""Offline tests for sync_dme.py, using documents shaped like the real DME feed."""
import io
import json
import os
import sys
import unittest
from datetime import date, datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_dme as dme  # noqa: E402

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 6)


def doc(name, d, venue, city, acts=None, status=1, on_sale="2026-11-01T10:00:00Z", genres=("Hard rock / Metal",),
        tm_id=None, door="19:00", alert=""):
    acts = acts or [name]
    return {
        "name": name, "eventDate": f"{d}T00:00:00Z", "doorTime": door, "isDeleted": False,
        "ticketmasterDiscoveryId": tm_id or f"TM-{name}", "allTicketStatus": status, "alertText": alert,
        "venue": {"name": venue, "city": city},
        "lineup": [{"name": a, "isPrimary": i == 0, "rank": i + 1, "genres": list(genres)} for i, a in enumerate(acts)],
        "tickets": [{"typeId": 2, "isVisible": True, "ticketStatus": status, "validFromUtc": on_sale,
                     "ticketUrl": f"https://www.ticketmaster.ie/{name.lower()}/event/ABC?brand=cce2&camefrom=X"}],
    }


def gig(d, headliner, venue, city, status=None, support=None, label="Ticketmaster search"):
    return {"date": d, "headliner": headliner, "venue": venue, "city": city, "priceFrom": None, "status": status,
            "ticketsReleased": None, "tickets": {"label": label, "url": "https://www.ticketmaster.ie/search?q=x"},
            "setlist": None, "support": support, "genre": "Thrash", "venueSize": "Club", "notes": "hand note"}


def data_with(*gigs):
    return {"updated": "2026-12-01", "sources": [], "gigs": list(gigs)}


class DmeTests(unittest.TestCase):
    def test_fills_status_support_and_direct_link_keeps_notes(self):
        data = data_with(gig("2027-02-18", "Napalm Death", "The Academy", "Dublin"))
        rep, unknown, _ = dme.merge_dme(data, [doc("Napalm Death", "2027-02-18", "The Academy", "Dublin",
                                                   acts=["Napalm Death", "Misery Index"])], NOW, TODAY)
        g = data["gigs"][0]
        self.assertEqual(g["status"], "On sale")
        self.assertEqual(g["support"], "Misery Index")
        self.assertEqual(g["tickets"]["url"], "https://www.ticketmaster.ie/napalm death/event/ABC")
        self.assertEqual(g["notes"], "hand note")
        self.assertEqual(g["tmId"], "TM-Napalm Death")
        self.assertEqual(unknown, [])

    def test_sold_out_and_manual_sold_out_kept(self):
        data = data_with(gig("2027-06-14", "Evanescence", "3Arena", "Dublin", status="On sale"),
                         gig("2027-01-07", "Black Veil Brides", "3Olympia Theatre", "Dublin", status="Sold out"))
        dme.merge_dme(data, [doc("Evanescence", "2027-06-14", "3Arena", "Dublin", status=3, genres=("Rock",)),
                             doc("Black Veil Brides", "2027-01-07", "3Olympia Theatre", "Dublin", status=1)], NOW, TODAY)
        by = {g["headliner"]: g for g in data["gigs"]}
        self.assertEqual(by["Evanescence"]["status"], "Sold out")  # non-metal tag still updates an existing gig
        self.assertEqual(by["Black Veil Brides"]["status"], "Sold out")

    def test_future_on_sale_date_means_not_on_sale_yet(self):
        data = data_with()
        dme.merge_dme(data, [doc("Kreator", "2027-06-15", "3Arena", "Dublin", acts=["Kreator", "Gwar"],
                                 on_sale="2026-12-07T10:00:00Z")], NOW, TODAY)
        g = data["gigs"][0]
        self.assertEqual(g["status"], "Not on sale yet")
        self.assertEqual(g["ticketsReleased"], "2026-12-07")

    def test_adds_new_metal_show_skips_non_metal(self):
        data = data_with()
        rep, _, skipped = dme.merge_dme(data, [
            doc("Castle Rat", "2027-05-24", "Dublin Academy", "Dublin", door="19:00"),
            doc("Nickelback", "2027-05-30", "3Arena", "Dublin", genres=("Rock", "Pop")),
        ], NOW, TODAY)
        self.assertEqual([g["headliner"] for g in data["gigs"]], ["Castle Rat"])
        self.assertEqual(data["gigs"][0]["notes"], "Doors 19:00; DME Promotions")
        self.assertEqual(data["gigs"][0]["added"], "2026-12-06")
        self.assertEqual(skipped, ["2027-05-30 Nickelback"])

    def test_matches_reordered_co_headliners_by_venue(self):
        data = data_with(gig("2027-01-26", "Whitechapel & Sylosis", "3Olympia Theatre", "Dublin", status="On sale"))
        rep, _, _ = dme.merge_dme(data, [doc("Sylosis & Whitechapel", "2027-01-26", "3Olympia Theatre", "Dublin",
                                             acts=["Sylosis & Whitechapel", "Sylosis", "Whitechapel"])], NOW, TODAY)
        self.assertEqual(len(data["gigs"]), 1)
        self.assertEqual(rep["added"], [])

    def test_unknown_status_code_reported_and_left_alone(self):
        data = data_with(gig("2027-03-09", "Megadeth", "The O2 Belfast", "Belfast", status=None))
        _, unknown, _ = dme.merge_dme(data, [doc("Megadeth", "2027-03-09", "The O2, Belfast", "Belfast", status=7)],
                                      NOW, TODAY)
        self.assertIsNone(data["gigs"][0]["status"])
        self.assertEqual(len(unknown), 1)

    def test_cancelled_alert(self):
        data = data_with(gig("2027-03-09", "Megadeth", "The O2 Belfast", "Belfast", status="On sale"))
        dme.merge_dme(data, [doc("Megadeth", "2027-03-09", "The O2, Belfast", "Belfast", alert="This show is cancelled")],
                      NOW, TODAY)
        self.assertEqual(data["gigs"][0]["status"], "Cancelled")

    def test_feed_format_change_aborts(self):
        fake = mock.MagicMock()
        fake.__enter__.return_value = io.BytesIO(json.dumps({"results": []}).encode())
        with mock.patch("urllib.request.urlopen", return_value=fake):
            with self.assertRaises(SystemExit):
                dme.fetch_all()


if __name__ == "__main__":
    unittest.main()
