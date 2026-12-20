"""Author-publication paths: no real people, network calls, or identifier lookups."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import helpers  # noqa: F401  (the same import path as the other offline tests)
import ruma as ru
import sync_ruma as sync


def work(n, title, author="A21", references=()):
    return {"id": "https://openalex.org/W%d" % n, "title": title,
            "authorships": [{"author": {"display_name": "Same Name", "id": "https://openalex.org/" + author}}],
            "referenced_works": list(references)}


class AuthorList(unittest.TestCase):
    def test_chat_paths_include_alternate_analyses_and_provenance(self):
        files, entry, chat = sync.common()
        for instructions in [entry, files["references/ruma.md"].decode(), chat]:
            for term in ("著者の業績一覧", "博士論文", "英題"):
                self.assertIn(term, instructions)
        for term in ("researchmap", "研究者総覧", "同姓同名", "ORCID", "著者の業績一覧経由",
                     "未照合", "手元の書誌", "外部検索を行わない"):
            self.assertIn(term, chat)
        self.assertNotIn("--online", chat)

    def test_page_two_foreign_title_unrelated_namesake_and_no_invented_edges(self):
        calls, log = [], []

        def get(endpoint, params):
            self.assertEqual(endpoint, ru.OA)
            self.assertEqual(params["filter"], "authorships.author.id:A21")
            self.assertNotIn("search", params)
            self.assertEqual(params["per_page"], 2)
            calls.append(params["page"])
            pages = [[work(1, "音韻変化"), work(2, "同姓同名", "A22")],
                     [work(3, "Sound shifts across words"), work(1, "音韻変化")]]
            return json.dumps({"results": pages[params["page"] - 1]})

        results = list(ru.discover([], [], ["openalex"], 2, log, get,
                                   author_ids=["a21", "https://openalex.org/A21"], author_pages=2))
        self.assertEqual(calls, [1, 2])
        entries = ru.catalogue(results, ["W1"], ["音韻"], log, ["A21"])
        self.assertEqual(len(entries), 2)
        other = entries[1]
        self.assertEqual(other["hits"], [])
        self.assertEqual(other["author_matches"], ["A21"])
        self.assertFalse(other["cites"] or other["cited_by_seeds"])
        self.assertIn("関連性未確認", other["relation"])
        self.assertIn("保留 W2", str(log))
        self.assertIn("ページ上限", str(log))
        self.assertIn("Same Name (A21)", ru.report(entries, [], log))

    def test_citation_is_independent_and_one_record_can_have_both_routes(self):
        works = [work(1, "起点"), work(2, "Continuation", references=["W1"])]
        data = list(ru.openalex(json.dumps({"results": works})))
        data += [dict(id="W2", title="Continuation", author_ids=["A21"], source="Other")]
        records = ru.catalogue(data, ["W1"], [], [], ["A21"])
        self.assertEqual(len(records), 2)
        self.assertEqual(records[1]["relation"], "起点を引用")
        self.assertEqual(records[1]["author_matches"], ["A21"])
        self.assertEqual(records[1]["cites"], ["R001"])

    def test_offline_verified_profile_link_is_a_key_not_a_destination(self):
        profile = "https://directory.example.org/researchers/one"
        rows = [dict(id="seed", title="学位論文", author_ids=[profile], seed=True),
                dict(title="An Earlier Study", author_ids=[profile]),
                dict(title="Namesake", author_ids=[profile + "-other"]),
                dict(title="No identity", authors=["Same Name"])]
        with tempfile.TemporaryDirectory() as d, patch("ruma.discover") as discover, contextlib.redirect_stdout(io.StringIO()):
            src = Path(d, "publications.json")
            src.write_text(json.dumps(rows), encoding="utf-8")
            out = Path(d, "out")
            ru.main(["--input", str(src), "--author-id", profile, "--online", "--out", str(out)])
            discover.assert_not_called()
            data = json.loads((out / "map.json").read_text(encoding="utf-8"))
            self.assertEqual([r["title"] for r in data["records"]], ["学位論文", "An Earlier Study"])
            self.assertIn("外部検索なし", data["log"][0])
            self.assertIn(profile, (out / "map.md").read_text(encoding="utf-8"))
            self.assertIn("An Earlier Study", (out / "map.bib").read_text(encoding="utf-8"))

    def test_local_ids_never_trigger_discovery(self):
        with tempfile.TemporaryDirectory() as d, patch("ruma.discover", return_value=[]) as discover, contextlib.redirect_stdout(io.StringIO()):
            src = Path(d, "data.json")
            src.write_text(json.dumps([dict(title="Private", authors=["Private"], author_ids=["A77"])]))
            ru.main(["--input", str(src), "--author-id", "A77", "--out", str(Path(d, "offline"))])
            discover.assert_not_called()
            ru.main(["--input", str(src), "--query", "一般語", "--online", "--out", str(Path(d, "online"))])
            self.assertEqual(discover.call_args[1]["author_ids"], [])
            self.assertNotIn("Private", str(discover.call_args))

    def test_no_following_coauthors_and_stop_on_short_page(self):
        calls = []

        def get(endpoint, params):
            calls.append(params["filter"])
            row = work(1, "題名")
            row["authorships"] += work(2, "other", "A18")["authorships"]
            return json.dumps({"results": [row]})

        rows = list(ru.discover([], [], ["openalex"], 3, [], get, ["A21"], 5))
        self.assertEqual(calls, ["authorships.author.id:A21"])
        self.assertEqual(rows[0]["author_ids"], ["A21", "A18"])

    def test_repeated_full_page_stops(self):
        calls = []

        def get(endpoint, params):
            calls.append(params["page"])
            return json.dumps({"results": [work(1, "題名")]})

        rows = list(ru.discover([], [], ["openalex"], 1, [], get, ["A21"], 5))
        self.assertEqual(calls, [1, 2])
        self.assertEqual(len(rows), 1)

    def test_invalid_selectors_limits_and_unrequested_provider(self):
        for bad in ["名前", "W1", "https://openalex.org/W1", "A2|A6", "https://a:b@example.org/aa",
                    "https://", "javascript:x", "http://example.org/people", "A21,filter:abc"]:
            self.assertFalse(ru.author_key(bad), bad)
        for args in (["--author-id", "A21"], ["--online", "--author-id", "W2"],
                     ["--author-id", "A2", "--online", "--author-pages", "6"],
                     ["--author-id", "A2", "--online", "--author-pages", "0"],
                     ["--query", "x", "--author-pages", "2"],
                     ["--online"] + ["--author-id=A%d" % i for i in range(4)]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                ru.main(args)
        log = []
        self.assertFalse(list(ru.discover([], [], ["jalc"], 2, log, self.fail, ["A21"])))
        self.assertIn("未検索", str(log))

    def test_failure_and_no_key_disclosure(self):
        def get(endpoint, params):
            raise OSError("private-key")
        log = []
        with patch.dict(os.environ, {"OPENALEX_API_KEY": "private-key"}):
            self.assertFalse(list(ru.discover([], [], ["openalex"], 2, log, get, ["A21"], 2)))
        self.assertIn("取得失敗", str(log))
        self.assertNotIn("private-key", str(log))
