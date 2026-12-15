#!/usr/bin/env python3
"""Reject any ranked result whose quote is not literally in the candidate's text.
Usage: verify_quotes.py CANDIDATES.json --pick "id|bucket|quote" [--pick ...]   (or RANKED.json | -) -> prints verified list + rejected count.
RANKED.json: [{"id","bucket","reason","quote"}]"""
import json, re, sys, unicodedata

def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", unicodedata.normalize("NFKC", str(s or "")).lower())).strip()
MIN_QUOTE = 12  # characters; a one-word quote proves nothing

def verify(candidates, ranked):
    by_id = {str(c["id"]): c for c in candidates}
    ok, bad = [], []
    if isinstance(ranked, dict):  # also accept {"picks": [...]}
        ranked = next((ranked[k] for k in ("picks", "ranked", "results") if isinstance(ranked.get(k), list)), [])
    for r in ranked if isinstance(ranked, list) else []:
        if not isinstance(r, dict):
            continue
        c = by_id.get(str(r.get("id")))
        q = norm(r.get("quote", ""))
        q_real = re.sub(r"(email|phone|link) removed", "", q).strip()  # a redaction marker is not evidence
        if c and len(q_real) >= MIN_QUOTE and len(q) >= MIN_QUOTE and q in norm(c["title"] + " " + c["text"]):
            ok.append({**r, "url": c["url"], "age_days": c.get("age_days"), "source": c["source"],
                       "links": c.get("links", []), "author_url": c.get("author_url")})
        else:
            bad.append(r.get("id"))
    return ok, bad

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    with open(sys.argv[1], encoding="utf-8-sig") as f: cands = json.load(f)
    if "--pick" in sys.argv:  # brace-free: --pick "id|bucket|quote" (repeat), no JSON on the command line
        ranked = []
        for i, a in enumerate(sys.argv):
            if a == "--pick" and i + 1 < len(sys.argv):
                parts = sys.argv[i + 1].split("|", 2)
                if len(parts) == 3: ranked.append({"id": parts[0].strip(), "bucket": parts[1].strip(), "quote": parts[2]})
    elif sys.argv[2] == "-": ranked = json.loads(sys.stdin.read().lstrip("\ufeff"))  # ranked list on stdin
    else:
        with open(sys.argv[2], encoding="utf-8-sig") as f: ranked = json.load(f)
    cands = cands.get("candidates", cands)
    ok, bad = verify(cands, ranked)
    print(json.dumps({"verified": ok, "rejected_ids": bad}, ensure_ascii=False))
