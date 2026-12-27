import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import indexnow as ix

TODAY = "2026-12-27"
OLD = "2026-12-25"
HOME = ix.BASE + "/"
BOOK = ix.BASE + "/insights.html"
PORT = ix.BASE + "/portfolio/"
NEW = ix.BASE + "/training/new.html"
GONE = ix.BASE + "/training/old.html"


def xml(urls, date=OLD):
    return ('<urlset xmlns="' + ix.NS + '">' + "".join(
        '<url><loc>' + url + '</loc><lastmod>' + date + '</lastmod></url>'
        for url in urls) + '</urlset>').encode()


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stage = Path(self.tmp.name) / "public"
        self.stage.mkdir()
        self.output = Path(self.tmp.name) / "plan.json"
        self.posts = []

    def make(self, pages, date=TODAY):
        for url, body in pages.items():
            file = self.stage / ix.path_for(url)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(body)
        (self.stage / "sitemap.xml").write_bytes(xml(pages, date))

    def fake(self, old, overrides=None, post_status=200):
        responses = {ix.BASE+"/sitemap.xml": (200, xml(old)),
                     ix.KEY_URL: (200, ix.KEY.encode())}
        responses.update({url: (200, body) for url, body in old.items()})
        responses.update(overrides or {})
        def get(url, payload=None):
            if payload is not None:
                self.assertEqual(url, ix.ENDPOINT)
                self.posts.append(json.loads(payload))
                return post_status, b""
            return responses.get(url, (404, b""))
        return get

    def test_path_mapping_and_reject_foreign_or_nonhtml(self):
        self.assertEqual(ix.path_for(HOME), "index.html")
        self.assertEqual(ix.path_for(PORT), "portfolio/index.html")
        for url in ("https://other.example/", "http://seunghui.com/",
                    ix.BASE+"/private.xlsx", ix.BASE+"/../index.html",
                    ix.BASE+"/portfolio/?x=1", ix.BASE+"/#person", ix.BASE+"/%2e%2e/"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ix.path_for(url)

    def test_changes_new_retired_unchanged_and_dates(self):
        before = {HOME: b"old", BOOK: b"same", GONE: b"remove"}
        after = {HOME: b"new", BOOK: b"same", NEW: b"new page"}
        self.make(after)
        result = ix.plan(self.stage, self.output, self.fake(before), TODAY)
        self.assertEqual([(e["url"], e["kind"]) for e in result["entries"]],
                         [(HOME,"updated"), (NEW,"added"), (GONE,"retired")])
        self.assertEqual(self.posts, [])
        _, dates = ix.sitemap((self.stage/"sitemap.xml").read_bytes())
        self.assertEqual(dates[BOOK].findtext(ix.Q("lastmod")), OLD)
        self.assertEqual(dates[HOME].findtext(ix.Q("lastmod")), TODAY)
        self.assertEqual(dates[NEW].findtext(ix.Q("lastmod")), TODAY)
        self.assertNotIn(GONE, dates)
        self.assertEqual((self.stage/(ix.KEY+".txt")).read_text(), ix.KEY)
        self.assertEqual(ix.notify(self.output, self.fake(after), lambda _: None), 0)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.posts[0], {"host":ix.HOST, "key":ix.KEY,
            "keyLocation":ix.KEY_URL, "urlList":[HOME,NEW,GONE]})

    def test_unchanged_and_css_only_never_post(self):
        self.make({HOME: b"same", PORT: b"same"})
        (self.stage/"extra.css").write_text("body{color:red}")
        result = ix.plan(self.stage, self.output, self.fake({HOME:b"same",PORT:b"same"}), TODAY)
        self.assertEqual(result["entries"], [])
        fetch = Mock(side_effect=AssertionError("No request expected"))
        self.assertEqual(ix.notify(self.output, fetch), 0)
        fetch.assert_not_called()

    def test_missing_baseline_skips_without_mass_submission(self):
        self.make({HOME:b"new"})
        result = ix.plan(self.stage,self.output,self.fake({}, {ix.BASE+"/sitemap.xml": (503,b"")}),TODAY)
        self.assertFalse(result["baseline"])
        self.assertEqual(result["entries"], [])
        self.assertEqual(self.posts, [])

    def test_unreachable_page_is_skipped(self):
        self.make({HOME:b"new",BOOK:b"new"})
        result = ix.plan(self.stage,self.output,self.fake({HOME:b"old",BOOK:b"old"},{HOME:(503,b"")}),TODAY)
        self.assertEqual(result["skipped"], [HOME])
        self.assertEqual([e["url"] for e in result["entries"]], [BOOK])

    def test_served_key_failure_prevents_post(self):
        self.make({HOME:b"new"})
        ix.plan(self.stage,self.output,self.fake({HOME:b"old"}),TODAY)
        self.assertEqual(ix.notify(self.output,self.fake({HOME:b"new"},{ix.KEY_URL:(404,b"")}),lambda _:None),1)
        self.assertEqual(self.posts, [])

    def test_only_verifiable_live_urls_are_submitted(self):
        self.make({HOME:b"new",BOOK:b"new"})
        ix.plan(self.stage,self.output,self.fake({HOME:b"old",BOOK:b"old"}),TODAY)
        self.assertEqual(ix.notify(self.output,self.fake({HOME:b"new",BOOK:b"old"}),lambda _:None),1)
        self.assertEqual(self.posts[0]["urlList"], [HOME])

    def test_retired_alias_must_match_deployed_redirect_html(self):
        self.make({HOME:b"same"})
        alias = self.stage / ix.path_for(GONE)
        alias.parent.mkdir(parents=True)
        alias.write_bytes(b"<meta http-equiv='refresh' content='0;url=/'>")
        result = ix.plan(self.stage,self.output,self.fake({HOME:b"same",GONE:b"old"}),TODAY)
        self.assertEqual(result["entries"][0]["kind"], "retired")
        self.assertEqual(ix.notify(self.output,self.fake({HOME:b"same",GONE:alias.read_bytes()}),lambda _:None),0)
        self.assertEqual(self.posts[0]["urlList"], [GONE])

    def test_202_accepted_not_indexed_and_429_no_repeat(self):
        self.make({HOME:b"new"})
        ix.plan(self.stage,self.output,self.fake({HOME:b"old"}),TODAY)
        self.assertEqual(ix.notify(self.output,self.fake({HOME:b"new"},post_status=202),lambda _:None),0)
        self.assertEqual(ix.notify(self.output,self.fake({HOME:b"new"},post_status=429),lambda _:None),1)
        self.assertEqual(len(self.posts), 2)

    def test_bad_plan_does_not_send(self):
        self.output.write_text(json.dumps({"version":1,"host":ix.HOST,
          "entries":[{"url":"https://other.example/","kind":"added","sha256":"a"*64}]}))
        with self.assertRaises(ValueError):
            ix.notify(self.output, self.fake({}), lambda _:None)
        self.assertFalse(self.posts)

    def test_new_sitemap_missing_local_file_aborts(self):
        self.make({HOME:b"new"})
        (self.stage/"sitemap.xml").write_bytes(xml([HOME,NEW]))
        with self.assertRaises(ValueError):
            ix.plan(self.stage,self.output,self.fake({HOME:b"old"}),TODAY)
        self.assertFalse(self.posts)


if __name__ == "__main__":
    unittest.main()
