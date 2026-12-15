"""Shared safe helpers: allowlisted GET-only HTTP, deny-list, rate limiting, cache, sanitising, state. Stdlib only."""
import calendar, datetime, email.utils, hashlib, html, http.client, json, os, re, shutil, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser, zlib

UA = "intentscout/1.1 (open-source read-only research tool; +https://github.com/Abhilashgupta2706/intentscout)"
ALLOWED_HOSTS = {
    "hn.algolia.com", "api.github.com", "www.reddit.com", "weworkremotely.com", "remotive.com",
    "www.arbeitnow.com", "boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com",
    "www.contractsfinder.service.gov.uk", "api.stackexchange.com", "mastodon.social",
}
BUILTIN_HOSTS = frozenset(ALLOWED_HOSTS)  # hosts a user-supplied feed may never override
# Never requested, ever, even if someone adds them to the allowlist by mistake.
DENY_DOMAINS = ("lnkd.in", "t.co", "linkedin.com", "x.com", "twitter.com", "indeed.com", "glassdoor.com", "upwork.com", "fiverr.com")
MIN_INTERVAL = {"www.reddit.com": 2.0, "api.github.com": 2.0, "www.contractsfinder.service.gov.uk": 1.0, "api.stackexchange.com": 1.0, "mastodon.social": 1.0}
DEFAULT_INTERVAL = 0.5
HOME = os.environ.get("INTENTSCOUT_HOME") or os.path.expanduser("~/.intentscout")
CACHE_DIR = os.path.join(HOME, "cache")
CACHE_TTL = 3600
MAX_BYTES = 12_000_000
_last = {}
WARNINGS = []


class Blocked(Exception):
    pass


class Unreachable(Blocked):
    """The connection itself failed (offline, or a sandbox that only allows some websites)."""


FETCHED = []      # hosts that answered a live request this run
UNREACHABLE = []  # hosts the connection to failed this run


class Schema(Blocked):
    """The site answered, but not in the shape we expect: the source probably changed. Never shown as an empty result."""


def warn(msg):
    WARNINGS.append(msg)


_REGIONAL = re.compile(r"(^|\.)(linkedin|indeed|glassdoor|upwork|fiverr|twitter)\.(com?\.)?[a-z]{2}$")  # indeed.co.in, linkedin.cn


def _denied(host):
    import unicodedata
    host = unicodedata.normalize("NFKC", host or "").lower().replace("\u3002", ".").rstrip(".")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return True  # unparseable host: refuse
    return any(host == d or host.endswith("." + d) for d in DENY_DOMAINS) or bool(_REGIONAL.search(host))


CONTACT_HOSTS = ("wa.me", "whatsapp.com", "t.me", "telegram.me", "telegram.dog", "telegram.org", "discord.gg", "discord.com", "discordapp.com", "signal.me", "calendly.com", "cal.com", "m.me", "telegram.org", "web.telegram.org", "zoom.us", "linktr.ee")
_NEEDS_QUERY = ("watch", "open", "details", "view", "item", "page", "show", "index.php", "profile.php")
_NOISE_HOSTS = ("reddit.com", "redd.it", "redditmedia.com", "ycombinator.com", "algolia.com", "mastodon.social",
                "arbeitnow.", "remotive.com", "weworkremotely.com")  # job boards' own footer and tracking links


_FEDI_PATH = re.compile(r"/@[\w.-]{1,40}(/\d{1,25})?")  # mastodon profile and post paths contain an @ that is not an email


def safe_url(u):
    """Reference links only: https, real dotted hostname (no IP), not deny-listed, no userinfo, no query or fragment."""
    if not isinstance(u, str) or len(u) > 300: return None
    if re.search(r"[\s\u202a-\u202e\u2066-\u2069\x00-\x1f\x7f\\]", u.strip()): return None
    try:
        p = urllib.parse.urlparse(u.strip())
        host = (p.hostname or "").lower()
    except ValueError:
        return None
    if p.scheme != "https" or not host or "." not in host or p.username or p.password: return None
    if "%" in p.netloc or not re.fullmatch(r"[a-z0-9.-]+", host) or re.fullmatch(r"[\d.]+", host) or _denied(host): return None
    if any(host == d or host.endswith("." + d) for d in CONTACT_HOSTS) or ("@" in urllib.parse.unquote(p.path) and not _FEDI_PATH.fullmatch(p.path)) or re.search(r"\d{8,}", re.sub(r"[\s+()-]", "", urllib.parse.unquote(p.path))): return None  # contact channels are never reference links
    if _BARE_SITE.search(urllib.parse.unquote(p.path)): return None  # archive or redirect wrapper around a blocked site
    if p.query and p.path.rstrip("/").rsplit("/", 1)[-1] in _NEEDS_QUERY: return None  # opens nothing without its query
    return urllib.parse.urlunparse((p.scheme, p.netloc, p.path, "", "", ""))


def _check(url):
    parts = urllib.parse.urlparse(url)
    host = parts.hostname or ""
    if _denied(host):
        raise Blocked(f"{host} is never requested (deny-list)")
    if host not in ALLOWED_HOSTS:
        raise Blocked(f"{host} is not on the allowlist")
    if parts.scheme != "https":
        raise Blocked("https only")
    return host


USER_HOSTS = set()  # hosts that came from a feed address the user typed


def _site(host):
    return ".".join((host or "").split(".")[-2:])


def _follow_same_site(old, new):
    """A user's feed may move inside its own site (www.python.org -> peps.python.org). Same site, https, and still public-looking only."""
    old_host = (urllib.parse.urlparse(old).hostname or "").lower()
    new_host = (urllib.parse.urlparse(new).hostname or "").lower()
    if old_host in USER_HOSTS and new_host not in ALLOWED_HOSTS and _site(new_host) == _site(old_host):
        if allow_user_url(new): USER_HOSTS.add(new_host)


class _Redirect(urllib.request.HTTPRedirectHandler):
    """A redirect must pass the same host check, and never carries our token to another host."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _follow_same_site(req.full_url, newurl)
        host = _check(newurl)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and host != urllib.parse.urlparse(req.full_url).hostname:
            new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(_Redirect)


def _unzip(raw, enc):
    """Stack Exchange always compresses. Decompression is capped, so a small bomb cannot fill memory."""
    if raw[:2] == b"\x1f\x8b" or (enc or "").lower() == "gzip":
        try:
            return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, MAX_BYTES + 1)
        except zlib.error:
            raise Blocked("sent compressed data we could not read")
    return raw


def get(url, headers=None, timeout=15, use_cache=True):
    """GET only, allowlisted hosts only, deny-list enforced. Returns body text. Raises Blocked."""
    host = _check(url)
    key = os.path.join(CACHE_DIR, hashlib.sha256(url.encode()).hexdigest())
    if use_cache and os.path.exists(key) and time.time() - os.path.getmtime(key) < CACHE_TTL:
        try:
            with open(key, encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            pass  # unreadable cache entry: fetch fresh
    wait = MIN_INTERVAL.get(host, DEFAULT_INTERVAL) - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip", **(headers or {})}, method="GET")
    try:
        with _opener.open(req, timeout=timeout) as r:
            raw = _unzip(r.read(MAX_BYTES + 1), getattr(getattr(r, "headers", None), "get", lambda k: None)("Content-Encoding"))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Blocked(f"{host} blocked or rate-limited us (HTTP {e.code})")
        raise Blocked(f"{host} returned HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
        if host not in UNREACHABLE: UNREACHABLE.append(host)
        raise Unreachable(f"could not reach {host} (network blocked or offline)")
    finally:
        _last[host] = time.time()
    if host not in FETCHED: FETCHED.append(host)
    if len(raw) > MAX_BYTES:
        raise Blocked(f"{host} sent too much data")
    body = raw.decode("utf-8", "replace")
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(key, "w", encoding="utf-8") as f:
            f.write(body)
    except OSError:
        pass  # a read-only home must not break a search that worked
    return body


def allow_user_url(url):
    """A feed address the user typed: https, a real public-looking hostname, not deny-listed. Adds only that host. Returns the URL or None."""
    try:
        p = urllib.parse.urlparse((url or "").strip())
        host, port = (p.hostname or "").lower(), p.port
    except ValueError:
        return None
    if (p.scheme != "https" or not host or "." not in host or p.username or p.password or port not in (None, 443)
            or not re.fullmatch(r"[a-z0-9.-]+", host) or re.fullmatch(r"[\d.]+", host) or len(url) > 400
            or host.endswith((".local", ".internal", ".lan", ".localhost", ".home.arpa")) or _denied(host)):
        return None
    ALLOWED_HOSTS.add(host)
    USER_HOSTS.add(host)
    return urllib.parse.urlunparse((p.scheme, p.netloc, p.path or "/", "", p.query, ""))


def robots_ok(url, fetch=None):
    """True when the site's robots.txt lets our user agent fetch this URL. A missing robots.txt (404) means yes; a broken one means no."""
    p = urllib.parse.urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse((fetch or get)(f"{p.scheme}://{p.netloc}/robots.txt", {"Accept": "text/plain"}).splitlines())
    except Blocked as e:
        if "HTTP 404" in str(e) or "HTTP 410" in str(e): return True
        return False
    return rp.can_fetch("intentscout", url)


_TAG = re.compile(r"</?[a-zA-Z!][^<>]*>")  # real tags only: "<100k" survives, no slow backtracking
_URL = re.compile(r"https?://\S+")
_ZW = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WS = re.compile(r"\s+")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(\.[\w-]+)+")
_EMAIL2 = re.compile(r"(?<![\w.+-])[\w.+-]+(?:\s+(?:at|\(at\)|\[at\])\s+[\w-]+\s+(?:dot|\(dot\)|\[dot\])\s+\w+"
                     r"|\s*[\[({]\s*(?:at|@)\s*[\])}]\s*[\w-]+(?:(?:\.|\s*[\[({]\s*dot\s*[\])}]\s*)[\w-]+)+"
                     r"|\s+@\s*(?:[\w-]+\.)+[a-z]{2,}\b)", re.I)
_PHONE = re.compile(r"\+?\(?\d[\d\s().-]{8,}\d")


# Blocked and contact sites typed without "https://", which _URL does not catch.
_BARE_SITE = re.compile(r"(?<![a-z0-9])(?:(?:linkedin|indeed|glassdoor|upwork|fiverr|twitter)\.(?:com?\.)?[a-z]{2,3}|x\.com|t\.co|lnkd\.in|wa\.me|whatsapp\.com|t\.me|telegram\.(?:me|dog|org)|discord(?:app)?\.(?:gg|com))\.?(?::\d+)?[/\\?#]", re.I)


_BYLINE = re.compile(r"submitted by\s+/u/\S+")


def _no_phone(m):
    s = m.group()
    if re.fullmatch(r"\d{2,4}000\s*-\s*\d{2,4}000", s):
        return s  # salary range
    d = re.match(r"(?:\d{4}-\d\d-\d\d[\s().-]*)+", s)
    if d:
        return d.group() + _PHONE.sub(_no_phone, s[d.end():])  # keep leading dates, check the rest once
    return "[phone removed]" if sum(ch.isdigit() for ch in s) >= 10 else s


def clean(text, limit=400):
    """Strip HTML, zero-width chars, URLs, emails and phone numbers; collapse space; truncate. Scraped text is data only."""
    t = _TAG.sub(" ", html.unescape(text or ""))
    t = _ZW.sub("", t)
    t = _URL.sub("", t)
    t = _EMAIL.sub("[email removed]", t)
    t = _EMAIL2.sub("[email removed]", t)
    t = re.sub(r"\S+", lambda m: "[link removed]" if _BARE_SITE.search(m.group()) else m.group(), t)  # after emails, so no half address stays
    t = _PHONE.sub(_no_phone, t)
    t = _BYLINE.sub("", t)
    return _WS.sub(" ", t).strip()[:limit]


def parse_ts(v):
    """Epoch seconds from epoch (s or ms), ISO-8601 or RFC-822. None if unknown."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        try:
            return int(v / 1000) if v > 1e11 else int(v)
        except (OverflowError, ValueError):
            return None
    s = str(v).strip()
    if s.isascii() and s.isdigit():
        try: return parse_ts(int(s))
        except ValueError: return None
    try:
        return calendar.timegm(datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).utctimetuple())
    except ValueError:
        pass
    try:
        return int(email.utils.parsedate_to_datetime(s).timestamp())
    except (TypeError, ValueError, OverflowError):
        return None


_HREF = re.compile(r"""href=["'](https?://[^"'\s<>]+)""", re.I)
_BARE = re.compile(r"https?://[^\s<>\"'\]]+", re.I)
_ANCHOR = re.compile(r"<a\b[^<>]*>[^<]*</a>", re.I)  # anchor text is often a cut-off copy of the href
_ASSET = re.compile(r"\.(gif|jpe?g|png|webp|svg)$", re.I)


def _cut_paren(u):
    """Stop at the first ")" that the link did not open (markdown, "(see url)")."""
    depth = 0
    for i, ch in enumerate(u):
        if ch == "(": depth += 1
        elif ch == ")":
            if not depth: return u[:i]
            depth -= 1
    return u


def links_in(raw, limit=3):
    """Links the poster put in their own post (portfolio, site). Reference only, never fetched."""
    t = html.unescape(raw or "")
    seen, out = set(), []
    for u in _HREF.findall(t) + _BARE.findall(_ANCHOR.sub(" ", t)):
        if len(u) > 600 or u.rstrip(")],;:!?").endswith(("...", "\u2026")): continue  # cut off by the source site
        u = _cut_paren(u).rstrip(".,;:!?*_")
        if u in seen or len(u) > 300: continue
        seen.add(u)
        u = safe_url(u)
        if not u or any(h in u.split("/")[2].lower() for h in _NOISE_HOSTS) or u in out or _ASSET.search(u): continue
        out.append(u)
        if len(out) >= limit: break
    return out


_TRACK = re.compile(r"^(utm_.*|fbclid|gclid|msclkid|mc_[a-z]+|ref|ref_src|referrer|source|campaign|_hsenc|_hsmi|igshid|yclid|trk|trkid)$", re.I)


def strip_tracking(url):
    """Remove analytics parameters (utm_*, fbclid, ...) from a link; keep the ones the page needs (e.g. gh_jid)."""
    try:
        p = urllib.parse.urlparse(url)
        if not p.query: return url
        keep = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not _TRACK.match(k)]
        return urllib.parse.urlunparse(p._replace(query=urllib.parse.urlencode(keep)))
    except ValueError:
        return url


def item(source, title, text, url, ts=None, extra=None, author_url=None):
    if not isinstance(url, str) or not url.strip():
        return None  # callers drop records without a usable link
    url = strip_tracking(url.strip())
    try:
        _p = urllib.parse.urlparse(url.strip())
        if (_p.scheme and _p.scheme not in ("http", "https")) or (_p.hostname and _denied(_p.hostname)):
            return None  # no odd schemes and no deny-listed sites, even as a link
    except ValueError:
        return None
    iid = hashlib.sha1(url.encode()).hexdigest()[:10]
    return {"id": iid, "source": source, "title": clean(title, 160), "text": clean(text, 4000), "url": url,  # prefilter matches on this, then cuts to 400
            "ts": parse_ts(ts), "links": links_in(text),
            "author_url": (author_url if isinstance(author_url, str) and re.fullmatch(r"https://news\.ycombinator\.com/user\?id=[\w-]{1,40}", author_url) else safe_url(author_url)),
            **(extra or {})}


# ---- local state: seen history (URL hashes only, no content) ----
def _seen_path():
    return os.path.join(HOME, "seen.json")


def load_seen():
    try:
        with open(_seen_path()) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def save_seen(seen, keep_days=30):
    cutoff = time.time() - keep_days * 86400
    seen = {k: v for k, v in seen.items() if v >= cutoff}
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(_seen_path(), "w") as f:
            json.dump(seen, f)
    except OSError:
        warn("Could not save the 'already seen' list (folder not writable).")


def url_hash(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def purge_cache():
    """Cached pages hold other people's posts: delete them once stale."""
    try:
        for name in os.listdir(CACHE_DIR):
            p = os.path.join(CACHE_DIR, name)
            if time.time() - os.path.getmtime(p) >= CACHE_TTL:
                os.remove(p)
    except OSError:
        pass


def forget():
    had = os.path.exists(CACHE_DIR)
    shutil.rmtree(CACHE_DIR, ignore_errors=True)
    try:
        os.remove(_seen_path())
        return True
    except OSError:
        return had


# ---- per-source health: a source that finds nothing run after run is flagged, not shown as a quiet day ----
def record_health(status, today=None):
    """status: {source: 'ok (N found)' | 'skipped: ...'}. Returns {source: consecutive zero-result runs} (only sources with >= 1)."""
    path = os.path.join(HOME, "health.json")
    try:
        with open(path) as f: h = json.load(f)
        if not isinstance(h, dict): h = {}
    except (OSError, ValueError):
        h = {}
    out = {}
    today = today or time.strftime("%Y-%m-%d")
    days = h.setdefault("_day", {}) if isinstance(h.get("_day", {}), dict) else h.setdefault("_day", {})
    for name, st in status.items():
        if not str(st).startswith("ok"): continue  # blocked is reported on its own
        n = int(str(st).split("(")[1].split()[0]) if "(" in str(st) else 0
        prev = h.get(name, 0) if isinstance(h.get(name, 0), int) else 0
        if n: h[name] = 0
        elif days.get(name) != today: h[name] = prev + 1  # a quiet source counts once per day, so several runs in one day are not "a streak"
        else: h[name] = prev
        days[name] = today
        if h[name]: out[name] = h[name]
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(path, "w") as f: json.dump(h, f)
    except OSError:
        pass
    return out
