# anno-save-analyzer

[![CI](https://github.com/yuuka-dev/anno-save-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/yuuka-dev/anno-save-analyzer/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/yuuka-dev/anno-save-analyzer/branch/main/graph/badge.svg)](https://codecov.io/gh/yuuka-dev/anno-save-analyzer)
[![release](https://img.shields.io/github/v/release/yuuka-dev/anno-save-analyzer?include_prereleases)](https://github.com/yuuka-dev/anno-save-analyzer/releases/latest)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status: alpha](https://img.shields.io/badge/status-alpha-orange)](docs/ROADMAP.ja.md)

> **一言で説明**: Anno 1800 / Anno 117: Pax Romana のセーブデータ (`.a7s` / `.a8s`) から貿易履歴を抽出し，Textual TUI / CLI から眺められるようにするツール．

> **現状**: v0.4.2 リリース済（ルート名表示・チャート時間窓・直近取引 pane・設定永続化）．PyPI 未配信．Git tag からインストールする．English README: [README.md](README.md).

## 概要

Anno のセーブはマトリョーシカ構造:

1. `.a7s` / `.a8s` — RDA V2.2 アーカイブ (Anno 1404 / 2070 / 2205 / 1800 / 117 共通)
2. 内部の `data.a7s` — zlib 圧縮ストリーム
3. 解凍後: FileDB V3 バイナリ
4. `<SessionData><BinaryData>` — さらに内側に丸ごと埋まっている FileDB V3 ドキュメント (ラティウム / アルビオン / 旧世界 / …)
5. 内側: `AreaInfo` / `PassiveTrade > History` / `ConstructionAI > TradeRoute` 等

本プロジェクトは各層を Python で native にはがし，生の取引イベントをプレイヤーが欲しい形（集計台帳，取引相手内訳，累積推移グラフ，スパークライン，2 セーブ差分）に落とす．

## 主な機能 (v0.4.2)

### Textual TUI (`anno-save-analyzer tui <save>`)

- 3 カラム構成: セッション > 島 Tree / items / routes / **inventory** DataTable / Partners pane + 時系列 chart
- **Tree フィルタ**: session / island ノードをクリックすると中央テーブル・Partners・chart・^O エクスポートすべてがその粒度に絞られる
- **Inventory タブ**: 島ごとの StorageTrends (120 サンプル ring buffer) を latest/peak/mean/slope + sparkline で表示．行選択で時系列 chart
- **可変レイアウト**: wide (≥120) / mid (80-119) / narrow (<80) で列の出し分け．Partners pane はスクロール対応
- **画面切替**: 起動直後は Overview 画面．`^T` で Overview ⇄ Statistics を往復 (filter / 選択状態は保持)
- nano 風ホットキー:
  - `^X` 終了 · `^G` ヘルプ · `^T` 画面切替 · `^L` 言語切替 · `^O` CSV エクスポート
  - `^R` chart 時間窓 cycle (120 分 → 4 時間 → 12 時間 → 24 時間 → 全期間) · `^P` 直近取引の表示範囲パレット (全期間 / 60 / 120 / 360 分 / 24 時間)
- **カスタムルート名**: Anno 117 セーブから `route_name` を抽出．書記長がゲーム内で命名したルート名が `route_id` の代わりに表示される
- **直近取引 pane**: 物資を選ぶと Partners pane 下に最新 50 件が「N 分前 / N 時間前」ラベル付きで並ぶ．row 毎に分 / 時間を自動切替
- **Chart 時間窓**: `^R` で cycle．デフォルト 120 分で 200 時間級セーブでも直近の動きが見える．chart タイトル末尾に `· 直近 120 分` が常時表示
- items-table の推移 sparkline 列 (`▁▂▃▄▅▆▇█`)
- 行選択で Partners pane + plotext 折れ線 chart が同時更新
- chart x 軸は spread に応じて「分前 / 時間前」を auto 切替
- en / ja ロケール切替．Anno 117 / 1800 のセッション名も翻訳
- Anno 117 のセッション 0 / 1 / 2 は Latium / Albion / Aegyptus に固定対応し，セーブから名前を読み取らない
- 起動時にステージ粒度のプログレスゲージ (`[n/5] <stage>`)
- **USSR テーマ** (`--theme ussr`) — 書記長専用ジョーク枠．title に ☭ 付与
- **設定永続化**: locale / theme / chart 窓 / 直近取引窓を `~/.config/anno-save-analyzer/config.toml` に保存 (XDG 準拠．Windows は `%APPDATA%`)．CLI 引数指定時はそちら優先．`ANNO_SAVE_ANALYZER_CONFIG` で任意パスに上書き可

### CLI

- `trade list <save>` — 全 TradeEvent を JSON で吐く (`--island` / `--session` フィルタ対応)
- `trade summary <save> --by item|route` — 集計 (同フィルタ対応)
- `trade diff <before> <after>` — 2 セーブ間 added / removed / changed / unchanged
- `players <save>` — Anno 117 セーブ内のプレイヤー ID と会社名を一覧表示
- `ships <save> --config-rda <path> --locale de` — Anno 117 の全船を名前・所有者 ID・所有者名・現在のルート ID と共に JSON 出力．所有者は船または `MetaID` の記録から取得．ゲームの `maindata/config.rda` が必要．`--locale` は `en` / `de` / `ja`．不明な所有者，未解決の名前，ルート ID がない場合は `null`．ルート ID の対応付けは同じ所有者の範囲で行う．
- `user-texts <save>` — Anno 117 のセーブ内の表示テキストを JSON 出力．`key` は保存順の 8 バイトを 16 進表記，`text` は表示テキスト．島・船などの名前やゲーム生成名が混在し，分類や島への対応付けは行わない．異なるキーの同名は別々に出力する．
- `export-json <save> <output> --config-rda <path> --player-id <ID> --locale de` — Anno 117 の解析済みセッション，島，在庫，ルート，取引，船，参加者，テキストを UTF-8 JSON ファイルへ出力．ゲームの `config.rda` が必要．出力先は新規ファイルに限る．`--player-id` はセーブごとの ID，言語は `en` / `de` / `ja`．未解析の生データは含まず，固定セッション名や未分類テキストは自動対応付けされない．島の `resolved_name` / `resolved_island_name` は判明していれば元の島名，そうでなければ既存の識別子を示す．
- `tui <save>` — TUI 起動

`OwnerProfile` で島の所有者を示すセーブでは，`trade list` / `summary` / `diff` および `tui` にローカルプレイヤーの ID を `--player-id <ID>` で指定する．ID はセーブごとに異なるため，`players <save>` で参加者と ID を確認してから選択する．ツールはローカルプレイヤーを推測しない．従来の `CityName` 形式では指定不要．Python API の対応引数は `player_id` と `locale`．元の島名は指定言語を優先し，未収録なら英語にフォールバックする．TUI の島名の言語は読み込み時に決まる．

エクスポートの ER 図とデータ間の対応の制限については
[データモデル（ドイツ語）](docs/export-datenmodell.md) を参照．

### Parser

- **RDA V2.2** コンテナ parser ([@lysannschlegel/RDAExplorer](https://github.com/lysannschlegel/RDAExplorer) の clean-room port)．`.a7s` / `.a8s` 両対応．
- **FileDB V3** streaming DOM + tag/attrib 辞書，SessionData 再帰抽出，AreaManager / 島列挙．
- **Anno 117 interpreter** for `PassiveTrade > History > {TradeRouteEntries,PassiveTradeEntries}` と `ConstructionAI > TradeRoute > TradeRoutes` (idle route 含む)．
- NPC 同士の取引は旧形式では `AreaInfo > CityName`，新形式では指定した所有者 ID で除外．

### データパイプライン

- `items_anno117.{en,ja}.yaml` をゲーム本体の `config.rda/assets.xml` + `texts_japanese.xml` から自動生成 (151 Products × 33,146 翻訳行)．ゲームアップデート時は `scripts/generate_items_anno117.py` で再生成．

### テスト

- 400+ tests，**branch coverage 下限 90%** を CI で強制 (``pyproject.toml`` の
  ``fail_under = 90``)．純関数層 (``parser/*`` / ``trade.aggregate`` /
  ``trade.diff`` / ``trade.exports`` 等) は実質 100% を維持．90% 下限は
  async Textual UI の ``pragma: no cover`` 戦いを緩和するための余白．
- Python 3.12 / 3.13 両対応．

## インストール

### **uv** 経由 (推奨)

[uv](https://github.com/astral-sh/uv) を使うと Python 本体の用意 + venv + 依存解決が 1 コマンドで終わる．

```bash
# 最新タグからインストール
uv pip install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"

# CLI ツールとして globally install (venv 管理不要)
uv tool install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"
```

`[tui]` extra で Textual + textual-plotext が入る．CLI / ライブラリだけなら外して良い．

### ローカル clone (開発)

```bash
git clone https://github.com/yuuka-dev/anno-save-analyzer.git
cd anno-save-analyzer
uv sync --extra tui    # または: python -m venv .venv && .venv/bin/pip install -e '.[tui]'
```

### uv なし (plain pip)

```bash
pip install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"
```

> PyPI 配信は v1.0 予定．それまで Git tag が正式配布経路．

## 使い方

すべて `anno-save-analyzer` コマンド配下．`--title` でゲーム (``anno117`` / ``anno1800``)，
`--locale` で UI 表記 (``en`` / ``ja``) を選ぶ．

### TUI を起動

```bash
anno-save-analyzer tui sample_anno117.a8s --title anno117 --locale ja
```

- `^X` 終了 · `^G` ヘルプ · `^T` 画面切替 (Overview ⇄ Statistics) · `^L` 言語切替 · `^O` CSV エクスポート
- `^R` chart 時間窓 cycle · `^P` 直近取引の表示範囲パレット
- 書記長カラー欲しいときは `--theme ussr`（title に ☭ prefix）
- 起動時は 5 ステージのロードゲージが stderr に流れる
- locale / theme / 各種窓の選択は `~/.config/anno-save-analyzer/config.toml` に自動保存．次回起動時に復元される

### CLI で貿易を覗く

```bash
# 全 TradeEvent を JSON
anno-save-analyzer trade list sample_anno117.a8s --title anno117

# 参加者と profile ID を確認
anno-save-analyzer players sample_anno117.a8s

# 物資別 / ルート別集計
anno-save-analyzer trade summary sample_anno117.a8s --title anno117 --by item
anno-save-analyzer trade summary sample_anno117.a8s --title anno117 --by route

# 2 セーブ間差分（added / removed / changed / unchanged）
anno-save-analyzer trade diff before.a8s after.a8s --title anno117 --locale ja
anno-save-analyzer trade diff before.a8s after.a8s --by route --show-unchanged
```

全サブコマンド stdout に JSON を吐くので `jq` / DuckDB / ノートブックにそのまま流せる．

### 別の Python プロジェクトから利用

別プロジェクトの Python 3.12 以上の環境に，この fork のローカル clone をインストールする．
Windows の例（別プロジェクトのディレクトリで実行）:

```powershell
.\.venv\Scripts\python.exe -m pip install -e "C:\path\to\anno-save-analyzer"
```

パスはこの fork の `pyproject.toml` があるディレクトリに置き換える．editable install は
未コミットの変更を含むローカルソースを使う．上記の upstream リリースには fork 独自の変更は含まれない．

Anno 117 のデータを CLI を介さず取得できる:

```python
from pathlib import Path

from anno_save_analyzer.trade.save_export import export_save

data = export_save(
    Path(r"C:\path\to\save.a8s"),
    Path(r"C:\path\to\Anno 117 - Pax Romana\maindata\config.rda"),
    player_id=41,  # 例: セーブに対応するプロフィール ID に変更する．
    locale="de",
)

print(len(data["ships"]))
print(data["participants"])
print(data["sessions"])
```

戻り値は辞書であり，ファイルは自動で作成されない．`sessions`，`trade_events`，
`trade_summary_by_item`，`trade_summary_by_route`，`ships`，`participants`，`user_texts`
などを含み，上記 `export-json` と同じ制限がある．`locale` は `en`（デフォルト），`de`，
`ja` に対応する．API はまだ安定版ではない．

JSON ファイルに書き出す場合:

```python
import json

with Path("export.json").open("x", encoding="utf-8") as output:
    json.dump(data, output, ensure_ascii=False, indent=2)
```

`"x"` モードは既存ファイルの上書きを防ぐ．

### ヘルプ

```bash
anno-save-analyzer --help
anno-save-analyzer trade --help
anno-save-analyzer tui --help
```

## ロードマップ

| 版 | スコープ | 状態 |
|---|---|---|
| v0.1.0 | RDA V2.2 native parser | ✅ 完了 |
| v0.2.x | FileDB V3 parser，recursive SessionData，島メタ | ✅ 完了 (0.3.0 に統合) |
| v0.3.0 | Trade history viewer (Textual TUI + CLI + snapshot diff) | ✅ リリース済 |
| v0.4.0 | 島ごと在庫推移 (StorageTrends) + Tree filter + 可変レイアウト | ✅ リリース済 |
| v0.4.1 | 在庫 chart x 軸を相対時間表記に | ✅ リリース済 |
| **v0.4.2** | **ルート名表示 + chart 時間窓 (`^R`) + 直近取引 pane (`^P`) + 設定永続化** | ✅ **リリース済** |
| v0.4+ | データ量連動 progress gauge ([#26](https://github.com/yuuka-dev/anno-save-analyzer/issues/26))，Anno 1800 parity ([#24](https://github.com/yuuka-dev/anno-save-analyzer/issues/24)) | 計画中 |
| v0.5 | OR-Tools MILP ルート最適化 | 計画中 |
| v0.6 | DOM 全域の Pydantic 型化 (Island / Building / Population) | 計画中 |
| v1.0 | PyPI 配信，英語ドキュメント完備，API 安定化 | 計画中 |

詳細は [docs/ROADMAP.ja.md](docs/ROADMAP.ja.md) / [docs/ROADMAP.md](docs/ROADMAP.md) と [GitHub Milestones](https://github.com/yuuka-dev/anno-save-analyzer/milestones)．

## 技術スタック

| カテゴリ | 採用 |
|---|---|
| 言語 | Python 3.12+ |
| パッケージ管理 | uv (推奨), pip 互換 |
| CLI フレームワーク | typer |
| XML パーサ | lxml (`huge_tree=True`, `recover=True`) |
| データモデル | pydantic v2 |
| 集計 | pandas |
| TUI | [Textual](https://github.com/Textualize/Textual) + [textual-plotext](https://github.com/Textualize/textual-plotext) |
| 最適化 (任意, v0.5) | OR-Tools |
| Notebook (任意) | JupyterLab (`notebooks/island_inventory.ipynb` 用) |
| CI | GitHub Actions, pytest-cov, Codecov |
| Lint / format | ruff |

## アーキテクチャ

```text
sample_anno117.a8s  (RDA V2.2 コンテナ)
└─ data.a7s  (内部の zlib ストリーム)
   └─ outer FileDB V3
      ├─ <SessionData><BinaryData>  (セッション単位．再帰的 FileDB V3)
      │  ├─ AreaInfo > <1> > AreaEconomy > StorageTrends  (在庫時系列 — v0.4)
      │  ├─ AreaInfo > <1> > PassiveTrade > History > TradeRouteEntries / PassiveTradeEntries > …
      │  └─ ConstructionAI > TradeRoute > TradeRoutes > <1>  (idle 含む route 定義)
      └─ meta / header / gamesetup.a7s  (RDAArchive 層)
```

詳細は [docs/rda_format_spec.md](docs/rda_format_spec.md) / [docs/filedb_format_investigation.md](docs/filedb_format_investigation.md) を参照．

## テスト / 開発

```bash
uv run pytest --cov=anno_save_analyzer --cov-branch --cov-config=pyproject.toml
uv run ruff check src tests
uv run ruff format --check src tests
```

``fail_under`` は ``pyproject.toml`` から読まれる (現状 90%)．

実セーブ要のテストは save が無ければ auto-skip．`sample.a7s` / `sample_anno117.a8s` を repo root に置くか，`SAMPLE_A7S` / `SAMPLE_A8S` を指定．

## コントリビューション

PR 歓迎．[CONTRIBUTING.md](CONTRIBUTING.md) にブランチ戦略・コミットメッセージ規約（英語 subject + 任意の日本語本文）・Copilot レビュー方針・100% カバレッジ維持を記載．要点:

- Feature 作業は `feature/*` → `dev` → `release/*` → `main`．
- 全 PR は Copilot レビューを通し，CI 緑 + カバレッジ 100% を維持．
- パーサ追加時は format reference を `docs/` に書くこと．

## 免責事項

本プロジェクトは Ubisoft / Blue Byte / Anno フランチャイズとは**一切無関係**の third-party 読み取り専用解析ツールです．*Anno*, *Anno 1800*, *Anno 117: Pax Romana*, *Ubisoft*, *Blue Byte* は各社の商標です．

## 謝辞

- RDA V2.2 フォーマット: [@lysannschlegel/RDAExplorer](https://github.com/lysannschlegel/RDAExplorer)
- FileDB フォーマット: [anno-mods/FileDBReader](https://github.com/anno-mods/FileDBReader)
- 先行実装: [Anno1800SavegameVisualizer](https://github.com/NiHoel/Anno1800SavegameVisualizer), [AnnoSavegameViewer](https://github.com/Veraatversus/AnnoSavegameViewer), [anno1800-save-game-explorer](https://github.com/RobertLeePrice/anno1800-save-game-explorer)

## ライセンス

MIT — [LICENSE](LICENSE) 参照（ファイル追加予定）．
