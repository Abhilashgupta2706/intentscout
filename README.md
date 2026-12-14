# IntentScout

Free, read-only helper for Claude. Say what you need in plain words; it searches free public sources and shows the newest matches first, each marked **Exact** or **Might be it**, with a quote and a link.

Start with one of these (or just type "help"):
- **Find clients**: "find clients for my web design studio" (experimental)
- **Find jobs**: "find jobs python remote"
- **Hire people**: "I need to hire a React developer" (experimental)
- **Find software**: "is there invoice software" (experimental)

Free text works too; the phrases just make it faster. It never posts, comments, messages, connects or logs in, and never visits LinkedIn, X or Indeed. No API keys or accounts needed (if `GITHUB_TOKEN` is set, it is sent to api.github.com only). Manual runs only.

## Install (Claude Code)
```
npx skills add Abhilashgupta2706/intentscout
```
or `/plugin marketplace add Abhilashgupta2706/intentscout` then `/plugin install intentscout`, or copy `skills/intentscout` into `~/.claude/skills/intentscout`. Needs Python 3.8+ (on Windows the command is `python` or `py`, not `python3`). On claude.ai the sandbox may block the sources.

## What it is not
Not a monitoring service: no alerts, no scheduling, no dashboards. Not LinkedIn or X coverage. Free public sources are thin, so some runs honestly say "nothing fresh found". It reports what it searched and what was skipped.

## Status
Early version. No preset has been measured with the test set in `tests/eval/` yet. **Jobs is the most useful.** Finding clients rarely turns up real buyer posts, and Reddit often blocks requests, which leaves Hacker News only. Hiring is thin. Sources: Hacker News (Algolia), GitHub repositories, Reddit RSS (often blocked), remote job feeds, company job boards (Greenhouse, Lever, Ashby; edit `data/ats_slugs.json` or `~/.intentscout/ats_slugs.json`).

## Your responsibilities
Follow each source's terms and privacy law for anything you do with results. See `skills/intentscout/references/safety.md`.

## Develop
`python3 -I -m unittest discover tests` (offline). Live check: `python3 skills/intentscout/scripts/run_search.py spec.json`. Quality check: `python3 tests/eval/precision.py labels.json`.
