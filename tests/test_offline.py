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
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>[FOR HIRE] Need dev</title><link href="https://www.reddit.com/r/x/1"/><updated>2023-11-14T22:13:20Z</updated><content>hire</content></entry></feed>'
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

class Round1Fixes(unittest.TestCase):
    """Bugs found by the first QA round: one bad record must never drop a whole source."""
    def patch(self, fake):
        self.orig = sources.get; sources.get = fake
    def tearDown(self):
        if hasattr(self, "orig"): sources.get = self.orig
    def test_ats_odd_records_survive(self):
        def fake(u, *a, **k):
            if "greenhouse" in u: return json.dumps({"jobs": [{"title": "A", "location": None, "absolute_url": "https://x/1"}, {"title": "B"}]})
            if "lever" in u: return json.dumps({"ok": False})
            return json.dumps({"jobs": [{"title": "C", "jobUrl": None}]})
        self.patch(fake)
        out = sources.ats_boards(["x"], 30)
        self.assertEqual([i["title"] for i in out][:1], ["A @ stripe"])
    def test_null_job_url_does_not_kill_feeds(self):
        def fake(u, *a, **k):
            if "remotive" in u: return json.dumps({"jobs": [{"title": "t", "company_name": None, "url": None}, {"title": "u", "company_name": "c", "url": "https://r/2"}]})
            if "arbeitnow" in u: return json.dumps({"data": [{"title": "z", "company_name": "c", "url": "https://a/1"}]})
            return "<rss/>"
        self.patch(fake)
        self.assertEqual(len(sources.job_feeds(["x"], 30)), 2)
    def test_reddit_entry_without_link(self):
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>no link</title></entry><entry><title>[FOR HIRE] ok</title><link href="https://www.reddit.com/r/x/1"/></entry></feed>'
        self.patch(lambda u, *a, **k: xml)
        self.assertEqual(len(sources.reddit_rss(["dev"], 30, "forhire")), 1)
    def test_blocked_second_query_keeps_first_results(self):
        calls = []
        def fake(u, *a, **k):
            calls.append(u)
            if len(calls) > 1: raise core.Blocked("rate limited")
            return json.dumps({"hits": [{"objectID": "1", "title": "t", "created_at_i": 5}]})
        self.patch(fake); core.WARNINGS.clear()
        self.assertEqual(len(sources.hn_search(["a", "b"], 30)), 1)
        self.assertTrue(core.WARNINGS)
    def test_hidden_unicode_is_stripped(self):
        t = core.clean("a\U000e0041\u202eb\u00adc\x07d")
        self.assertEqual(t, "abcd")
    def test_parse_ts_odd_values(self):
        for v in ("\u00b2", float("inf"), True, "", "99999999999999999999"):
            core.parse_ts(v)
        self.assertIsNone(core.parse_ts(True))
    def test_validate_bad_numbers_and_queries(self):
        for bad in ({"max_items": "abc"}, {"queries": [1]}, {"queries": [" "]}, {"recency_days": "x"}, {"max_items": 1e999}, {"sources": [1]}):
            spec = {"intent": "x", "preset": "jobs", "queries": ["a"], **bad}
            with self.assertRaises(SystemExit): run_search.validate(spec)
        for bad in (-5, 0, True):
            with self.assertRaises(SystemExit): run_search.validate({"intent": "x", "preset": "jobs", "queries": ["a"], "max_items": bad})
        spec = {"intent": "x", "preset": "jobs", "queries": ["a"], "max_items": None, "recency_days": None, "nice": None, "must": "remote"}
        run_search.validate(spec); self.assertEqual((spec["max_items"], spec["must"], spec["nice"]), (30, ["remote"], []))
        self.assertNotIn("recency_days", spec)
    def test_empty_must_exclude_ignored(self):
        its = [core.item("x", "react job", "", "u1")]
        self.assertEqual(len(prefilter(its, {"queries": ["react"], "exclude": [""], "must": [""]}, 10)), 1)
    def test_non_latin_query_matches(self):
        its = [core.item("x", "d\u00e9veloppeur senior", "", "u1")]
        self.assertEqual(len(prefilter(its, {"queries": ["d\u00e9veloppeur"]}, 10)), 1)
    def test_seen_file_wrong_type(self):
        os.makedirs(core.HOME, exist_ok=True)
        for content in ("[]", "null", '{"a": "x"}'):
            with open(os.path.join(core.HOME, "seen.json"), "w") as f: f.write(content)
            self.assertEqual(core.load_seen(), {})
    def test_quote_rules(self):
        c = [core.item("hn", "Ask", "Anyone know a reactive tool for late invoices?", "https://u/1")]
        cid = c[0]["id"]
        ok, bad = verify(c, [{"id": cid, "quote": "act"}, {"id": cid, "quote": "tool for late invoices"}, "junk", {"id": 123, "quote": "tool for late invoices"}])
        self.assertEqual(len(ok), 1); self.assertEqual(len(bad), 2)
        ok, _ = verify([{"id": "1234567890", "title": "t", "text": "tool for late invoices", "url": "u", "source": "s"}],
                       [{"id": 1234567890, "quote": "tool for late invoices"}])
        self.assertEqual(len(ok), 1)

class RealUserPhrases(unittest.TestCase):
    CASES = {
      "jobs": ["pls find me work", "FIND ME A JOB", "need work", "need a job", "job", "jobs", "gig", "remote jobs", "open to work",
               "job for fresher python", "mujhe naukri chahiye", "hire me", "I'm a freelance developer looking for work", "companies hiring python"],
      "selling": ["looking 4 clients", "fnd clients for my shop", "find cliens", "clients", "customers", "leads for my agency", "sell my course",
                  "who buys stuff like mine", "who needs a website", "i do video editing and need clients", "mujhe client chahiye"],
      "hiring": ["hiring", "any1 need a dev", "need accountant", "need a designer", "need a plumber", "find me a developer", "we are hiring a designer",
                 "hiring a plumber in Pune", "mujhe developer hire karna hai", "looking for freelancers to hire"],
      "buying": ["invoice app", "software", "best crm software", "want to buy a crm", "find me a tool to track expenses", "koi accha invoice software batao"],
    }
    def test_phrases(self):
        for preset, xs in self.CASES.items():
            for x in xs: self.assertEqual(route(x)["preset"], preset, x)
    def test_no_intent_and_help(self):
        for x in ("make me money", "asdf", "123", "hello", "tell me a joke"): self.assertIsNone(route(x)["preset"], x)
        for x in ("help me", "help please", "how do you work?", "", "?"): self.assertTrue(route(x)["help"], x)
    def test_topic_is_short_and_mixed_intent_cut(self):
        self.assertLessEqual(len(route("find jobs " + "python " * 500)["topic"]), 80)
        r = route("I sell shoes and want to hire a designer")
        self.assertEqual((r["preset"], r["topic"], r["others"]), ("selling", "shoes", ["hiring"]))
        self.assertEqual(route("I'm a freelance developer looking for work")["topic"], "freelance developer")
    def test_hire_me_means_jobs(self):
        self.assertIn("looking for work", route("hire me")["message"])

class Repo(unittest.TestCase):
    def test_schema_exists_and_not_ignored(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        self.assertTrue(os.path.exists(os.path.join(root, "skills", "intentscout", "schemas", "search_spec.json")))
        with open(os.path.join(root, ".gitignore")) as f: g = f.read()
        self.assertNotIn("\nsearch_spec.json", g)

class Round2Fixes(unittest.TestCase):
    CASES = {
      "selling": ["can u find me some people who want logos", "people asking for a web developer", "WHO IS LOOKING FOR A TUTOR", "lead gen",
                  "mere liye customers dhundo", "findclientsformyyogastudio", "find web design clients", "no jobs please just clients",
                  "find people complaining about their current crm", "customers kaha milenge for my tiffin service"],
      "jobs": ["i'm job hunting, remote python roles", "nurse looking for night shift openings", "work from home opportunities", "Jobs?", "jobs!"],
      "hiring": ["need a nanny", "looking for a babysitter in mumbai", "tutors needed", "looking for bakers", "need an electrician urgently", "i need a lawyer"],
    }
    def test_more_phrases(self):
        for preset, xs in self.CASES.items():
            for x in xs: self.assertEqual(route(x)["preset"], preset, x)
    def test_other_meanings_of_hire_and_negation(self):
        for x in ("i want to hire purchase a car", "dont want a job", "i dont want to hire anyone", "hall hire for my event"):
            self.assertIsNone(route(x)["preset"], x)
    def test_second_intent_found(self):
        self.assertEqual(route("find jobs and clients")["others"], ["jobs"] if route("find jobs and clients")["preset"] == "selling" else ["selling"])
        self.assertTrue(route("find me a job or maybe clients for my photography")["others"])
    def test_topics_skip_filler(self):
        self.assertEqual(route("i need a lawyer")["topic"], "lawyer")
        self.assertEqual(route("need an electrician urgently")["topic"], "electrician urgently")
        self.assertEqual(route("mujhe naukri chahiye")["topic"], "")
        self.assertEqual(route("find web design clients")["topic"], "web design")
        self.assertEqual(route("I need a React developer")["topic"], "react developer")
    def test_adversarial_input_is_fast(self):
        t0 = time.time()
        for x in ("find " * 5000, "looking for " * 600, "hire " * 1000 + "jobs", "need a " * 2000 + "x"): route(x)
        self.assertLess(time.time() - t0, 3)
    def test_json_lists_and_nulls_from_sources(self):
        orig = sources.get
        sources.get = lambda u, *a, **k: json.dumps({"hits": None, "jobs": None, "data": None, "items": None})
        try:
            self.assertEqual(sources.hn_search(["a"], 30), [])
            self.assertEqual(sources.github_repos(["a"], 30), [])
        finally: sources.get = orig


class HiringWork(unittest.TestCase):
    def test_no_github_people_source(self):
        self.assertNotIn("github_people", sources.REGISTRY)
        with open(os.path.join(os.path.dirname(__file__), "..", "skills", "intentscout", "presets", "hiring.json"), encoding="utf-8") as f: d = json.load(f)
        self.assertEqual(d["sources"], ["hn_wants_hired", "reddit_rss:forhire|offer", "mastodon_tags:getfedihired+forhire+lookingforwork"])


class PanelFindings(unittest.TestCase):
    def test_phrases(self):
        for text, preset, topic in (("hire react dev", "hiring", "react developer"), ("need a waiter", "hiring", "waiter"),
                                    ("i have no clients", "selling", None), ("any1 hiring freshers pls", "jobs", None),
                                    ("not looking for work, hiring a designer", "hiring", None), ("electrician jobs", "jobs", "electrician"),
                                    ("remote react jobs", "jobs", "remote react"), ("help me find a job", "jobs", ""),
                                    ("koi plumber chahiye", "hiring", "plumber"), ("looking for work as electrician", "jobs", "electrician")):
            r = route(text)
            self.assertEqual(r["preset"], preset, text)
            if topic is not None: self.assertEqual(r["topic"], topic, text)
        self.assertNotEqual(route("want to hire me?")["preset"], "hiring")
    def test_contacts_and_tags(self):
        for s in ("john [at] gmail.com", "john(at)gmail(dot)com", "john @ gmail.com", "2024-03-01 - 415-555-2671"):
            t = core.clean(s); self.assertIn("removed]", t, s); self.assertNotIn("gmail", t); self.assertNotIn("2671", t)
        self.assertEqual(core.clean("salary <100k, remote > office"), "salary <100k, remote > office")
    def test_matches_past_400_chars_but_outputs_400(self):
        it = core.item("x", "job", "word " * 200 + "kubernetes", "u1")
        out = prefilter([it], {"queries": ["kubernetes"]}, 5)
        self.assertEqual(len(out), 1); self.assertEqual(len(out[0]["text"]), 400)
    def test_filler_words_do_not_match(self):
        self.assertEqual(prefilter([core.item("x", "it is on to an end", "", "u1")], {"queries": ["looking to buy an art"]}, 5), [])

class SecondRound(unittest.TestCase):
    def test_one_long_source_cannot_crowd_out_others(self):
        its = [core.item("hn_hiring", "python remote backend", "", f"h{i}") for i in range(10)] + [core.item("ats", "python", "", "a1")]
        out = prefilter(its, {"queries": ["python remote backend"]}, 4)
        self.assertEqual(sum(i["source"] == "ats" for i in out), 1); self.assertEqual(len(out), 4)
        self.assertNotIn("_turn", out[0])
    def test_every_route_carries_the_tip(self):
        for t in ("help", "find jobs", "2", "zzz"): self.assertIn("Lean Token", route(t)["tip"])

class FinalReview(unittest.TestCase):
    def test_many_dates_do_not_crash(self):
        core.clean("2024-01-01 " * 3000, 4000)
    def test_at_in_normal_text_survives(self):
        for s in ("We work (at) scale. Join us", "meet me @ 5.30", "pip install pkg @ 1.2.3"):
            self.assertEqual(core.clean(s), s)
        for s in ("john[@]gmail.com", "john{at}gmail{dot}com", "john @gmail.com", "john (at) gmail (dot) com"):
            self.assertNotIn("gmail", core.clean(s), s)
    def test_role_topic_is_clean(self):
        self.assertEqual(route("not looking for a job, need a developer")["topic"], "developer")
        self.assertEqual(route("no jobs in my town, need a plumber")["topic"], "plumber")
        self.assertEqual(route("anyone hiring?")["others"], [])
        self.assertEqual(route("i want to hire me a developer")["preset"], "hiring")
        self.assertEqual(route("i have no job")["topic"], "")

class ReferenceLinks(unittest.TestCase):
    def test_links_and_author(self):
        raw = 'Dev here. <a href="https://myfolio.dev/me">x</a> and https://linkedin.com/in/x and mail a@b.co'
        it = core.item("hn", "t", raw, "https://news.ycombinator.com/item?id=1", None, None, "https://news.ycombinator.com/user?id=bob")
        self.assertEqual(it["links"], ["https://myfolio.dev/me"])
        self.assertEqual(it["author_url"], "https://news.ycombinator.com/user?id=bob")
        self.assertNotIn("a@b.co", it["text"])
        self.assertIsNone(core.item("hn", "t", "x", "https://a.b/c", None, None, "javascript:alert(1)")["author_url"])
        for bad in ("https://linkedin.com./in/x", "https://lnkd.in/a", "http://a.com", "https://192.168.1.1/a", "https://u:p@evil.com/x"):
            self.assertIsNone(core.safe_url(bad), bad)
        self.assertEqual(core.safe_url("https://example.com/p?email=a@b.com#f"), "https://example.com/p")
        self.assertEqual(core.links_in('<a href="https://www.reddit.com/user/x">u</a> https://myfolio.dev/me'), ["https://myfolio.dev/me"])
        self.assertEqual(route("get hired as nurse")["preset"], "jobs")
        for bad in ("https://wa.me/919876543210", "https://t.me/bob", "https://lnkd.in\\.evil.com/x", "https://%6cnkd.in/x", "https://a.com/x y", "https://a.com/\u202ejpg", "https://a.com/call/9876543210"):
            self.assertIsNone(core.safe_url(bad), bad)
    def test_hiring_sources_locked_and_forhire_filter(self):
        import inspect
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>[HIRING] Need dev</title><link href="https://www.reddit.com/r/x/1"/></entry><entry><title>[FOR HIRE] Dev</title><link href="https://www.reddit.com/r/x/2"/></entry></feed>'
        orig = sources.get; sources.get = lambda u, *a, **k: xml
        try:
            self.assertEqual(len(sources.reddit_rss(["dev"], 30, "forhire")), 2)
            self.assertEqual(len(sources.reddit_rss(["dev"], 30, "forhire|offer")), 1)
        finally: sources.get = orig
        for bad in ("https://example.com/john.doe%40gmail.com", "https://example.com/+1-555-123-4567", "https://zoom.us/j/1", "https://linktr.ee/bob"):
            self.assertIsNone(core.safe_url(bad), bad)
        self.assertIn('spec["preset"] == "hiring"', inspect.getsource(run_search))

class LinkSafety(unittest.TestCase):
    def test_regional_and_contact_sites_are_refused(self):
        for u in ("https://indeed.co.in/x", "https://linkedin.cn/in/a", "https://discordapp.com/users/1",
                  "https://telegram.dog/a", "https://www.youtube.com/watch?v=abc"):
            self.assertIsNone(core.safe_url(u), u)
        self.assertEqual(core.safe_url("https://ok.com/portfolio/2024"), "https://ok.com/portfolio/2024")
    def test_typed_blocked_sites_leave_the_text(self):
        t = core.clean("see linkedin.com/in/john or www.upwork.com/f/x or x.com/john or discord.gg/abc or t.me/john and box.com/a")
        for bad in ("linkedin", "upwork", " x.com", "discord", "t.me/john"): self.assertNotIn(bad, t)
        self.assertIn("box.com/a", t)
    def test_only_links_that_work(self):
        self.assertEqual(core.links_in('<a href="https://drive.example/d/abcdef/view">https://drive.example/d/abc...</a>'), ["https://drive.example/d/abcdef/view"])
        self.assertEqual(core.links_in("(see https://en.wikipedia.org/wiki/A_(b))."), ["https://en.wikipedia.org/wiki/A_(b)"])
        self.assertEqual(core.links_in("https://remotive.com/job/track/1/blank.gif https://www.arbeitnow.nl/x https://a.example/p.jpg"), [])
    def test_review_bypasses(self):
        for s in ("linkedin.com./in/john", "linkedin.com:443/in/john", "...linkedin.com/in/john", "_t.me/john", "in.linkedin.com?x", "linkedin.com" + chr(92) + "in" + chr(92) + "john"):
            self.assertEqual(core.clean("see " + s), "see [link removed]", s)
        self.assertNotIn("john", core.clean("john.doe@indeed.com/jobs"))
        for u in ("https://web.archive.org/web/2020/https://www.linkedin.com/in/jo", "https://twitter.co.uk/a",
                  "https://drive.google.com/open?id=abc", "https://play.google.com/store/apps/details?id=a"):
            self.assertIsNone(core.safe_url(u), u)
        self.assertEqual(core.links_in("https://drive.example.com/file/d/1AbC..."), [])
        self.assertEqual(core.links_in("[CV](https://jo.dev/cv)** (https://jo.dev),and"), ["https://jo.dev/cv", "https://jo.dev"])
    def test_long_input_is_fast(self):
        start = time.time()
        core.clean("a." * 20000, 4000); core.links_in("<a href=x>" * 5000)
        core.links_in("https://a.com/" + ")." * 60000)
        self.assertLess(time.time() - start, 2)
    def test_wanna_hire(self):
        self.assertEqual(route("i wanna hire sm1 for logo design")["preset"], "hiring")
        self.assertNotEqual(route("i wanna hire me out")["preset"], "hiring")

class StdinSpec(unittest.TestCase):
    def test_run_search_reads_spec_from_stdin(self):
        import io, subprocess
        d = os.path.join(os.path.dirname(__file__), "..", "skills", "intentscout", "scripts")
        p = subprocess.run([sys.executable, "-I", os.path.join(d, "run_search.py"), "-", "--dry-run"],
                           input=json.dumps({"intent": "x", "preset": "jobs", "queries": ["a"]}), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("would_query", p.stdout)

class RankedShape(unittest.TestCase):
    def test_verify_accepts_picks_wrapper(self):
        import verify_quotes
        c = [{"id": "1", "title": "t", "text": "hello world quote here ok", "url": "u", "source": "s"}]
        r = {"picks": [{"id": "1", "bucket": "exact", "quote": "hello world quote here"}]}
        self.assertEqual(len(verify_quotes.verify(c, r)[0]), 1)

class IntentOptional(unittest.TestCase):
    def test_intent_defaults(self):
        spec = {"preset": "hiring", "queries": ["react dev"]}
        run_search.validate(spec); self.assertEqual(spec["intent"], "react dev")
        with self.assertRaises(SystemExit): run_search.validate({"queries": ["a"]})

class FlagForm(unittest.TestCase):
    def test_flag_spec(self):
        spec = run_search.flag_spec(["x", "--preset", "hiring", "--query", "a b", "--query", "c", "--must", "react", "--days", "60", "--out", "c.json"])
        run_search.validate(spec)
        self.assertEqual((spec["preset"], spec["queries"], spec["must"], spec["recency_days"]), ("hiring", ["a b", "c"], ["react"], 60))
    def test_verify_pick_flags(self):
        import subprocess, tempfile
        d = os.path.join(os.path.dirname(__file__), "..", "skills", "intentscout", "scripts")
        f = os.path.join(tempfile.mkdtemp(), "c.json")
        with open(f, "w") as h: json.dump({"candidates": [{"id": "1", "title": "t", "text": "hello world quote here ok", "url": "u", "source": "s"}]}, h)
        p = subprocess.run([sys.executable, "-I", os.path.join(d, "verify_quotes.py"), f, "--pick", "1|exact|hello world quote here"], capture_output=True, text=True)
        self.assertEqual(len(json.loads(p.stdout)["verified"]), 1, p.stderr)

class FreelanceSource(unittest.TestCase):
    def test_only_seeking_freelancer_posts(self):
        def fake(u, *a, **k):
            if "tags=story" in u:
                title = "Ask HN: Freelancer? Seeking freelancer? (December 2026)"
                assert "author_jon_north" in u and "author_whoishiring" in u
                assert abs(int(u.split("created_at_i>")[1].split("&")[0]) - sources._since(60)) < 5
                return json.dumps({"hits": [{"objectID": "5", "title": title, "author": "impostor"},
                                            {"objectID": "6", "title": "Ask HN: threads gone?", "author": "jon_north"},
                                            {"objectID": "9", "title": title, "author": "jon_north"}]})
            assert "story_9" in u
            assert "query=" not in u  # no search words: Algolia would require every word
            return json.dumps({"hits": [
                {"objectID": "1", "parent_id": 9, "comment_text": "<p>SEEKING FREELANCER | React dev needed", "created_at_i": 5},
                {"objectID": "2", "parent_id": 9, "comment_text": "SEEKING WORK | React dev available", "created_at_i": 6}]})
        orig = sources.get; sources.get = fake
        try:
            out = sources.hn_freelance(["react"], 30)
        finally: sources.get = orig
        self.assertEqual([i["source"] for i in out], ["hn_freelance"])
        self.assertEqual(len(out), 1)
    def test_says_so_when_there_is_no_thread_or_no_buyer(self):
        def fake(u, *a, **k):
            if "tags=story" in u: return json.dumps({"hits": threads})
            return json.dumps({"hits": [{"objectID": "2", "parent_id": 9, "comment_text": "SEEKING WORK | me"}]})
        orig = sources.get, list(core.WARNINGS); sources.get = fake
        try:
            for threads, expect in (([], "No current"), ([{"objectID": "9", "author": "jon_north", "title": "Ask HN: Freelancer? Seeking freelancer? (December 2026)"}], "item?id=9")):
                del core.WARNINGS[:]
                self.assertEqual(sources.hn_freelance(["react"], 30), [])
                self.assertIn(expect, core.WARNINGS[0])
        finally: sources.get = orig[0]; core.WARNINGS[:] = orig[1]

if __name__ == "__main__": unittest.main()
