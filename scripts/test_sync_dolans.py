"""Offline tests for sync_dolans.py, with items shaped like Dolans' real Squarespace JSON."""
import os
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_dolans as dol  # noqa: E402

TODAY = date(2026, 12, 6)


def item(title, d, venue="Dolans Warehouse", hour=21, yapsody=True, body_extra=""):
    ms = int(datetime(*map(int, d.split("-")), hour, 0, tzinfo=timezone.utc).timestamp() * 1000)
    link = f'<a href="https://dolans.yapsody.com/event/index/1/{title[:5]}">Tickets</a>' if yapsody else ""
    return {"title": title, "startDate": ms, "body": f"<p>{body_extra}</p>{link}", "fullUrl": "/gigs/x",
            "location": {"addressTitle": venue}}


def fake_ticket(price=17.0, sold=False):
    return lambda url: (price, sold)


def gig(d, headliner, venue, status=None):
    return {"date": d, "headliner": headliner, "venue": venue, "city": "Limerick", "priceFrom": None,
            "status": status, "ticketsReleased": None, "tickets": {"label": "Dolans (Yapsody)", "url": "x"},
            "setlist": None, "support": None, "genre": "Thrash", "venueSize": "Club", "notes": "hand note"}


class DolansTests(unittest.TestCase):
    def test_picks_metal_only(self):
        items = [item("Elder Druid + special guests Outback &amp; Owl Crusher presented by Bad Reputation", "2027-01-07"),
                 item("VNV Nation presented by Bad Reputation", "2027-01-30"),
                 item("Craic Sabbath", "2026-12-19"),
                 item("David O'Doherty (comedy)", "2027-01-07"),
                 item("Paddy Young", "2027-01-08", body_extra="A night with Bad Reputation? no – presented by Bad Reputation")]
        picked = [i["title"] for i in items if dol.is_metal(i)]
        self.assertEqual(len(picked), 3)
        self.assertNotIn("VNV Nation presented by Bad Reputation", picked)

    def test_split_title(self):
        self.assertEqual(dol.split_title("Elder Druid + special guests Outback &amp; Owl Crusher presented by Bad Reputation"),
                         ("Elder Druid", "Outback, Owl Crusher", False))
        self.assertEqual(dol.split_title("Madra Salach-sold out"), ("Madra Salach", None, True))
        self.assertEqual(dol.split_title("1986 + guests Indominus and Molarbear presented by Bad Reputation"),
                         ("1986", "Indominus, Molarbear", False))

    def test_adds_new_with_price_and_status(self):
        data = {"updated": "x", "sources": [], "gigs": []}
        rep, picked = dol.merge_dolans(data, [item("Slomosa presented by Bad Reputation", "2027-04-08")], TODAY,
                                       fetch_ticket=fake_ticket(25.0))
        g = data["gigs"][0]
        self.assertEqual((g["headliner"], g["city"], g["status"], g["priceFrom"]), ("Slomosa", "Limerick", "On sale", 25.0))
        self.assertEqual(g["tickets"]["label"], "Dolans (Yapsody)")
        self.assertEqual(g["notes"], "Presented by Bad Reputation")

    def test_matches_existing_tribute_by_core_name(self):
        data = {"updated": "x", "sources": [], "gigs": [gig("2026-12-26", "Whiplash (Metallica tribute)", "Dolans Warehouse")]}
        rep, _ = dol.merge_dolans(data, [item("Whiplash, Tribute to Metallica, presented by Bad Reputation", "2026-12-26")],
                                  TODAY, fetch_ticket=fake_ticket(17.0))
        self.assertEqual(len(data["gigs"]), 1)
        g = data["gigs"][0]
        self.assertEqual((g["status"], g["priceFrom"], g["notes"]), ("On sale", 17.0, "hand note"))

    def test_waiting_list_means_sold_out(self):
        data = {"updated": "x", "sources": [], "gigs": []}
        dol.merge_dolans(data, [item("Thin Az Lizzy", "2027-01-02")], TODAY, fetch_ticket=fake_ticket(None, sold=True))
        self.assertEqual(data["gigs"][0]["status"], "Sold out")

    def test_late_show_keeps_irish_date(self):
        data = {"updated": "x", "sources": [], "gigs": []}
        dol.merge_dolans(data, [item("Slipknowt presented by Bad Reputation", "2027-04-10", hour=23)], TODAY,
                         fetch_ticket=fake_ticket())
        self.assertEqual(data["gigs"][0]["date"], "2027-04-11")  # 23:00 UTC = 00:00 Irish summer time


if __name__ == "__main__":
    unittest.main()
