"""Keyword prefilter: recency, dedupe, drop excluded, score by term overlap, cap, then newest first. No LLM."""
import re, time

# Words that appear in almost any post and so say nothing about relevance.
STOP = {"need", "for", "looking", "the", "and", "with", "anyone", "can", "who", "you", "any", "how", "are", "that", "want", "recommend",
        "an", "to", "of", "in", "on", "is", "it", "my", "me", "we", "our", "or", "be", "at", "as", "by", "if", "so",
        "do", "am", "some", "from", "this", "your"}

def _terms(strings):
    return {w.rstrip(".") for s in strings for w in re.findall(r"[\w+#.]{2,}", s.lower())} - STOP

def _has_word(word, blob):
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", blob) is not None

def prefilter(items, spec, cap, days=None, now=None):
    now = now or time.time()
    must = [m.lower() for m in spec.get("must", []) if isinstance(m, str) and m.strip()]
    excl = [e.lower() for e in spec.get("exclude", []) if isinstance(e, str) and e.strip()]
    nice = spec.get("nice", []); nice = [nice] if isinstance(nice, str) else [x for x in nice if isinstance(x, str)] if isinstance(nice, list) else []
    q_terms = _terms(spec["queries"] + nice)
    seen, scored = set(), []
    for it in items:
        if it["url"] in seen: continue
        seen.add(it["url"])
        if it.get("ts") and it["ts"] > now + 86400: it["ts"] = None  # future date is not trustworthy
        if days and it.get("ts") and it["ts"] < now - days * 86400: continue
        blob = f"{it['title']} {it['text']}".lower()
        if any(_has_word(e, blob) for e in excl): continue
        if must and not any(m in blob for m in must): continue
        overlap = len(q_terms & _terms([blob]))
        if overlap == 0: continue
        it["_score"] = overlap + 2 * sum(m in blob for m in must)
        scored.append(it)
    # Sources take turns (best first), so long posts from one site cannot crowd the others out.
    scored.sort(key=lambda x: (-x["_score"], -(x.get("ts") or 0)))
    turn = {}
    for it in scored:
        it["_turn"] = turn[it["source"]] = turn.get(it["source"], 0) + 1
    top = sorted(scored, key=lambda x: x["_turn"])[:cap]
    for it in scored: del it["_turn"]
    top.sort(key=lambda x: -(x.get("ts") or 0))   # newest first, undated last
    for it in top:
        it["text"] = it["text"][:400]
        it["age_days"] = None if not it.get("ts") else max(0, int((now - it["ts"]) // 86400))
    return top
