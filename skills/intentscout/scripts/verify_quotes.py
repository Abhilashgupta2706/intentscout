#!/usr/bin/env python3
"""Reject any ranked result whose quote is not literally in the candidate's text.
Usage: verify_quotes.py CANDIDATES.json RANKED.json -> prints verified list + rejected count.
RANKED.json: [{"id","bucket","reason","quote"}]"""
import json, re, sys

def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (s or "").lower())).strip()

def verify(candidates, ranked):
    by_id = {c["id"]: c for c in candidates}
    ok, bad = [], []
    for r in ranked:
        c = by_id.get(r.get("id"))
        q = norm(r.get("quote", ""))
        if c and q and q in norm(c["title"] + " " + c["text"]):
            ok.append({**r, "url": c["url"], "age_days": c.get("age_days"), "source": c["source"]})
        else:
            bad.append(r.get("id"))
    return ok, bad

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cands = json.load(open(sys.argv[1], encoding="utf-8-sig"))
    cands = cands.get("candidates", cands)
    ok, bad = verify(cands, json.load(open(sys.argv[2], encoding="utf-8-sig")))
    print(json.dumps({"verified": ok, "rejected_ids": bad}, ensure_ascii=False))
