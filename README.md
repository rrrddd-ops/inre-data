# inre-data

Open data feeds for **InRe**, a non-commercial study app for international relations and economics by Bivaet Software.

| File | What it is | How it is updated |
| --- | --- | --- |
| `events.json` | Upcoming international summits and conferences shown in the app and on the site | Curated by hand; finished events are removed automatically every day |
| `youth.json` | Flagship international programmes for ages 16–20 (forums, exchanges, camps, competitions) | Curated by hand from official sites |
| `youth-feed.json` | New calls for conferences and exchanges, plus the Eurodesk programme catalogue | Automatically, every day |
| `volunteering.json` | Open volunteering calls for students | Automatically, every day |
| `volunteer-platforms.json` | Permanent volunteering programmes | Curated by hand from official sites |
| `world.json` | Headlines of major world events (Russian and English) and a two-day log of events by category | Automatically, every 2 hours |

The daily job is `.github/workflows/update.yml`, which runs `scripts/update.py` (Python standard library only). World events are refreshed by `.github/workflows/world.yml`, which runs `scripts/world.py`.

## Sources of the automatic feeds

- [Opportunity Desk](https://opportunitydesk.org)
- [Opportunities for Youth](https://opportunitiesforyouth.org)
- [OYA Opportunities](https://oyaop.com)
- [Eurodesk Programme Database](https://programmes.eurodesk.eu)
- World events: Wikipedia, [In the news](https://en.wikipedia.org/wiki/Template:In_the_news), [Portal:Current events](https://en.wikipedia.org/wiki/Portal:Current_events) and the Russian main page «Текущие события». Text is abridged and licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); every log item links to the cited news source.

Only titles, short summaries, deadlines and links to the original pages are stored. Deadlines and age limits are extracted automatically and can be wrong: always check the official page before applying. All rights to the original texts belong to their publishers.

Contact: bivaetsoftware@protonmail.com
