"""Keyword prefilter: recency, dedupe, drop excluded, score by term overlap, cap, then newest first. No LLM."""
import re, time
import location

# Words that appear in almost any post and so say nothing about relevance.
STOP = {"need", "for", "looking", "the", "and", "with", "anyone", "can", "who", "you", "any", "how", "are", "that", "want", "recommend",
        "an", "to", "of", "in", "on", "is", "it", "my", "me", "we", "our", "or", "be", "at", "as", "by", "if", "so",
        "do", "am", "some", "from", "this", "your"}

# Words that fit almost any request in this tool. A post that matches only these is chatter, not a hit.
GENERIC = {"alternative", "alternatives", "software", "tool", "tools", "app", "apps", "website", "websites", "service", "services",
           "platform", "solution", "solutions", "free", "best", "good", "new", "like", "similar", "client", "clients", "customer",
           "customers", "job", "jobs", "work", "find", "hire", "hiring", "freelance", "freelancer", "freelancers", "help", "looking",
           "someone", "people", "person", "business", "businesses", "small", "online", "open", "source", "cheap", "simple", "easy",
           "looking", "want", "wanted", "build", "need", "needs", "use", "using", "recommendation", "recommendations", "suggest", "suggestions", "remote", "developer", "developers", "engineer", "engineers", "role", "roles", "position", "hire", "available", "freelance"}

# A post that says the role is gone is not a lead, whatever else it says.
CLOSED = re.compile(r"come in all the time|talent (?:network|pool|community)|evergreen (?:role|position)|applications? (?:are|is|have been|has been)? ?(?:now )?closed|no longer (?:accepting|hiring|available)|(?:position|role|job|vacancy|opening)s? (?:has|have|is|are)? ?(?:been )?(?:filled|closed)|not (?:currently )?(?:hiring|accepting applications)|this (?:position|role|job) is closed", re.I)

# Skill word -> other words a job TITLE would use for the same kind of work. A hit through these is a weaker "might be it".
SYN = {w: ("frontend", "front-end", "front end", "javascript", "typescript", "full-stack", "full stack", "fullstack", "ui engineer", "web developer")
       for w in ("react", "reactjs", "vue", "angular", "nextjs", "svelte")}
SYN.update({"javascript": ("frontend", "front-end", "front end", "full-stack", "full stack", "fullstack", "node", "typescript", "web developer"),
            "python": ("backend", "back-end", "back end", "django", "flask", "fastapi", "data engineer", "machine learning"),
            "django": ("python", "backend", "back-end"), "flutter": ("mobile", "dart", "cross-platform"),
            "devops": ("sre", "site reliability", "platform engineer", "infrastructure", "cloud engineer")})

def _terms(strings):
    return {w.rstrip(".") for s in strings for w in re.findall(r"[\w+#.]{2,}", s.lower())} - STOP

def _has_word(word, blob):
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", blob) is not None

def _window(text, terms, size=400):
    """Keep 400 characters, but centred on the first matching word, so a skill named deep in a long post can still be quoted."""
    if len(text) <= size: return text
    low, pos = text.lower(), None
    for t in terms:
        m = re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", low)
        if m and (pos is None or m.start() < pos): pos = m.start()
    if pos is None or pos < size - 60: return text[:size]
    start = max(0, min(pos - 150, len(text) - (size - 3)))
    return "..." + text[start:start + size - 3]

def prefilter(items, spec, cap, days=None, now=None):
    now = now or time.time()
    must = [m.lower() for m in spec.get("must", []) if isinstance(m, str) and m.strip()]
    excl = [e.lower() for e in spec.get("exclude", []) if isinstance(e, str) and e.strip()]
    nice = spec.get("nice", []); nice = [nice] if isinstance(nice, str) else [x for x in nice if isinstance(x, str)] if isinstance(nice, list) else []
    where, not_where = spec.get("where") or [], spec.get("not_where") or []
    q_terms = _terms(spec["queries"] + nice)
    key_terms = q_terms - GENERIC or q_terms  # when the request has real subject words, a hit must match one of them
    seen, scored = set(), []
    for it in items:
        if it["url"] in seen: continue
        seen.add(it["url"])
        if it.get("ts") and it["ts"] > now + 86400: it["ts"] = None  # future date is not trustworthy
        if days and it.get("ts") and it["ts"] < now - days * 86400: continue
        blob = f"{it['title']} {it['text']}".lower()
        if any(_has_word(e, blob) for e in excl): continue
        if CLOSED.search(blob): continue
        raw = f"{it['title']} {it['text']}"
        if not_where and (location.item_region_hit(it, not_where, True) or location.mentions(blob, not_where, raw)): continue
        local = bool(where) and (location.item_region_hit(it, where) or location.mentions(blob, where, raw))
        must_ok = not must or any(_has_word(m, blob) for m in must)  # whole words: "react" is not "reaction"
        if not must_ok and not any(_has_word(p, it["title"].lower()) for m in must for p in SYN.get(m, ())): continue  # a related job title can stand in
        have = _terms([blob])
        overlap = len(q_terms & have)
        syn = False
        if overlap == 0 or not (key_terms & have):
            title = it["title"].lower()
            if any(_has_word(p, title) for k in key_terms for p in SYN.get(k, ())): overlap, syn = 1, True  # same kind of job by another name
            else: continue
        it["_score"] = overlap + 2 * sum(_has_word(m, blob) for m in must) + (it.get("rank_boost") or 0) + (3 if local else 0)  # small tenders and local posts survive the cut
        if local: it["local"] = True
        if syn: it["related_title"] = True
        scored.append(it)
    # Sources take turns (best first), so long posts from one site cannot crowd the others out.
    scored.sort(key=lambda x: (-x["_score"], -(x.get("ts") or 0)))
    turn = {}
    for it in scored:
        it["_turn"] = turn[it["source"]] = turn.get(it["source"], 0) + 1
    top = sorted(scored, key=lambda x: x["_turn"])[:cap]
    for it in scored: del it["_turn"]
    top.sort(key=lambda x: (not x.get("local") if where else 0, -(x.get("ts") or 0)))   # a named place: local first; always newest first within a group, undated last
    for it in top:
        it["text"] = _window(it["text"], must or sorted(key_terms))
        it["age_days"] = None if not it.get("ts") else max(0, int((now - it["ts"]) // 86400))
    return top
