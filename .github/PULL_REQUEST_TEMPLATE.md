## What and why

<!-- One change per PR. Link the issue: Fixes #123 -->

## How I tested it

- [ ] `python3 -I -m unittest discover tests` passes (offline, stdlib only)
- [ ] If I touched a source: `python3 skills/intentscout/scripts/doctor.py` run, result pasted below
- [ ] If I changed ranking or a preset: labelled results added (see `tests/eval/precision.py`)

## Safety checklist

- [ ] No new host that needs a login, and nothing added to the allowlist for linkedin.com, x.com, indeed.com or similar
- [ ] Nothing posts, messages, connects or looks people up; no contact details added to output
- [ ] A new source has: allowlist entry, per-record error guard, mocked test, and a line in `skills/intentscout/references/safety.md`
- [ ] Docs updated if behaviour changed: README, `docs/GUIDE.md`, `CHANGELOG.md`
