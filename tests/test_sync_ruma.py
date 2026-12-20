"""Regression tests for the shared instructions. All example packages are synthetic."""
import re
import tempfile
import unittest
from pathlib import Path

from helpers import fbsearch  # put scripts on sys.path
import sync_ruma as sync


class SeminarPackages(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.downloads = self.folder / "downloads"
        self.downloads.mkdir()
        for name in sync.NAMES:
            entry = "Personal role\n%s\nold\n%s\nRole-specific reading\n" % (sync.ENTRY_START, sync.ENTRY_END)
            plugin = {"plugin.json": b'{"version":"4.2.1"}', "assets/icon.png": b"icon",
                      "skills/%s/SKILL.md" % name: entry.encode(), "skills/%s/extra" % name: b"keep"}
            (self.downloads / (name + ".zip")).write_bytes(sync.zipped(plugin))
            chat = "Role\n%s\nold\n%s\nAfter\n" % (sync.CHAT_START, sync.CHAT_END)
            (self.downloads / (name + ".txt")).write_text(chat, encoding="utf-8")

    def test_shared_behavior_is_packaged(self):
        files, entry, txt = sync.common()
        whole = files[sync.GUIDE].decode()
        for data in [entry, whole, txt]:
            for key in ("先行研究を探して", "/searchlit", "/searchlit snowball", "/searchlit deepen",
                        "/ruma 追加", "/ruma 蔵書", "推定分類", "一つ"):
                self.assertIn(key, data)
            self.assertNotIn("複数併記可", data)
        for text in [whole, txt]:
            block = text.split("## 問いに対する文献の5分類")[1].split("## 結果を渡す")[0]
            self.assertEqual(re.findall(r"^(\d)\. \*\*", block, re.M), list("12345"))
            self.assertIn("題名・著者・引用文脈", block)
            self.assertIn("推定", block)
            self.assertIn("未読", block)

    def test_preserve_private_roles_and_assets(self):
        before = {f.name: f.read_bytes() for f in self.downloads.iterdir()}
        out = self.folder / "out"
        self.assertTrue(sync.build(self.downloads, out))
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.downloads.iterdir()})
        self.assertEqual(sync.build(out), [])
        files, entry, chat = sync.common()
        for name in sync.NAMES:
            items = sync.archive_items((out / (name + ".zip")).read_bytes())
            self.assertEqual(items["assets/icon.png"], b"icon")
            self.assertEqual(items["plugin.json"], b'{"version":"4.2.1"}')
            sk = "skills/%s/" % name
            self.assertEqual(items[sk + "extra"], b"keep")
            self.assertEqual(items[sk + "SKILL.md"].decode(), "Personal role\n" + entry + "\nRole-specific reading\n")
            for key, value in files.items():
                self.assertEqual(items[sk + key], value)
            self.assertEqual((out / (name + ".txt")).read_text(encoding="utf-8"), "Role\n" + chat + "\nAfter\n")

    def test_detect_single_drift(self):
        out = self.folder / "out"
        sync.build(self.downloads, out)
        path = out / "nenchaku-phd.zip"
        contents = sync.archive_items(path.read_bytes())
        key = "skills/nenchaku-phd/references/ruma.md"
        contents[key] += b"drift"
        path.write_bytes(sync.zipped(contents))
        self.assertEqual(sync.build(out), ["nenchaku-phd.zip / " + key])

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            sync.build(self.downloads, self.downloads)
        with self.assertRaises(ValueError):
            sync.sync_text(b"unknown format", sync.common())
        with self.assertRaises(ValueError):
            sync.sync_skill({"skills/a/SKILL.md": b"x", "skills/b/SKILL.md": b"y"}, sync.common())
        with self.assertRaises(ValueError):
            sync.replace_block("start start finish", "start", "finish", "replacement")
