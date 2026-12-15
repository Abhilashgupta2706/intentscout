"""Location understanding. Default is worldwide: nothing is restricted until the user names a real place.
Places come from data/places.json (countries, big cities, a few regions); anything not in that file is NOT a place, so
"jobs in Python" or "from LinkedIn" restrict nothing. "in India" includes, "outside India" / "except in India" excludes,
"I live in Pune but want jobs abroad" excludes India. Free sources have no location field, so places are matched as words
in the post text. Stdlib only."""
import json, os, re

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "places.json")
with open(_DATA, encoding="utf-8") as _f: _D = json.load(_f)
PLACES, AMBIG, NEUTRAL = _D["places"], _D["ambiguous"], _D["neutralise"]

_ALIAS = {}  # alias -> place key
_ADJ = {}    # adjective ("indian") -> place key; only valid after only / -based / non- / not
for k, v in PLACES.items():
    for a in v.get("aliases", []): _ALIAS.setdefault(a.lower(), k)
    for a in v.get("adjectives", []): _ADJ[a.lower()] = k

HOME_ABROAD = (r"\b(?:abroad|overseas|videsh|foreign|international|outside\s+(?:my|the)\s+country|out\s+of\s+(?:the\s+)?country)\b"
               r"|\boutside\s*[.!?]?\s*$")
WORLDWIDE = r"\b(?:worldwide|world\s*wide|anywhere|globally|global|any\s+country|all\s+over(?:\s+the\s+world)?)\b"
BOTH = r"\b(?:(?:or|and)\s+(?:abroad|overseas|outside|anywhere|worldwide|elsewhere|other\s+countries)|both\s+inside\s+and\s+outside)\b"
SEP = r"(?:\s*(?:,|/|&|\band\b|\bor\b)\s*)"
NEG = (r"(?:outside(?:\s+of)?(?:\s+(?:the|my)\s+country)?(?:\s+(?:like|such\s+as))?|except(?:\s+for)?|excluding|exclude|not|no|non[- ]?|other\s+than|apart\s+from"
       r"|anywhere\s+but|besides|without|beyond|bahar|bhar)")
CANCEL = r"(?:(?:doesn't|does\s+not|don't|do\s+not|need\s+not|needn't)\s+(?:have\s+to\s+)?be\s+(?:in\s+)?|not\s+necessarily\s+(?:in\s+)?|not\s+only\s+(?:in\s+)?)$"
POS = r"(?:in|from|near|around|within|across|inside|at|to|based\s+in|located\s+in)"
HOME = r"\b(?:i|we)\s*(?:'m|'re|am|are|live|reside|stay|work|study)\s+(?:currently\s+|now\s+)?(?:in|at|from)\s*$|\bmy\s+(?:team|family|company|office|home)\s+(?:is\s+)?(?:in|at)\s*$"
AFTER_NOT = r"\s*(?:(?:se|ke)\s+bahar|ke\s+alawa|ke\s+siwa|ke\s+bina|ko\s+chh?od(?:kar|\s+ke)?|chh?od\s+ke|chh?od\s+kar|ke\s+ilawa)\b"
AFTER_IN = r"\s*(?:only\b|-?\s*based\b|(?:me|mein|mai|men|में|ke|ka|ki)(?![\w]))"
CLIENT_NOUN = r"\s+(?:clients?|customers?|companies|businesses|firms|agencies|startups?|buyers?|employers)\b"

def label(key):
    v = PLACES.get(key)
    return v["label"] if v else key.title()

def _members(key, seen=None):
    """Countries and cities inside a region (or a country's cities); the place itself for a city."""
    v = PLACES.get(key)
    if not v: return {key}
    out = {key}
    if v["type"] == "region":
        for m in v.get("members", []): out |= _members(m)
    elif v["type"] == "country":
        out |= {k for k, x in PLACES.items() if x.get("country") == key}
    return out

def covers(keys):
    """Places a source or post can be in for a request that INCLUDES keys: the places, what is inside them, and a city's country."""
    out = set()
    for k in keys or []:
        out |= _members(k)
        c = (PLACES.get(k) or {}).get("country")
        if c: out.add(c)
    return out

def contains(keys):
    """Places an EXCLUSION removes: the places and what is inside them (excluding London does not exclude the UK)."""
    out = set()
    for k in keys or []: out |= _members(k)
    return out

_cache = {}
def _alias_re(keys):
    t = tuple(sorted(keys))
    if t not in _cache:
        al = {a for k in keys for a in PLACES.get(k, {"aliases": [k]})["aliases"] if a not in AMBIG}
        al |= {a for k in keys for a in PLACES.get(k, {}).get("adjectives", []) if a not in ("polish",)}  # "Indian startup" is evidence too
        def one(a): return (r"(?<!latin )(?<!south )(?<!north )(?<!central )" if a == "america" else "") + re.escape(a)
        _cache[t] = re.compile(r"(?<![\w])(?:" + "|".join(one(a) for a in sorted(al, key=len, reverse=True)) + r")(?![\w])") if al else None
    return _cache[t]

def _neutralise(s):
    s = re.sub(r"\bu\.s\.a?\.?(?=\W|$)", "usa", s.lower()); s = s.replace("u.k.", "uk")
    for n in NEUTRAL: s = s.replace(n, " ")
    return s

def mentions(blob, keys, raw=None):
    """True if a post names any place inside keys as a whole word. 'US' also counts when written in capitals."""
    if not keys: return False
    ks = contains(keys)
    rx = _alias_re(ks)
    if rx and rx.search(_neutralise(blob)): return True
    if "us" in ks and raw and re.search(r"(?<![\w'])US(?![\w'])", raw): return True
    return False

SOURCE_REGIONS = {"contracts_finder": {"uk"}}  # sources that only cover some places; every other source is worldwide

def source_allowed(name, where, not_where):
    cover = SOURCE_REGIONS.get(name)
    if not cover: return True
    if where and not (cover & covers(where)): return False
    if not_where and cover <= contains(not_where): return False
    return True

def source_scope(name):
    c = SOURCE_REGIONS.get(name)
    return "its coverage is limited to " + " and ".join(label(r) for r in sorted(c)) if c else None

def item_region_hit(it, keys, exclude=False):
    return bool(it.get("region")) and it["region"] in (contains(keys) if exclude else covers(keys))

# ---- parsing -------------------------------------------------------------------------------------------------
def _mentions(orig):
    """[(start, end, key, is_adjective)] for every place named in the request. Ambiguous names (Georgia, Jersey, Turkey...)
    need a capital letter; a place followed by a capitalised word is part of a name ("Delhi Sweets") and is skipped."""
    low = orig.lower(); out = []
    dead = [(m.start(), m.end()) for n in NEUTRAL for m in re.finditer(re.escape(n), low)]  # "New England" is not England
    names = sorted(set(_ALIAS) | set(_ADJ), key=len, reverse=True)
    for m in re.finditer(r"(?<![\w])(?:" + "|".join(re.escape(n) for n in names) + r")(?![\w])", low):
        a, s, e = m.group(), m.start(), m.end()
        if any(x <= s < y or x < e <= y for x, y in dead): continue
        if a in AMBIG and not (orig[s:s + 1].isupper()): continue
        if a in ("us", "la", "sf", "nz", "blr", "nz") and orig[s:e] != a.upper(): continue  # only the capitalised form is a place
        tail = orig[e:]
        nxt = re.match(r"\s+([A-Z][a-z]+)", tail)
        if nxt and orig[s:s + 1].isupper() and nxt.group(1).lower() not in _ALIAS and nxt.group(1).lower() not in _ADJ: continue  # a name: "Washington Post", "Delhi Sweets"
        if tail.startswith("'s") or tail.startswith("’s"): continue
        out.append((s, e, _ALIAS.get(a) or _ADJ[a], a in _ADJ and a not in _ALIAS))
    if re.search(r"(?<![\w])US(?![\w'])", orig):
        for m in re.finditer(r"(?<![\w])US(?![\w'])", orig): out.append((m.start(), m.end(), "us", False))
    return sorted(set(out))

def parse(text):
    """-> {"where": [...], "not_where": [...], "label": "India" | "anywhere except India" | "", "text": text without the place phrases, "ask": None | question}"""
    orig = re.sub(r"(?i)\bu\.s\.a?\b\.?", "USA", text or "").replace("’", "'")
    low = orig.lower()
    where, not_where, home, cut, ask = [], [], [], [], None
    abroad = re.search(HOME_ABROAD, low)
    mem = _mentions(orig)
    prev = None  # (kind, end) of the last classified mention, for lists "in India, UK and Canada"
    for s, e, key, adj in mem:
        before = low[max(0, s - 40):s]
        kind, start, end = None, s, e
        tail_not = re.match(AFTER_NOT, low[e:])
        m = re.search(CANCEL, before)
        if m: cut.append((s - (len(before) - m.start()), e)); continue  # "not only in India", "doesn't have to be in India": no restriction
        m = re.search(NEG + r"(?:\s+(?:the|in|from))*\s*(?:based\s+)?$", before)
        if tail_not: kind, end = "not", e + tail_not.end()  # "india ke bahar", "india se bahar"
        elif m: kind, start = "not", s - (len(before) - m.start())
        else:
            m = re.search(HOME, before)
            if m: kind, start = "home", s - (len(before) - m.start())
            else:
                m = re.search(r"\b" + POS + r"(?:\s+the)?\s*$", before) or re.search(r"\bremote\s+(?:in\s+)?$", before)
                suffix = re.match(AFTER_IN, low[e:])
                if m: kind, start = "in", s - (len(before) - m.start())
                elif suffix: kind, end = "in", e + suffix.end()
                elif re.search(r"\bonly\s*$", before): kind, start = "in", s - (len(before) - re.search(r"\bonly\s*$", before).start())  # "only Indian clients"
                elif adj and re.match(CLIENT_NOUN, low[e:]): kind = "in"  # "American clients"
                elif prev and re.fullmatch(SEP + r"(?:the\s+)?", low[prev[1]:s]): kind, start = prev[0], s - len(low[prev[1]:s])  # list continuation
                elif not adj and (low[:s].strip(" ,.:;!?") == "" or low[e:].strip(" ,.:;!?") == "") and not re.search(r"\bnot\b", low): kind = "in"  # "India jobs", "jobs India"
        if adj and kind == "in" and not (re.match(AFTER_IN, low[e:]) or re.search(r"\bonly\s*$", before) or re.match(CLIENT_NOUN, low[e:])): kind = None  # "Indian restaurant" is a style, not a place
        if kind is None: continue
        if AMBIG.get(low[s:e]):  # "Georgia": country or US state? Ask instead of guessing.
            ask = ask or AMBIG[low[s:e]]; continue
        prev = (kind, end)
        cut.append((start, end))
        {"not": not_where, "in": where, "home": home}[kind].append(key)
    if re.search(BOTH, low):  # "in India or abroad", "both inside and outside India": no restriction
        cut.append(re.search(BOTH, low).span()); where, not_where, home = [], [], []
    elif re.search(WORLDWIDE, low) and home and not where and not not_where:
        home = []  # "I am from India, find clients worldwide": where they live is not a filter
    elif abroad:
        cut.append(abroad.span())
        if home: not_where += [(PLACES.get(h) or {}).get("country") or h for h in home]; home = []
        elif not where and not not_where: ask = "Abroad from where? Tell me the country to leave out (for example 'outside India')."
    elif home and not where and not not_where: where += home  # "I'm in Pune looking for jobs": the only place named is where they want it
    for w, q in AMBIG.items():  # names that are not in the table because they are too ambiguous to guess
        if q and w not in _ALIAS and re.search(r"\b(?:" + POS + r")\s+" + w.title() + r"\b", orig): ask = ask or q
    if re.search(r"\btier[\s-]*(2|ii|two)\b", low): ask = ask or _D["ask"]["tier"]
    clean = orig
    for s, e in sorted(set(cut), reverse=True): clean = clean[:s] + " " + clean[e:]
    clean = re.sub(r"\s+", " ", clean).strip(" ,.;")
    clean = re.sub(r"^(?:and|or|but|also|ke|se|ki|ka)\s+|\s+(?:and|or|but|also|ke|se|ki|ka|but want)$", "", clean, flags=re.I).strip(" ,.;")
    where, not_where = list(dict.fromkeys(where)), list(dict.fromkeys(not_where))
    both = set(where) & set(not_where)  # named both ways: restrict nothing for it
    where, not_where = [w for w in where if w not in both], [w for w in not_where if w not in both]
    parts = []
    if where: parts.append(_join([label(w) for w in where], "and"))
    if not_where: parts.append(("anywhere except " if not where else "not ") + _join([label(w) for w in not_where], "or"))
    return {"where": where, "not_where": not_where, "label": ", ".join(parts), "text": clean, "ask": ask}

def _join(xs, word):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {word} " + xs[-1]
