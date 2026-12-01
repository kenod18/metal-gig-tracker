# Metal Gigs IE (Android)

A read-only Android app for the *Ireland Metal & Hard Rock Gig Tracker* Sheet.

- Every time you open the app (or pull down on the list), it downloads `data/gigs.json` from this repo.
- The last good copy is saved on the phone. If you're offline, you see that copy.
- The list has filters for city and genre, a search box, and grouping by month. Tap a gig for notes plus ticket and setlist links.
- A second tab lists the "Where to check" sources.

## Updating the gig list

1. Update the Claude Sheet as usual.
2. Ask Claude to export the Sheet to `data/gigs.json` and push it.
3. Open the app. It picks up the new list, usually within a few minutes of the push. No rebuild or reinstall is needed.

## Getting the app on your phone

When code changes are pushed to `main`, GitHub Actions builds the APK and attaches it to the **latest** release:

`https://github.com/<you>/<repo>/releases/download/latest/metal-gig-tracker.apk`

Open that link on your phone and install the APK. Allow "Install unknown apps" for your browser if Android asks. Every build is signed with the same key (`app/signing.keystore`), so a newer APK installs over the old one.

> The signing key lives in this repo, so it is only suitable for a personal, sideloaded app. Don't reuse it for anything on the Play Store.

## Building locally (optional)

Open the folder in Android Studio. Set `gigsUrl` in `gradle.properties` to your repo's raw `gigs.json` URL, then run.

## gigs.json format

```json
{
  "updated": "2026-12-01",
  "gigs": [
    {
      "date": "2027-03-14", "headliner": "Anthrax", "venue": "3Arena", "city": "Dublin",
      "priceFrom": 70.7, "status": "On sale", "ticketsReleased": "2026-11-27",
      "tickets": {"label": "Ticketmaster search", "url": "https://..."},
      "setlist": {"label": "Latest setlists", "url": "https://..."},
      "support": "Kerry King, Sacred Reich", "genre": "Thrash", "venueSize": "Arena", "notes": "..."
    }
  ],
  "sources": [{"name": "Stereoboard", "url": "https://www.stereoboard.com", "description": "..."}]
}
```

`status` is one of: On sale, Few left, Sold out, Not on sale yet, Unknown. "Days to go" isn't stored: the app works it out from today's date.
