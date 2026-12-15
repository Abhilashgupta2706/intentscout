# IntentScout

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/Abhilashgupta2706/intentscout/ci.yml?branch=main&label=CI)](https://github.com/Abhilashgupta2706/intentscout/actions/workflows/ci.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![Read-only](https://img.shields.io/badge/read--only-never%20posts-informational)

**New here and not technical? Read the [plain guide](docs/GUIDE.md).** It explains what this is, how to install it, how to use it and its limits, step by step.

Free, read-only helper for Claude. **Best today for remote and tech jobs; the other searches are experimental.** Say what you need in plain words; it searches free public sources and shows the newest matches first, each marked **Exact** or **Might be it**, with a short brief, a quote and reference links (the post, the poster's profile on the same site, and any links they wrote in the post). The brief uses only what the post itself says; nothing is looked up on other sites. **Exact** = the post clearly says what you asked for; **Might be it** = related, so check it yourself. IntentScout never opens the reference links or contacts anyone.

Start with one of these (or just type "help"):
- **Find public tenders** (UK only): "find government tenders for my web design studio". For companies that sell to governments. It is not general client finding: clients come back as a headline feature when a free source with real buyers exists. Typing "find clients" still runs, but it mostly returns job seekers and chatter, and says so.
- **Find jobs**: "find jobs python remote"
- **Hire people**: "I need to hire a React developer" (experimental; it shows posts where people advertise their own availability)
- **Find software**: "is there invoice software" (experimental)

Free text works too; the phrases just make it faster. **Worldwide by default.** Name a place and it follows: "find jobs in India" lists posts that mention India first, "find clients outside India" drops posts that mention it, and the "Reading this as" line shows what it understood. It is instructed never to post, comment, message, connect or log in, and its scripts never request LinkedIn, X or Indeed (blocked in code). No API keys or accounts needed (if `GITHUB_TOKEN` is set, it is sent to api.github.com only). Manual runs only.

## Token use
Scripts filter and cap results (about 30 short items) before the AI sees anything. For lower token use across all your projects, see [Lean Token](https://github.com/Abhilashgupta2706/lean-token-setup), a free Claude Code plugin by the same author. IntentScout works without it; it only tells you about it once at the start of a session.

## Install (Claude Code)
```
npx skills add Abhilashgupta2706/intentscout
```
or `/plugin marketplace add Abhilashgupta2706/intentscout` then `/plugin install intentscout`, or copy `skills/intentscout` into `~/.claude/skills/intentscout`. Commands: `/intentscout:find` and `/intentscout:help`. Or just type, for example: `find jobs python remote`. Needs Python 3.8+ (on Windows the command is `python` or `py`, not `python3`). **Claude.ai chat:** run `python tools/build_skill_zip.py`, upload the zip in Settings > Capabilities > Skills, and allow the source websites for code execution; by default the chat blocks them, and IntentScout then says "No website could be reached from here" instead of showing empty results. Steps: [docs/GUIDE.md](docs/GUIDE.md), "Using it in Claude.ai chat". Not yet confirmed by a live test in a signed-in account.

## What it is not
Not a monitoring service: no alerts, no scheduling, no dashboards. Not LinkedIn or X coverage. Free public sources are thin, so some runs honestly say "nothing fresh found". It reports what it searched and what was skipped.

The skill writes only `candidates-NNNN.json` (a different number each search) in the folder you are working in (your search words and the ranked picks are passed as plain command flags, so there is no file-write prompt); delete it when done.

## Known limits
- Job sources are mostly remote and tech work. Local or trade work (electrician, welder, plumber) will rarely appear.
- **Client finding is not a headline feature in 1.0.** It does not work well enough to promise. Reddit, where buyers post, blocks automated reads, so it relies on Hacker News plus **UK public tenders** (formal bids with deadlines, from organisations, UK only; there is no free tender source for other places, and it says so).
- Places are matched as words in the post text because free sources have no location field, so a post that never names its place can still be local.
- Free sources are thin and can return nothing; the answer then says so and what was searched.
- Emails and phone numbers are removed by pattern matching, so some can slip through. Names, handles and other contact details (Telegram, Discord) are not removed, and hiring posts often contain them.
- "Hire people" shows people's own public availability posts. Contact someone only through the post's own channel. It is experimental.
- Results are not measured against a benchmark yet (v1.0.0 is a first public release, not a quality claim).
- English works best; common shorthand and a few Hindi-English words are understood.
- Not LinkedIn or X coverage, no alerts, no scheduling.

## Status
First public release (1.0.0). No preset has been measured with the test set in `tests/eval/` yet. **Jobs is the most useful.** Finding clients rarely turns up real buyer posts, and Reddit often blocks requests, which leaves Hacker News only. Hiring is thin. Sources: Hacker News (Algolia), GitHub repositories, Reddit RSS (often blocked), remote job feeds, company job boards (Greenhouse, Lever, Ashby; edit `data/ats_slugs.json` or `~/.intentscout/ats_slugs.json`), **UK Contracts Finder** (Find clients), **Stack Exchange Software Recommendations** (Find software), **Mastodon hashtags** (#getfedihired, #forhire, #lookingforwork; Hire people), and **your own RSS/Atom feeds**.

## Sources added in 1.1 (read this before relying on them)
- **UK Contracts Finder** (open API, no key). Public tenders are formal bids from organisations, with paperwork and a closing date; many are too big for one person. Each shows the buyer, value, whether it is open to small businesses, and when it closes. Closed tenders are dropped and the buyer's contact person is never read. Contains public sector information licensed under the Open Government Licence v3.0. Rate limit: the service asks you to wait 5 minutes after a 403.
- **Stack Exchange Software Recommendations** (public API, no key; 300 requests a day per internet address, `STACKEXCHANGE_KEY` is an optional free key). Posts are CC BY-SA; every link goes to the original and its author. It stops at once when the API says to back off. Low volume: a few new questions a week.
- **Mastodon hashtags** on mastodon.social (public tag pages; its keyword search needs a login, so only tags are used). Bots, replies, boosts, non-public posts and accounts that opted out of search indexing are skipped. Hire people only.
- **Your own feeds**: `--sources "own_feed:https://example.com/feed.xml"`, or one address per line in `~/.intentscout/feeds.txt`. https only, the site's robots.txt is obeyed, no logins. This is how you cover a forum or blog the built-in sources do not reach.
- **Health check**: `python skills/intentscout/scripts/doctor.py` makes one small request per source and prints OK, EMPTY, SCHEMA-CHANGED or BLOCKED. A source that finds nothing three runs in a row is flagged in the results too.
- Not included, on purpose: Bluesky (search now needs a login), Reddit workarounds, EU TED tenders and extra job boards (planned for 1.2).

## Your responsibilities
Follow each source's terms and privacy law for anything you do with results. See `skills/intentscout/references/safety.md`.

## Develop
From the repository root: `python3 -I -m unittest discover tests` (offline). Live check: `python3 skills/intentscout/scripts/doctor.py`. Quality check: `python3 tests/eval/precision.py labels.json`.

## Contributing
Pull requests are welcome; CI runs the offline tests on Linux, Windows and macOS. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Security or privacy problems: [SECURITY.md](SECURITY.md). Working with an AI assistant? Point it at [AGENTS.md](AGENTS.md).

## Maintainer
[Abhilash Gupta](https://github.com/Abhilashgupta2706). If this helps you, a star helps others find it.

## License
[MIT](LICENSE)
