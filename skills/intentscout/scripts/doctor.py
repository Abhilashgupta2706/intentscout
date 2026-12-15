#!/usr/bin/env python3
"""Source health check: one small live request per source, and the answer's shape is checked, not just the HTTP status.
Prints OK / EMPTY / SCHEMA-CHANGED / BLOCKED per source. Read-only, same rules as a search.
Usage: doctor.py [--source NAME ...] [--list]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
from core import Blocked, Schema
from sources import REGISTRY

SKIP = {"own_feed", "my_feeds"}  # need an address from the user; they report their own problems in a search
ARGS = {"reddit_rss": "forhire", "mastodon_tags": "getfedihired"}  # one small target each, not the whole default list

def check(name):
    del core.WARNINGS[:]
    t0 = time.time()
    try:
        got = REGISTRY[name](["software"], 30, ARGS.get(name))
    except Schema as e: return "SCHEMA-CHANGED", f"{e}", t0
    except Blocked as e: return "BLOCKED", str(e), t0
    except Exception as e: return "SCHEMA-CHANGED", f"unexpected {type(e).__name__}: {e}", t0
    if not got: return "EMPTY", "answered, but no usable items" + (f" ({core.WARNINGS[0]})" if core.WARNINGS else ""), t0
    bad = [k for k in ("title", "url", "source") if not all(isinstance(i.get(k), str) and i[k] for i in got)]
    if bad: return "SCHEMA-CHANGED", "items are missing: " + ", ".join(bad), t0
    if not any(i.get("ts") for i in got): return "SCHEMA-CHANGED", f"{len(got)} items but none has a readable date", t0
    return "OK", f"{len(got)} items", t0

def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--list" in argv:
        print("\n".join(sorted(REGISTRY))); return 0
    names = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--source"] or [n for n in REGISTRY if n not in SKIP]
    unknown = [n for n in names if n not in REGISTRY]
    if unknown: raise SystemExit("unknown source: " + ", ".join(unknown))
    worst = 0
    for n in names:
        status, why, t0 = check(n)
        print(f"{status:15} {n:28} {why} ({time.time() - t0:.1f}s)")
        worst = max(worst, 0 if status == "OK" else 1)
    print("\nOK = answered with usable items. EMPTY = answered but nothing usable (may just be quiet). "
          "SCHEMA-CHANGED = the site changed, please open an issue. BLOCKED = refused or unreachable (try later or another network).")
    return worst

if __name__ == "__main__":
    sys.exit(main(sys.argv))
