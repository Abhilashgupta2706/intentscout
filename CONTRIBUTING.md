# Contributing

- Run `python3 -I -m unittest discover tests` before opening a pull request. Keep it stdlib only (Python 3.8+).
- Never add a host that needs a login, scraping around blocks, proxies, or anything that posts, messages or connects.
- A new source needs: an allowlist entry, a per-record error guard, a test with mocked data, and a line in `skills/intentscout/references/safety.md`.
- Do not add linkedin.com, x.com, indeed.com or similar to the allowlist; the deny-list always wins.
- To claim a preset is stable, include labelled results (see `tests/eval/precision.py`).
