"""Local, append-only scan intake for Yukida Ruma. Does not access the network.

Optional local tools: Poppler for PDFs, Tesseract with jpn or jpn_vert for images.
Without them, keep the bibliographic card and explicit page-level warnings.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

if __package__:
    from . import jptext
else:
    import jptext

IMAGES = (".jpg", ".jpeg", ".png")
INDEX = "index.json"
PRIVATE = {"digest", "page_status", "page_text", "printed_start"}


def execute(command):
    p = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
                       check=True, env=dict(os.environ, LC_ALL="C"))
    return p.stdout.decode("utf-8", errors="replace").strip()


def page_count(path):
    info = execute(["pdfinfo", str(path)])
    match = re.search(r"^Pages:\s+(\d+)", info, re.M)
    if not match or int(match.group(1)) < 1:
        raise ValueError("PDF のページ数を確認できません")
    return int(match.group(1))


def recognize(image, vertical):
    lang = "jpn_vert" if vertical else "jpn"
    return execute(["tesseract", str(image), "stdout", "-l", lang, "--psm", "5" if vertical else "6"])


def extract(path, page, mode, vertical):
    pdf = path.suffix.lower() == ".pdf"
    interval = ["-f", str(page), "-l", str(page)]
    if pdf and mode != "force":
        try:
            text = execute(["pdftotext", *interval, "-enc", "UTF-8", str(path), "-"])
            if text and len(jptext.compact(text)) >= 6 and "\ufffd" not in text:
                return "抽出文字（未校合）", text
        except (OSError, subprocess.SubprocessError):
            pass
    if mode == "off":
        return "未読（OCR 無効）", ""
    try:
        if pdf:
            with tempfile.TemporaryDirectory() as tmp:
                prefix = Path(tmp, "page")
                execute(["pdftoppm", *interval, "-scale-to", "3200", "-singlefile", "-png", str(path), str(prefix)])
                text = recognize(prefix.with_suffix(".png"), vertical)
        else:
            text = recognize(path, vertical)
        if text:
            return "OCR（未校合）", text
        return "未読（文字なし）", ""
    except (OSError, subprocess.SubprocessError):
        return "未読（Poppler・Tesseract・言語データ、画像、制限時間を確認）", ""


def digest(files):
    result = hashlib.sha256()
    for path in files:
        result.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1048576), b""):
                result.update(block)
    return result.hexdigest()


def read_shelf(folder):
    path = folder / INDEX
    if not path.is_file():
        raise ValueError("指定した本棚に index.json がありません")
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not row.get("title") for row in rows):
        raise ValueError("本棚の形式を確認してください")
    return rows


def metadata(row):
    return {k: v for k, v in row.items() if k not in PRIVATE}


def page_matches(row, query):
    result = []
    for page, text in row.get("page_text", {}).items():
        if jptext.contains(text, query):
            label = "画像順 " + page
            if row.get("printed_start"):
                label += "（推定紙面 %s）" % (row["printed_start"] + int(page) - 1)
            result.append(label + " " + row["page_status"][page])
    return result


def for_map(folder, queries, log):
    rows = read_shelf(folder)
    log.append("手元の本棚 %d 件を照合。索引本文と原本ファイルは出力対象外。" % len(rows))
    for row in rows:
        meta = metadata(row)
        hits = [x for q in queries for x in page_matches(row, q)]
        if hits:
            meta["note"] = "本文索引の一致（原本で要確認） " + "、".join(dict.fromkeys(hits))
            meta["_matched_pages"] = True
        yield meta


def append(folder, args):
    files = [p.resolve(strict=True) for p in args.files]
    if any(not p.is_file() or p.suffix.lower() not in IMAGES + (".pdf",) for p in files):
        raise ValueError("PDF 1冊、または1件分の PNG/JPEG をページ順に指定してください")
    pdf = files[0].suffix.lower() == ".pdf"
    if len(files) > 1 and any(p.suffix.lower() == ".pdf" for p in files):
        raise ValueError("PDF は1件ずつ登録してください")
    if not args.title.strip():
        raise ValueError("仮題または題名を指定してください")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / INDEX
    before = path.read_bytes() if path.exists() else None
    rows = read_shelf(folder) if before is not None else []
    fingerprint = digest(files)
    ident = args.id or ("scan-" + fingerprint[:14])
    for row in rows:
        if row.get("digest") == fingerprint:
            print("同じファイルを登録済み", row["id"])
            return
        if row["id"] == ident:
            raise ValueError("使用済みの ID。別の ID を指定してください")
    card = dict(id=ident, title=args.title.strip(), authors=args.author, year=args.year,
                venue=args.venue, pages=args.pages, doi=args.doi, source="手元のスキャン",
                references=args.cites, digest=fingerprint, page_status={}, page_text={},
                printed_start=args.printed_start)
    if args.metadata_only:
        card["page_status"]["-"] = "書誌のみ"
    else:
        try:
            total = page_count(files[0]) if pdf else len(files)
        except (OSError, ValueError, subprocess.SubprocessError):
            card["page_status"]["-"] = "未読（PDF または pdfinfo を確認）"
            total = 0
        for i in range(1, total + 1):
            state, text = extract(files[0] if pdf else files[i - 1], i, args.ocr, args.vertical)
            card["page_status"][str(i)] = state
            if text:
                card["page_text"][str(i)] = text
    rows.append(card)
    # Write in the same directory. Never edit the scan itself.
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, mode="w", encoding="utf-8") as f:
        temp = Path(f.name)
        json.dump(rows, f, ensure_ascii=False, indent=2)
    try:
        if before != (path.read_bytes() if path.exists() else None):
            raise ValueError("本棚が更新されました。読み直してください")
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()
    print(ident, card["title"], "索引化 %d 頁" % len(card["page_text"]))
    for i, state in card["page_status"].items():
        if state.startswith("未読") or i == "-":
            print(i, state)


def main(argv=None):
    p = argparse.ArgumentParser(description="雪田ルマの手元の本棚。外部通信なし。原本は変更せず別途保管してください。")
    p.add_argument("--shelf", type=Path, required=True, help="非公開の保存先フォルダー")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add", help="PDF 1冊、または複数の画像をページ順に追加")
    a.add_argument("files", nargs="+", type=Path)
    a.add_argument("--title", required=True, help="題名。仮題の場合は仮題と明記")
    a.add_argument("--id", help="手元の照合 ID")
    a.add_argument("--author", action="append", default=[])
    for k in ("year", "venue", "pages", "doi"):
        a.add_argument("--" + k, default="")
    a.add_argument("--printed-start", type=int, help="第1画像に印刷された頁番号。連続する場合のみ")
    a.add_argument("--cites", action="append", default=[], help="文献表で確認した引用先 ID。複数可")
    a.add_argument("--ocr", choices=["auto", "force", "off"], default="auto")
    a.add_argument("--vertical", action="store_true", help="縦書き OCR")
    a.add_argument("--metadata-only", action="store_true", help="本文を読み取らず書誌だけ登録")
    sub.add_parser("list", help="登録書誌の一覧")
    sub.add_parser("find", help="題名・著者・本文を検索").add_argument("term")
    sub.add_parser("export", help="本文・原本を含まない書誌 JSON").add_argument("output", type=Path)
    args = p.parse_args(argv)
    try:
        if args.command == "add":
            return append(args.shelf, args)
        rows = read_shelf(args.shelf)
        if args.command == "export":
            with args.output.open("x", encoding="utf-8") as f:
                json.dump([metadata(r) for r in rows], f, ensure_ascii=False, indent=2)
            return
        for row in rows:
            info = " ".join([row["id"], row["title"], *row["authors"], row["year"], row["venue"]])
            hits = page_matches(row, args.term) if args.command == "find" else []
            if args.command == "list" or hits or jptext.contains(info, args.term):
                print(info, " / ".join(hits))
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
