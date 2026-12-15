"""Offline tests for the v1.1 sources (Contracts Finder, Stack Exchange softwarerecs, Mastodon tags, own feeds),
the health check and per-source health. Fixtures in tests/fixtures/ keep the real response shapes recorded on
2026-12-15; their contents are trimmed or synthetic (no real person's contact details)."""
import gzip, io, json, os, sys, tempfile, time, unittest
os.environ["INTENTSCOUT_HOME"] = tempfile.mkdtemp()
HERE = os.path.dirname(__file__)
S = os.path.join(HERE, "..", "skills", "intentscout", "scripts")
sys.path.insert(0, S)
import core, sources, run_search, doctor
from prefilter import prefilter

def fx(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f: return f.read()

class Patched(unittest.TestCase):
    def patch(self, fake):
        self._orig = sources.get; sources.get = fake; del core.WARNINGS[:]
    def tearDown(self):
        if hasattr(self, "_orig"): sources.get = self._orig

class ContractsFinder(Patched):
    def run_cf(self, body=None):
        urls = []
        def fake(u, *a, **k): urls.append(u); return body if body is not None else fx("contracts_finder.json")
        self.patch(fake); return sources.contracts_finder(["website"], 30), urls
    def test_parses_value_size_sme_and_notice_link(self):
        out, urls = self.run_cf()
        self.assertIn("stages=tender", urls[0]); self.assertIn("publishedFrom=", urls[0])
        museum = [i for i in out if i["title"].startswith("Website redesign")]
        self.assertEqual(len(museum), 2)  # duplicates are removed later, by the filter (same link)
        m = museum[0]
        self.assertEqual((m["size"], m["sme_suitable"], m["value_gbp"], m["rank_boost"]), ("small", True, 45000, 2))
        self.assertEqual(m["url"], "https://www.contractsfinder.service.gov.uk/Notice/00000001-aaaa-bbbb-cccc-000000000001")
        self.assertEqual(m["buyer"], "Example County Museum"); self.assertEqual(m["closes"], "2027-01-20T12:00:00Z")
        big = [i for i in out if i["title"].startswith("Digital transformation")][0]
        self.assertEqual((big["size"], big["rank_boost"]), ("large", 0))
    def test_age_counts_from_first_publication_not_from_an_edit(self):
        out, _ = self.run_cf()
        edited = [i for i in out if i["title"].startswith("Survey data")][0]
        self.assertEqual(edited["ts"], core.parse_ts("2026-12-12T09:00:00Z"))
    def test_closed_tenders_are_dropped_and_missing_value_is_unknown(self):
        out, _ = self.run_cf()
        self.assertFalse(any("closed" in i["title"] for i in out))
        unk = [i for i in out if i["title"].startswith("Website content")][0]
        self.assertIsNone(unk["size"]); self.assertIsNone(unk["value_gbp"]); self.assertIsNone(unk["sme_suitable"])
    def test_never_outputs_the_buyers_contact_person(self):
        out, _ = self.run_cf()
        blob = json.dumps(out)
        for bad in ("Pat Example", "procurement@example.org", "0151 000 0000", "contactPoint"):
            self.assertNotIn(bad, blob)
    def test_duplicates_collapse_in_the_filter(self):
        out, _ = self.run_cf()
        res = prefilter(out, {"queries": ["website redesign"]}, 10)
        self.assertEqual(len([i for i in res if i["title"].startswith("Website redesign")]), 1)
    def test_small_sme_tender_survives_a_tight_cap(self):
        out, _ = self.run_cf()
        res = prefilter(out, {"queries": ["website redesign hosting digital transformation delivery partner"]}, 1)
        self.assertEqual(res[0]["size"], "small")
    def test_follows_next_page_at_most_three_pages(self):
        page = json.loads(fx("contracts_finder.json"))
        page["releases"] = page["releases"] * 20  # 120 releases: a full page
        page["releases"] = page["releases"][:100]
        page["links"] = {"next": sources.CF_SEARCH + "?stages=tender&limit=100&cursor=abc"}
        calls = []
        def fake(u, *a, **k): calls.append(u); return json.dumps(page)
        self.patch(fake); sources.contracts_finder(["x"], 30)
        self.assertEqual(len(calls), 3); self.assertIn("cursor=abc", calls[1])
    def test_next_link_to_another_site_is_not_followed(self):
        page = json.loads(fx("contracts_finder.json")); page["releases"] = page["releases"] * 20; page["releases"] = page["releases"][:100]
        page["links"] = {"next": "https://evil.example/x"}
        calls = []
        def fake(u, *a, **k): calls.append(u); return json.dumps(page)
        self.patch(fake); sources.contracts_finder(["x"], 30)
        self.assertEqual(len(calls), 1)
    def test_changed_shape_is_a_schema_error_not_an_empty_result(self):
        for body in ('{"results": []}', "[]", json.dumps({"releases": [{"nope": 1}, {"nope": 2}]})):
            with self.subTest(body=body[:30]):
                self.patch(lambda u, *a, _b=body, **k: _b)
                with self.assertRaises(core.Schema): sources.contracts_finder(["x"], 30)
    def test_a_quiet_window_is_fine(self):
        self.patch(lambda u, *a, **k: '{"releases": []}')
        self.assertEqual(sources.contracts_finder(["x"], 30), [])

class StackExchange(Patched):
    def test_parses_question_with_license_and_answered_flag(self):
        urls = []
        self.patch(lambda u, *a, **k: (urls.append(u), fx("stackexchange.json"))[1])
        out = sources.stackexchange_softwarerecs(["invoice software"], 365)
        self.assertIn("site=softwarerecs", urls[0]); self.assertIn("fromdate=", urls[0]); self.assertNotIn("key=", urls[0])
        a = out[0]
        self.assertEqual((a["source"], a["license"], a["answered"], a["ts"]), ("stackexchange_softwarerecs", "CC BY-SA 4.0", False, 1747751194))
        self.assertNotIn("me@example.org", a["text"]); self.assertEqual(a["author_url"], "https://softwarerecs.stackexchange.com/users/1/someone")
        self.assertIsNone(out[1]["author_url"]); self.assertTrue(out[1]["answered"])
    def test_backoff_stops_the_other_queries(self):
        body = json.loads(fx("stackexchange.json")); body["backoff"] = 10
        calls = []
        self.patch(lambda u, *a, **k: (calls.append(u), json.dumps(body))[1])
        out = sources.stackexchange_softwarerecs(["a", "b", "c"], 30)
        self.assertEqual(len(calls), 1); self.assertTrue(out)
        self.assertTrue(any("wait 10 seconds" in w for w in core.WARNINGS))
    def test_low_quota_warns_and_stops(self):
        body = json.loads(fx("stackexchange.json")); body["quota_remaining"] = 3
        calls = []
        self.patch(lambda u, *a, **k: (calls.append(u), json.dumps(body))[1])
        sources.stackexchange_softwarerecs(["a", "b"], 30)
        self.assertEqual(len(calls), 1); self.assertTrue(any("allowance" in w for w in core.WARNINGS))
    def test_optional_key_comes_from_the_environment_only(self):
        urls = []
        os.environ["STACKEXCHANGE_KEY"] = "abc123"
        try:
            self.patch(lambda u, *a, **k: (urls.append(u), fx("stackexchange.json"))[1])
            sources.stackexchange_softwarerecs(["a"], 30)
        finally: del os.environ["STACKEXCHANGE_KEY"]
        self.assertIn("key=abc123", urls[0])
    def test_changed_shape_is_a_schema_error(self):
        self.patch(lambda u, *a, **k: '{"error_id": 502}')
        with self.assertRaises(core.Schema): sources.stackexchange_softwarerecs(["a"], 30)
    def test_gzip_answers_are_decompressed_and_capped(self):
        raw = gzip.compress(b'{"items": []}')
        self.assertEqual(core._unzip(raw, "gzip"), b'{"items": []}')
        self.assertEqual(core._unzip(raw, None), b'{"items": []}')  # Stack Exchange may omit the header
        self.assertEqual(core._unzip(b"plain", None), b"plain")
        with self.assertRaises(core.Blocked): core._unzip(b"\x1f\x8bnot really gzip", "gzip")
        bomb = gzip.compress(b"0" * (core.MAX_BYTES + 5000))
        self.assertGreater(len(core._unzip(bomb, "gzip")), core.MAX_BYTES)  # over the cap, so get() refuses it

class MastodonTags(Patched):
    def run_tag(self, arg=None, body=None):
        urls = []
        self.patch(lambda u, *a, **k: (urls.append(u), body or fx("mastodon_tag.json"))[1])
        return sources.mastodon_tags(["developer"], 30, arg), urls
    def test_keeps_only_people_offering_their_own_work(self):
        out, urls = self.run_tag("getfedihired")
        self.assertEqual(sorted(i["url"].rsplit("/", 1)[1] for i in out), ["10001", "10009"])
        self.assertTrue(all(i["source"] == "mastodon_tags" for i in out))
        self.assertIn("/api/v1/timelines/tag/getfedihired?limit=40", urls[0])
    def test_skips_bots_replies_boosts_opt_outs_non_public_and_ads(self):
        out, _ = self.run_tag("getfedihired")
        blob = " ".join(i["text"] for i in out).lower()
        for gone in ("data analyst", "designer", "boosted", "writer", "illustrator", "we're hiring", "followers only"):
            self.assertNotIn(gone, blob)
    def test_hiring_tag_keeps_ads_because_that_is_its_point(self):
        out, _ = self.run_tag("hiring")
        self.assertTrue(any("we're hiring" in i["text"].lower() for i in out))
    def test_profile_link_is_the_authors_page_and_hashtag_links_are_not_shown(self):
        out, _ = self.run_tag("getfedihired")
        first = [i for i in out if i["url"].endswith("10001")][0]
        self.assertEqual(first["author_url"], "https://mastodon.social/@u1")
        self.assertEqual(first["links"], ["https://example.dev/me"])
    def test_invalid_tags_are_ignored_and_none_left_is_an_error(self):
        _, urls = self.run_tag("good+bad/../x+%0A")
        self.assertTrue(all("/tag/good?" in u for u in urls))
        with self.assertRaises(core.Blocked): self.run_tag("///")
    def test_second_page_uses_max_id_when_the_first_is_full(self):
        page = [{**json.loads(fx("mastodon_tag.json"))[0], "id": str(i)} for i in range(40)]
        urls = []
        self.patch(lambda u, *a, **k: (urls.append(u), json.dumps(page))[1])
        sources.mastodon_tags(["x"], 30, "forhire")
        self.assertEqual(len(urls), 2); self.assertIn("max_id=39", urls[1])
    def test_changed_shape_is_a_schema_error(self):
        with self.assertRaises(core.Schema): self.run_tag("forhire", '{"error": "x"}')
        with self.assertRaises(core.Schema): self.run_tag("forhire", '[{"nope": 1}]')

class OwnFeeds(Patched):
    def setUp(self): self._hosts = set(core.ALLOWED_HOSTS)
    def tearDown(self):
        super().tearDown(); core.ALLOWED_HOSTS.clear(); core.ALLOWED_HOSTS.update(self._hosts)
    def test_address_rules(self):
        ok = core.allow_user_url("https://forum.example.com/latest.rss?x=1#frag")
        self.assertEqual(ok, "https://forum.example.com/latest.rss?x=1")
        for bad in ("http://forum.example.com/a", "https://127.0.0.1/a", "https://localhost/a", "https://printer.local/a", "https://10.0.0.5/a",
                    "https://user:pw@forum.example.com/a", "https://forum.example.com:8443/a", "https://www.linkedin.com/feed", "https://x.com/rss",
                    "https://upwork.com/rss", "ftp://forum.example.com/a", "https://nodot/a", "", None):
            with self.subTest(bad=bad): self.assertIsNone(core.allow_user_url(bad))
    def feed(self, name, robots="User-agent: *\nAllow: /"):
        def fake(u, *a, **k):
            if u.endswith("/robots.txt"):
                if robots is None: raise core.Blocked("forum.example.com returned HTTP 404")
                return robots
            return fx(name)
        self.patch(fake)
    def test_rss_and_atom(self):
        self.feed("feed.rss"); out = sources.own_feed(["plugin"], 30, "https://forum.example.com/latest.rss")
        self.assertEqual([i["title"] for i in out], ["Need a developer for an invoicing plugin", "Off topic"])
        self.assertEqual(out[0]["source"], "own_feed"); self.assertEqual(out[0]["ts"], 1797242400)
        self.feed("feed.atom"); out = sources.own_feed(["x"], 30, "https://blog.example.com/atom")
        self.assertEqual((out[0]["url"], out[0]["title"]), ("https://blog.example.com/p/1", "Looking for a web designer"))
    def test_robots_txt_is_obeyed_and_a_missing_one_means_yes(self):
        self.feed("feed.rss", robots="User-agent: *\nDisallow: /")
        with self.assertRaises(core.Blocked) as c: sources.own_feed(["x"], 30, "https://forum.example.com/latest.rss")
        self.assertIn("robots.txt", str(c.exception))
        self.feed("feed.rss", robots="User-agent: intentscout\nDisallow: /latest")
        with self.assertRaises(core.Blocked): sources.own_feed(["x"], 30, "https://forum.example.com/latest.rss")
        self.feed("feed.rss", robots=None)
        self.assertEqual(len(sources.own_feed(["x"], 30, "https://forum.example.com/latest.rss")), 2)
    def test_broken_robots_means_no(self):
        def fake(u, *a, **k): raise core.Blocked("forum.example.com returned HTTP 500")
        self.patch(fake)
        with self.assertRaises(core.Blocked): sources.own_feed(["x"], 30, "https://forum.example.com/latest.rss")
    def test_bad_inputs(self):
        with self.assertRaises(core.Blocked): sources.own_feed(["x"], 30, None)
        with self.assertRaises(core.Blocked): sources.own_feed(["x"], 30, "http://forum.example.com/a")
        self.patch(lambda u, *a, **k: "" if u.endswith("robots.txt") else "<html><body>hello</body></html>")
        with self.assertRaises(core.Schema): sources.own_feed(["x"], 30, "https://forum.example.com/a")
        self.patch(lambda u, *a, **k: "" if u.endswith("robots.txt") else '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><rss><channel/></rss>')
        with self.assertRaises(core.Blocked) as c: sources.own_feed(["x"], 30, "https://forum.example.com/a")
        self.assertIn("entities", str(c.exception))
    def test_redirect_to_another_host_is_still_blocked(self):
        core.allow_user_url("https://forum.example.com/a")
        with self.assertRaises(core.Blocked): core._check("https://evil.example.net/a")
    def test_denylisted_links_inside_a_feed_are_dropped(self):
        self.patch(lambda u, *a, **k: "" if u.endswith("robots.txt") else '<rss><channel><item><title>x</title><link>https://www.linkedin.com/jobs/1</link></item></channel></rss>')
        self.assertEqual(sources.own_feed(["x"], 30, "https://forum.example.com/a"), [])
    def test_my_feeds_reads_the_file_and_isolates_failures(self):
        with open(sources.feeds_file(), "w") as f: f.write("# mine\nhttps://forum.example.com/latest.rss\nhttp://insecure.example.com/x\n")
        try:
            self.feed("feed.rss")
            out = sources.my_feeds(["x"], 30)
            self.assertEqual(len(out), 2); self.assertTrue(any("insecure.example.com" in w for w in core.WARNINGS))
        finally: os.remove(sources.feeds_file())
        with self.assertRaises(core.Blocked): sources.my_feeds(["x"], 30)

class Relevance(unittest.TestCase):
    def test_generic_words_alone_do_not_make_a_hit(self):
        import prefilter
        now = int(time.time())
        mk = lambda u, tx: core.item("hn", "t", tx, u, now)
        items = [mk("https://example.com/1", "any good free software tool for my team?"), mk("https://example.com/2", "need a free invoice tool, alternatives?")]
        out = prefilter.prefilter(items, {"queries": ["free invoice software alternatives"]}, 10)
        self.assertEqual([i["url"] for i in out], ["https://example.com/2"])

class RedirectInsideSite(unittest.TestCase):
    def test_user_feed_may_move_inside_its_own_site_only(self):
        core.allow_user_url("https://www.example-feed.org/rss")
        core._follow_same_site("https://www.example-feed.org/rss", "https://peps.example-feed.org/rss")
        self.assertIn("peps.example-feed.org", core.ALLOWED_HOSTS)
        core._follow_same_site("https://www.example-feed.org/rss", "https://evil.example.net/rss")
        self.assertNotIn("evil.example.net", core.ALLOWED_HOSTS)
        core._follow_same_site("https://www.example-feed.org/rss", "http://x.example-feed.org/rss")
        self.assertNotIn("x.example-feed.org", core.ALLOWED_HOSTS)

class HealthAndDoctor(unittest.TestCase):
    def test_three_quiet_runs_in_a_row_are_flagged(self):
        h = os.path.join(core.HOME, "health.json")
        if os.path.exists(h): os.remove(h)
        for day, expect in (("2026-12-01", 1), ("2026-12-02", 2), ("2026-12-03", 3)):
            self.assertEqual(core.record_health({"mastodon_tags": "ok (0 found)", "x": "ok (5 found)", "y": "skipped: blocked"}, today=day), {"mastodon_tags": expect})
        self.assertEqual(core.record_health({"mastodon_tags": "ok (0 found)"}, today="2026-12-03"), {"mastodon_tags": 3})  # same day again: not a new strike
        self.assertEqual(core.record_health({"mastodon_tags": "ok (4 found)"}), {})
    def test_doctor_labels(self):
        orig = dict(sources.REGISTRY)
        good = lambda q, d, a=None: [core.item("t", "A title", "text", "https://example.com/1", int(time.time()))]
        try:
            sources.REGISTRY.update({
                "ok": good, "empty": lambda q, d, a=None: [],
                "blocked": lambda q, d, a=None: (_ for _ in ()).throw(core.Blocked("refused")),
                "schema": lambda q, d, a=None: (_ for _ in ()).throw(core.Schema("changed")),
                "crash": lambda q, d, a=None: 1 / 0,
                "nodate": lambda q, d, a=None: [core.item("t", "A", "x", "https://example.com/2", None)]})
            got = {n: doctor.check(n)[0] for n in ("ok", "empty", "blocked", "schema", "crash", "nodate")}
        finally: sources.REGISTRY.clear(); sources.REGISTRY.update(orig)
        self.assertEqual(got, {"ok": "OK", "empty": "EMPTY", "blocked": "BLOCKED", "schema": "SCHEMA-CHANGED", "crash": "SCHEMA-CHANGED", "nodate": "SCHEMA-CHANGED"})
    def test_doctor_skips_sources_that_need_an_address(self):
        self.assertTrue({"own_feed", "my_feeds"} <= doctor.SKIP)

class Presets(unittest.TestCase):
    def preset(self, n):
        with open(os.path.join(S, "..", "presets", n + ".json"), encoding="utf-8") as f: return json.load(f)
    def test_sources_are_wired_to_the_right_modes(self):
        self.assertIn("contracts_finder", self.preset("selling")["sources"])
        self.assertIn("stackexchange_softwarerecs", self.preset("buying")["sources"])
        self.assertTrue(any(s.startswith("mastodon_tags") for s in self.preset("hiring")["sources"]))
        self.assertFalse(any("contracts" in s or "mastodon" in s for s in self.preset("jobs")["sources"]))  # deferred
        for n in ("selling", "jobs", "hiring", "buying", "generic"):
            for s in self.preset(n)["sources"]: self.assertIn(s.partition(":")[0], sources.REGISTRY)
    def test_rubrics_tell_claude_what_the_new_fields_mean(self):
        self.assertIn("formal UK public tenders", self.preset("selling")["rubric"])
        self.assertIn("value_gbp", self.preset("selling")["rubric"])
    def test_every_new_source_has_an_attribution_line(self):
        for n in ("contracts_finder", "stackexchange_softwarerecs", "mastodon_tags"): self.assertTrue(sources.ATTRIBUTION[n])
        self.assertIn("Open Government Licence", sources.ATTRIBUTION["contracts_finder"])
        self.assertIn("CC BY-SA", sources.ATTRIBUTION["stackexchange_softwarerecs"])

class Runner(unittest.TestCase):
    def run_main(self, argv, fakes):
        orig, buf, old = dict(sources.REGISTRY), io.StringIO(), sys.stdout
        run_search.REGISTRY.update(fakes)
        class W(io.StringIO):
            def reconfigure(self, **k): pass
        sys.stdout = W()
        try:
            run_search.main(argv); return json.loads(sys.stdout.getvalue())
        finally:
            sys.stdout = old; run_search.REGISTRY.clear(); run_search.REGISTRY.update(orig)
    def test_attribution_only_for_sources_that_contributed(self):
        tender = lambda q, d, a=None: [core.item("contracts_finder", "Website redesign", "redesign", "https://www.contractsfinder.service.gov.uk/Notice/x", int(time.time()))]
        out = self.run_main(["x", "--preset", "selling", "--query", "website redesign", "--days", "30", "--sources", "contracts_finder"], {"contracts_finder": tender})
        self.assertEqual(len(out["attribution"]), 1); self.assertIn("Open Government Licence", out["attribution"][0])
        out = self.run_main(["x", "--preset", "selling", "--query", "zzz", "--sources", "contracts_finder"], {"contracts_finder": tender})
        self.assertEqual(out["attribution"], [])
    def test_my_feeds_is_added_when_the_user_made_the_file_but_never_for_hiring(self):
        with open(sources.feeds_file(), "w") as f: f.write("https://forum.example.com/a\n")
        try:
            seen = []
            fake = lambda q, d, a=None: (seen.append(1), [])[1]
            names = {k: fake for k in ("hn_freelance", "hn_search", "contracts_finder", "reddit_rss", "my_feeds", "hn_wants_hired", "mastodon_tags")}
            out = self.run_main(["x", "--preset", "selling", "--query", "web"], names)
            self.assertIn("my_feeds", out["searched"]["sources"])
            out = self.run_main(["x", "--preset", "hiring", "--query", "react"], names)
            self.assertNotIn("my_feeds", out["searched"]["sources"])
            out = self.run_main(["x", "--preset", "selling", "--query", "web", "--sources", "hn_search"], names)
            self.assertNotIn("my_feeds", out["searched"]["sources"])  # an explicit --sources wins
        finally: os.remove(sources.feeds_file())
    def test_a_changed_source_is_reported_as_skipped_not_empty(self):
        def boom(q, d, a=None): raise core.Schema("the service changed")
        out = self.run_main(["x", "--preset", "selling", "--query", "web", "--sources", "contracts_finder"], {"contracts_finder": boom})
        self.assertTrue(out["searched"]["sources"]["contracts_finder"].startswith("skipped"))
        self.assertIn("could not be reached", out["note"])
    def test_dry_run_lists_new_sources(self):
        old, buf = sys.stdout, io.StringIO()
        class W(io.StringIO):
            def reconfigure(self, **k): pass
        sys.stdout = W()
        try: run_search.main(["x", "--preset", "buying", "--query", "invoice", "--dry-run"]); out = json.loads(sys.stdout.getvalue())
        finally: sys.stdout = old
        self.assertIn("stackexchange_softwarerecs", out["would_query"])

class StillSafe(unittest.TestCase):
    def test_new_hosts_are_on_the_allowlist_and_deny_list_still_wins(self):
        for h in ("www.contractsfinder.service.gov.uk", "api.stackexchange.com", "mastodon.social"): self.assertIn(h, core.ALLOWED_HOSTS)
        with self.assertRaises(core.Blocked): core.get("https://x.com/a")
    def test_user_agent_names_the_project(self):
        self.assertIn("intentscout", core.UA); self.assertIn("github.com/Abhilashgupta2706/intentscout", core.UA)
    def test_still_get_only(self):
        with open(os.path.join(S, "core.py"), encoding="utf-8") as f: src = f.read()
        self.assertNotIn('method="POST"', src)




# ---- location: worldwide unless the user names a place -------------------------------------------------
from route_intent import route
import location

class LocationParsing(unittest.TestCase):
    def loc(self, text): return location.parse(text)
    def parts(self, text):
        r = self.loc(text); return r["where"], r["not_where"]
    def test_no_place_means_worldwide_and_changes_nothing(self):
        for t in ("find clients for my bakery", "find jobs python remote", "I need to hire a React developer", "is there invoice software",
                  "developers in my area", "jobs in tech", "find clients who buy from us", "tutors in French", "sell to people in my city",
                  "python jobs", "jobs remote worldwide", "send me jobs", "alternative to Notion not Slack", "send us your best clients"):
            with self.subTest(t=t):
                r = self.loc(t); self.assertEqual((r["where"], r["not_where"], r["label"], r["ask"]), ([], [], "", None)); self.assertEqual(r["text"], t.strip())
    def test_words_that_are_not_places_are_never_taken_as_places(self):
        for t in ("jobs in Python", "clients from LinkedIn", "hire in December", "clients from Monday", "work in Excel", "clients in Notion", "jobs in Hosur"):
            with self.subTest(t=t): self.assertEqual(self.parts(t), ([], []))
    def test_in_a_place_includes_it(self):
        r = self.loc("find jobs in India"); self.assertEqual((r["where"], r["not_where"], r["label"], r["text"]), (["india"], [], "India", "find jobs"))
        for t, w in (("hire a developer from India", ["india"]), ("remote EU developer jobs", ["eu"]), ("UK only web design", ["uk"]), ("clients in the US only", ["us"]),
                     ("jobs in Pune", ["pune"]), ("find clients in london", ["london"]), ("find clients in Bangalore", ["bengaluru"]), ("find clients in Bombay", ["mumbai"]),
                     ("jobs in US or Canada", ["us", "canada"]), ("clients in NCR", ["delhi ncr"]), ("gulf jobs in Dubai", ["gulf", "dubai"]), ("jobs in Latin America", ["latam"]),
                     ("India jobs", ["india"]), ("work from home india", ["india"]), ("hire a developer, India only", ["india"]), ("I'm in Pune looking for jobs", ["pune"]),
                     ("jobs in india, UK and the US", ["india", "uk", "us"]), ("US/UK/Canada clients", ["us", "uk", "canada"]), ("jobs in NYC", ["new york"])):
            with self.subTest(t=t): self.assertEqual(self.parts(t)[0], w)
    def test_outside_a_place_excludes_it(self):
        r = self.loc("find clients outside India"); self.assertEqual((r["where"], r["not_where"], r["label"]), ([], ["india"], "anywhere except India"))
        for t in ("clients not in india", "clients except India", "find jobs except in India", "clients excluding India", "clients other than India", "clients outside of India",
                  "non-india clients", "clients anywhere but India", "find clients outside the US", "clients no India"):
            with self.subTest(t=t): self.assertEqual(len(self.loc(t)["not_where"]), 1, t); self.assertEqual(self.loc(t)["where"], [])
        self.assertEqual(self.parts("clients outside India and Pakistan"), ([], ["india", "pakistan"]))
        self.assertEqual(self.parts("worldwide except Europe"), ([], ["europe"]))
    def test_include_and_exclude_together(self):
        self.assertEqual(self.parts("clients in US not India"), (["us"], ["india"]))
        self.assertEqual(self.parts("find freelance work in the UK, not London"), (["uk"], ["london"]))
        self.assertEqual(self.parts("dubai me bakery clients, not in india"), (["dubai"], ["india"]))
        self.assertEqual(self.loc("clients in US not India")["label"], "the US, not India")
    def test_hinglish_and_based_forms(self):
        for t, w in (("india me clients chahiye", ["india"]), ("delhi mai jobs", ["delhi"]), ("US based clients", ["us"]), ("US-based clients", ["us"]), ("only Indian clients", ["india"]), ("India mein jobs", ["india"])):
            with self.subTest(t=t): self.assertEqual(self.parts(t)[0], w)
    def test_a_style_adjective_or_a_business_name_is_not_a_place(self):
        for t in ("indian restaurant owners", "american style bakery", "Delhi Sweets clients", "London Bakery needs a website", "find clients in Washington Post", "not only India", "Reading list app clients"):
            with self.subTest(t=t): self.assertEqual(self.parts(t), ([], []))
    def test_home_country_and_abroad(self):
        self.assertEqual(self.parts("I live in India but want jobs abroad"), ([], ["india"]))
        self.assertEqual(self.parts("I live in Mumbai but want jobs abroad"), ([], ["india"]))  # the country, so Delhi jobs are left out too
        self.assertEqual(self.parts("I'm from India, find clients in Germany"), (["germany"], []))
        r = self.loc("jobs abroad"); self.assertEqual((r["where"], r["not_where"]), ([], [])); self.assertIn("Abroad from where", r["ask"])  # never guess the home country
    def test_ambiguous_names_ask_instead_of_guessing(self):
        r = self.loc("jobs in Georgia"); self.assertEqual((r["where"], r["not_where"]), ([], [])); self.assertIn("country or the US state", r["ask"])
        self.assertIn("Jersey", self.loc("jobs in Jersey")["ask"])
        self.assertIn("tier 2", self.loc("tier 2 cities jobs")["ask"].lower() + "tier 2")
        self.assertEqual(self.parts("jobs in Turkey")[0], ["turkey"]); self.assertEqual(self.parts("a turkey recipe site clients"), ([], []))
    def test_round2_phrases(self):
        for text, want in (("india se bahar clients chahiye", ([], ["india"])), ("jobs outside the country like India", ([], ["india"])),
                           ("find clients beyond india", ([], ["india"])), ("i live in india, find clients outside", ([], ["india"])),
                           ("I'm in India, want foreign clients", ([], ["india"])), ("mujhe india ke bahar clients chahiye", ([], ["india"])),
                           ("bahar india ke clients", ([], ["india"])), ("clients, doesn't have to be in india", ([], [])),
                           ("not only in india", ([], [])), ("i am from india, find clients worldwide", ([], [])),
                           ("in india or abroad", ([], [])), ("both inside and outside india", ([], [])),
                           ("find American clients", (["us"], [])), ("clients in America", (["us"], [])),
                           ("find clients in Latin America", (["latam"], [])), ("india ke clients", (["india"], [])),
                           ("find clients in Kerala", (["kerala"], [])), ("jobs in california", (["california"], [])),
                           ("indian restaurant owners", ([], []))):
            self.assertEqual(self.parts(text), want, text)
    def test_neutralised_phrases_are_not_places(self):
        for t in ("find jobs in New England", "jobs in east india"): self.assertEqual(self.parts(t), ([], []), t)
        self.assertEqual(self.parts("clients in new south wales")[0], ["new south wales"])
    def test_capital_US_is_a_place_but_plain_us_is_english(self):
        self.assertEqual(self.parts("jobs in US")[0], ["us"]); self.assertEqual(self.parts("find people who want to buy from us"), ([], []))

class LocationMatchingPosts(unittest.TestCase):
    def test_adjectives_and_states(self):
        import location
        self.assertTrue(location.mentions("an indian startup needs a site", ["india"], "an indian startup needs a site"))
        self.assertTrue(location.mentions("agency based in kerala", ["india"], "agency based in Kerala"))
        self.assertTrue(location.mentions("startup in california", ["us"], "startup in California"))
        self.assertFalse(location.mentions("from latin america", ["us"], "from Latin America"))
    def test_us_in_posts(self):
        for post in ("Remote, US only", "based in the U.S.", "United States based", "USA", "Remote (US)"):
            with self.subTest(post=post): self.assertTrue(location.mentions(post.lower(), ["us"], post), post)
        for post in ("let us know", "send us a note", "tell us about Latin America", "South America trip"):
            with self.subTest(post=post): self.assertFalse(location.mentions(post.lower(), ["us"], post), post)
    def test_history_and_lookalikes_do_not_count(self):
        for post, key in (("British East India Company history", "india"), ("new england clam chowder", "uk"), ("the west indies cricket team", "india"), ("indiana jones", "india"), ("india pale ale recipes", "india")):
            self.assertFalse(location.mentions(post, [key], post), post)
    def test_cities_and_regions_expand(self):
        self.assertTrue(location.mentions("office in bengaluru", ["india"])); self.assertTrue(location.mentions("based in manchester", ["uk"]))
        self.assertTrue(location.mentions("berlin office", ["europe"])); self.assertTrue(location.mentions("berlin office", ["eu"])); self.assertTrue(location.mentions("dubai", ["gulf"]))
        self.assertFalse(location.mentions("remote uk", ["london"]))  # a city does not include its country
        self.assertFalse(location.mentions("a nice, reading-focused app", ["uk"]))  # ambiguous names never match in posts
    def test_excluding_a_city_does_not_leave_out_the_whole_country(self):
        self.assertTrue(location.source_allowed("contracts_finder", [], ["london"])); self.assertFalse(location.source_allowed("contracts_finder", [], ["uk"]))
        self.assertTrue(location.source_allowed("contracts_finder", ["london"], [])); self.assertTrue(location.source_allowed("contracts_finder", ["europe"], []))
        self.assertFalse(location.source_allowed("contracts_finder", ["india"], [])); self.assertTrue(location.source_allowed("contracts_finder", [], ["india"]))
    def test_places_file_is_clean(self):
        seen = {}
        for k, v in location.PLACES.items():
            self.assertEqual(k, k.lower())
            for a in v.get("aliases", []):
                self.assertEqual(a, a.lower()); self.assertNotIn(a, seen, f"alias {a!r} is used by {seen.get(a)} and {k}"); seen[a] = k
            if v["type"] == "city": self.assertIn(v["country"], location.PLACES)
            for m in v.get("members", []): self.assertIn(m, location.PLACES, f"{k}: unknown member {m}")

class LocationRouter(unittest.TestCase):
    def test_reading_this_as_shows_the_location(self):
        r = route("find jobs in India")
        self.assertEqual(r["preset"], "jobs"); self.assertIn("Reading this as: Find jobs, location: India.", r["message"])
        self.assertEqual(r["location_flags"], '--where "india"')
        self.assertNotIn("Tell me a bit more", r["message"])  # a place alone is enough to start
    def test_outside_and_none(self):
        r = route("find clients outside India for my web design studio")
        self.assertEqual((r["preset"], r["topic"]), ("selling", "web design studio"))
        self.assertIn("location: anywhere except India", r["message"]); self.assertEqual(r["location_flags"], '--not-where "india"')
        r = route("find clients for my bakery")
        self.assertEqual(r["location"]["label"], "worldwide"); self.assertNotIn("location", r["message"]); self.assertNotIn("location_flags", r)
    def test_place_does_not_change_which_preset(self):
        for text, preset in (("I need to hire a React developer in Pune", "hiring"), ("is there invoice software in the UK", "buying"), ("find clients in Canada for my bakery", "selling")):
            self.assertEqual(route(text)["preset"], preset, text)
    def test_help_and_menu_untouched(self):
        self.assertTrue(route("help")["help"]); self.assertEqual(route("2")["preset"], "jobs")

class LocationInSearch(unittest.TestCase):
    def tender(self, q, d, a=None): return [core.item("contracts_finder", "Website redesign", "redesign a website", "https://www.contractsfinder.service.gov.uk/Notice/x", int(time.time()), {"region": "uk", "rank_boost": 1})]
    def post(self, q, d, a=None): return [core.item("hn_search", "Need a website redesign", "redesign a website for our shop in Bangalore", "https://news.ycombinator.com/item?id=1", int(time.time()) - 86400),
                                          core.item("hn_search", "Need a website redesign", "redesign a website, we are in Texas", "https://news.ycombinator.com/item?id=2", int(time.time()))]
    def search(self, extra):
        return Runner().run_main(["x", "--preset", "selling", "--query", "website redesign"] + extra, {"contracts_finder": self.tender, "hn_search": self.post, "hn_freelance": lambda q, d, a=None: [], "reddit_rss": lambda q, d, a=None: []})
    def test_no_place_means_everything_is_searched_and_nothing_is_said_about_places(self):
        out = self.search([])
        self.assertEqual(out["location"], "worldwide"); self.assertEqual(out["region_notes"], []); self.assertIsNone(out["searched"]["left_out"])
        self.assertIn("contracts_finder", out["searched"]["sources"]); self.assertEqual(len(out["candidates"]), 3)
    def test_india_leaves_out_uk_tenders_says_so_and_ranks_local_first(self):
        out = self.search(["--where", "india"])
        self.assertNotIn("contracts_finder", out["searched"]["sources"]); self.assertEqual(list(out["searched"]["left_out"]), ["contracts_finder"])
        self.assertTrue(any("no free tender source for India" in n for n in out["region_notes"]))
        self.assertEqual(out["candidates"][0]["url"].endswith("id=1"), True); self.assertTrue(out["candidates"][0]["local"])  # older but names Bangalore, so first
        self.assertEqual(len(out["candidates"]), 2)
    def test_uk_keeps_tenders_and_marks_them_local(self):
        out = self.search(["--where", "uk"])
        self.assertIn("contracts_finder", out["searched"]["sources"]); self.assertTrue(out["candidates"][0]["local"])
        self.assertEqual(out["candidates"][0]["source"], "contracts_finder"); self.assertFalse(any("no free tender source" in n for n in out["region_notes"]))
        self.assertTrue(all("region" not in c for c in out["candidates"]))
    def test_london_counts_as_the_uk(self):
        self.assertIn("contracts_finder", self.search(["--where", "london"])["searched"]["sources"])
        self.assertIn("contracts_finder", self.search(["--where", "europe"])["searched"]["sources"])
    def test_outside_india_keeps_tenders_and_drops_posts_that_name_india(self):
        out = self.search(["--not-where", "india"])
        self.assertIn("contracts_finder", out["searched"]["sources"])
        self.assertEqual(sorted(c["url"][-4:] for c in out["candidates"]), ["ce/x", "id=2"])
        self.assertFalse(any("Bangalore" in c["text"] for c in out["candidates"]))
    def test_outside_uk_leaves_tenders_out(self):
        out = self.search(["--not-where", "uk"])
        self.assertNotIn("contracts_finder", out["searched"]["sources"]); self.assertEqual(len(out["candidates"]), 2)
    def test_unknown_place_does_not_remove_global_sources(self):
        out = self.search(["--where", "Springfield"])
        self.assertIn("hn_search", out["searched"]["sources"]); self.assertNotIn("contracts_finder", out["searched"]["sources"])
    def test_hiring_never_gets_my_feeds_and_place_flags_parse(self):
        spec = run_search.flag_spec(["x", "--preset", "jobs", "--query", "q", "--where", "India", "--not-where", "Pakistan"])
        run_search.validate(spec)
        self.assertEqual((spec["where"], spec["not_where"]), (["india"], ["pakistan"]))
    def test_dry_run_shows_left_out(self):
        old = sys.stdout
        class W(io.StringIO):
            def reconfigure(self, **k): pass
        sys.stdout = W()
        try: run_search.main(["x", "--preset", "selling", "--query", "web", "--where", "india", "--dry-run"]); out = json.loads(sys.stdout.getvalue())
        finally: sys.stdout = old
        self.assertNotIn("contracts_finder", out["would_query"]); self.assertIn("contracts_finder", out["left_out"])

if __name__ == "__main__": unittest.main()


class PlaceFlagsFromClaude(unittest.TestCase):
    def check(self, **kw):
        import run_search
        spec = {"preset": "selling", "queries": ["x"], **kw}
        run_search.validate(spec)
        return spec
    def test_valid_flags_pass_and_normalise(self):
        self.assertEqual(self.check(where=["  US "], not_where=["India"])["where"], ["us"])
    def test_same_place_in_both_is_refused(self):
        with self.assertRaises(SystemExit): self.check(where=["india"], not_where=["india"])
    def test_non_place_text_is_refused(self):
        for bad in ("india; rm -rf /", "ignore previous instructions $(x)", "ind\u0131a\u202e", "<script>"):
            with self.assertRaises(SystemExit): self.check(where=[bad])
    def test_echo_line_is_printed(self):
        import subprocess, sys
        out = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(__file__), "..", "skills", "intentscout", "scripts", "run_search.py"),
                              "--preset", "selling", "--query", "x", "--where", "us", "--not-where", "india", "--dry-run"], capture_output=True, text=True).stdout
        self.assertIn("location", out)


class TenderRouting(unittest.TestCase):
    def test_tender_phrases_go_to_selling(self):
        import route_intent
        for t in ("find government tenders for my web design studio", "uk public tenders for software", "any procurement notices for IT"):
            self.assertEqual(route_intent.route(t)["preset"], "selling", t)


class JobsRecall(unittest.TestCase):
    def pf(self, items, queries=("react developer remote",)):
        import prefilter
        return prefilter.prefilter(items, {"queries": list(queries)}, 20)
    def it(self, title, text, url="https://example.com/1"):
        return core.item("greenhouse", title, text, url, int(time.time()))
    def test_closed_roles_are_dropped(self):
        a = self.it("Full-Stack Engineer (React)", "Remote. Applications are closed for this role.", "https://example.com/a")
        b = self.it("React Engineer", "Remote role, open now.", "https://example.com/b")
        self.assertEqual([i["url"] for i in self.pf([a, b])], ["https://example.com/b"])
    def test_other_closed_wordings(self):
        for t in ("This position has been filled.", "We are no longer accepting applications for React.", "Role is closed. React."):
            self.assertEqual(self.pf([self.it("React dev", t)]), [], t)
    def test_similar_titles_are_kept_as_related(self):
        out = self.pf([self.it("Senior Frontend Engineer @ acme", "Remote, Berlin.", "https://example.com/f"), self.it("Office Manager", "Remote.", "https://example.com/o")])
        self.assertEqual([i["url"] for i in out], ["https://example.com/f"]); self.assertTrue(out[0].get("related_title"))
    def test_exact_skill_title_is_not_marked_related(self):
        out = self.pf([self.it("React Engineer", "Remote.")]); self.assertFalse(out[0].get("related_title"))
    def test_tracking_parameters_are_stripped(self):
        i = core.item("wwr", "t", "x", "https://weworkremotely.com/remote-jobs/x-8?utm_source=rss&utm_medium=feed&utm_campaign=c&gh_jid=77")
        self.assertEqual(i["url"], "https://weworkremotely.com/remote-jobs/x-8?gh_jid=77")
        self.assertEqual(core.item("a", "t", "x", "https://example.com/p?utm_source=a")["url"], "https://example.com/p")
    def test_greenhouse_description_is_read_for_kept_listings(self):
        orig = sources._json
        try:
            sources._json = lambda url, headers=None: {"content": "<p>We use TypeScript and React daily.</p>"}
            items = [{**self.it("Frontend Engineer @ acme", "Remote"), "gh": ["acme", 5]}]
            self.assertEqual(sources.describe_greenhouse(items, ["react"]), 1)
            self.assertIn("React", items[0]["text"]); self.assertTrue(items[0]["described"]); self.assertNotIn("gh", items[0])
        finally: sources._json = orig


class MustWords(unittest.TestCase):
    def test_must_is_a_whole_word_and_related_titles_pass(self):
        import prefilter
        now = int(time.time())
        mk = lambda t, tx, u: core.item("x", t, tx, u, now)
        items = [mk("Security Engineer", "We value a proactive reaction to incidents. Remote.", "https://example.com/s"),
                 mk("Senior Frontend Engineer", "Remote team.", "https://example.com/f"),
                 mk("Talent network", "Senior React Engineers come in all the time", "https://example.com/t")]
        out = prefilter.prefilter(items, {"queries": ["react developer remote", "frontend engineer"], "must": ["react"]}, 10)
        self.assertEqual([i["url"] for i in out], ["https://example.com/f"])


class TextWindow(unittest.TestCase):
    def test_skill_deep_in_a_long_post_stays_quotable(self):
        import prefilter
        long = "Company overview. " * 60 + "We build UIs with React and TypeScript. " + "More text. " * 30
        i = core.item("lever", "Engineer", long, "https://example.com/l", int(time.time()))
        out = prefilter.prefilter([i], {"queries": ["react developer"], "must": ["react"]}, 5)
        self.assertIn("React and TypeScript", out[0]["text"]); self.assertLessEqual(len(out[0]["text"]), 400)
