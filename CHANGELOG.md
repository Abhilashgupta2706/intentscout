# Changelog

## Unreleased
**Claude.ai chat**: `tools/build_skill_zip.py` builds the upload zip (one `intentscout/` folder, Claude Code-only `allowed-tools` line removed). When no website can be reached at all (a sandbox that allows only some sites), the search now reports `network_blocked` with a plain message and the list of websites to allow, instead of looking like "nothing found". Guide section "Using it in Claude.ai chat". The permission-question line is said only in Claude Code. Verified offline (a refusing proxy) and in a real allowlist-only sandbox; not yet in a signed-in claude.ai account.

## 1.0.0

**Find jobs fixes**: posts that say the role is closed or filled are never shown; similar job titles (for example Frontend for React) are kept as "Might be it"; for the best few company (Greenhouse) listings the full description is read so skills can be checked; tracking parts of links (utm_*, fbclid) are removed.
New free sources, all read-only, no keys: **UK Contracts Finder** public tenders (for companies that sell to governments; Find clients is no longer a headline feature because it returns mostly job seekers, and comes back when a source with real buyers exists) (buyer, value, small-business suitability and closing date shown; closed tenders and contact persons dropped; small tenders favoured when the list is cut), **Stack Exchange Software Recommendations** for Find software, **Mastodon hashtags** for Hire people (bots, replies, boosts and accounts that opted out of search indexing skipped), and **your own RSS/Atom feeds** (`own_feed:URL` or `~/.intentscout/feeds.txt`; https only, robots.txt obeyed).
**Places**: worldwide by default, understood from a place list in `data/places.json` (countries, big cities, regions; "jobs in Python" is not a place), with exclusions ("except in India", "non-India"), Hinglish and "US-based" forms, "I live in X but want jobs abroad", and one clarifying question when a guess could flip the result. A named place ("in India", "outside India", "UK only", "remote EU") is understood by the router, shown on the "Reading this as" line, passed as `--where` / `--not-where`, lists local posts first or leaves out posts that name the place, and leaves out region-limited sources that do not cover it. When a place has no free tender source, the result says so.
**Health**: `doctor.py` checks each source's answer shape (OK / EMPTY / SCHEMA-CHANGED / BLOCKED); a source that finds nothing three runs in a row is flagged; a changed site is reported as skipped, never as an empty result. Responses may be gzip-compressed (capped). Attribution lines are printed for the new sources. Test fixtures in `tests/fixtures/`.
Not added: Bluesky (search needs a login), Reddit workarounds, EU TED and extra job boards (1.2).

## Earlier 1.0.0 candidate notes
First public release. Four presets (Find clients, Find jobs, Hire people, Find software; Find jobs is the most useful, none are benchmarked; Find clients, Hire people and Find software are marked experimental). Plain-text intake with phrase detection and `help`. Read-only allowlisted sources with a hard deny-list. Newest-first results with age, quote verification, local "show only new" history with `--forget`, plain-English source status. No quality benchmark has been run yet.
After testing with real Claude sessions: matching reads the whole post, job sources take turns in the results, Lever and Ashby jobs show their location, more email and phone forms are removed, common phrases such as "hire react dev" and "need a waiter" are understood, and the skill no longer changes folders or falls back to other web searches.

Every result now has a short brief built only from the post, plus reference links (the post, the poster's profile on the same site, links they wrote in the post). Links are https only, with no query strings, no raw IP addresses and no deny-listed sites (including lnkd.in and t.co). Hire people lists only people who posted that they are available. Typed links to blocked and contact sites are removed from post text, and cut-off, image, tracking and job-board footer links are no longer shown.

Added `docs/GUIDE.md`, a step-by-step guide written for non-technical readers.

The skill pre-approves only its own three helper scripts (`allowed-tools`), and the guide explains the permission question.
