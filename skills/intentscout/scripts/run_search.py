#!/usr/bin/env python3
"""Read-only search runner. Input: a search_spec JSON file. Output: capped JSON, newest first.
Usage: run_search.py SPEC.json [--out FILE] [--dry-run] [--new-only]     run_search.py --forget"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
from core import Blocked
from sources import REGISTRY
from prefilter import prefilter

PRESETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "presets")
PRESET_NAMES = ("selling", "jobs", "hiring", "buying", "generic")

def validate(spec):
    for k in ("intent", "preset", "queries"):
        if k not in spec: raise SystemExit(f"spec missing '{k}'")
    if spec["preset"] not in PRESET_NAMES: raise SystemExit("preset must be one of: " + ", ".join(PRESET_NAMES))
    if not isinstance(spec["queries"], list) or not 1 <= len(spec["queries"]) <= 6: raise SystemExit("queries must be 1-6 strings")
    spec["max_items"] = min(int(spec.get("max_items", 30)), 50)

def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    if "--forget" in argv:
        print(json.dumps({"forgot_history": core.forget()})); return
    spec = json.load(open(argv[1], encoding="utf-8-sig"))
    validate(spec)
    with open(os.path.join(PRESETS, spec["preset"] + ".json"), encoding="utf-8") as f:
        preset = json.load(f)
    days = int(spec.get("recency_days", preset["recency_days"]))
    sources = spec.get("sources") or preset["sources"]
    if "--dry-run" in argv:
        print(json.dumps({"would_query": sources, "queries": spec["queries"], "max_items": spec["max_items"],
                          "est_tokens": spec["max_items"] * 130 + 800})); return
    core.purge_cache()
    items, status = [], {}
    for s in sources:
        name, _, arg = s.partition(":")
        fn = REGISTRY.get(name)
        if not fn: status[s] = "unknown source"; continue
        try:
            got = fn(spec["queries"], days, arg or None)
            status[s] = f"ok ({len(got)} found)"; items += got
        except Blocked as e: status[s] = f"skipped: {e}"
        except Exception as e: status[s] = f"skipped: unexpected problem ({type(e).__name__})"
    fresh = None
    if "--new-only" in argv:  # hide seen links before capping, so unseen ones take their place
        seen = core.load_seen(); now = time.time(); before = len({i["url"] for i in items})
        items = [i for i in items if core.url_hash(i["url"]) not in seen]
        fresh = before - len({i["url"] for i in items})
    out = prefilter(items, spec, spec["max_items"], days)
    if "--new-only" in argv:
        for i in out: seen[core.url_hash(i["url"])] = now
    for it in out: it.pop("_score", None)
    note = None
    if not out:
        note = ("Nothing fresh found. Try broader words, a longer time window, or run again later. "
                "Example: 'find clients for my bakery'.")
    result = json.dumps({"preset": spec["preset"], "experimental": bool(preset.get("experimental")), "rubric": preset["rubric"],
                         "searched": {"sources": status, "queries": spec["queries"], "last_days": days},
                         "warnings": core.WARNINGS, "already_seen_hidden": fresh, "note": note, "candidates": out},
                        ensure_ascii=False)
    if "--out" in argv:
        with open(argv[argv.index("--out") + 1], "w", encoding="utf-8") as f: f.write(result)
    print(result)
    if "--new-only" in argv: core.save_seen(seen)  # only once the results are really out

if __name__ == "__main__":
    main(sys.argv)
