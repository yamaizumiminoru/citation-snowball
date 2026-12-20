"""Local fixtures, including zero-index merges and missing coverage. No web access."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from helpers import fbsearch as fb
import jptext
import ruma as ru

ROOT = Path(__file__).resolve().parents[1]


class Language(unittest.TestCase):
    def test_non_latin(self):
        self.assertTrue(jptext.acceptable("連体修飾"))
        self.assertNotEqual(fb.norm("授受"), fb.norm("受身"))
        self.assertTrue(fb.same_title("「ＡＩ」と 日本語", "AIと日本語"))
        self.assertFalse(fb.same_title("助詞「が」の用法", "助詞「の」の用法"))
        self.assertFalse(fb.same_title("連体修飾", "連体修飾の意味"))
        self.assertEqual(fb.phrase_hits("モダリティをめぐる問題", ["ﾓﾀﾞﾘﾃｨ", "問題点"]), ["ﾓﾀﾞﾘﾃｨ"])
        self.assertEqual(fb.topic_hits({"title": "疑問文の引用"}, ["疑問文"]), ["疑問文"])
        self.assertIn("修飾", fb.content_terms("連体修飾研究"))
        self.assertFalse(jptext.contains("相対的な変化と補充療法", "相対補充"))

    def test_titles_are_not_ids(self):
        a = dict(paperId="a", title="序論")
        b = dict(paperId="b", title="序論")
        self.assertEqual(fb.dedupe_titles([a, b, a]), [a, b])
        self.assertEqual(len(ru.catalogue([a, b], [], [], [])), 2)

    def test_edges_do_not_depend_on_title_gate(self):
        data = [dict(title="一", id="A", references=["C", "unknown", "C"]),
                dict(title="二", id="B", references=["C"]),
                dict(title="三", id="C", doi="10.1234/abc"),
                dict(title="三", doi="https://doi.org/10.1234/ABC", source="出典二"),
                dict(title="四", references=["B"])]
        rows = ru.catalogue(data, ["A", "B"], ["無関係"], [])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["unresolved"], ["unknown"])
        self.assertEqual(rows[2]["relation"], "共通の参考文献")
        self.assertEqual(rows[2]["cited_by_seeds"], ["R001", "R002"])
        self.assertEqual(rows[-1]["relation"], "起点を引用")
        self.assertEqual(rows[2]["sources"], ["入力書誌", "出典二"])

    def test_conflict(self):
        with self.assertRaises(ValueError):
            ru.catalogue([dict(title="例", id="x", doi="10.1234/ABC"),
                          dict(title="別", id="x", doi="10.1234/DEF")], [], [], [])
        log = []
        ru.catalogue([dict(id="x", title="例", pages="22–45"), dict(id="x", title="例", pages="22–46")], [], [], log)
        self.assertIn("書誌差異", log[0])

    def test_real_map_offline(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), patch("ruma.discover") as get:
            ru.main(["--input", str(ROOT / "examples/ja.json"), "--query", "相対補充", "--out", tmp])
            get.assert_not_called()
            mapped = Path(tmp, "map.md").read_text(encoding="utf-8")
            self.assertEqual(mapped, (ROOT / "examples/ja.md").read_text(encoding="utf-8"))
            self.assertIn("R002 → R001", mapped)
            self.assertIn("起点を引用", mapped)
            self.assertIn("CiNii Research / 国立国語研究所", mapped)
            self.assertIn("@phdthesis", Path(tmp, "map.bib").read_text(encoding="utf-8"))
            self.assertEqual(len(json.loads(Path(tmp, "map.json").read_text(encoding="utf-8"))["records"]), 3)
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                ru.main(["--query", "上書き", "--out", tmp])

    def test_no_markup_injection(self):
        record = ru.catalogue([dict(title="[x](bad)<script>", url="javascript:bad")], [], [], [])
        self.assertNotIn("<script>", ru.report(record, [], []))
        self.assertFalse(record[0]["urls"])


class Providers(unittest.TestCase):
    def test_jstage(self):
        xml = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:prism="urn:prism"><result><status>0</status></result>
        <entry><article_title><ja>疑問</ja><en>Questions</en></article_title><pubyear>2001</pubyear>
        <material_title><en>Journal</en></material_title><prism:doi>10.1234/A</prism:doi>
        <author><ja><name>甲</name><name>乙</name></ja></author></entry></feed>"""
        item = next(ru.jstage(xml))
        self.assertEqual((item["title"], item["authors"], item["venue"], item["doi"]), ("疑問", ["甲", "乙"], "Journal", "10.1234/a"))
        with self.assertRaises(ValueError):
            list(ru.jstage(xml.replace(">0<", ">9<")))

    def test_cinii(self):
        data = {"items": [{"title": "助詞の研究", "@id": "https://cir.nii.ac.jp/crid/1",
                           "prism:publicationDate": "1986-01", "dc:creator": ["甲"],
                           "dc:identifier": [{"@type": "doi", "@value": "10.1234/X"}]}]}
        r = next(ru.cinii(json.dumps(data)))
        self.assertEqual((r["year"], r["authors"], r["doi"]), ("1986", ["甲"], "10.1234/x"))

    def test_coverage_and_no_secrets(self):
        def failing(endpoint, params):
            raise OSError("secret-test")
        log = []
        with patch.dict(os.environ, {"OPENALEX_API_KEY": "secret-test", "CINII_APPID": ""}):
            rows = list(ru.discover(["助詞"], [], ru.ALL, 2, log, failing))
        self.assertEqual(rows, [])
        self.assertIn("未検索", str(log))
        self.assertIn("取得失敗", str(log))
        self.assertNotIn("secret-test", str(log))

    def test_search_and_two_directions(self):
        def get(endpoint, params):
            if "search" in params:
                return json.dumps({"results": [dict(id="W42", title="相対的 … 補充療法")]})
            if endpoint.endswith("/W1"):
                return json.dumps(dict(id="W1", title="相対補充", referenced_works=["https://openalex.org/W2"]))
            if params["filter"] == "cites:W1":
                return json.dumps({"results": [dict(id="W3", title="Later")]})
            self.assertEqual(params["filter"], "openalex:W2")
            return json.dumps({"results": [dict(id="W2", title="Earlier")]})
        log = []
        hits = list(ru.discover(["相対補充"], ["W1"], ["openalex"], 5, log, get))
        rows = ru.catalogue(hits, ["W1"], ["相対補充"], log)
        self.assertEqual([r["relation"] for r in rows], ["起点", "起点の参考文献", "起点を引用"])
        self.assertIn("除外 1 件", str(log))

    def test_jalc_fallback(self):
        def get(endpoint, params):
            if endpoint.startswith(ru.OA):
                raise OSError()
            return json.dumps({"data": {"doi": "10.1234/a", "title_list": [{"lang": "en", "title": "ABC"},
                                                                            {"lang": "ja", "title": "助詞"}]}})
        rows = list(ru.discover([], ["10.1234/a"], ru.ALL, 5, [], get))
        self.assertTrue(rows[0]["seed"])
        self.assertEqual(rows[0]["title"], "助詞")
