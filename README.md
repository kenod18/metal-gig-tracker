# Metal Gigs IE (Android)

A read-only Android app listing metal and hard rock gigs across Ireland and Belfast. `data/gigs.json` is the master list. The old *Ireland Metal & Hard Rock Gig Tracker* Claude Sheet is no longer maintained.

- Every time you open the app (or pull down on the list), it downloads `data/gigs.json` from this repo.
- The last good copy is saved on the phone. If you're offline, you see that copy.
- The list has filters for city and genre, a search box, and grouping by month. Tap a gig for notes plus ticket and setlist links, **Add to calendar** (timed from the door time when known, otherwise all day) and **Share**.
- A second tab lists the "Where to check" sources.
- **New-gig notifications:** every 3 hours or so, a background check downloads the list and posts one notification for any gigs added since the last check, for example "3 new gigs". Android picks the exact time to save battery. Status changes don't trigger a notification. The first check after installing only records the current list, and gigs you've already seen in the open app aren't announced. Turn the notifications off in Android's app settings under *New gigs*.

## Keeping the gig list up to date

`data/gigs.json` is the master list.

- **Sync, twice daily plus backups:** the main runs are at 05:30 and 10:30 UTC (06:30 and 11:30 Irish summer time), so the second run catches the usual 10:00 on-sales. Backup runs at 07:30 and 13:30 UTC cover GitHub delaying or skipping a scheduled run. A run with nothing new makes no commit. [sync-gigs.yml](.github/workflows/sync-gigs.yml) runs four scripts on GitHub's servers, so no PC needs to be on. Each runs separately: if one source fails, the others are still saved, and the run is marked as failed so you notice.
  - [scripts/sync_dme.py](scripts/sync_dme.py) reads DME Promotions' public event feed. It needs no key.
  - [scripts/sync_dolans.py](scripts/sync_dolans.py) reads Dolans' (Limerick) listings as JSON. It needs no key. It takes shows "presented by Bad Reputation" plus metal titles and tributes, and gets prices from the ticket pages.
  - [scripts/sync_eventbrite.py](scripts/sync_eventbrite.py) uses Eventbrite's official API. It needs the `EVENTBRITE_TOKEN` secret. It follows the promoters listed in [eventbrite_organizers.json](scripts/eventbrite_organizers.json); add a new promoter there.
  - [scripts/sync_ticketmaster.py](scripts/sync_ticketmaster.py) is skipped until the `TICKETMASTER_API_KEY` secret is added.

  All four follow these rules:
  - **Adds:** new metal and hard rock gigs in Ireland and Belfast, tribute acts included (labelled "(tribute)"). They show a **NEW** badge in the app for a week.
  - **Updates:** ticket status, release date and a missing price. Gigs that just went on sale show **NOW ON SALE** for a week. Cancelled and postponed shows are flagged.
  - **Keeps:** hand-written notes, support acts, genres and curated links. A "Few left" or "Sold out" status set by hand is never overwritten with "On sale".
  - **Prunes:** gigs more than 60 days in the past.
  - **Can't see:** Eventbrite promoters not in the list, the Metal Warfare forum, Cork and Galway venue listings, Skiddle and WeGotTickets. Add those gigs by editing `gigs.json` directly, or ask Claude.
- **On-time trigger:** GitHub often starts scheduled runs many hours late, so cron-job.org starts the sync at 05:30 and 10:30 Irish time by calling GitHub's `workflow_dispatch` API (`POST https://api.github.com/repos/<owner>/<repo>/actions/workflows/sync-gigs.yml/dispatches`, body `{"ref":"main"}`). It uses a fine-grained token limited to this repo with *Actions: read and write*, which is stored only in cron-job.org. When the token expires, make a new one and paste it into both cron-job.org jobs. The GitHub schedule above stays on as a backup.
- **Manual run:** Actions → *Sync gigs (DME, Dolans, Eventbrite, Ticketmaster)* → *Run workflow*.
- **Stale warning:** the app's header turns red ("list is N days old") if the list hasn't synced for more than 3 days.

No rebuild is needed for data changes: the app downloads the list every time it opens.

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
