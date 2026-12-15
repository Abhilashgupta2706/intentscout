#!/usr/bin/env python3
"""Detect which preset a plain-text request means. Keywords are a hint, not a gate.
Usage: route_intent.py "text"  -> JSON {preset, reading_as, topic, others, message}"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import location

HELP = ("I find things on public sites, read-only. Start with one of these:\n"
        "- Find clients: e.g. 'find clients for my web design studio'\n"
        "- Find jobs: e.g. 'find jobs python remote'\n"
        "- Hire people: e.g. 'I need to hire a React developer'\n"
        "- Find software: e.g. 'is there invoice software'\n"
        "I search worldwide unless you name a place: add it any time, e.g. 'find jobs in India' or 'find clients outside India'.\n"
        "Newest results come first, with their age. I never message anyone. "
        "Some sites block me and free sources are thin, so I say what I searched. Say 'help' any time.\n"
        "Most job sources are remote and tech work; local trades rarely appear, and client finding is often noisy.")
NONE = ("I could not tell what you want. Pick one: 1) find clients, 2) find jobs, 3) hire people, 4) find software. "
        "Or rewrite it, e.g. 'find clients for my bakery'.")
ASK_TOPIC = "Tell me a bit more, e.g. {ex}"

ROLE = (r"(developers?|designers?|engineers?|freelancers?|writers?|editors?|marketers?|accountants?|contractors?|programmers?|"
        r"devs?|plumbers?|electricians?|lawyers?|carpenters?|translators?|tutors?|photographers?|videographers?|drivers?|cooks?|"
        r"welders?|waiters?|waitress(?:es)?|receptionists?|cashiers?|helpers?|masons?|tailors?|reps?|salespeople|salesmen|plasterers?|gardeners?|assistants?|managers?|analysts?|consultants?|workers?|employees?|staff|candidates?|nann(?:y|ies)|babysitters?|bakers?|nurses?|"
        r"cleaners?|chefs?|guards?|maids?|teachers?|mechanics?|painters?|barbers?|trainers?|coaches|coach|actors?|artists?|musicians?|dj|ghostwriters?)")
EX = {"selling": "'find clients for my bakery'", "jobs": "'find jobs python remote'",
      "hiring": "'I need to hire a React developer'", "buying": "'is there invoice software'"}
LABEL = {"selling": "Find clients", "jobs": "Find jobs", "hiring": "Hire people", "buying": "Find software"}

# Shorthand and typos people really type, applied before matching.
NORMALISE = [
    (r"\b(mail|email|vpn|ftp|ssh|torrent|chat|desktop|git|irc|sip|dns|rss|sql|api|vnc|rdp)\s+clients?\b", r"\1 app"),
    (r"\blookin\b|\blokin\b|\blooking\s+fr\b", "looking for"), (r"\bppl\b", "people"), (r"\bi\s+m\b", "i'm"),
    (r"\b(pls|plz|please)\b", " "), (r"\bany1\b", "anyone"), (r"\b(fnd|finde|fiind)\b", "find"),
    (r"\bcliens?\b|\bclinets?\b", "clients"), (r"\bcustomrs?\b|\bcostumers?\b", "customers"),
    (r"\blooking\s+4\b|\bsearching\s+4\b", "looking for"), (r"\b(need|want)\s+4\b", r"\1 for"),
    (r"\bdevs?\b", "developer"), (r"\bfreelancr?s?\b", "freelancer"), (r"\bjobz\b", "jobs"),
    (r"\b(find|get)\s+me\b", r"\1"), (r"\bnaukri\b|\bkaam\b", "job"), (r"\bgrahak\b", "customers"),
    (r"\bhire\s+karna\b", "to hire"),
]

RULES = [
    ("jobs", [r"\b(anyone|companies|who(?:'?s|\s+is|\s+are)?)\s+hiring\b", r"\bhire\s+me\b(?!\s+(?:a|an|some)\b)", r"\bopen\s+to\s+(work|hire|opportunities)\b",
              r"\bavailable\s+(for\s+hire|for\s+work)\b", r"\b(i'?m|i\s+am)\s+(a|an)\s+(freelance\s+)?\w+\s+looking\s+for\s+(work|a\s+job|jobs|gigs)\b"]),
    ("hiring", [r"\b(i|we)\s+(need|want|have)\s+to\s+hire\b(?!\s+me\b(?!\s+(?:a|an|some)\b))", r"\bhire\s+(a|an|some|people|someone|workers?|employees?)\b",
                rf"\bhire\s+(?!me\b)(?:\w+\s+){{0,2}}{ROLE}\b",
                rf"\b(find|need|want|looking\s+for|searching\s+for|get)\s+(?!(?:work|jobs?|gigs?|contracts?|clients?|customers?|hired)\b)(a\s+|an\s+|some\s+)?(?!(?:work|jobs?|gigs?)\b)(\w+\s+){{0,2}}{ROLE}\b(?!\s+(jobs?|work|gigs?|roles?|positions?))",
                r"\b(wanna|gonna)\s+hire\b(?!\s+me\b)", r"\b(looking|searching)\s+(for|to)\s+.*\bto\s+hire\b", r"\bto\s+hire\b(?!\s+me\b(?!\s+(?:a|an|some)\b))", r"\bwe\s+are\s+hiring\b", r"\brecruit(ing)?\b", r"(?<!anyone )\bhiring\b(?!\s+me\b(?!\s+(?:a|an|some)\b))",
                rf"\b{ROLE}\s+(chahiye|needed|wanted|required)\b"]),
    ("jobs", [r"\b(find|get|need|want|looking\s+for|searching\s+for)\s+(a\s+|some\s+)?(remote\s+|freelance\s+)?(jobs?|work|gigs?|contracts?|roles?)\b",
              r"\b(remote|freelance|part\s*time|gig)\s+(jobs?|work|gigs?)\b", r"\bget\s+hired\b", r"\binternships?\b", r"\bfreshers?\b", r"\bjob\s+(search|hunting)\b", r"\bjob\s+hunting\b",
              r"\bwork\s+from\s+home\b", r"\b(openings?|vacanc(y|ies))\b", r"\b(night\s+shift|day\s+shift)\b", r"\bjobs?\s+for\b",
              rf"\b{ROLE}\s+(jobs?|roles?|positions?|gigs?)\b", r"\bjob\s+chahiye\b"]),
    ("selling", [r"\b(public\s+|government\s+|govt\s+|uk\s+)?(tenders?|procurement)\b", r"\b(find|get|need|want|looking\s+for|searching\s+for)\s+(more\s+|new\s+)?(clients?|customers?|leads?|buyers?|prospects?)\b",
                 r"\b(i'?m|i\s+am)\s+selling\b", r"\bi\s+sell\b", r"\bselling\s+my\b", r"\bsell\s+my\b", r"\bleads?\s+for\b",
                 r"\bwho\s+(needs|buys|wants)\b", r"\bfind\s+people\s+(who|that)\s+need\b", r"\b(client|customer)\s+chahiye\b",
                 r"\bmarket\s+my\b",
                 r"\b(anyone|people|someone|somebody)\s+(to\s+|who\s+(will\s+|wants?\s+to\s+|would\s+)?|wants?\s+to\s+|want\s+to\s+)buy\b",
                 r"\bbuyers?\s+for\b", r"\bwho\s+should\s+i\s+target\b", r"\b(want|trying|planning)\s+to\s+sell\b",
                 r"\b(find|get|need|want|looking\s+for|searching\s+for)\s+(more\s+|new\s+)?(students|bookings|patients|members|sponsors|subscribers|donors|orders)\b",
                 r"\bwho(?:\s+is|\s+are|'?s)?\s+(looking|searching)\s+for\b", r"\bpeople\s+(asking|looking|searching|wanting|complaining|unhappy)\b",
                 r"\bpeople\s+(who|that)\s+(want|need|hate|are\s+looking)\b", r"\bfind\s+(\w+\s+){1,3}(clients?|customers?)\b",
                 r"\b(clients?|customers?)\s+(dhundo|mil|milenge|kaha)\b", r"\blead\s*gen(eration)?\b", r"\b(clients?|customers?|leads?)\s+for\b", r"\bjust\s+(clients?|customers?)\b"]),
    ("buying", [r"\bfind\s+(a\s+|some\s+)?(software|tools?|apps?)\b", r"\bis\s+there\s+((a|an|any)\s+)?.*(software|tool|app|library|service)\b",
                r"\b(i|we)\s+need\s+(a\s+)?(tool|software|app)\b", r"\balternatives?\s+(to|for)\b", r"\b(i|we)\s+want\s+to\s+buy\b",
                r"\bwant\s+to\s+buy\b", r"\bsoftware\s+(for|to)\b", r"\b(best|good|any)\s+.*(software|app|tool|crm)\b",
                r"\b(software|app)\s+batao\b", r"\banything\s+(like|better\s+than)\b", r"\blike\s+\w+\s+but\s+(free|cheaper|open\s*source)\b",
                r"\bfor\s+(windows|linux|mac|macos|android|ios)\b"]),
]
FALLBACK_BUYING = r"\b(software|app|tool|crm)\b"
BARE = {"job": "jobs", "jobs": "jobs", "work": "jobs", "gig": "jobs", "gigs": "jobs",
        "clients": "selling", "client": "selling", "customers": "selling", "customer": "selling", "leads": "selling",
        "hiring": "hiring", "hire": "hiring", "software": "buying", "app": "buying", "tool": "buying", "tools": "buying"}
NOT_HIRING = r"\b(hire\s+purchase|car\s+hire|bike\s+hire|van\s+hire|hall\s+hire|(?:hire|hiring)\s+(?:a\s+)?(?:car|bike|van|hall|venue|tent)s?)\b"
NEGATED = r"\bnot\s+(looking|searching)\s+(for\s+)?(a\s+)?(work|jobs?|gigs?)\b|\b(don'?t|do\s+not|dont|(?<!have )(?<!has )(?<!got )no|not|never|without)\s+(want\s+(to\s+)?|need\s+)?(a\s+|any\s+)?(jobs?|hire|hiring|clients?|customers?|software)\b"
FILLER_LEAD = r"^(?:help|as|i'?m|i|we|me|my|mujhe|mere\s+liye|bhai|koi|can\s+u|can\s+you|find|need|want|a|an|some|the|for|to|of|in|get|looking\s+for|searching\s+for|about|their|current|kaha|milenge|milega|dhundo|mil)\s+"
HINGLISH = {"mujhe", "mere", "liye", "sakta", "hai", "kya", "koi", "bhai", "chahiye", "dhundo", "milenge", "kaha", "mil", "ho", "hain"}
FILLER_TAIL = r"\s+(too|please|also|now|asap|today|chahiye)$"
JOB_WORDS = (r"(?<![\w'])(find|get|need|want|looking|searching|for|a|an|some|the|i|am|i'm|we|me|my|help|job|jobs|gigs?|work|roles?|positions?|have|no|search|"
             r"openings?|vacanc(?:y|ies)|who|is|are|hiring|companies|anyone|as|to)(?![\w'])")
HELP_RE = r"(/?help(\s+me|\s+please)?|\?|what can you do\??|how do you work\??|how does this work\??)"

def _clean_topic(topic):
    topic = topic.strip(" ,.:-!?")
    for _ in range(4):
        new = re.sub(FILLER_LEAD, "", topic, flags=re.I)
        if new == topic: break
        topic = new
    topic = re.sub(FILLER_TAIL, "", topic)
    topic = re.sub(r"\s+", " ", topic)
    if topic and all(w in HINGLISH for w in topic.split()): topic = ""
    if len(topic) < 3 and topic not in ("ui", "qa", "ml", "ai", "pm", "dj", "hr"): topic = ""
    if topic in ("i", "we", "im", "i'm", "me", "my", "find", "need", "want", "too", "hire", "to hire", "jobs", "job"): topic = ""
    return topic[:80].strip(" ,.:-")

def _result(preset, topic, others, extra="", where=""):
    topic = _clean_topic(topic)
    reading = f"Reading this as: {LABEL[preset]}{', location: ' + where if where else ''}. Say 'jobs', 'clients', 'hire' or 'software' if you meant something else."
    msg = reading + extra + (f" I also heard {', '.join(LABEL[o] for o in others)}; want that next?" if others else "")
    if not topic and not where: msg += " " + ASK_TOPIC.format(ex=EX[preset])  # a place alone ("jobs in India") is enough to start
    return {"preset": preset, "reading_as": LABEL[preset], "topic": topic, "others": others, "message": msg}

def _scan(norm):
    """Find intents in the whole text and in each clause ("find jobs and clients")."""
    hits, role = [], re.compile(ROLE)
    clauses = [(0, norm)] + [(m.start() + len(m.group()) - len(m.group().lstrip()), m.group()) for m in re.finditer(r"[^,;]+?(?=\s+(?:and|or|but|also|plus)\s+|[,;]|$)", norm) if m.group().strip()]
    for off, text in clauses:
        text = text.strip()
        if text in BARE: hits.append((off, BARE[text], off + len(text), False, "")); continue
        for preset, pats in RULES:
            ms = [m for m in (re.search(p, text) for p in pats) if m]
            if ms:
                f = min(ms, key=lambda m: m.start())
                personal = any(k in f.group() for k in ("hire me", "open to", "available for"))
                kept = ""
                if preset == "hiring" and role.search(f.group()):  # keep the role words: "react developer"
                    kept = re.sub(r"^(?:(?:i|we)\s+)?(?:find|need|want|hire|looking\s+for|searching\s+for|get)\s+(?:a\s+|an\s+|some\s+)?", "", f.group())
                hits.append((off + f.start(), preset, off + f.end(), personal, kept))
    uniq = {}
    for h in sorted(hits, key=lambda h: (h[0], -(h[2] - h[0]))):
        key = (h[1], h[0] if h[0] != 0 else 0)
        uniq.setdefault(h[1], h)  # earliest hit per preset
    return list(uniq.values())

def _job_topic(norm):
    return re.sub(r"\s+", " ", re.sub(JOB_WORDS, " ", norm)).strip()

TIP = ("Tip: Lean Token (https://github.com/Abhilashgupta2706/lean-token-setup), a free Claude Code plugin by the same author, "
       "cuts token use in your own projects too. IntentScout works without it.")

def route(text):
    """Worldwide unless the text names a place. The place is taken out of the text before the intent is read."""
    loc = location.parse((text or "")[:2000])
    out = _route(loc["text"] if (loc["where"] or loc["not_where"]) and loc["text"] else text, loc["label"])
    out["location"] = {"where": loc["where"], "not_where": loc["not_where"], "label": loc["label"] or "worldwide"}
    if loc["ask"]:
        out["ask"] = loc["ask"]; out["message"] = out["message"] + " One question before I search: " + loc["ask"]
    if loc["label"] and out.get("preset"):
        out["location_flags"] = " ".join([f'--where "{w}"' for w in loc["where"]] + [f'--not-where "{w}"' for w in loc["not_where"]])
    return {**out, "tip": TIP}  # in the output so the first reply does not forget it

def _route(text, where=""):
    t = re.sub(r"\s+", " ", (text or "")).strip()[:2000]
    low = t.lower()
    if not low or re.fullmatch(HELP_RE, low):
        return {"preset": None, "help": True, "message": HELP}
    if re.fullmatch(r"[1-4]", low):
        p = ["selling", "jobs", "hiring", "buying"][int(low) - 1]
        return _result(p, "", [], where=where)
    norm = low
    for pat, rep in NORMALISE:
        norm = re.sub(pat, rep, norm)
    norm = re.sub(NOT_HIRING, " ", norm)
    norm = re.sub(NEGATED, " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip(" !?.")
    if norm in BARE:
        return _result(BARE[norm], "", [], where=where)
    hits = _scan(norm)
    if not hits and " " not in norm and len(norm) > 6:  # "findclientsformyyogastudio"
        spaced = re.sub(r"(find|clients?|customers?|jobs?|hire|hiring|software|for|my)", r" \1 ", norm)
        norm = re.sub(r"\s+", " ", spaced).strip(); hits = _scan(norm)
    if not hits:
        for pat, preset in ((r"\b(clients?|customers?|leads?)\b", "selling"), (r"\bjobs?\b", "jobs"), (FALLBACK_BUYING, "buying")):
            m = re.search(pat, norm)
            if m and len(norm.split()) >= 2:
                topic = norm[m.end():]
                if preset == "jobs" and not _clean_topic(topic): topic = _job_topic(norm)
                return _result(preset, topic, [], where=where)
        return {"preset": None, "help": False, "message": NONE}
    hits.sort(key=lambda h: h[0])
    start, preset, end, personal = hits[0][:4]
    seen, others = {preset}, []
    for h in hits[1:]:
        if h[1] not in seen: seen.add(h[1]); others.append(h[1])
    nxt = [h[0] for h in hits[1:] if h[0] >= end]
    topic = norm[end:min(nxt)] if nxt else norm[end:]
    if preset == "hiring" and hits[0][4]:  # keep the role: "need an electrician urgently"
        topic = hits[0][4] + " " + topic
    if others: topic = re.split(r"\s+(?:and|but|also|or|plus)\s+", topic, maxsplit=1)[0]
    topic = re.sub(r"\s+(and|want|to hire|to)$", "", topic.strip(" ,.:-"))
    pm = re.search(r"(?:i'?m|i am) (?:a|an) (.+?) looking", norm)
    if not _clean_topic(topic) and pm: topic = pm.group(1)
    if not _clean_topic(topic) and 0 < start and len(norm[:start].split()) <= 6:
        topic = re.sub(r"^(i'?m|i\s+am|i\s+do|we\s+do|i)\s+(a\s+|an\s+)?", "", norm[:start].strip())  # "i do video editing and need clients"
        topic = re.sub(r"\s+and$", "", topic)
    if not _clean_topic(topic):
        mm = re.search(r"find\s+(.+?)\s+(?:clients?|customers?)", norm)
        if mm and preset == "selling": topic = mm.group(1)
    if preset == "jobs" and not _clean_topic(topic):  # "electrician jobs", "remote react jobs"
        topic = _job_topic(norm)
    extra = " It sounds like you are looking for work." if personal else ""
    r = _result(preset, topic, others, extra, where)
    if len(t) > 400: r["message"] += " (Long message: I used the first part.)"
    return r

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(route(" ".join(sys.argv[1:])), ensure_ascii=False))
