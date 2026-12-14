#!/usr/bin/env python3
"""Precision@10 for Exact results. labels.json: [{"query","preset","results":[{"url","bucket","relevant":true|false}]}]
Label by hand; a second person should spot-check. A preset is 'stable' only at >= 0.70 and if it beats plain Claude search on half the queries."""
import json, sys
data = json.load(open(sys.argv[1])); by = {}
for q in data:
    ex = [r for r in q["results"] if r["bucket"] == "exact"][:10]
    if ex: by.setdefault(q["preset"], []).append(sum(r["relevant"] for r in ex) / len(ex))
for p, v in by.items(): print(f"{p}: precision@10 = {sum(v)/len(v):.2f} over {len(v)} queries ->", "stable" if sum(v)/len(v) >= 0.7 and len(v) >= 10 else "experimental")
