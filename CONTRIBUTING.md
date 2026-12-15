# Contributing

- Run `python3 -I -m unittest discover tests` before opening a pull request. Keep it stdlib only (Python 3.8+).
- Never add a host that needs a login, scraping around blocks, proxies, or anything that posts, messages or connects.
- A new source needs: an allowlist entry, a per-record error guard, a test with mocked data, and a line in `skills/intentscout/references/safety.md`.
- Do not add linkedin.com, x.com, indeed.com or similar to the allowlist; the deny-list always wins.
- To claim a preset is stable, include labelled results (see `tests/eval/precision.py`).
- Pull requests are checked by CI on Linux, Windows and macOS (Python 3.8 to 3.13). Use clear commit messages, one change per pull request, and fill in the pull request template.
- Using an AI assistant? Have it read [AGENTS.md](AGENTS.md) first.
- By contributing you agree your work is licensed under the MIT License.
- Be kind and specific. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Security issues: [SECURITY.md](SECURITY.md).
