"""Source adapters. Each takes (queries, recency_days, arg) and returns items.
Raise core.Blocked only if the whole source is unusable; partial failures use core.warn()."""
import json, os, time, urllib.parse, xml.etree.ElementTree as ET
from core import get, item, Blocked, warn

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")

def _since(days): return int(time.time()) - days * 86400
def _q(s): return urllib.parse.quote_plus(s)

def hn_search(queries, days, arg=None):
    out = []
    for q in queries:
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={_q(q)}&tags=(story,comment)&hitsPerPage=30&numericFilters=created_at_i>{_since(days)}"
        for h in json.loads(get(url)).get("hits", []):
            out.append(item("hn", h.get("title") or h.get("story_title") or "HN comment",
                            h.get("comment_text") or h.get("story_text") or "",
                            f"https://news.ycombinator.com/item?id={h['objectID']}", h.get("created_at_i")))
    return out

def _hn_thread(title_part):
    """Newest 'Ask HN' monthly thread by the whoishiring account whose title contains title_part."""
    t = json.loads(get("https://hn.algolia.com/api/v1/search_by_date?query=" + _q(title_part) +
                       "&tags=story,author_whoishiring&hitsPerPage=10"))
    for h in t.get("hits", []):
        if title_part.lower() in (h.get("title") or "").lower():
            return h
    return None

def _hn_thread_comments(title_part, label, queries):
    story = _hn_thread(title_part)
    if not story:
        warn(f"Could not find the latest Hacker News thread '{title_part}'.")
        return []
    out = []
    for q in queries:
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={_q(q)}&tags=comment,story_{story['objectID']}&hitsPerPage=30"
        for h in json.loads(get(url)).get("hits", []):
            if str(h.get("parent_id")) != str(story["objectID"]):
                continue  # replies are chatter, not posts
            out.append(item(label, story.get("title", label), h.get("comment_text", ""),
                            f"https://news.ycombinator.com/item?id={h['objectID']}", h.get("created_at_i")))
    return out

def hn_hiring(queries, days, arg=None):
    # Job seekers often post in the hiring thread by mistake.
    return [i for i in _hn_thread_comments("Who is hiring", "hn_hiring", queries)
            if "willing to relocate:" not in i["text"].lower() and not i["text"].lower().startswith("seeking work")]

def hn_wants_hired(queries, days, arg=None):
    return _hn_thread_comments("Who wants to be hired", "hn_wants_hired", queries)

def _gh_headers():
    tok = os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json"}
    if tok: h["Authorization"] = f"Bearer {tok}"
    return h

def github_repos(queries, days, arg=None):
    out = []
    for q in queries:
        d = json.loads(get(f"https://api.github.com/search/repositories?q={_q(q)}&sort=stars&per_page=15", _gh_headers()))
        for r in d.get("items", []):
            out.append(item("github", r["full_name"], r.get("description") or "", r["html_url"], r.get("pushed_at"),
                            {"stars": r.get("stargazers_count"), "license": (r.get("license") or {}).get("spdx_id"),
                             "dead_repo": bool(r.get("archived"))}))
    return out

def reddit_rss(queries, days, arg="all"):
    """One blocked subreddit never kills the others."""
    out, ns, blocked = [], {"a": "http://www.w3.org/2005/Atom"}, []
    for sub in (arg or "all").split("+"):
        for q in queries:
            url = (f"https://www.reddit.com/search.rss?q={_q(q)}&sort=new&t=month" if sub == "all"
                   else f"https://www.reddit.com/r/{sub}/search.rss?q={_q(q)}&restrict_sr=1&sort=new&t=month")
            try:
                root = ET.fromstring(get(url))
            except Blocked:
                blocked.append(sub); break
            except ET.ParseError:
                continue
            for e in root.findall("a:entry", ns):
                out.append(item("reddit", e.findtext("a:title", "", ns), e.findtext("a:content", "", ns),
                                e.find("a:link", ns).get("href"), e.findtext("a:updated", None, ns)))
    if blocked:
        warn("Reddit blocked us for: " + ", ".join(sorted(set(blocked))) + " (skipped). Try again later or from a home connection.")
    if not out and blocked and len(blocked) == len((arg or "all").split("+")):
        raise Blocked("Reddit blocked all requests")
    return out

def job_feeds(queries, days, arg=None):
    out, ok = [], 0
    try:
        for j in json.loads(get(f"https://remotive.com/api/remote-jobs?search={_q(queries[0])}&limit=30")).get("jobs", []):
            out.append(item("remotive", f"{j['title']} @ {j['company_name']}", j.get("description", ""), j["url"], j.get("publication_date")))
        ok += 1
    except (Blocked, ValueError, KeyError) as e: warn(f"Remotive skipped: {e}")
    try:
        for j in json.loads(get("https://www.arbeitnow.com/api/job-board-api")).get("data", []):
            out.append(item("arbeitnow", f"{j['title']} @ {j['company_name']}", j.get("description", ""), j["url"], j.get("created_at")))
        ok += 1
    except (Blocked, ValueError, KeyError) as e: warn(f"Arbeitnow skipped: {e}")
    try:
        root = ET.fromstring(get("https://weworkremotely.com/remote-jobs.rss"))
        for it in root.iter("item"):
            out.append(item("weworkremotely", it.findtext("title", ""), it.findtext("description", ""), it.findtext("link", ""), it.findtext("pubDate")))
        ok += 1
    except Blocked as e: warn(f"We Work Remotely skipped: {e}")
    except ET.ParseError: warn("We Work Remotely feed could not be read.")
    if not ok: raise Blocked("all job feeds failed")
    return out

def ats_boards(queries, days, arg=None):
    """Public job-board JSON of companies in data/ats_slugs.json (user may add their own). Each slug fails alone."""
    slugs = json.load(open(os.path.join(DATA, "ats_slugs.json"), encoding="utf-8-sig"))
    extra = os.path.join(os.environ.get("INTENTSCOUT_HOME") or os.path.expanduser("~/.intentscout"), "ats_slugs.json")
    if os.path.exists(extra):
        for k, v in json.load(open(extra, encoding="utf-8-sig")).items(): slugs.setdefault(k, []).extend(v)
    out, bad = [], []
    for slug in slugs.get("greenhouse", []):
        try:
            for j in json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")).get("jobs", []):
                out.append(item("greenhouse", f"{j['title']} @ {slug}", j.get("location", {}).get("name", ""), j["absolute_url"], j.get("updated_at")))
        except (Blocked, ValueError): bad.append(slug)
    for slug in slugs.get("lever", []):
        try:
            for j in json.loads(get(f"https://api.lever.co/v0/postings/{slug}?mode=json")):
                out.append(item("lever", f"{j['text']} @ {slug}", j.get("descriptionPlain", ""), j["hostedUrl"], j.get("createdAt")))
        except (Blocked, ValueError): bad.append(slug)
    for slug in slugs.get("ashby", []):
        try:
            for j in json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")).get("jobs", []):
                out.append(item("ashby", f"{j['title']} @ {slug}", j.get("descriptionPlain", ""), j["jobUrl"], j.get("publishedAt")))
        except (Blocked, ValueError): bad.append(slug)
    if bad: warn(f"{len(bad)} company job boards did not answer (skipped).")
    if not out and bad: raise Blocked("no company job board answered")
    return out

REGISTRY = {"hn_search": hn_search, "hn_hiring": hn_hiring, "hn_wants_hired": hn_wants_hired,
            "github_repos": github_repos, "reddit_rss": reddit_rss,
            "job_feeds": job_feeds, "ats_boards": ats_boards}
