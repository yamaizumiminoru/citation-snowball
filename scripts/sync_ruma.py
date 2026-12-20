"""Sync or check the shared literature guide in the Wani seminar packages.

Read the fork's canonical guide and local archives only. No extraction, networking,
publishing, account identifiers or automatic edits to the input packages.
"""
import argparse
import io
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("wani-seminar", "nenchaku-phd", "yukida-ruma")
ENTRY_START = "<!-- ruma-entry -->"
ENTRY_END = "<!-- /ruma-entry -->"
CHAT_START = "■ 雪田ルマ　共通ガイド"
CHAT_END = "■ ここまでが雪田ルマの共通ガイド"
GUIDE = "references/ruma.md"
TOOLS = ("scripts/ruma.py", "scripts/shelf.py", "scripts/jptext.py")


def common(root=ROOT):
    """One authoritative guide for the chat editions and the plugins."""
    guide = (root / GUIDE).read_text(encoding="utf-8")
    version = re.search(r"(\d+\.\d+\.\d+)$", guide.splitlines()[0]).group(1)
    if 'VERSION = "%s"' % version not in (root / TOOLS[0]).read_text(encoding="utf-8"):
        raise ValueError("Guide and CLI versions differ")
    files = {GUIDE: guide.encode(), "references/ruma-LICENSE.txt": (root / "LICENSE").read_bytes()}
    for path in TOOLS:
        files[path] = (root / path).read_bytes()
    start = guide.index("## 文献探索の入口")
    first = guide[start:guide.index("\n\n- ", start)]
    entry = "\n\n".join([
        ENTRY_START, first,
        "最初に同じパッケージの [雪田ルマの共通ガイド](references/ruma.md) を読み、探索と5分類はそこで一度だけ行う。"
        "先行研究・関連文献の探索では、同じ対象に別の分析を与える研究や博士論文も起点に、著者の業績一覧から別題・英題までたどる。"
        "一文献につき最も具体的な分類を一つ選び、本文未入手なら題名・著者・引用文脈等から推定分類して根拠を添える。"
        "`/ruma 追加` は登録だけ、`/ruma 蔵書` は手元だけ。使い方の質問、雑談、精読だけ、検算だけの依頼では検索を始めない。"
        "別のプラグインを呼び出す必要はない。", ENTRY_END,
    ])
    text = guide[:guide.index("## 検索補助を使えるとき")].strip()
    text = text.replace("下記のローカル版", "公開フォークのローカル版")
    chat = "\n\n".join([
        CHAT_START, text,
        "この TXT ではチャットで利用できる検索と読取機能を使う。ローカル版と共通手順の公開元は以下のとおり。\n"
        "https://github.com/yamaizumiminoru/citation-snowball\n"
        "原作　Andy-LZH/citation-snowball（MIT、Copyright (c) 2026 Zhuoheng Li）", CHAT_END,
    ])
    return files, entry, chat


def replace_block(text, start, end, replacement):
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("Expected a single marked block: " + start)
    return text[:text.index(start)] + replacement + text[text.index(end) + len(end):]


def sync_skill(items, payload):
    """Accept a complete archive or just its entry point and return the shared overlay."""
    files, entry, _ = payload
    matches = [p for p in items if re.fullmatch(r"skills/[^/]+/SKILL\.md", p)]
    if len(matches) != 1:
        raise ValueError("Expected one seminar skill")
    skill = matches[0]
    prefix = skill[:-len("SKILL.md")]
    changed = {prefix + key: value for key, value in files.items()}
    changed[skill] = replace_block(items[skill].decode(), ENTRY_START, ENTRY_END, entry).encode()
    return changed


def sync_text(data, payload):
    return replace_block(data.decode(), CHAT_START, CHAT_END, payload[2]).encode()


def archive_items(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate archive entries")
        return {name: z.read(name) for name in names}


def zipped(items):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for path, content in items.items():
            z.writestr(zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), content,
                       compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return data.getvalue()


def build(downloads, out=None):
    payload = common()
    output, changes = {}, []
    for name in NAMES:
        txt, archive = name + ".txt", name + ".zip"
        raw = (downloads / txt).read_bytes()
        output[txt] = sync_text(raw, payload)
        if raw != output[txt]:
            changes.append(txt)
        raw_zip = (downloads / archive).read_bytes()
        items = archive_items(raw_zip)
        overlay = sync_skill(items, payload)
        delta = [path for path, value in overlay.items() if items.get(path) != value]
        changes.extend(archive + " / " + path for path in delta)
        output[archive] = zipped({**items, **overlay}) if delta else raw_zip
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        if any(out.iterdir()):
            raise ValueError("Please select an empty output folder")
        for name, data in output.items():
            with (out / name).open("xb") as f:
                f.write(data)
    return changes


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--downloads", required=True, type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="compare shared sections without writes")
    g.add_argument("--out", type=Path, help="write candidates to a separate empty directory")
    args = p.parse_args(argv)
    try:
        delta = build(args.downloads, args.out)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        p.error(str(exc))
    if args.check and delta:
        p.exit(1, "Out of sync:\n" + "\n".join(delta) + "\n")
    print("3 ZIP + 3 TXT: " + ("verified" if args.check else "written to " + str(args.out)))


if __name__ == "__main__":
    main()
