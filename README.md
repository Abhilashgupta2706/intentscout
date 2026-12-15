# IntentScout

**New here and not technical? Read the [plain guide](docs/GUIDE.md).** It explains what this is, how to install it, how to use it and its limits, step by step.

Free, read-only helper for Claude. **Best today for remote and tech jobs; the other searches are experimental.** Say what you need in plain words; it searches free public sources and shows the newest matches first, each marked **Exact** or **Might be it**, with a short brief, a quote and reference links (the post, the poster's profile on the same site, and any links they wrote in the post). The brief uses only what the post itself says; nothing is looked up on other sites. **Exact** = the post clearly says what you asked for; **Might be it** = related, so check it yourself. IntentScout never opens the reference links or contacts anyone.

Start with one of these (or just type "help"):
- **Find clients**: "find clients for my web design studio" (experimental)
- **Find jobs**: "find jobs python remote"
- **Hire people**: "I need to hire a React developer" (experimental; it shows posts where people advertise their own availability)
- **Find software**: "is there invoice software" (experimental)

Free text works too; the phrases just make it faster. It is instructed never to post, comment, message, connect or log in, and its scripts never request LinkedIn, X or Indeed (blocked in code). No API keys or accounts needed (if `GITHUB_TOKEN` is set, it is sent to api.github.com only). Manual runs only.

## Token use
Scripts filter and cap results (about 30 short items) before the AI sees anything. For lower token use across all your projects, see [Lean Token](https://github.com/Abhilashgupta2706/lean-token-setup), a free Claude Code plugin by the same author. IntentScout works without it; it only tells you about it once at the start of a session.

## Install (Claude Code)
```
npx skills add Abhilashgupta2706/intentscout
```
or `/plugin marketplace add Abhilashgupta2706/intentscout` then `/plugin install intentscout`, or copy `skills/intentscout` into `~/.claude/skills/intentscout`. Commands: `/intentscout:find` and `/intentscout:help`. Or just type, for example: `find jobs python remote`. Needs Python 3.8+ (on Windows the command is `python` or `py`, not `python3`). On claude.ai the sandbox may block the sources.

## What it is not
Not a monitoring service: no alerts, no scheduling, no dashboards. Not LinkedIn or X coverage. Free public sources are thin, so some runs honestly say "nothing fresh found". It reports what it searched and what was skipped.

The skill writes only `candidates.json` in the folder you are working in (your search words and the ranked picks are passed as plain command flags, so there is no file-write prompt); delete it when done.

## Known limits
- Job sources are mostly remote and tech work. Local or trade work (electrician, welder, plumber) will rarely appear.
- Client finding is often noise, especially when Reddit is blocked.
- Reddit often blocks requests, so "Find clients" can end up with Hacker News only.
- Free sources are thin and can return nothing; the answer then says so and what was searched.
- Emails and phone numbers are removed by pattern matching, so some can slip through. Names, handles and other contact details (Telegram, Discord) are not removed, and hiring posts often contain them.
- "Hire people" shows people's own public availability posts. Contact someone only through the post's own channel. It is experimental.
- Results are not measured against a benchmark yet (v1.0.0 is a first public release, not a quality claim).
- English works best; common shorthand and a few Hindi-English words are understood.
- Not LinkedIn or X coverage, no alerts, no scheduling.

## Status
First public release (1.0.0). No preset has been measured with the test set in `tests/eval/` yet. **Jobs is the most useful.** Finding clients rarely turns up real buyer posts, and Reddit often blocks requests, which leaves Hacker News only. Hiring is thin. Sources: Hacker News (Algolia), GitHub repositories, Reddit RSS (often blocked), remote job feeds, company job boards (Greenhouse, Lever, Ashby; edit `data/ats_slugs.json` or `~/.intentscout/ats_slugs.json`).

## Your responsibilities
Follow each source's terms and privacy law for anything you do with results. See `skills/intentscout/references/safety.md`.

## Develop
From the repository root: `python3 -I -m unittest discover tests` (offline). Live check: `python3 skills/intentscout/scripts/run_search.py spec.json`. Quality check: `python3 tests/eval/precision.py labels.json`.
