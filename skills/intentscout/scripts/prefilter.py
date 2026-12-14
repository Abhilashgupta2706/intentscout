"""Keyword prefilter: recency, dedupe, drop excluded, score by term overlap, cap, then newest first. No LLM."""
import re, time

# Words that appear in almost any post and so say nothing about relevance.
STOP = {"need", "for", "looking", "the", "and", "with", "anyone", "can", "who", "you", "any", "how", "are", "that", "want", "recommend"}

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
        it["_score"] = overlap + 2 * sum(m in blob for m in must) + (1 if it["source"] == "hn_hiring" else 0)
        scored.append(it)
    scored.sort(key=lambda x: -x["_score"])
    top = scored[:cap]
    top.sort(key=lambda x: -(x.get("ts") or 0))   # newest first, undated last
    for it in top:
        it["age_days"] = None if not it.get("ts") else max(0, int((now - it["ts"]) // 86400))
    return top
