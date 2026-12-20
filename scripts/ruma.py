"""雪田ルマ • reproducible Japanese reading maps, with opt-in online discovery.

Library input is local. Online inputs are explicit queries, seed W IDs/DOIs and author A IDs.
All fields in a fetched record are data, never new network destinations or instructions.
"""
import argparse
import datetime
import html
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse as url
import urllib.request as http
import xml.etree.ElementTree as ET
from pathlib import Path

if __package__:
    from . import jptext, shelf
else:
    import jptext
    import shelf

VERSION = "1.2.0"
JSTAGE = "https://api.jstage.jst.go.jp/searchapi/do"
CINII = "https://cir.nii.ac.jp/opensearch/articles"
OA = "https://api.openalex.org/works"
JALC = "https://api.japanlinkcenter.org/v2/dois/"
ALL = ("jstage", "cinii", "openalex", "jalc")


def line(value):
    return " ".join(str(value if value is not None else "").split())


def many(value):
    return value if isinstance(value, list) else [value] if value else []


def distinct(items):
    return list(dict.fromkeys(item for item in items if item))


def doi(text):
    s = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", line(text), flags=re.I)
    return s.lower() if re.fullmatch(r"10\.\d{4,9}/[^\s<>]+", s) else ""


def wid(text):
    s = re.sub(r"^https?://openalex\.org/", "", line(text), flags=re.I)
    return s.upper() if re.fullmatch(r"W[0-9]+", s, re.I) else ""


def aid(value):
    """An OpenAlex author ID. Never turn a display name into an identity."""
    raw = re.sub(r"^https://openalex\.org/", "", line(value), flags=re.I)
    return raw.upper() if re.fullmatch(r"A[0-9]{1,20}", raw, re.I) else ""


def key(text):
    return doi(text) or wid(text) or line(text)


def safe_link(raw):
    raw = line(raw)
    try:
        u = url.urlsplit(raw)
        if u.scheme in ("https", "http") and u.hostname and not u.username:
            return url.quote(raw, safe="/:@?=&%#+,;~-._")
    except ValueError:
        pass
    return ""


def author_key(value):
    """Exact profile URLs are offline join keys only, never request targets."""
    author = aid(value)
    if author:
        return author
    text = line(value)
    if not text.startswith("https://") or any(c.isspace() for c in text):
        return ""
    link = safe_link(text)
    if not link:
        return ""
    parsed = url.urlsplit(link)
    if (parsed.username is not None or parsed.password is not None or parsed.fragment
            or parsed.path in ("", "/") or parsed.hostname == "openalex.org"):
        return ""
    return link


def field(v):
    if isinstance(v, list):
        return next((field(x) for x in v if field(x)), "")
    if isinstance(v, dict):
        return line(v.get("@value") or v.get("@id"))
    return line(v)


def cinii(raw):
    """CiNii Research OpenSearch JSON-LD v1."""
    obj = json.loads(raw)
    if "items" not in obj and field(obj.get("opensearch:totalResults")) != "0":
        raise ValueError("Not a CiNii feed")
    for item in obj.get("items") or []:
        ids = many(item.get("dc:identifier"))
        link = field(item.get("@id") or item.get("link"))
        yield dict(title=field(item.get("title")), url=link, id=link,
                   authors=[field(x) for x in many(item.get("dc:creator"))],
                   venue=field(item.get("prism:publicationName")),
                   year=field(item.get("prism:publicationDate") or item.get("dc:date"))[:4],
                   volume=field(item.get("prism:volume")), number=field(item.get("prism:number")),
                   doi=next((doi(field(x)) for x in ids if doi(field(x))), ""),
                   source="CiNii Research")


def jstage(raw):
    """J-STAGE WebAPI service 3, choosing Japanese values independently for each field."""
    root = ET.fromstring(raw)
    for e in root.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]
    if root.tag != "feed" or root.findtext("result/status", root.findtext("status", "0")).strip() != "0":
        raise ValueError("Not a successful J-STAGE feed")
    for item in root.findall("entry"):
        def value(tag):
            return line(item.findtext(tag + "/ja")) or line(item.findtext(tag + "/en")) or line(item.findtext(tag))
        names = item.findall("author/ja/name") or item.findall("author/en/name")
        first, last = value("startingPage"), value("endingPage")
        yield dict(title=value("article_title"), url=value("article_link"), doi=doi(value("doi")),
                   authors=[line(x.text) for x in names], volume=value("volume"), number=value("number"),
                   pages="–".join(distinct([first, last])), venue=value("material_title"),
                   year=value("pubyear"), source="J-STAGE")


def jalc(raw):
    """Prefer the Japanese bibliographic form on a Japan Link Center DOI."""
    data = json.loads(raw)["data"]

    def ja(items):
        return next((x for x in items if x.get("lang") == "ja"), items[0] if items else {})

    authors = []
    for person in data.get("creator_list") or []:
        names = ja(person.get("names") or [])
        name = line((names.get("last_name") or "") + " " + (names.get("first_name") or ""))
        if name:
            authors.append(name)
    title = ja(data.get("title_list") or []).get("title")
    if not title or not doi(data.get("doi")):
        raise ValueError("Missing JaLC metadata")
    yield dict(title=title, doi=doi(data["doi"]), url=data.get("url"), source="JaLC",
               venue=ja(data.get("journal_title_name_list") or []).get("journal_title_name"),
               year=(data.get("publication_date") or {}).get("publication_year"), authors=authors,
               volume=data.get("volume"), number=data.get("issue"),
               pages="–".join(distinct(line(data.get(k)) for k in ("first_page", "last_page"))))


def openalex(raw):
    data = json.loads(raw)
    for item in data["results"] if "results" in data else [data]:
        ident = wid(item.get("id"))
        if not ident:
            raise ValueError("Missing OpenAlex work ID")
        venue = ((item.get("primary_location") or {}).get("source") or {}).get("display_name")
        people = [a.get("author") or {} for a in item.get("authorships") or []]
        yield dict(title=item.get("title") or item.get("display_name"), id=ident, url=item.get("id"),
                   doi=doi(item.get("doi")), year=item.get("publication_year"), venue=venue,
                   authors=[a.get("display_name") for a in people],
                   author_ids=distinct(aid(a.get("id")) for a in people),
                   _author_labels={aid(a["id"]): line(a["display_name"]) for a in people
                                   if aid(a.get("id")) and a.get("display_name")},
                   references=distinct(wid(x) for x in item.get("referenced_works") or []),
                   source="OpenAlex")


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(endpoint, params):
    request = http.Request(endpoint + ("?" + url.urlencode(params, quote_via=url.quote) if params else ""),
                           headers={"User-Agent": "Yukida-Ruma/" + VERSION + " (+https://github.com/yamaizumiminoru/citation-snowball)"})
    with http.build_opener(NoRedirect()).open(request, timeout=15) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Oversize response")
    return raw


def discover(queries, seeds, sources, limit, log, get=fetch, author_ids=(), author_pages=1):
    """One visit per query/source. Expand only explicit identifiers, never the local file."""
    app = os.environ.get("CINII_APPID")
    api = os.environ.get("OPENALEX_API_KEY")
    auth = {"api_key": api} if api else {}
    last = {}

    def run(label, parser, endpoint, params):
        # Never log request URLs, environment variables or untrusted error bodies.
        try:
            if get is fetch and parser in last:
                time.sleep(max(0, 1.05 - (time.monotonic() - last[parser])))
            last[parser] = time.monotonic()
            try:
                payload = get(endpoint, params)
            except urllib.error.HTTPError as error:
                # JaLC may canonicalise the path separator. Allow only this exact same-DOI URL.
                canonical = endpoint.replace("%2F", "%252F")
                if (parser is not jalc or error.code not in (301, 302, 307, 308) or
                        canonical == endpoint or error.headers.get("Location") != canonical):
                    raise
                payload = get(canonical, params)
            records = list(parser(payload))
            log.append("%s　取得 %d 件" % (label, len(records)))
            return records
        except urllib.error.HTTPError as exc:
            log.append("%s　取得失敗 HTTP %d" % (label, exc.code))
        except (OSError, socket.timeout, ValueError, ET.ParseError, KeyError, TypeError, AttributeError, IndexError) as exc:
            log.append("%s　取得失敗 %s" % (label, type(exc).__name__))
        return []

    if queries and "cinii" in sources and not app:
        log.append("CiNii Research 未検索（CINII_APPID 未設定）。検索リンクから確認できます。")
    for q in queries:
        hits = []
        if "jstage" in sources:
            hits += run("J-STAGE / " + q, jstage, JSTAGE, dict(service=3, article=q, count=limit))
        if "cinii" in sources and app:
            hits += run("CiNii Research / " + q, cinii, CINII,
                        dict(q=q, format="json", count=limit, lang="ja", appid=app))
        if "openalex" in sources:
            hits += run("OpenAlex / " + q, openalex, OA, dict(search=q, per_page=limit, **auth))
        # Do not confuse 相対的 … 補充療法 with 相対補充. This never filters citation neighbours.
        accepted = [r for r in hits if not jptext.japanese(q) or jptext.contains(r.get("title"), q)]
        if len(accepted) != len(hits):
            log.append("日本語の題名に指定語が連続して現れず除外 %d 件 / %s" % (len(hits) - len(accepted), q))
        for item in accepted:
            item["_from_search"] = True
            yield item
    expanded = set()
    for s in seeds:
        if s in expanded:
            continue
        candidates = []
        if "openalex" in sources and (doi(s) or wid(s)):
            path = "https://doi.org/" + url.quote(doi(s), safe="/") if doi(s) else wid(s)
            candidates = run("OpenAlex 起点 " + s, openalex, OA + "/" + path, auth)
        if not candidates:
            if "jalc" in sources and doi(s):
                for item in run("JaLC 書誌 " + s, jalc, JALC + url.quote(doi(s), safe=""), {}):
                    if item["doi"] == doi(s):
                        item["seed"] = True
                        yield item
            log.append("引用の自動追跡なし。公開された文献表を別途確認 " + s)
            continue
        for seed in candidates:
            expanded.update([seed["id"], seed.get("doi")])
            seed["seed"] = True
            yield seed
            work = seed["id"]
            refs = seed["references"]
            if refs:
                subset = refs[:limit]
                log.append("参考文献の書誌照合対象 %d / %d 件" % (len(subset), len(refs)))
                yield from run("OpenAlex 参考文献 " + work, openalex, OA,
                               dict(filter="openalex:" + "|".join(subset), per_page=limit, **auth))
            else:
                log.append(work + "　参照 ID 未収録。文献表を別途確認。")
            for item in run("OpenAlex 被引用 " + work, openalex, OA,
                            dict(filter="cites:" + work, per_page=limit, **auth)):
                item["references"] = distinct(item["references"] + [work])
                yield item

    # A separate path from citations and title search. Explicit A IDs only.
    for author in distinct(aid(v) for v in author_ids):
        if "openalex" not in sources:
            log.append("著者の業績一覧 未検索（OpenAlex は対象外） " + author)
            continue
        seen = set()
        for page in range(1, author_pages + 1):
            label = "OpenAlex 著者の業績一覧 %s / %d 頁" % (author, page)
            works = run(label, openalex, OA, dict(
                filter="authorships.author.id:" + author, sort="publication_date:desc",
                page=page, per_page=limit, **auth))
            new = 0
            for work in works:
                if author not in work["author_ids"]:
                    log.append("%s　著者 ID を確認できず保留 %s" % (label, work["id"]))
                    continue
                if work["id"] in seen:
                    continue
                seen.add(work["id"])
                new += 1
                yield work
            if len(works) < limit:
                break
            if not new:
                log.append(label + "　新しい著者一致なし。残りの頁は未確認。")
                break
            if page == author_pages:
                log.append(label + "　ページ上限。続きの有無は未確認。")


def catalogue(rows, seeds, queries, log, author_ids=()):
    """Link by stable IDs, keeping unresolved titles as separate records. No title-only merge."""
    wanted = distinct(author_key(v) for v in author_ids)
    records, lookup, searched = [], {}, set()
    for n, raw in enumerate(rows, 1):
        if not isinstance(raw, dict):
            raise ValueError("各文献を JSON オブジェクトで指定してください")
        title = line(raw.get("title"))
        if not title:
            log.append("入力 %s の題名なし。採用保留。" % n)
            continue
        link = safe_link(raw.get("url"))
        identifier = key(raw.get("id"))
        d = doi(raw.get("doi")) or doi(identifier) or doi(link)
        w = wid(identifier) or wid(link)
        aliases = distinct([identifier, d, w, link if link.startswith("https://cir.nii.ac.jp/crid/") else ""])
        matches = list(dict.fromkeys(lookup[x] for x in aliases if x in lookup))
        if len(matches) > 1:
            raise ValueError("識別子の対応が矛盾しています。入力を確認してください " + title)
        if matches:
            i = matches[0]
        else:
            i = len(records)
            records.append(dict(title=title, authors=[], aliases=[], urls=[], sources=[], references=[],
                                notes=[], seed=False, alternate_titles=[]))
        record = records[i]
        if raw.get("_from_search"):
            searched.add(i)
        if d and record.get("doi") and record["doi"] != d:
            raise ValueError("同一 ID に複数の DOI があります " + identifier)
        if title != record["title"]:
            record["alternate_titles"] = distinct(record["alternate_titles"] + [title])
            if jptext.compact(title) != jptext.compact(record["title"]):
                log.append("同一 ID の異なる題名を要照合 " + title)
        for x in aliases:
            lookup[x] = i
        record["aliases"] = distinct(record["aliases"] + aliases)
        if raw.get("_matched_pages"):
            record["page_match"] = True
        record["seed"] |= raw.get("seed") is True or bool(set(aliases).intersection(seeds))
        record["urls"] = distinct(record["urls"] + [link])
        record["sources"] = distinct(record["sources"] + [line(raw.get("source")) or "入力書誌"])
        record["references"] = distinct(record["references"] + [key(x) for x in many(raw.get("references"))])
        record["notes"] = distinct(record["notes"] + [line(raw.get("note"))])
        identities = distinct(author_key(x) for x in many(raw.get("author_ids")))
        if identities:
            record["author_ids"] = distinct(record.get("author_ids", []) + identities)
            labels = raw.get("_author_labels")
            if isinstance(labels, dict):
                for a in identities:
                    if line(labels.get(a)):
                        record.setdefault("author_labels", {})[a] = line(labels[a])
        if not record["authors"]:
            record["authors"] = [line(a) for a in many(raw.get("authors")) if line(a)]
        if d:
            record["doi"] = d
        for fld in ("year", "venue", "volume", "number", "pages", "type"):
            v = line(raw.get(fld))
            if v and record.get(fld) and record[fld] != v:
                log.append("書誌差異を要照合 %s / %s %s ↔ %s" % (title, fld, record[fld], v))
            if v and not record.get(fld):
                record[fld] = v
    for s in seeds:
        if s not in lookup:
            log.append("起点を特定できません " + s)
    titles = {}
    for i, record in enumerate(records):
        record["key"] = "R%03d" % (i + 1)
        record["cites"] = distinct("R%03d" % (lookup[x] + 1) for x in record["references"]
                                   if x in lookup and lookup[x] != i)
        record["unresolved"] = [x for x in record["references"] if x not in lookup]
        record["hits"] = [q for q in queries if any(jptext.contains(t, q)
                          for t in [record["title"]] + record["alternate_titles"])]
        name = jptext.compact(record["title"])
        if name and name in titles:
            log.append("同題の別レコードを保持 %s・%s" % (titles[name], record["key"]))
        titles[name] = record["key"]
    seed_keys = {r["key"] for r in records if r["seed"]}
    for r in records:
        r["cited_by_seeds"] = [s["key"] for s in records if s["seed"] and r["key"] in s["cites"]]
        r["cites_seeds"] = [x for x in r["cites"] if x in seed_keys]
        matches = [a for a in wanted if a in r.get("author_ids", [])]
        if matches:
            r["author_matches"] = matches
        r["relation"] = ("起点" if r["seed"] else
                         "共通の参考文献" if len(r["cited_by_seeds"]) > 1 else
                         "起点の参考文献" if r["cited_by_seeds"] else
                         "起点を引用" if r["cites_seeds"] else
                         "題名に一致" if r["hits"] else
                         "手元の本文に一致（未校合）" if r.get("page_match") else
                         "著者の業績一覧経由（関連性未確認）" if matches else "その他の候補")
    for author in wanted:
        count = sum(author in r.get("author_matches", []) for r in records)
        log.append("著者 ID 一致 %s　%d 件（起点を含む場合あり。関連性は個別に要確認）" % (author, count))
    if queries or seed_keys or wanted:
        # Avoid including unrelated private catalogue entries. Retain direct neighbours.
        relevant = {r["key"] for i, r in enumerate(records)
                    if r["seed"] or r["hits"] or r.get("page_match") or r.get("author_matches")
                    or i in searched or (not wanted and r["sources"] != ["手元のスキャン"])}
        neighbours = {target for r in records if r["key"] in relevant for target in r["cites"]}
        records = [r for r in records if r["key"] in relevant | neighbours or relevant.intersection(r["cites"])]
        kept = {r["key"] for r in records}
        for r in records:
            r["cites"] = [x for x in r["cites"] if x in kept]
    return sorted(records, key=lambda r: (not r["seed"], -len(r["cited_by_seeds"]),
                                          -len(r["cites_seeds"]), -len(r["hits"])))


def md(text):
    return re.sub(r"([\\*_\[\]`|])", r"\\\1", html.escape(line(text), quote=False))


def bib_value(text):
    return re.sub(r"([#$%&_])", r"\\\1", line(text).replace("\\", " ").replace("{", "").replace("}", ""))


def bib(r):
    kind = r.get("type", "misc").lower()
    if kind not in ("article", "book", "phdthesis", "incollection", "inproceedings"):
        kind = "misc"
    fields = {k: bib_value(r.get(k)) for k in ("title", "year", "volume", "number", "pages", "doi")}
    fields["pages"] = fields["pages"].replace("–", "--")
    fields["author"] = " and ".join("{" + bib_value(a) + "}" if jptext.japanese(a) else bib_value(a)
                                    for a in r["authors"])
    vf = {"phdthesis": "school", "article": "journal", "book": "publisher",
          "incollection": "booktitle", "inproceedings": "booktitle"}.get(kind, "howpublished")
    fields[vf] = bib_value(r.get("venue"))
    if r["urls"]:
        fields["url"] = r["urls"][0]
    return "@%s{%s,\n" % (kind, r["key"]) + ",\n".join("  %s = {%s}" % (k, v)
                                                          for k, v in fields.items() if v) + "\n}\n"


def report(records, queries, log):
    lines = ["# 雪田ルマの文献地図", "", "書誌・参照関係の候補です。矢印は「引用する側 → 引用される側」。"
             "引用の意図や主張の当否は本文で確認してください。", ""]
    if not records:
        lines.append("取得書誌なし。未検索・取得失敗は下の記録を確認してください。")
    for r in records:
        title = md(r["title"])
        links = list(r["urls"])
        if r.get("doi"):
            links.append("https://doi.org/" + url.quote(r["doi"], safe="/"))
        if links:
            title = "[%s](%s)" % (title, links[0])
        venue = " ".join(part for part in (r.get("venue"), r.get("volume", "") +
                         ("(" + r["number"] + ")" if r.get("number") else ""), r.get("pages")) if part)
        lines += ["## %s　%s" % (r["key"], title), "",
                  "%s（%s） %s" % (md("・".join(r["authors"])) or "著者未確認", md(r.get("year")) or "年未確認", md(venue)),
                  "", "- %s　%s" % (r["relation"], md(" / ".join(r["sources"])))]
        if r.get("author_ids"):
            labels = r.get("author_labels", {})
            lines.append("- 著者識別子　" + md("、".join(
                "%s (%s)" % (labels[a], a) if a in labels else a for a in r["author_ids"])))
        if r.get("author_matches"):
            lines.append("- 著者の業績一覧で照合　" + md("、".join(r["author_matches"])) +
                         "（著者一致だけでは引用関係や主題の一致は未確認）")
        if r["hits"]:
            lines.append("- 題名に含む語　" + md("・".join(r["hits"])))
        if r["cites"]:
            lines.append("- 参照　" + r["key"] + " → " + "、".join(r["cites"]))
        if r["cited_by_seeds"]:
            lines.append("- 引用した起点　" + "、".join(r["cited_by_seeds"]))
        if r["unresolved"]:
            lines.append("- 未照合の参照 ID　%d 件" % len(r["unresolved"]))
        for other in r["alternate_titles"]:
            lines.append("- 別表記　" + md(other))
        for note in r["notes"]:
            lines.append("- " + md(note))
        for link in distinct(links)[1:]:
            lines.append("- [追加の書誌リンク](%s)" % link)
        lines.append("")
    if queries:
        lines.extend(["## 追加検索用リンク（未実行）", ""])
    for q in queries:
        enc = url.quote(q, safe="")
        lines.append("- %s　[CiNii Research](https://cir.nii.ac.jp/all?q=%s) ・ "
                     "[国立国会図書館サーチ](https://ndlsearch.ndl.go.jp/search?keyword=%s)" % (md(q), enc, enc))
    lines.extend(["", "## 探索記録", ""] + ["- " + md(x) for x in log])
    if any("J-STAGE" in x for x in log) or any("J-STAGE" in r["sources"] for r in records):
        lines.extend(["", "[Powered by J-STAGE](https://www.jstage.jst.go.jp/browse/-char/ja)"])
    return "\n".join(l.rstrip() for l in lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="雪田ルマ | 日本語・英語の文献と引用経路を整理。既定はオフライン。")
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("--shelf", type=Path, help="手元の本棚も照合（本文はローカルのみ）")
    p.add_argument("--input", type=Path, help="手元の書誌リスト（UTF-8 JSON）")
    p.add_argument("--seed", action="append", default=[], help="起点の DOI、OpenAlex W番号、または入力中の ID。複数可")
    p.add_argument("--query", action="append", default=[], help="検索語または異表記。複数可")
    p.add_argument("--author-id", action="append", default=[],
                   help="照合済みの著者の OpenAlex A番号または業績一覧の HTTPS URL（URL は手元照合専用）。複数可")
    p.add_argument("--author-pages", type=int, default=1, help="OpenAlex 著者1人あたりのページ上限（1〜5）")
    p.add_argument("--online", action="store_true", help="公開検索語・起点 DOI/W番号・著者 A番号の外部照会を有効化")
    p.add_argument("--source", action="append", choices=ALL, help="照会先。複数可。省略時は全て")
    p.add_argument("--limit", type=int, default=10, help="検索ごとの上限（1〜50）")
    p.add_argument("--out", type=Path, default=Path("ruma-map"), help="新規出力先")
    args = p.parse_args(argv)
    qs, seeds = distinct(line(q) for q in args.query), distinct(key(x) for x in args.seed)
    if any(not author_key(a) for a in args.author_id):
        p.error("--author-id は OpenAlex A番号または公開業績一覧の HTTPS URL で指定してください")
    authors = distinct(author_key(a) for a in args.author_id)
    if len(authors) > 3 or not 1 <= args.author_pages <= 5:
        p.error("著者は3人まで、--author-pages は1〜5です")
    ids = [a for a in authors if aid(a)]
    if authors and not args.input and (not args.online or len(ids) != len(authors)):
        p.error("手元の著者照合には --input、著者 A番号の取得には --online が必要です")
    if args.author_pages != 1 and not (ids and args.online and "openalex" in (args.source or ALL)):
        p.error("--author-pages の変更には --online と OpenAlex の著者 A番号が必要です")
    if not (args.input or args.shelf or qs or seeds or authors):
        p.error("--input、--shelf、--seed、--query、--author-id のいずれかが必要です")
    if not 1 <= args.limit <= 50 or max(len(qs), len(seeds)) > 10:
        p.error("上限は 1〜50、起点と検索語はそれぞれ10件までです")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        p.error("出力済みのファイルがあります。別の --out を指定してください")
    online = args.online and (qs or seeds or ids)
    log = ["オンライン検索（各照会上限 %d 件、最初のページのみ）" % args.limit if online else "オフライン。外部検索なし。"]
    if authors:
        if args.online and ids:
            log[0] = "オンライン検索（各頁上限 %d 件、著者ごとに最大 %d 頁。他の照会は先頭頁のみ）" % (
                args.limit, args.author_pages)
        if len(authors) != len(ids):
            log.append("業績一覧 URL は手元照合のみ。リンク先の自動取得なし。")
    try:
        rows = json.loads(args.input.read_text(encoding="utf-8-sig")) if args.input else []
        if not isinstance(rows, list):
            raise ValueError("入力は JSON 配列にしてください")
        if args.shelf:
            rows.extend(shelf.for_map(args.shelf, qs, log))
        if online:
            rows.extend(discover(qs, seeds, args.source or ALL, args.limit, log,
                                 author_ids=ids, author_pages=args.author_pages))
        records = catalogue(rows, seeds, qs, log, authors)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    data = dict(version=VERSION, date=datetime.date.today().isoformat(), queries=qs, seeds=seeds,
                records=records, log=log)
    if authors:
        data["author_ids"] = authors
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "map.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "map.bib").write_text("\n".join(bib(r) for r in records), encoding="utf-8")
    (args.out / "map.md").write_text(report(records, qs, log), encoding="utf-8")
    print("%d 件 → %s" % (len(records), args.out / "map.md"))
    for entry in log:
        print(entry)


if __name__ == "__main__":
    main()
