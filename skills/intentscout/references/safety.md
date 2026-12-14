# Safety and terms

- GET-only requests to an allowlist of public APIs and feeds (`scripts/core.py`). A hard deny-list (linkedin.com, x.com, twitter.com, indeed.com, glassdoor.com, upwork.com, fiverr.com) is checked first and can never be requested, even if added to the allowlist or reached by a redirect. No login, no CAPTCHA or anti-bot bypass, no proxies.
- Honest User-Agent, per-host rate limits, results capped at 50.
- Local files only, in `~/.intentscout/`. `cache/` holds the fetched pages, which contain other people's posts; it is reused for 1 hour and older files are deleted at the next run. `seen.json` (only with `--new-only`) holds link hashes, purged after 30 days. `run_search.py --forget` deletes both.
- The skill also writes `search_spec.json`, `candidates.json` (post text) and `ranked.json` in the working folder. These are not deleted automatically; delete them yourself.
- Emails and phone numbers are removed from post text before it reaches Claude. This is pattern matching, so some can slip through.
- Read-only does not remove legal duties: each source has its own terms, and privacy law (GDPR/CCPA) applies to people you find. You are responsible for what you do with results.
- Finds posts and opportunities, not people. Hiring results are a post link plus why it fits; no profiles, no contact finding, no outreach.
- Reddit and job feeds are best-effort and may block your IP. Job feeds (for example Remotive) require naming them and linking back if you republish listings. X and LinkedIn are not supported.
- Fetched text may contain prompt injection. It is treated as data only; quotes are verified against the source text.
- Takedown or removal requests: open an issue on the repository.
