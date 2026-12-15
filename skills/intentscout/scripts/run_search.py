#!/usr/bin/env python3
"""Read-only search runner. Input: a search_spec JSON file. Output: capped JSON, newest first.
Usage: run_search.py SPEC.json [--out FILE] [--dry-run] [--new-only]     run_search.py --forget"""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, location
from core import Blocked
from sources import REGISTRY, ATTRIBUTION, feeds_file, describe_greenhouse
from prefilter import prefilter, _terms, GENERIC

PRESETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "presets")
EXAMPLE = {"selling": "'find clients for my bakery'", "jobs": "'find jobs python remote'",
           "hiring": "'I need to hire a React developer'", "buying": "'is there invoice software'"}
PRESET_NAMES = ("selling", "jobs", "hiring", "buying", "generic")

NETWORK_NOTE = ("No website could be reached from here, so nothing was searched. This usually means the place Claude is running code (for example the chat on claude.ai) only allows some websites. "
                "Nothing is wrong with your request. Use Claude Code on your computer, or turn on internet access for code in Claude settings and add these websites: " + ", ".join(sorted(core.BUILTIN_HOSTS)) + ". See docs/GUIDE.md, section 'Using it in Claude.ai chat'.")

def validate(spec):
    for k in ("preset", "queries"):
        if k not in spec: raise SystemExit(f"spec missing '{k}' (use the preset name from the router, for example \"hiring\")")
    if not isinstance(spec.get("intent"), str) or not spec["intent"].strip():  # optional: default to the first query
        q0 = spec["queries"][0] if isinstance(spec["queries"], list) and spec["queries"] and isinstance(spec["queries"][0], str) else "search"
        spec["intent"] = q0[:500]
    if spec["preset"] not in PRESET_NAMES: raise SystemExit("preset must be one of: " + ", ".join(PRESET_NAMES))
    q = spec["queries"]
    if not isinstance(q, list) or not 1 <= len(q) <= 6 or not all(isinstance(x, str) and x.strip() for x in q):
        raise SystemExit("queries must be 1-6 non-empty strings")
    spec["queries"] = [x.strip()[:200] for x in q]
    for key in ("max_items", "recency_days", "sources"):
        if key in spec and spec[key] is None: del spec[key]  # a null means "use the default"
    for key, default in (("max_items", 30), ("recency_days", None)):
        if key in spec or default is not None:
            lo, hi = (1, 50) if key == "max_items" else (1, 365)
            v = spec.get(key, default)
            if isinstance(v, bool) or (isinstance(v, (int, float)) and v < 1):
                raise SystemExit(f"{key} must be a whole number of at least 1")
            try: spec[key] = max(lo, min(int(v), hi))
            except (TypeError, ValueError, OverflowError): raise SystemExit(f"{key} must be a whole number")
    src = spec.get("sources", [])
    if not isinstance(src, list) or not all(isinstance(x, str) for x in src): raise SystemExit("sources must be a list of names")
    for key in ("must", "nice", "exclude", "where", "not_where"):
        v = spec.get(key, [])
        spec[key] = [v] if isinstance(v, str) else [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
    for key in ("where", "not_where"):  # a place the user named; empty means worldwide
        spec[key] = [re.sub(r"\s+", " ", x.strip().lower())[:40] for x in spec[key] if x.strip()][:6]
        bad = [x for x in spec[key] if not re.fullmatch(r"[a-z0-9 .'-]{1,40}", x)]  # a place is plain letters; nothing else gets through
        if bad: raise SystemExit(f"{key.replace('_', '-')}: not a place name: {bad[0]!r}")
    both = set(spec["where"]) & set(spec["not_where"])
    if both: raise SystemExit("the same place is in both --where and --not-where: " + ", ".join(sorted(both)) + ". Decide include or exclude, or ask the user.")

def flag_spec(argv):
    """Build the spec from plain flags: --preset P --query Q (1-6x) --must W --nice W --exclude W --days N --max N --intent T --sources S"""
    multi = {"--query": "queries", "--must": "must", "--nice": "nice", "--exclude": "exclude", "--sources": "sources", "--where": "where", "--not-where": "not_where"}
    single = {"--preset": "preset", "--intent": "intent", "--days": "recency_days", "--max": "max_items"}
    spec, i = {}, 1
    while i < len(argv):
        a = argv[i]
        if a in multi or a in single:
            if i + 1 >= len(argv): raise SystemExit(f"{a} needs a value")
            v = argv[i + 1]; i += 2
            if a in multi: spec.setdefault(multi[a], []).append(v)
            else: spec[single[a]] = v
        elif a == "--out": i += 2
        else: i += 1
    for k in ("recency_days", "max_items"):
        if k in spec:
            try: spec[k] = int(spec[k])
            except ValueError: raise SystemExit(f"{k} must be a whole number")
    return spec

def _key_words(spec):
    t = _terms(spec['queries'] + list(spec.get('nice', [])))
    return (t - GENERIC) or t

def region_notes(preset, where, not_where, left_out):
    """Plain sentences about what a named place changes. Nothing is said when no place was named."""
    if not where and not not_where: return []
    names = " and ".join(location.label(w) for w in where) if where else ""
    out = []
    if where:
        out.append(f"Most free sources have no location field, so I match {names} as words in each post; results that mention it are listed first, and posts that do not mention any place may still be local.")
    if not_where:
        out.append("Posts that mention " + " or ".join(location.label(w) for w in not_where) + " are left out; a post that never names a place can still be from there.")
    for src, scope in left_out.items():
        if src == "contracts_finder":
            out.append(f"UK public tenders were left out because {scope}." + (f" There is no free tender source for {names}, so no government buyers are shown for it." if where and preset == "selling" else ""))
        else:
            out.append(f"{src} was left out because {scope}.")
    return out

def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    if "--forget" in argv:
        had = core.forget()
        print(json.dumps({"forgot_history": had, "message": "Cleared the saved history and cached pages." if had else "Nothing to forget."})); return
    spec = None
    if "--preset" in argv:  # brace-free form: no JSON in the command line, so Claude Code needs no prompt
        spec = flag_spec(argv)
    elif len(argv) < 2 or argv[1].startswith("--"): raise SystemExit("usage: run_search.py --preset P --query Q [--query Q] [--must W] [--exclude W] [--days N] [--max N] [--out FILE] [--dry-run] [--new-only] | SPEC.json|- | --forget [--out FILE] [--dry-run] [--new-only] | --forget")
    try:
        if spec is not None: pass
        elif argv[1] == "-":  # spec on stdin: no file to write, so no permission prompt for a file write
            spec = json.loads(sys.stdin.read().lstrip("\ufeff"))
        else:
            with open(argv[1], encoding="utf-8-sig") as f: spec = json.load(f)
    except FileNotFoundError: raise SystemExit(f"I can't find the file {argv[1]}.")
    except ValueError as e: raise SystemExit(f"{argv[1]} is not valid JSON ({e}).")
    if not isinstance(spec, dict): raise SystemExit("spec must be a JSON object")
    validate(spec)
    if "--out" in argv and argv.index("--out") + 1 >= len(argv): raise SystemExit("--out needs a file name")
    with open(os.path.join(PRESETS, spec["preset"] + ".json"), encoding="utf-8") as f:
        preset = json.load(f)
    days = int(spec.get("recency_days") or preset["recency_days"])
    sources = spec.get("sources") or preset["sources"]
    if not spec.get("sources") and spec["preset"] != "hiring" and os.path.exists(feeds_file()): sources = sources + ["my_feeds"]  # the user made this file on purpose
    if spec["preset"] == "hiring": sources = [x for x in sources if x in preset["sources"]] or preset["sources"]  # the hiring rule is enforced in code
    unknown = [x for x in sources if x.partition(":")[0] not in REGISTRY]
    if unknown: raise SystemExit("unknown source: " + ", ".join(unknown) + ". Known: " + ", ".join(sorted(REGISTRY)))
    where, not_where = spec["where"], spec["not_where"]
    left_out = {x.partition(":")[0]: location.source_scope(x.partition(":")[0]) for x in sources if not location.source_allowed(x.partition(":")[0], where, not_where)}
    sources = [x for x in sources if x.partition(":")[0] not in left_out]
    notes = region_notes(spec["preset"], where, not_where, left_out)
    if "--dry-run" in argv:
        print(json.dumps({"would_query": sources, "left_out": left_out, "location": {"where": where, "not_where": not_where}, "queries": spec["queries"], "max_items": spec["max_items"],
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
    described = describe_greenhouse(out, sorted(_key_words(spec))) if any(i.get("gh") for i in out) else 0
    for it in out: it.pop("gh", None)
    if "--new-only" in argv:
        for i in out: seen[core.url_hash(i["url"])] = now
    for it in out: it.pop("_score", None); it.pop("rank_boost", None); it.pop("region", None)
    if described: notes.append(f"Read the full description of {described} company job listings so their skills could be checked.")
    health = core.record_health({k.partition(":")[0]: v for k, v in status.items()})
    for name, n in health.items():
        if n >= 3: core.warn(f"{name} has found nothing {n} runs in a row. It may have changed or just be quiet; run doctor.py to check it.")
    used = {i["source"] for i in out}
    note = None
    if where and out and not any(i.get("local") for i in out):
        notes.append(f"None of these results names {' or '.join(location.label(w) for w in where)}, so they are global; check each one before assuming it is local.")
    network_blocked = bool(core.UNREACHABLE) and not core.FETCHED  # not one live request got through
    if network_blocked:
        note = NETWORK_NOTE
    elif status and all(str(v).startswith("skipped") or v == "unknown source" for v in status.values()):
        if any(k in str(v) for v in status.values() for k in ("deny-list", "not a usable", "robots.txt", "not on the allowlist")):
            note = "Those addresses were refused: they are not https, are on the never-request list, or the site's robots.txt does not allow automated reads. See the status lines."
        else:
            note = "Every source refused or could not be reached, so nothing could be searched. Some sites block automated reads; try again later. If it keeps happening, say so in an issue."
    elif not out and fresh:
        note = f"All {fresh} matches were already shown to you before. Run with --forget to see them again, or try new words."
    elif not out:
        note = ("Nothing fresh found. Try broader words, a longer time window, or run again later. "
                f"Example: {EXAMPLE.get(spec['preset'], EXAMPLE['selling'])}.")
    echo = "Searching: " + (", ".join(location.label(w) for w in where) if where else "worldwide") + ("; excluding: " + ", ".join(location.label(w) for w in not_where) if not_where else "")
    result = json.dumps({"echo": echo, "preset": spec["preset"], "location": {"where": where, "not_where": not_where} if (where or not_where) else "worldwide", "region_notes": notes, "experimental": bool(preset.get("experimental")), "rubric": preset["rubric"],
                         "searched": {"left_out": left_out or None, "sources": {k.partition(":")[0]: v for k, v in status.items()} if len({k.partition(":")[0] for k in status}) == len(status) else status, "queries": spec["queries"], "last_days": days},
                         "attribution": [ATTRIBUTION[k] for k in ATTRIBUTION if k in used],
                         "warnings": core.WARNINGS, "already_seen_hidden": fresh, "network_blocked": network_blocked, "note": note, "candidates": out},
                        ensure_ascii=False)
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
        try:
            with open(out_path, "w", encoding="utf-8", errors="replace") as f: f.write(result)
        except OSError: raise SystemExit(f"I can't write the file {out_path}.")
    print(result)
    if "--new-only" in argv: core.save_seen(seen)  # only once the results are really out

if __name__ == "__main__":
    main(sys.argv)
