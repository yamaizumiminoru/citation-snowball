"""No OCR engine, PDF tools, private scans or network needed for these tests."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from helpers import fbsearch  # sets the script path
import ruma
import shelf


class ShelfTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.file = self.folder / "sample.png"
        self.file.write_bytes(b"test")
        self.shelf = self.folder / "private"

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            shelf.main(["--shelf", str(self.shelf), *map(str, args)])
        return out.getvalue()

    def test_vertical_and_private_export(self):
        with patch("shelf.execute", return_value="秘密の本文と相 対 補 充") as run:
            self.run_cli("add", self.file, "--title", "確認用", "--vertical", "--printed-start", "85")
        self.assertIn("jpn_vert", run.call_args[0][0])
        self.assertIn("推定紙面 85", self.run_cli("find", "相対補充"))
        self.assertIn("登録済み", self.run_cli("add", self.file, "--title", "重複"))
        self.assertEqual(len(shelf.read_shelf(self.shelf)), 1)
        self.assertEqual(self.file.read_bytes(), b"test")
        output = self.folder / "out.json"
        self.run_cli("export", output)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result[0]["title"], "確認用")
        for key in shelf.PRIVATE:
            self.assertNotIn(key, result[0])
        self.assertNotIn("秘密の本文", str(result))

    def test_missing_tools(self):
        with patch("shelf.execute", side_effect=FileNotFoundError()):
            self.assertIn("未読", self.run_cli("add", self.file, "--title", "資料"))
        self.assertIn("資料", self.run_cli("list"))
        self.assertEqual(shelf.read_shelf(self.shelf)[0]["page_text"], {})

    def test_mixed_pdf(self):
        self.file = self.file.with_suffix(".pdf")
        self.file.write_bytes(b"dummy")
        responses = ["Pages: 2", "一枚目は文字層です", "", "", "二枚目は画像です"]
        with patch("shelf.execute", side_effect=responses):
            self.run_cli("add", self.file, "--title", "二頁")
        self.assertIn("抽出文字", self.run_cli("find", "一枚目"))
        self.assertIn("画像順 2 OCR", self.run_cli("find", "二枚目"))

    def test_map_never_exports_page_text(self):
        other = self.folder / "second.jpg"
        other.write_bytes(b"other")
        self.run_cli("add", other, "--title", "無関係な本", "--metadata-only")
        with patch("shelf.execute", return_value="本文の秘密語を検索"):
            self.run_cli("add", self.file, "--title", "本棚の資料", "--cites", "public")
        public = self.folder / "public.json"
        public.write_text(json.dumps([{"title": "Public", "id": "public", "seed": True}]), encoding="utf-8")
        out = self.folder / "result"
        with redirect_stdout(io.StringIO()), patch("ruma.discover") as network:
            ruma.main(["--query", "秘密語", "--shelf", str(self.shelf), "--input", str(public), "--out", str(out)])
            network.assert_not_called()
        for path in out.iterdir():
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("本文の秘密語を検索", text)
            self.assertNotIn("無関係な本", text)
            self.assertNotIn(self.file.name, text)
            self.assertIn("本棚の資料", text)
        self.assertIn("起点を引用", (out / "map.md").read_text(encoding="utf-8"))
