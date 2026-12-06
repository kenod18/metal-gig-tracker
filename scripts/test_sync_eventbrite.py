"""Offline tests for sync_eventbrite.py, with events shaped like Eventbrite API v3 responses."""
import io
import json
import os
import sys
import unittest
from datetime import date, datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_eventbrite as eb  # noqa: E402

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 6)


def ev(name, d, venue="Voodoo", city="Belfast", sold=False, avail=True, sales_start="2026-10-01T09:00:00Z",
       currency="GBP", price="15.00", status="live", sub="Metal", summary="", address=""):
    return {"id": name, "name": {"text": name}, "summary": summary, "status": status,
            "url": f"https://www.eventbrite.co.uk/e/{name[:6]}-tickets-1?aff=x", "start": {"local": f"{d}T19:00:00"},
            "venue": {"name": venue, "address": {"city": city, "localized_address_display": address}},
            "subcategory": {"name": sub},
            "ticket_availability": {"is_sold_out": sold, "has_available_tickets": avail,
                                    "start_sales_date": {"utc": sales_start},
                                    "minimum_ticket_price": {"currency": currency, "major_value": price,
                                                             "display": ("£" if currency == "GBP" else "€") + price}}}


def gig(d, headliner, venue, city, status=None):
    return {"date": d, "headliner": headliner, "venue": venue, "city": city, "priceFrom": None, "status": status,
            "ticketsReleased": None, "tickets": {"label": "Eventbrite", "url": "x"}, "setlist": None,
            "support": None, "genre": "Death/Black/Grind", "venueSize": "Club", "notes": "hand note"}


def data_with(*g):
    return {"updated": "x", "sources": [], "gigs": list(g)}


class EventbriteTests(unittest.TestCase):
    def test_clean_name(self):
        self.assertEqual(eb.clean_name("TRIVAX - FIRE OVER EIRÉ TOUR - VOODOO BELFAST"), ("TRIVAX", None))
        self.assertEqual(eb.clean_name("Gun Ghaol - With Support From Tide 7 & Evoke"), ("Gun Ghaol", "Tide 7, Evoke"))
        self.assertEqual(eb.clean_name("Contention (US) / Crowquill (UK)  / Bad Dose  @ The Kino, Cork"),
                         ("Contention (US)", "Crowquill (UK), Bad Dose"))
        self.assertEqual(eb.clean_name("Discharge at Ulster Sports Club Belfast 5/3/27"), ("Discharge", None))

    def test_updates_existing_status_and_keeps_notes(self):
        data = data_with(gig("2027-05-08", "Trivax", "Voodoo", "Belfast"))
        eb.merge_eventbrite(data, [ev("TRIVAX - FIRE OVER EIRÉ TOUR - VOODOO BELFAST", "2027-05-08", sold=True)], NOW, TODAY)
        self.assertEqual(len(data["gigs"]), 1)
        self.assertEqual((data["gigs"][0]["status"], data["gigs"][0]["notes"]), ("Sold out", "hand note"))

    def test_new_euro_show_gets_price_gbp_goes_to_notes(self):
        data = data_with()
        eb.merge_eventbrite(data, [ev("Trivax - Fibber Magees", "2027-05-07", venue="Fibber Magees", city="Dublin 1",
                                      currency="EUR", price="15.00"),
                                   ev("Gun Ghaol - With Support From Tide 7 & Evoke", "2027-03-04")], NOW, TODAY)
        by = {g["city"]: g for g in data["gigs"]}
        self.assertEqual((by["Dublin"]["priceFrom"], by["Dublin"]["tickets"]["label"]), (15.0, "Eventbrite"))
        self.assertEqual(by["Dublin"]["tickets"]["url"], "https://www.eventbrite.co.uk/e/Trivax-tickets-1")
        self.assertEqual((by["Belfast"]["priceFrom"], by["Belfast"]["notes"]), (None, "From £15.00"))
        self.assertEqual(by["Belfast"]["support"], "Tide 7, Evoke")

    def test_skips_non_metal_talks_and_dateless_postponements(self):
        data = data_with(gig("2027-03-07", "Gun Ghaol", "Fibber Magees", "Dublin"))
        rep, skipped = eb.merge_eventbrite(data, [
            ev("Look Who's Talking Megadeth!", "2027-03-08"),
            ev("Emo Nite! at The Parlour Belfast", "2026-12-31", sub="Alternative"),
            ev("Venom Inc at The Deers Head Belfast - New date coming soon", "2027-01-29"),
            ev("Discharge at Ulster Sports Club Belfast 5/3/27", "2027-03-05", sub="Punk/Hardcore"),
            ev("A Tribute to Kings Of Leon & The Strokes Belfast 3rd April 2027.", "2027-04-03", sub="Rock"),
            ev("Gun Ghaol – Fred Zeppelins, Cork", "2027-03-05", city="Cork", sub=""),  # known act, no genre
        ], NOW, TODAY)
        self.assertEqual([(g["headliner"], g["city"]) for g in data["gigs"]], [("Gun Ghaol", "Cork"), ("Gun Ghaol", "Dublin")])
        self.assertEqual(len(skipped), 5)

    def test_known_act_counts_whatever_eventbrite_tags_it(self):
        data = data_with(gig("2027-05-07", "Trivax", "Fibber Magees", "Dublin"))
        eb.merge_eventbrite(data, [ev("TRIVAX - FIRE OVER EIRÉ TOUR - KINOS, CORK", "2027-05-06", venue="Kino Events House",
                                      city="Kino", address="Kino Events House, 22 Washington Street West, Cork",
                                      sub="Electronic")], NOW, TODAY)
        self.assertEqual([(g["headliner"], g["city"]) for g in data["gigs"]], [("TRIVAX", "Cork"), ("Trivax", "Dublin")])

    def test_metal_tribute_targets_accepted(self):
        data = data_with()
        _, skipped = eb.merge_eventbrite(data, [
            ev("Motörwrecked - The UK's most authentic sounding tribute to Motörhead!", "2027-04-30", sub="Rock"),
            ev("Linkin Cork! Ireland's tribute to Linkin Park", "2027-01-23", city="Cork", sub="Rock"),
            ev("GREEN WEEK – The Irish Tribute to Green Day!", "2027-01-22", sub="Rock"),
        ], NOW, TODAY)
        self.assertEqual(len(data["gigs"]), 2)
        self.assertEqual(len(skipped), 1)

    def test_city_from_address_not_city_field(self):
        data = data_with(gig("2027-02-20", "The Grudge (Tool tribute)", "Kino", "Cork"))
        rep, _ = eb.merge_eventbrite(data, [ev("The Grudge (Tool Tribute) / 13th Step (A perfect Circle Tribute) @ The Kino",
                                               "2027-02-20", venue="Kino Events House", city="Kino",
                                               address="22 Washington Street West, Cork", sub="Rock")], NOW, TODAY)
        self.assertEqual(len(data["gigs"]), 1)  # matched, not duplicated
        self.assertEqual(rep["added"], [])

    def test_not_on_sale_yet_and_cancelled(self):
        data = data_with(gig("2027-03-26", "Underdark", "The Deer's Head", "Belfast", status="On sale"))
        eb.merge_eventbrite(data, [
            ev("Underdark / Tyrannus / Sacred Noose - Belfast", "2027-03-26", venue="The Deer's Head", status="canceled"),
            ev("Incision: Metal & Hardcore Fest", "2027-05-22", venue="Kino Events House", city="Cork",
               sales_start="2027-01-10T10:00:00Z", avail=False),
        ], NOW, TODAY)
        by = {g["headliner"]: g for g in data["gigs"]}
        self.assertEqual(by["Underdark"]["status"], "Cancelled")
        self.assertEqual((by["Incision: Metal & Hardcore Fest"]["status"], by["Incision: Metal & Hardcore Fest"]["ticketsReleased"]),
                         ("Not on sale yet", "2027-01-10"))

    def test_bad_token_stops_with_clear_message(self):
        err = eb.urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"{}"))
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(SystemExit) as cm:
                eb.organizer_events("1", "bad")
        self.assertIn("token", str(cm.exception))

    def test_pagination_follows_continuation(self):
        pages = [{"events": [{"id": "a"}], "pagination": {"has_more_items": True, "continuation": "c2"}},
                 {"events": [{"id": "b"}], "pagination": {"has_more_items": False}},
                 {"events": [], "pagination": {}}]
        with mock.patch.object(eb, "api_get", side_effect=pages):
            self.assertEqual([e["id"] for e in eb.organizer_events("1", "t")], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
