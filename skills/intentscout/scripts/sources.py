"""Source adapters. Each takes (queries, recency_days, arg) and returns items.
Raise core.Blocked only if the whole source is unusable; partial failures use core.warn().
A bad record or a blocked query never throws away what was already collected."""
import json, os, re, time, urllib.parse, xml.etree.ElementTree as ET
from core import get, item, Blocked, warn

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
                try: _add(out, "greenhouse", f"{j['title']} @ {slug}", loc(j), j.get("absolute_url"), j.get("updated_at"))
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

REGISTRY = {"hn_search": hn_search, "hn_hiring": hn_hiring, "hn_wants_hired": hn_wants_hired, "hn_freelance": hn_freelance,
            "github_repos": github_repos, "reddit_rss": reddit_rss,
            "job_feeds": job_feeds, "ats_boards": ats_boards}
