"""Source adapters. Each takes (queries, recency_days, arg) and returns items.
Raise core.Blocked only if the whole source is unusable; partial failures use core.warn().
A bad record or a blocked query never throws away what was already collected."""
import json, os, re, time, urllib.parse, xml.etree.ElementTree as ET
import core
from core import get, item, Blocked, Schema, warn

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
BAD = (KeyError, TypeError, AttributeError, ValueError, IndexError)

def _since(days): return int(time.time()) - days * 86400
def _q(s): return urllib.parse.quote_plus(s)
def _slug(s): return urllib.parse.quote(str(s), safe="")

def _add(out, *args, **kw):
    it = item(*args, **kw)
    if it: out.append(it)

def _json(url, headers=None):
    try:
        return json.loads(get(url, headers))
    except ValueError:
        raise Blocked("sent something unreadable")

def _each_query(name, queries, fn):
    """Run fn(query) for each query; a block on one stops the rest but keeps earlier results."""
    out, blocked = [], None
    for q in queries:
        try:
            out += fn(q)
        except Blocked as e:
            blocked = e; break
    if blocked and not out: raise blocked
    if blocked: warn(f"{name} stopped early: {blocked}")
    return out

def _hn_user(h):
    a = h.get("author")
    return f"https://news.ycombinator.com/user?id={_q(a)}" if isinstance(a, str) and a else None

def hn_search(queries, days, arg=None):
    def one(q):
        out = []
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={_q(q)}&tags=(story,comment)&hitsPerPage=30&numericFilters=created_at_i>{_since(days)}"
        for h in (_json(url).get("hits") or []):
            try:
                _add(out, "hn", h.get("title") or h.get("story_title") or "HN comment",
                     h.get("comment_text") or h.get("story_text") or "",
                     f"https://news.ycombinator.com/item?id={h['objectID']}", h.get("created_at_i"),
                     author_url=_hn_user(h))
            except BAD: continue
        return out
    return _each_query("Hacker News", queries, one)

def _hn_thread(title_part):
    """Newest 'Ask HN' monthly thread by the whoishiring account whose title contains title_part."""
    t = _json("https://hn.algolia.com/api/v1/search_by_date?query=" + _q(title_part) + "&tags=story,author_whoishiring&hitsPerPage=10")
    for h in t.get("hits") or []:
        if title_part.lower() in (h.get("title") or "").lower() and h.get("objectID"):
            return h
    return None

def _hn_thread_comments(title_part, label, queries):
    story = _hn_thread(title_part)
    if not story:
        warn(f"Could not find the latest Hacker News thread '{title_part}'.")
        return []
    def one(q):
        out = []
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={_q(q)}&tags=comment,story_{story['objectID']}&hitsPerPage=30"
        for h in (_json(url).get("hits") or []):
            try:
                if str(h.get("parent_id")) != str(story["objectID"]):
                    continue  # replies are chatter, not posts
                _add(out, label, story.get("title", label), h.get("comment_text", ""),
                     f"https://news.ycombinator.com/item?id={h['objectID']}", h.get("created_at_i"),
                     author_url=_hn_user(h))
            except BAD: continue
        return out
    return _each_query("Hacker News", queries, one)

def hn_hiring(queries, days, arg=None):
    # Job seekers often post in the hiring thread by mistake.
    return [i for i in _hn_thread_comments("Who is hiring", "hn_hiring", queries)
            if "willing to relocate:" not in i["text"].lower() and not i["text"].lower().startswith("seeking work")]

# The official account stopped posting this thread after October 2025; a community member posts it since.
# Only these two are trusted, because anyone can post a thread with the same title.
FREELANCE_POSTERS = ("whoishiring", "jon_north")
FREELANCE_TITLE = "ask hn: freelancer? seeking freelancer?"

def _hn_freelance_thread():
    authors = ",".join("author_" + a for a in FREELANCE_POSTERS)
    url = ("https://hn.algolia.com/api/v1/search_by_date?query=Seeking+freelancer&tags=story,(" + authors +
           f")&numericFilters=created_at_i>{_since(60)}&hitsPerPage=10")  # monthly: never fall back to a dead thread
    for h in _json(url).get("hits") or []:
        if h.get("author") in FREELANCE_POSTERS and str(h.get("title") or "").lower().startswith(FREELANCE_TITLE) and h.get("objectID"):
            return h
    return None

def hn_freelance(queries, days, arg=None):
    """Buyers only: people who wrote 'SEEKING FREELANCER' in the monthly freelancer thread.
    Reads the thread itself (up to 300 comments, no search words) and lets the filter match locally,
    because Algolia needs every search word to appear and long phrases found nothing."""
    story = _hn_freelance_thread()
    if not story:
        warn("No current Hacker News freelancer thread found (looked for one from the last 60 days).")
        return []
    out = []
    for page in range(3):
        url = f"https://hn.algolia.com/api/v1/search_by_date?tags=comment,story_{story['objectID']}&hitsPerPage=100&page={page}"
        hits = _json(url).get("hits") or []
        for h in hits:
            try:
                if str(h.get("parent_id")) != str(story["objectID"]): continue
                if not re.match(r"\W*seeking\s+freelancer", re.sub(r"<[^>]+>", " ", h.get("comment_text") or ""), re.I): continue
                _add(out, "hn_freelance", story.get("title", "hn_freelance"), h.get("comment_text", ""),
                     f"https://news.ycombinator.com/item?id={h['objectID']}", h.get("created_at_i"), author_url=_hn_user(h))
            except BAD: continue
        if len(hits) < 100: break
    if not out:
        who = "" if story.get("author") == "whoishiring" else "community-run, "
        warn(f"Checked this Hacker News thread: {story['title']} ({who}https://news.ycombinator.com/item?id={story['objectID']}). Nobody in it is asking to hire a freelancer right now.")
    return out

def hn_wants_hired(queries, days, arg=None):
    return _hn_thread_comments("Who wants to be hired", "hn_wants_hired", queries)

def _gh_headers():
    tok = os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json"}
    if tok: h["Authorization"] = f"Bearer {tok}"
    return h

def github_repos(queries, days, arg=None):
    def one(q):
        out = []
        for r in _json(f"https://api.github.com/search/repositories?q={_q(q)}&sort=stars&per_page=15", _gh_headers()).get("items") or []:
            try:
                _add(out, "github", r["full_name"], r.get("description") or "", r["html_url"], r.get("pushed_at"),
                     {"stars": r.get("stargazers_count"), "license": (r.get("license") or {}).get("spdx_id"),
                      "dead_repo": bool(r.get("archived"))},
                     author_url=(r.get("owner") or {}).get("html_url"))
            except BAD: continue
        return out
    return _each_query("GitHub", queries, one)

def reddit_rss(queries, days, arg="all"):
    """One blocked subreddit never kills the others."""
    out, ns, blocked = [], {"a": "http://www.w3.org/2005/Atom"}, []
    subs = [s for s in (arg or "all").split("+") if s]
    for sub in subs:
        sub, _, mode = sub.partition("|")  # "forhire|offer" = keep only people offering their work
        for q in queries:
            url = (f"https://www.reddit.com/search.rss?q={_q(q)}&sort=new&t=month" if sub == "all"
                   else f"https://www.reddit.com/r/{_slug(sub)}/search.rss?q={_q(q)}&restrict_sr=1&sort=new&t=month")
            try:
                root = ET.fromstring(get(url))
            except Blocked:
                blocked.append(sub); break
            except ET.ParseError:
                continue
            for e in root.findall("a:entry", ns):
                link = e.find("a:link", ns)
                if link is None: continue
                if mode == "offer" and "[for hire]" not in (e.findtext("a:title", "", ns) or "").lower():
                    continue  # r/forhire is mostly employers; keep only people offering their work
                _add(out, "reddit", e.findtext("a:title", "", ns), e.findtext("a:content", "", ns),
                     link.get("href"), e.findtext("a:updated", None, ns),
                     author_url=e.findtext("a:author/a:uri", None, ns))
    if blocked:
        warn("Reddit refused our requests for: " + ", ".join(sorted(set(blocked))) + " (skipped). Reddit often blocks automated reads, even from a home connection, so this is usually not your network.")
    if not out and blocked and len(blocked) == len(subs):
        raise Blocked("Reddit blocked all requests")
    return out

def job_feeds(queries, days, arg=None):
    out, ok = [], 0
    def title(j): return f"{j['title']} @ {j.get('company_name') or 'unknown'}"
    try:
        for j in _json(f"https://remotive.com/api/remote-jobs?search={_q(queries[0])}&limit=30").get("jobs") or []:
            try: _add(out, "remotive", title(j), j.get("description", ""), j.get("url"), j.get("publication_date"))
            except BAD: continue
        ok += 1
    except Blocked as e: warn(f"Remotive skipped: {e}")
    try:
        for j in _json("https://www.arbeitnow.com/api/job-board-api").get("data") or []:
            try: _add(out, "arbeitnow", title(j), j.get("description", ""), j.get("url"), j.get("created_at"))
            except BAD: continue
        ok += 1
    except Blocked as e: warn(f"Arbeitnow skipped: {e}")
    try:
        root = ET.fromstring(get("https://weworkremotely.com/remote-jobs.rss"))
        for it in root.iter("item"):
            _add(out, "weworkremotely", it.findtext("title", ""), it.findtext("description", ""), it.findtext("link", ""), it.findtext("pubDate"))
        ok += 1
    except Blocked as e: warn(f"We Work Remotely skipped: {e}")
    except ET.ParseError: warn("We Work Remotely feed could not be read.")
    if not ok: raise Blocked("all job feeds failed")
    return out

def _user_slugs(slugs):
    extra = os.path.join(os.environ.get("INTENTSCOUT_HOME") or os.path.expanduser("~/.intentscout"), "ats_slugs.json")
    if not os.path.exists(extra): return
    try:
        with open(extra, encoding="utf-8-sig") as f: mine = json.load(f)
        for k, v in mine.items():
            if isinstance(v, list): slugs.setdefault(k, []).extend(str(x) for x in v)
            else: warn(f"Your ats_slugs.json entry '{k}' must be a list (ignored).")
    except (ValueError, OSError, AttributeError):
        warn("Your ~/.intentscout/ats_slugs.json could not be read (ignored).")

def ats_boards(queries, days, arg=None):
    """Public job-board JSON of companies in data/ats_slugs.json (user may add their own). Each slug fails alone."""
    with open(os.path.join(DATA, "ats_slugs.json"), encoding="utf-8-sig") as f: slugs = json.load(f)
    _user_slugs(slugs)
    out, bad = [], []
    def loc(j): return (j.get("location") or {}).get("name", "") if isinstance(j.get("location"), dict) else str(j.get("location") or "")
    for slug in slugs.get("greenhouse", []):
        try:
            for j in _json(f"https://boards-api.greenhouse.io/v1/boards/{_slug(slug)}/jobs").get("jobs") or []:
                try: _add(out, "greenhouse", f"{j['title']} @ {slug}", loc(j), j.get("absolute_url"), j.get("updated_at"), ({"gh": [_slug(slug), int(j["id"])]} if str(j.get("id", "")).isdigit() else None))
                except BAD: continue
        except (Blocked, *BAD): bad.append(slug)
    for slug in slugs.get("lever", []):
        try:
            for j in _json(f"https://api.lever.co/v0/postings/{_slug(slug)}?mode=json"):
                try: _add(out, "lever", f"{j['text']} @ {slug}", f"{(j.get('categories') or {}).get('location') or ''}. {j.get('descriptionPlain') or ''}", j.get("hostedUrl"), j.get("createdAt"))
                except BAD: continue
        except (Blocked, *BAD): bad.append(slug)
    for slug in slugs.get("ashby", []):
        try:
            for j in _json(f"https://api.ashbyhq.com/posting-api/job-board/{_slug(slug)}").get("jobs") or []:
                try: _add(out, "ashby", f"{j['title']} @ {slug}", f"{j.get('location') or ''}. {j.get('descriptionPlain') or ''}", j.get("jobUrl"), j.get("publishedAt"))
                except BAD: continue
        except (Blocked, *BAD): bad.append(slug)
    if bad: warn(f"{len(bad)} company job board{'s' if len(bad) != 1 else ''} did not answer (skipped): " + ", ".join(bad[:5]) + (" and more" if len(bad) > 5 else "") + ".")
    if not out and bad: raise Blocked("no company job board answered")
    return out

# ---- v1.1 sources -------------------------------------------------------------------------------
ATTRIBUTION = {
    "contracts_finder": "Contains public sector information licensed under the Open Government Licence v3.0 (UK Contracts Finder).",
    "stackexchange_softwarerecs": "Questions from Software Recommendations (softwarerecs.stackexchange.com), part of the Stack Exchange network, licensed CC BY-SA; each link goes to the original post and its author.",
    "mastodon_tags": "Public posts on mastodon.social; each link goes to the original post. Posts by accounts that opted out of search indexing, bots and replies are skipped.",
}

CF_BASE = "https://www.contractsfinder.service.gov.uk"
CF_SEARCH = CF_BASE + "/Published/Notices/OCDS/Search"
_UUID_ID = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})-\d+$")

def _size(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0: return None
    return "small" if v < 100_000 else "medium" if v < 1_000_000 else "large"

def contracts_finder(queries, days, arg=None):
    """UK public tenders (formal bids, organisations as buyers). The API has no keyword search, so we read the newest
    notices of the window (up to 3 pages of 100) and let the filter match locally. Open Government Licence v3.
    Never reads the buyer's contact person; closed tenders are dropped."""
    since = time.strftime("%Y-%m-%dT00:00:00", time.gmtime(_since(days)))
    url, out, bad, seen_rel, now = f"{CF_SEARCH}?stages=tender&limit=100&publishedFrom={since}", [], 0, 0, time.time()
    for _ in range(3):
        d = _json(url)
        rels = d.get("releases") if isinstance(d, dict) else None
        if not isinstance(rels, list): raise Schema("Contracts Finder answered in a shape we do not know (the service may have changed)")
        for r in rels:
            seen_rel += 1
            try:
                t = r["tender"]
                m = _UUID_ID.match(r["id"])
                if not m: raise KeyError("id")
                end = core.parse_ts((t.get("tenderPeriod") or {}).get("endDate"))
                if end and end < now: continue  # closed: nobody can bid any more
                val = (t.get("value") or {}).get("amount")
                size = _size(val) if (t.get("value") or {}).get("currency") in (None, "GBP") else None
                sme = (t.get("suitability") or {}).get("sme")
                _add(out, "contracts_finder", t["title"], t.get("description") or "", f"{CF_BASE}/Notice/{m.group(1)}", t.get("datePublished") or r.get("date"),  # first publication, not the latest edit
                     {"buyer": core.clean((r.get("buyer") or {}).get("name"), 120) or None,
                      "value_gbp": val if size else None, "size": size, "sme_suitable": sme if isinstance(sme, bool) else None,
                      "region": "uk", "closes": (t.get("tenderPeriod") or {}).get("endDate"), "method": t.get("procurementMethodDetails"),
                      "rank_boost": 2 if (size == "small" and sme) else 1 if size in ("small", "medium") else 0})
            except BAD: bad += 1; continue
        nxt = (d.get("links") or {}).get("next")
        if len(rels) < 100 or not isinstance(nxt, str) or not nxt.startswith(CF_SEARCH + "?"): break
        url = nxt
    if seen_rel and bad == seen_rel: raise Schema("Contracts Finder records no longer have the fields we read (the service may have changed)")
    return out

def stackexchange_softwarerecs(queries, days, arg=None):
    """'Which software does X?' questions. Free, no key (300 requests a day per address; an optional free key in
    STACKEXCHANGE_KEY raises it). We stop at once when the API sets 'backoff'."""
    key, stop = os.environ.get("STACKEXCHANGE_KEY"), []
    def one(q):
        if stop: return []
        url = ("https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=creation&site=softwarerecs&filter=withbody&pagesize=20"
               f"&fromdate={_since(days)}&q={_q(q)}" + (f"&key={_q(key)}" if key else ""))
        d = _json(url)
        if not isinstance(d, dict) or not isinstance(d.get("items"), list): raise Schema("Stack Exchange answered in a shape we do not know")
        if isinstance(d.get("quota_remaining"), int) and d["quota_remaining"] < 20:
            warn("Stack Exchange's free daily allowance for this address is almost used up; it will refuse more requests until tomorrow."); stop.append(1)
        if d.get("backoff"):
            warn(f"Stack Exchange asked us to wait {d['backoff']} seconds, so we stopped after this search word."); stop.append(1)
        out, bad = [], 0
        for h in d["items"]:
            try:
                o = h.get("owner") or {}
                _add(out, "stackexchange_softwarerecs", h["title"], h.get("body") or "", h["link"], h.get("creation_date"),
                     {"answered": bool(h.get("is_answered")), "answer_count": h.get("answer_count"), "license": h.get("content_license")},
                     author_url=o.get("link") if o.get("user_type") == "registered" else None)
            except BAD: bad += 1; continue
        if d["items"] and bad == len(d["items"]): raise Schema("Stack Exchange records no longer have the fields we read")
        return out
    return _each_query("Stack Exchange", queries, one)

_AD = re.compile(r"\b(we(?:'re| are) hiring|now hiring|is hiring|are hiring|apply (?:now|here|today)|job opening|open position)\b", re.I)
DEFAULT_TAGS = "getfedihired+forhire+lookingforwork"

def mastodon_tags(queries, days, arg=None):
    """Public hashtag timelines on mastodon.social (its keyword search needs a login, so only tags work).
    Skips bots, replies, boosts, non-public posts and accounts that opted out of search indexing."""
    tags = [t for t in re.split(r"[+,\s]+", arg or DEFAULT_TAGS) if re.fullmatch(r"\w{2,40}", t)][:6]
    if not tags: raise Blocked("no valid hashtag given")
    out, blocked, seen_n, bad = [], None, 0, 0
    for tag in tags:
        max_id = None
        for _ in range(2):
            url = f"https://mastodon.social/api/v1/timelines/tag/{_slug(tag.lower())}?limit=40" + (f"&max_id={_q(max_id)}" if max_id else "")
            try: d = _json(url)
            except Blocked as e: blocked = e; break
            if not isinstance(d, list): raise Schema("Mastodon answered in a shape we do not know")
            for st in d:
                seen_n += 1
                try:
                    a = st["account"]
                    if (a.get("bot") or a.get("noindex") is True or a.get("indexable") is False
                            or st.get("reblog") or st.get("in_reply_to_id") or st.get("visibility") != "public"): continue
                    text = st["content"]
                    if "hiring" not in tags and _AD.search(core.clean(text, 1000)): continue  # employers' ads: not a person offering work
                    _add(out, "mastodon_tags", core.clean(text, 80), text, st["url"], st.get("created_at"), {"tag": tag}, author_url=a.get("url"))
                except BAD: bad += 1; continue
            if len(d) < 40: break
            max_id = d[-1].get("id") if isinstance(d[-1], dict) else None
            if not max_id: break
    if seen_n and bad == seen_n: raise Schema("Mastodon posts no longer have the fields we read")
    if blocked and not out: raise blocked
    if blocked: warn(f"Mastodon stopped early: {blocked}")
    return out

# ---- bring your own feed: an RSS or Atom address the user supplies (never searched for, never guessed) ----
def _feed_items(url):
    url = core.allow_user_url(url)
    if not url: raise Blocked("that is not a usable https feed address")
    if not core.robots_ok(url, lambda u, h=None: get(u, h)): raise Blocked("the site's robots.txt does not allow automated reads of it")
    body = get(url, {"Accept": "application/atom+xml, application/rss+xml, application/xml;q=0.9, */*;q=0.1"})
    if "<!ENTITY" in body[:5000].upper(): raise Blocked("feed uses XML entities (refused for safety)")
    try: root = ET.fromstring(body)
    except ET.ParseError: raise Schema("that address did not return a readable RSS or Atom feed")
    host, out = urllib.parse.urlparse(url).hostname, []
    def t(e, *names):
        for n in names:
            x = e.find(n)
            if x is not None and (x.text or "").strip(): return x.text
        return ""
    A = "{http://www.w3.org/2005/Atom}"
    for e in list(root.iter("item"))[:50]:
        _add(out, "own_feed", t(e, "title"), t(e, "description", "{http://purl.org/rss/1.0/modules/content/}encoded"), t(e, "link"), t(e, "pubDate", "{http://purl.org/dc/elements/1.1/}date"), {"feed": host})
    for e in list(root.iter(A + "entry"))[:50]:
        links = [l for l in e.findall(A + "link") if l.get("rel") in (None, "alternate")]
        _add(out, "own_feed", t(e, A + "title"), t(e, A + "content", A + "summary"), links[0].get("href") if links else "", t(e, A + "published", A + "updated"), {"feed": host})
    if not out and not (root.tag.endswith("rss") or root.tag.endswith("feed") or root.tag.endswith("RDF")): raise Schema("that address is not an RSS or Atom feed")
    return out

def own_feed(queries, days, arg=None):
    if not arg: raise Blocked("own_feed needs an address, for example own_feed:https://example.com/feed.xml")
    return _feed_items(arg)

def feeds_file():
    return os.path.join(os.environ.get("INTENTSCOUT_HOME") or os.path.expanduser("~/.intentscout"), "feeds.txt")

def my_feeds(queries, days, arg=None):
    """Every feed address listed in ~/.intentscout/feeds.txt (one per line, # for comments, at most 10)."""
    try:
        with open(feeds_file(), encoding="utf-8-sig") as f: urls = [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")][:10]
    except OSError: raise Blocked("no ~/.intentscout/feeds.txt")
    out, bad = [], []
    for u in urls:
        try: out += _feed_items(u)
        except Blocked as e: bad.append(f"{urllib.parse.urlparse(u).hostname or 'a feed'} ({e})")
    if bad: warn("Your own feeds skipped: " + "; ".join(bad[:5]) + ".")
    if not out and bad: raise Blocked("none of your own feeds could be read")
    return out

REGISTRY = {"hn_search": hn_search, "hn_hiring": hn_hiring, "hn_wants_hired": hn_wants_hired, "hn_freelance": hn_freelance,
            "github_repos": github_repos, "reddit_rss": reddit_rss,
            "job_feeds": job_feeds, "ats_boards": ats_boards,
            "contracts_finder": contracts_finder, "stackexchange_softwarerecs": stackexchange_softwarerecs, "mastodon_tags": mastodon_tags,
            "own_feed": own_feed, "my_feeds": my_feeds}


def describe_greenhouse(items, spec_terms, cap=10):
    """Greenhouse's list has only a title and place. For the best few kept listings, read the one-job page so the skills can be checked.
    Each fetch fails alone; text becomes a window around the first matching word. Returns how many were described."""
    n = 0
    for it in items:
        gh = it.pop("gh", None)
        if n >= cap or it.get("source") != "greenhouse" or not gh: continue
        try:
            d = _json(f"https://boards-api.greenhouse.io/v1/boards/{gh[0]}/jobs/{gh[1]}")
            body = core.clean(d.get("content") or "", 6000)
        except (Blocked, *BAD):
            continue
        low = body.lower()
        pos = min([low.find(t) for t in spec_terms if t and low.find(t) >= 0] or [0])
        start = max(0, pos - 120)
        it["text"] = (it["text"] + ". " + body[start:start + 500])[:600]
        it["described"] = True
        n += 1
    return n
