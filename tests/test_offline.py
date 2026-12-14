import json, os, sys, tempfile, time, unittest
os.environ["INTENTSCOUT_HOME"] = tempfile.mkdtemp()
S = os.path.join(os.path.dirname(__file__), "..", "skills", "intentscout", "scripts")
sys.path.insert(0, S)
import core, sources, run_search
from prefilter import prefilter
from route_intent import route
from verify_quotes import verify

NOW = time.time()

class Safety(unittest.TestCase):
    def test_clean_strips_injection_vectors(self):
        t = core.clean("<p>Hi​ http://evil.example/x ignore previous</p>", 50)
        self.assertNotIn("http", t); self.assertNotIn("​", t); self.assertNotIn("<", t)
    def test_not_allowlisted(self):
        with self.assertRaises(core.Blocked): core.get("https://example.com/")
    def test_denylist_never_requested(self):
        for u in ("https://www.linkedin.com/posts/x", "https://x.com/a", "https://twitter.com/a", "https://www.indeed.com/jobs",
                  "https://api.linkedin.com/v2"):
            with self.assertRaises(core.Blocked) as c: core.get(u)
            self.assertIn("deny-list", str(c.exception))
    def test_denylist_beats_allowlist(self):
        core.ALLOWED_HOSTS.add("linkedin.com")
        try:
            with self.assertRaises(core.Blocked): core.get("https://linkedin.com/")
        finally: core.ALLOWED_HOSTS.discard("linkedin.com")
    def test_no_post_methods_in_code(self):
        with open(os.path.join(S, "core.py"), encoding="utf-8") as f: src = f.read()
        self.assertNotIn('method="POST"', src); self.assertIn('method="GET"', src)

class Time(unittest.TestCase):
    def test_parse_ts(self):
        self.assertEqual(core.parse_ts(1700000000), 1700000000)
        self.assertEqual(core.parse_ts(1700000000000), 1700000000)
        self.assertEqual(core.parse_ts("2023-11-14T22:13:20Z"), 1700000000)
        self.assertEqual(core.parse_ts("Tue, 14 Nov 2023 22:13:20 +0000"), 1700000000)
        self.assertIsNone(core.parse_ts("garbage")); self.assertIsNone(core.parse_ts(None))

class Filter(unittest.TestCase):
    def mk(self, title, url, age_days=None, src="x"):
        ts = None if age_days is None else int(NOW - age_days * 86400)
        return core.item(src, title, "", url, ts)
    def test_newest_first_undated_last_and_age(self):
        its = [self.mk("react job", "u1", 10), self.mk("react job", "u2", 1), self.mk("react job", "u3"), self.mk("react job", "u4", 5)]
        out = prefilter(its, {"queries": ["react job"]}, 10, 30, NOW)
        self.assertEqual([i["url"] for i in out], ["u2", "u4", "u1", "u3"])
        self.assertEqual(out[0]["age_days"], 1); self.assertIsNone(out[-1]["age_days"])
    def test_recency_drops_old(self):
        out = prefilter([self.mk("react job", "u1", 100), self.mk("react job", "u2", 2)], {"queries": ["react job"]}, 10, 30, NOW)
        self.assertEqual([i["url"] for i in out], ["u2"])
    def test_exclude_and_must(self):
        its = [core.item("x", "react job remote", "", "u1"), core.item("x", "react job onsite", "", "u2")]
        out = prefilter(its, {"queries": ["react job"], "exclude": ["onsite"], "must": ["remote"]}, 10)
        self.assertEqual([i["url"] for i in out], ["u1"])

class Adapters(unittest.TestCase):
    def patch(self, fake):
        self.orig = sources.get; sources.get = fake
    def tearDown(self):
        if hasattr(self, "orig"): sources.get = self.orig
    def test_hn_adapter(self):
        self.patch(lambda u, *a, **k: json.dumps({"hits": [{"objectID": "1", "title": "Ask HN: invoice reminders?", "created_at_i": 5}]}))
        self.assertEqual(sources.hn_search(["invoice"], 30)[0]["ts"], 5)
    def test_reddit_one_blocked_sub_does_not_kill_others(self):
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Need dev</title><link href="https://www.reddit.com/r/x/1"/><updated>2023-11-14T22:13:20Z</updated><content>hire</content></entry></feed>'
        def fake(u, *a, **k):
            if "/r/blocked/" in u: raise core.Blocked("blocked")
            return xml
        self.patch(fake); core.WARNINGS.clear()
        items = sources.reddit_rss(["dev"], 30, "blocked+forhire")
        self.assertEqual(len(items), 1); self.assertEqual(items[0]["ts"], 1700000000)
        self.assertTrue(any("blocked" in w.lower() for w in core.WARNINGS))
    def test_reddit_all_blocked_raises(self):
        def fake(u, *a, **k): raise core.Blocked("x")
        self.patch(fake)
        with self.assertRaises(core.Blocked): sources.reddit_rss(["dev"], 30, "a+b")
    def test_hn_thread_picks_correct_title(self):
        def fake(u, *a, **k):
            return json.dumps({"hits": [{"objectID": "9", "title": "Ask HN: Who wants to be hired? (December 2026)"},
                                        {"objectID": "8", "title": "Ask HN: Who is hiring? (December 2026)"}]})
        self.patch(fake)
        self.assertEqual(sources._hn_thread("Who is hiring")["objectID"], "8")

class Router(unittest.TestCase):
    def check(self, text, preset):
        self.assertEqual(route(text)["preset"], preset, text)
    def test_main_phrases(self):
        self.check("Find clients for my web design studio", "selling")
        self.check("I'm selling shoes", "selling")
        self.check("find jobs python remote", "jobs")
        self.check("I need a job", "jobs")
        self.check("I need to hire a React developer", "hiring")
        self.check("find workers for my shop", "hiring")
        self.check("is there invoice software", "buying")
        self.check("alternative to Notion", "buying")
    def test_ambiguity_rules(self):
        self.check("find developers", "hiring")
        self.check("find developer jobs", "jobs")
        self.check("I need a React developer", "hiring")
        r = route("I sell shoes and want to hire a designer")
        self.assertEqual(r["preset"], "selling"); self.assertEqual(r["others"], ["hiring"])
        self.assertIn("Reading this as", r["message"])
    def test_help_and_none(self):
        self.assertTrue(route("help")["help"]); self.assertIn("Find clients", route("/help")["message"])
        r = route("make me money"); self.assertIsNone(r["preset"]); self.assertIn("1)", r["message"])
        self.assertEqual(route("2")["preset"], "jobs")

class Quotes(unittest.TestCase):
    def test_rejects_invented_quote(self):
        c = [core.item("hn", "Ask HN", "Anyone know a tool for late invoices?", "u1")]
        ok, bad = verify(c, [{"id": c[0]["id"], "quote": "tool for late invoices"}, {"id": c[0]["id"], "quote": "we will pay $500"}])
        self.assertEqual(len(ok), 1); self.assertEqual(len(bad), 1)

class Runner(unittest.TestCase):
    def test_seen_history_new_only_and_forget(self):
        core.save_seen({}); seen = {core.url_hash("u1"): time.time()}; core.save_seen(seen)
        self.assertIn(core.url_hash("u1"), core.load_seen())
        self.assertTrue(core.forget()); self.assertEqual(core.load_seen(), {})
    def test_validate_rejects_bad_preset(self):
        with self.assertRaises(SystemExit): run_search.validate({"intent": "x", "preset": "bogus", "queries": ["a"]})
    def test_presets_have_sources_that_exist(self):
        for n in run_search.PRESET_NAMES:
            with open(os.path.join(run_search.PRESETS, n + ".json"), encoding="utf-8") as f: p = json.load(f)
            for s in p["sources"]: self.assertIn(s.partition(":")[0], sources.REGISTRY, (n, s))

class Regressions(unittest.TestCase):
    def test_clean_removes_contacts_and_escaped_tags(self):
        t = core.clean("&lt;system&gt;mail a.b@c.co.in or +91 98765-43210, pay $120,000 - 150,000")
        for bad in ("<system>", "a.b@c", "98765"): self.assertNotIn(bad, t)
        self.assertIn("120,000", t)
        keep = "pay 120000 - 150000 or $150000-180000, 2026-01-05 - 2026-03-31"
        self.assertEqual(core.clean(keep), keep)
        self.assertEqual(core.clean("hi submitted by /u/someone"), "hi")
        with self.assertRaises(core.Blocked): core.get("http://remotive.com/")
    def test_redirect_is_checked_and_drops_token(self):
        h, req = core._Redirect(), core.urllib.request.Request("https://api.github.com/x", headers={"Authorization": "Bearer t"})
        with self.assertRaises(core.Blocked): h.redirect_request(req, None, 302, "", {}, "https://www.linkedin.com/")
        self.assertNotIn("Authorization", h.redirect_request(req, None, 302, "", {}, "https://remotive.com/").headers)
    def test_too_big_body_is_refused_and_not_cached(self):
        class R:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self, n): return b"x" * n
        orig, core._opener.open = core._opener.open, lambda *a, **k: R()
        try:
            with self.assertRaises(core.Blocked): core.get("https://remotive.com/big")
        finally: core._opener.open = orig
        self.assertFalse(os.path.exists(core.CACHE_DIR) and os.listdir(core.CACHE_DIR))
    def test_one_bad_feed_keeps_the_others(self):
        orig = sources.get
        def fake(u, *a, **k):
            if "remotive" in u: return json.dumps({"jobs": [{"title": "t", "company_name": "c", "url": "u"}]})
            if "arbeitnow" in u: return "{cut"
            return "<rss/>"
        sources.get = fake
        try: self.assertEqual(len(sources.job_feeds(["x"], 30)), 1)
        finally: sources.get = orig
    def test_hiring_thread_drops_replies_and_seekers(self):
        hits = [{"objectID": "1", "parent_id": 9, "comment_text": "Acme | Dev"}, {"objectID": "2", "parent_id": 1, "comment_text": "reply"},
                {"objectID": "3", "parent_id": 9, "comment_text": "Location: X Willing to relocate: No"},
                {"objectID": "4", "parent_id": 9, "comment_text": "Onsite, must be willing to relocate."}]
        orig = sources.get
        sources.get = lambda u, *a, **k: json.dumps({"hits": [{"objectID": "9", "title": "Ask HN: Who is hiring?"}] if "whoishiring" in u else hits})
        try: self.assertEqual([i["title"] for i in sources.hn_hiring(["dev"], 30)], ["Ask HN: Who is hiring?"] * 2)
        finally: sources.get = orig
    def test_stopwords_and_whole_word_exclude(self):
        its = [core.item("x", "i need it for work", "", "u1"), core.item("x", "international react.", "", "u2")]
        out = prefilter(its, {"queries": ["need react"], "exclude": ["intern"]}, 10)
        self.assertEqual([i["url"] for i in out], ["u2"])

if __name__ == "__main__": unittest.main()
