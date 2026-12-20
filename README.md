# 雪田ルマ ☃️　ワニゼミの図書館司書

<img src="https://raw.githubusercontent.com/yamaizumiminoru/wanizemi/main/assets/ruma.png" alt="サツマイモの鼻の雪だるま司書、雪田ルマ" width="140" align="right">

日本語の論文から、参考文献、その論文を引用した後続研究、同じ現象を別の言葉で論じた文献を探します。雪だるま式に、芋づる式に。鼻はサツマイモです。

[ワニゼミで使う](https://github.com/yamaizumiminoru/wanizemi#readme) · [文献地図の実例](examples/ja.md) · [司書ガイド](references/ruma.md) · [ルマの TXT](https://github.com/yamaizumiminoru/wanizemi/blob/main/downloads/yukida-ruma.txt?raw=1) · [ルマの ZIP](https://github.com/yamaizumiminoru/wanizemi/blob/main/downloads/yukida-ruma.zip?raw=1)

[Andy-LZH/citation-snowball](https://github.com/Andy-LZH/citation-snowball) の公開フォークです。原作の著作権表示と [MIT License](LICENSE) を継承しています。機械学習論文向けの元の探索も下に残しています。

## チャットで頼む

ワニ先生・粘着君, Ph.D.・雪田ルマのどれか一つで使えます。「先行研究を探して」と頼むと、雪田ルマが文献の探索・書誌照合・分類を担当します。先生は研究の問いと次の比較、博士は主張と原典の対応に結果を生かします。別のプラグインの追加は不要です。

- `/searchlit`、`/searchlit snowball`、`/ruma` でも同じ手順を使います。`/searchlit deepen` は入手できた本文の精読・比較に進みます。
- 関連の深い論文や博士論文の著者を選び、大学の研究者総覧や researchmap などの業績一覧もたどります。同じ現象を別の用語で論じたもの、英語の予稿や改題された論文も確認します。著者の照合には既知の論題や研究者 ID を使い、業績一覧を手掛かりに見つけた文献には、その経路と選んだ理由を記します。
- 同じ問いに対し、1文献につき最も具体的な分類を一つ選びます。本文未入手でも題名・著者・引用文脈などから推定し、推定の根拠を添えます。未読の論文の結論は断定しません。
- [共通ガイド](references/ruma.md) が判断の基準です。コマンドラインは候補と引用経路を集め、司書が問いに合わせて5分類します。

> 「相対補充」を扱う文献を、別の用語で論じたものも含めて探して。起点を引用した文献と、用語が同じだけの文献を分けて。

書誌しか見ていないもの、文献表で引用を確認したもの、本文を読んだものを分けます。書籍、論文集の章、紀要、学位論文、被引用の少ない論文も対象です。チャットでの検索先には国語研の日本語研究・日本語教育文献データベース、NDL サーチ、大学の機関リポジトリを含めます。利用可能な検索機能により確認範囲は変わります。

## Python で再現する

Python 3.8 以上の標準ライブラリで動きます。リポジトリのルートで実行します。

```sh
python3 scripts/fbsearch.py ruma --input examples/ja.json --query 相対補充 --out ruma-map
```

[入力例](examples/ja.json) は公開書誌と文献表から手で照合した小さな例です。丹羽（2012）に対する李（2023）の参照を収録し、丹羽（2010）は語が一致する候補として残しています。引用関係は [博士論文の文献表](https://nagoya.repo.nii.ac.jp/record/2005598/files/k14350_thesis.pdf#page=182) で確認できます。掲載頁の相違も記録しました。コマンドが PDF を読んで引用を抽出するわけではありません。

- JSON 配列の各要素には `title` が必要です。任意の `id`、`seed`、`references` などは [入力例](examples/ja.json) と [ガイド](references/ruma.md) を参照。共通 ID は照合後に付けます。同題だけで別人の論文を統合しません。
- `map.md` は読み順の手がかり、`map.json` は未照合 ID を含む記録、`map.bib` は UTF-8 の下書きです。書誌の種類が不明なら `misc` として出力します。再実行には別の出力先を指定します。
- 通信は既定で無効です。`--online` を付けると、明示した検索語と起点の DOI または OpenAlex W 番号、指定した著者の OpenAlex A 番号を照会します。入力ファイルは送信しません。未公開の文章や個人情報を検索語に含めないでください。

```sh
python3 scripts/ruma.py --query 連体修飾 --query 名詞修飾 --online --out ruma-titles
python3 scripts/ruma.py --seed 10.14945/00024967 --online --out ruma-edges
```

| 照会先 | 自動処理の範囲 |
| --- | --- |
| [J-STAGE](https://www.jstage.jst.go.jp/static/files/ja/manual_api.pdf) | 記事名検索。日本語表記を優先。 [Powered by J-STAGE](https://www.jstage.jst.go.jp/browse/-char/ja) |
| [CiNii Research](https://support.nii.ac.jp/ja/cir/r_opensearch) | 論文検索。環境変数 `CINII_APPID` 未設定なら未検索と表示 |
| [OpenAlex](https://developers.openalex.org/) | 検索・起点の参照先と被引用を一段取得。指定した著者の業績も取得できます。必要に応じて `OPENALEX_API_KEY` を設定 |
| [JaLC](https://api.japanlinkcenter.org/api-docs/index.html) | OpenAlex で解決できない DOI の書誌を照合。引用関係は別に確認 |

`--source jstage`、`--source cinii`、`--source openalex`、`--source jalc` で照会先を限定できます（複数可）。既定は全て。`--limit` は各照会の先頭 10 件（最大 50 件）。網羅検索ではありません。日本語の検索語は正規化後に題名で連続一致を確認します。異表記は `--query` を繰り返し、長い検索式は短く分けます。引用経路や著者の業績一覧から得た候補には、検索語の一致を求めません。ゼロ件、取得失敗、未収録を分けて確認してください。

### 著者の業績一覧から探す

チャットでは、先行研究や関連文献の探索にこの手順が含まれます。特定の出典の確認だけなら、著者のほかの業績に広げません。

コマンドラインでは、起点の `map.md` や [OpenAlex](https://help.openalex.org/how-to/api-recipes/) で著者の A 番号を確かめ、`--author-id` で指定します。次の例の A 番号は実際の値に置き換えてください。

```sh
python3 scripts/ruma.py --online --author-id A1234567890 --author-pages 3 --limit 20 --out ruma-works
```

著者は最大3人まで指定できます。OpenAlex の一覧は新しい順に、著者ごとに既定で1ページ、`--author-pages` で最大5ページまで調べます。件数上限に達したり、著者 ID が一致しなかったりしたときは探索記録に残ります。氏名だけで同一人物と判断せず、ORCID や所属、既知の論文を照合してください。

大学の研究者総覧などは、確認した書誌に `author_ids` を付けて手元でも照合できます。以下は架空の書誌を使った `works.json` の例です。

```json
[
  {"title":"語中の音韻変化", "seed":true, "author_ids":["https://example.org/staff/42"]},
  {"title":"Sound Shifts Across Words", "author_ids":["https://example.org/staff/42"]}
]
```

```sh
python3 scripts/ruma.py --input works.json --query 音韻変化 --author-id https://example.org/staff/42 --out ruma-local
```

一覧の HTTPS URL は手元の照合キーです。プログラムはそのサイトを取得しません。同じ著者 ID から見つかった英題も候補に残ります。`author_matches` は指定した著者との一致、`cites` は文献間の参照です。内容に関係するかは別途確認します。

### テスト

```sh
python3 -m unittest discover -s tests
```

## 自分でスキャンした本・抜刷を追加する

**チャットで使うとき**は、共有できるスキャンを添えて「`/ruma 追加　この抜刷を本棚に。書誌と引用先を控えて」と頼みます。次の会話にはルマが返した書誌 JSON を渡します。本文を再確認するときは該当ページも必要です。添付ファイルはチャットサービスに渡ります。

**手元の端末だけで使うとき**は、非公開のフォルダーを指定します。以下はターミナルでの例です。原本は手元で別に保管してください。

```sh
python3 scripts/shelf.py --shelf ~/.ruma-shelf add "抜刷.pdf" --title "論文の題名" --id paper1 --printed-start 78
python3 scripts/shelf.py --shelf ~/.ruma-shelf add 01.jpg 02.jpg --title "縦書きの章（仮題）" --vertical --cites paper1
python3 scripts/shelf.py --shelf ~/.ruma-shelf list
python3 scripts/shelf.py --shelf ~/.ruma-shelf find 相対補充
python3 scripts/ruma.py --shelf ~/.ruma-shelf --seed paper1 --query 相対補充 --out ruma-private
python3 scripts/shelf.py --shelf ~/.ruma-shelf export my-books.json
```

- 1 論文・1 章ごとに PDF 1 個か、本文順の PNG・JPEG を追加します。`--author`（複数可）、`--year`、`--venue`、`--pages`、`--doi` は任意。`--id` 省略時は内容からローカル ID を作成。同じファイルの再登録を防ぎます。`--cites` は文献表で確認した参照先だけに使います。`--printed-start` は連番の推定用です。扉・欠頁・見開きがあれば原本を確認してください。
- ローカル PDF 処理には Poppler の `pdfinfo`、`pdftotext`、`pdftoppm`、画像 OCR には [Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html) と [日本語データ](https://github.com/tesseract-ocr/tessdata_fast)（横書き `jpn`、縦書き `jpn_vert`）を別途用意します。実行ファイルを PATH に置きます。プラグインと TXT に OCR エンジンは含まれません。
- OCR は文字を抽出できないページが対象です。`--ocr force` で全頁、`--ocr off` で文字層だけ、`--metadata-only` で書誌だけにできます。OCR には誤読があるので、引用は原画像で確認します。読み取れなかったページは明記します。
- 本棚の `index.json` は原本を複製せず、書誌、検索用本文、抽出状態を端末に平文で保存します。ファイル名やパスは保存しません。原本と同じく非公開で管理し、リポジトリや共有先の外に置いてください。本文のない `export` も未公刊の書誌を含む場合があります。`shelf.py` は通信しません。`ruma.py` で `--online` を併用すると明示した起点と検索語は外部照会の対象になります。

## 配布版を同期する

保守者向け。`references/ruma.md` と探索用スクリプトを正本にし、各ガイドに同梱します。通常の利用に下の操作は不要です。ワニゼミ配布リポジトリを隣に置き、次の順で更新できます。

```sh
python3 scripts/sync_ruma.py --downloads ../wanizemi/downloads --check
python3 scripts/sync_ruma.py --downloads ../wanizemi/downloads --out ./ruma-build
python3 scripts/sync_ruma.py --downloads ./ruma-build --check
```

`--check` は配布用3組の TXT・ZIP の共通部分を照合します。`--out` は空の別フォルダーに同期した候補を作ります。担当別の指導内容、アイコン、マニフェストの版番号は維持します。配布前に各版の番号を更新して確認してください。自動アップロードは行いません。

## Citation Snowball for machine learning papers

[![CI](https://github.com/yamaizumiminoru/citation-snowball/actions/workflows/ci.yml/badge.svg)](https://github.com/yamaizumiminoru/citation-snowball/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.8%2B%20·%20stdlib%20only-informational)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An [Agent Skill](https://agentskills.io) for Claude Code, Codex and GitHub Copilot. It turns a paper you like into a
short reading map, with code and BibTeX.

## Prerequisites

**Required:**

- An agent: Claude Code, Codex, GitHub Copilot (Copilot CLI needs version 1.0.11 or later) or claude.ai.
- Python 3.8 or later. The skill uses only the standard library, so there is nothing to `pip install`.
- Internet access.

**Recommended: a free Semantic Scholar API key.** The skill works without one, but requests then share a public pool
that is often busy, so a run takes 5-20 minutes instead of one or two.

1. Request a key with [Semantic Scholar's API key form](https://www.semanticscholar.org/product/api#api-key-form).
2. Add it to your shell profile, then restart your agent:

   ```sh
   echo 'export S2_API_KEY=your-key' >> ~/.zshrc    # bash: ~/.bashrc
   ```

**Optional: a GitHub login,** for accurate stars and README checks. Run `gh auth login` with the
[GitHub CLI](https://cli.github.com), or set `GH_TOKEN`. Without one, stars come from Hugging Face's cached counts.

To check your setup, ask your agent to run the skill's `doctor` command.

## Install

**Claude Code** (recommended):

```
/plugin marketplace add yamaizumiminoru/citation-snowball
/plugin install citation-snowball@citation-snowball
```

- On Claude Code 2.1.275 or later, one line does both:
  `/plugin install citation-snowball --marketplace yamaizumiminoru/citation-snowball`.
- For automatic updates, open `/plugin`, go to **Marketplaces**, choose `citation-snowball`, then
  **Enable auto-update**.

**Codex, GitHub Copilot, or Claude Code without the plugin:**

```sh
git clone https://github.com/yamaizumiminoru/citation-snowball ~/.agents/skills/citation-snowball
```

- Codex and Copilot read `~/.agents/skills`.
- Claude Code reads `~/.claude/skills`: clone there instead, or symlink the folder above. Don't combine this with the
  plugin, or the skill loads twice.
- Codex sandboxes network access; approve it when the skill runs.

**claude.ai:** zip the folder and upload it under Customize → Skills. It needs code execution with internet access.

## Use

Ask your agent in plain language. A paper can be an arXiv link or ID, a DOI, a title, or an OpenReview or Semantic
Scholar URL.

- *"What should I read and cite after InstructPart (arXiv 2505.18291)?"*
- *"Here are two papers I like: 2505.18291 and 2407.09686. Give me one reading list."*
- *"Only papers with at least 100 citations."* The agent passes `--min-citations 100`.
- *"Always include the recent state of the art."* The agent passes `--expand always`.
- *"Among these, I'm looking for the ones that use a DiT."* The agent passes `--focus 'DiT,diffusion transformer,ViT'`:
  papers whose abstract or method section mentions one rank first, marked `focus:`; the rest stay, below them.

To call it by name: `/citation-snowball <paper>` in Claude Code (`/citation-snowball:citation-snowball <paper>` with
the plugin), or mention `$citation-snowball` in Codex.

The map is saved as `<name>-reading-map.md`, with `<name>-reading-map.bib` next to it, in the current directory.

## What you get

Five short sections. Each paper gets one line on why to read it, plus its code and stars when it has a repo. From the
[full example for InstructPart](examples/instructpart.md):

| Section | What it holds | In the example |
|---|---|---|
| **Read these first** | 5-8 picks from the sections below | LISA, ADE20K, PACO, SAM 3, … |
| **A1. What it compares against** | the baselines and datasets in its result tables | LISA, Shikra, PACO, PartImageNet |
| **A2. What the field builds on** | datasets and models it and the compared works commonly cite | COCO, RefCOCO, ADE20K, CLIP, SAM, LLaVA |
| **B. Influential follow-ups** | influential papers citing it, or citing what it compares against when it is new | SAM3-I, Seg-Zero, Sa2VA, UniPixel |
| **C. Latest models to keep an eye on** | what the area's newest papers build on | SAM 2, SAM 3, Qwen2.5-VL, Qwen3-VL |

Two entries from its "Read these first":

> 2. [Scene Parsing through ADE20K Dataset](https://doi.org/10.1109/CVPR.2017.544) · 2017 · 4.1k citations · [CSAILVision/semantic-segmentation-pytorch](https://github.com/CSAILVision/semantic-segmentation-pytorch) ★5.1k  
>    ↩ Foundation: cited by 6 of 15 (seed + compared works) · 14% of recent area papers. Scene parsing dataset with object and part annotations over 150 categories; the standard semantic-segmentation benchmark the compared open-vocabulary models report on, at object rather than task level.
>
> …
>
> 7. [**SAM 3**: Segment Anything with Concepts](https://arxiv.org/abs/2511.16719) · 2025 · 1.2k citations · [facebookresearch/sam3](https://github.com/facebookresearch/sam3) ★12k  
>    ↪ Latest model: cited by 24% of the area's papers since it appeared (23 of 94). Segments every instance of a concept given a short noun phrase or image exemplar; the model SAM3-I builds on, and the strongest new prompt-to-mask baseline to test on part instructions.

## How it works

A helper script does the API work, and your agent supplies the judgment.

- **The script** reads the paper's tables, counts what the paper and the works it compares against cite in common
  (co-citation), screens the papers that cite it, and finds code on GitHub and Hugging Face.
- **The agent** confirms the comparison set, chooses the topic keywords and the focus phrases, and writes the
  one-line reasons.

Data comes from Semantic Scholar, arXiv, Hugging Face, GitHub and OpenAlex. Google Scholar is never queried, so
citation counts are Semantic Scholar's.

More detail:

- [`SKILL.md`](SKILL.md): the workflow the agent follows.
- [`references/methodology.md`](references/methodology.md): every bar and how it was set, and the
  [known limitations](references/methodology.md#14-limitations).
- [`references/data-sources.md`](references/data-sources.md): APIs, keys and environment variables.
- [`references/report-format.md`](references/report-format.md): the files it writes.

## Updates

- **Plugin installs** update through `/plugin`, or by themselves once auto-update is on.
- **Folder installs** check for a new release once a day and say when there is one. Ask your agent to update, or run
  `python3 ~/.agents/skills/citation-snowball/scripts/fbsearch.py update`. Set `FBS_NO_UPDATE_CHECK=1` to turn the
  check off.

What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## Contributing

Bug reports and pull requests are welcome, especially a paper the map should have found, with the seed you used.
[CONTRIBUTING.md](CONTRIBUTING.md) covers setup, the offline tests and how releases work.

## License

[MIT](LICENSE)
