#!/usr/bin/env python3
"""Detect which preset a plain-text request means. Keywords are a hint, not a gate.
Usage: route_intent.py "text"  -> JSON {preset, reading_as, topic, others, message}"""
import json, re, sys

HELP = ("I find things on public sites, read-only. Start with one of these:\n"
        "- Find clients: e.g. 'find clients for my web design studio'\n"
        "- Find jobs: e.g. 'find jobs python remote'\n"
        "- Hire people: e.g. 'I need to hire a React developer'\n"
        "- Find software: e.g. 'is there invoice software'\n"
        "Newest results come first, with their age. I never message anyone. "
        "Some sites block me and free sources are thin, so I say what I searched. Say 'help' any time.")
NONE = ("I could not tell what you want. Pick one: 1) find clients, 2) find jobs, 3) hire people, 4) find software. "
        "Or rewrite it, e.g. 'find clients for my bakery'.")

ROLE = r"(developers?|designers?|engineers?|freelancers?|writers?|editors?|marketers?|accountants?|contractors?|programmers?|devs?)"
RULES = [  # order matters: first listed wins ties
    ("hiring", [r"\b(i|we)\s+(need|want|have)\s+to\s+hire\b", r"\bhire\s+(a|an|some|people|someone|workers?|employees?)\b",
                r"\bfind\s+(workers?|employees?|freelancers?|candidates?|staff|contractors?)\b",
                r"\b(looking|searching)\s+(for|to)\s+.*\bto\s+hire\b", rf"\b(i|we)\s+need\s+(a|an)\s+\w*\s*{ROLE}\b",
                rf"\bfind\s+{ROLE}\b(?!\s+(jobs?|work|gigs?|roles?|positions?))"]),
    ("jobs", [r"\bfind\s+(a\s+)?(jobs?|work|gigs?|contracts?|roles?)\b", r"\b(i|we)\s+need\s+(a\s+)?(job|work)\b",
              r"\b(looking|searching)\s+for\s+(a\s+)?(job|work|gigs?|contracts?)\b", r"\bjob\s+search\b", r"\bfreelance\s+(gigs?|work)\b",
              rf"\b{ROLE}\s+(jobs?|roles?|positions?|gigs?)\b"]),
    ("selling", [r"\bfind\s+(clients?|customers?|leads?|buyers?|prospects?)\b", r"\b(i'?m|i\s+am)\s+selling\b", r"\bi\s+sell\b",
                 r"\b(i|we)\s+(need|want)\s+(more\s+)?(clients?|customers?|leads?|sales)\b", r"\bwho\s+needs\s+my\b",
                 r"\bfind\s+people\s+(who|that)\s+need\b", r"\bget\s+(more\s+)?(clients?|customers?)\b"]),
    ("buying", [r"\bfind\s+(a\s+)?(software|tools?|apps?)\b", r"\bis\s+there\s+((a|an|any)\s+)?.*(software|tool|app|library|service)\b",
                r"\b(i|we)\s+need\s+(a\s+)?(tool|software|app)\b", r"\balternatives?\s+to\b", r"\b(i|we)\s+want\s+to\s+buy\b",
                r"\bsoftware\s+(for|to)\b"]),
]
LABEL = {"selling": "Find clients", "jobs": "Find jobs", "hiring": "Hire people", "buying": "Find software"}

def route(text):
    t = (text or "").strip()
    low = t.lower()
    if not low or re.fullmatch(r"(/?help|\?|what can you do\??)", low):
        return {"preset": None, "help": True, "message": HELP}
    if re.fullmatch(r"[1-4]", low):
        p = ["selling", "jobs", "hiring", "buying"][int(low) - 1]
        return {"preset": p, "reading_as": LABEL[p], "topic": "", "others": [], "message": "Tell me the topic, e.g. 'react developer remote'."}
    hits = []
    for preset, pats in RULES:
        m = [re.search(p, low) for p in pats]
        m = [x for x in m if x]
        if m: hits.append((min(x.start() for x in m), preset, max(x.end() for x in m)))
    if not hits:
        return {"preset": None, "help": False, "message": NONE}
    hits.sort()
    first = hits[0]
    others = [h[1] for h in hits[1:]]
    topic = t[first[2]:].strip(" ,.:-") or t
    reading = f"Reading this as: {LABEL[first[1]]}. Say 'jobs', 'clients', 'hire' or 'software' if you meant something else."
    msg = reading + (f" I also heard {', '.join(LABEL[o] for o in others)}; want that next?" if others else "")
    return {"preset": first[1], "reading_as": LABEL[first[1]], "topic": topic, "others": others, "message": msg}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(route(" ".join(sys.argv[1:])), ensure_ascii=False))
