# anno-save-analyzer

[![CI](https://github.com/yuuka-dev/anno-save-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/yuuka-dev/anno-save-analyzer/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/yuuka-dev/anno-save-analyzer/branch/main/graph/badge.svg)](https://codecov.io/gh/yuuka-dev/anno-save-analyzer)
[![release](https://img.shields.io/github/v/release/yuuka-dev/anno-save-analyzer?include_prereleases)](https://github.com/yuuka-dev/anno-save-analyzer/releases/latest)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status: alpha](https://img.shields.io/badge/status-alpha-orange)](docs/ROADMAP.md)

> **One-liner**: Save file analyzer for *Anno 1800* and *Anno 117: Pax Romana* — decompress `.a7s` / `.a8s` containers, parse FileDB binaries, and surface trade history through a Textual TUI and a JSON-friendly CLI.

> **Status**: v0.4.2 shipped (custom route names, chart time windows, recent-trades pane, settings persistence). Not on PyPI yet; install from Git tag or a local clone. Japanese README: [README.ja.md](README.ja.md).

## Overview

Anno saves are matryoshka-style containers:

1. `.a7s` / `.a8s` — RDA archive (V2.2 container, shared across Anno 1404 / 2070 / 2205 / 1800 / 117)
2. `data.a7s` inside it — zlib-compressed stream
3. FileDB V3 binary after decompression
4. `<SessionData><BinaryData>` — re-embedded full FileDB V3 documents, one per game session (Latium, Albion, Old World, …)
5. Inside each session: `AreaInfo`, `PassiveTrade > History`, `ConstructionAI > TradeRoute`, …
6. Save-wide route-map entries live outside those session payloads under `SessionTradeRouteManager > RouteMap`.

This project peels every layer natively in Python and turns the raw trade events into things players actually want: aggregated ledgers, partner breakdowns, cumulative charts, sparklines, and snapshot diffs between saves.

## Features (v0.4.2)

### Textual TUI (`anno-save-analyzer tui <save>`)

- 3-column layout: sessions/islands tree · items / routes / **inventory** tables · Partners pane + plotext chart
- **Tree filter**: click a session / island node to scope every pane (items / routes / Partners / chart / CSV export) to that subset
- **Inventory tab**: per-island StorageTrends (120-sample ring buffer) with latest/peak/mean/slope + sparkline; row highlight plots the series
- **Responsive**: wide (≥120) / mid (80-119) / narrow (<80) breakpoints auto-switch column visibility; Partners pane is a scrollable container
- **Screen switch**: every launch opens the Overview screen; press `^T` to flip between Overview and Statistics (your current filter / selection is preserved)
- nano-flavored hotkeys:
  - `^X` exit · `^G` help · `^T` switch screen · `^L` toggle locale · `^O` export CSVs
  - `^R` cycle chart time window (120 min → 4 h → 12 h → 24 h → all) · `^P` pick a recent-trades window (all / 60 / 120 / 360 min / 24 h)
- **Custom route names** (`route_name`) extracted from Anno 117 save — your in-game route labels show up everywhere a bare `route_id` used to
- **Recent trades pane**: picking a good lists the latest 50 individual trades with a per-row "N min / h ago" timestamp, island, partner, quantity, gold
- **Chart time window** with `^R` cycle — default 120 min so 200 h saves don't drown the plot in ancient history; window suffix (`· last 120 min`) is always visible in chart titles
- Sparkline column (`▁▂▃▄▅▆▇█`) for cumulative quantity per good
- Selecting a row updates Partners pane + line chart in sync
- Chart x-axis auto-switches between minutes / hours ago by spread
- en / ja locale toggle for the TUI interface; Anno 117 / 1800 session names localized
- Anno 117 session indices 0, 1 and 2 are mapped to Latium, Albion and Aegyptus respectively; names are not read from the save
- Stage-granularity load gauge (`[n/5] <stage>`) on startup
- **USSR theme** (`--theme ussr`) — joke-tier palette with a ☭ title prefix
- **Settings persistence** — locale / theme / chart window / recent-trades window are remembered across launches via `~/.config/anno-save-analyzer/config.toml` (XDG-compliant; `%APPDATA%` on Windows). CLI flags still win when given; set `ANNO_SAVE_ANALYZER_CONFIG` to override the path

### CLI

- `trade list <save>` — dump every TradeEvent, including `route_name`, as JSON (`--island` / `--session` filters)
- `trade summary <save> --by item|route` — aggregated view (same filters; route summaries include `route_name`)
- `trade diff <before> <after>` — added / removed / changed / unchanged between two saves
- `players <save>` — list player profile IDs and company names from an Anno 117 save
- `ships <save> --config-rda <path>` — list Anno 117 ships and resolve their names from the game's text archive
- `user-texts <save>` — list the unclassified saved display texts in an Anno 117 save
- `export-json <save> <output> --config-rda <path>` — write interpreted Anno 117 save data to a JSON file, including player-owned routes from the global route map with station AreaIDs resolved to sessions and islands where unambiguous
- `tui <save>` — launch the Textual viewer

### Parser

- **RDA V2.2** container parser (clean-room port of [@lysannschlegel/RDAExplorer](https://github.com/lysannschlegel/RDAExplorer)). Handles both `.a7s` and `.a8s`.
- **FileDB V3** streaming DOM with tag/attrib dictionaries, recursive `SessionData` extraction, AreaManager/island enumeration, and save-wide route-map parsing.
- **Anno 117 interpreter** for `PassiveTrade > History > {TradeRouteEntries,PassiveTradeEntries}` and `ConstructionAI > TradeRoute > TradeRoutes` (idle route enumeration).
- NPC-vs-NPC trades are filtered using `AreaInfo > CityName` in older saves or the supplied player profile ID in newer saves.

### Data pipeline

- `items_anno117.{en,ja,de}.yaml` contains Anno 117 item names generated from the game's `config.rda` and localized text files. Regenerate after a game patch with `python scripts/generate_items_anno117.py --install "<game install>" --data-dir src/anno_save_analyzer/data --locales en ja de`.
- City-name tables are available in English, Japanese and German. They include Aegyptus island IDs observed in a save; other unknown IDs may remain unresolved. Regeneration preserves previously known IDs.

### Tests

- 400+ tests, **90 % branch coverage floor** enforced by CI (`fail_under = 90` in `pyproject.toml`).
  Pure-function layers (`parser/*`, `trade.aggregate`, `trade.diff`, `trade.exports`) are kept effectively at 100 %; the 90 % floor absorbs `pragma: no cover` friction on async Textual UI code.
- Python 3.12 and 3.13 both supported.

## Install

### With **uv** (recommended)

[uv](https://github.com/astral-sh/uv) installs a Python interpreter, creates a venv, and resolves dependencies in one step.

```bash
# Install the latest released version from the GitHub tag
uv pip install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"

# Or install as a standalone CLI tool (no venv management)
uv tool install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"
```

The `[tui]` extra pulls in Textual and textual-plotext. Omit it if you only need the CLI / library.

### Local clone (development)

```bash
git clone https://github.com/yuuka-dev/anno-save-analyzer.git
cd anno-save-analyzer
uv sync --extra tui        # or: python -m venv .venv && .venv/bin/pip install -e '.[tui]'
```

### Without uv (plain pip)

```bash
pip install "anno-save-analyzer[tui] @ git+https://github.com/yuuka-dev/anno-save-analyzer@v0.4.2"
```

> PyPI publication is planned for v1.0. Until then, Git tags are the supported distribution channel.

## Quick start

Everything runs under the `anno-save-analyzer` command. ``--title`` selects the
game (`anno117` / `anno1800`). For CLI trade commands, `--locale` selects localized
item and island names; Anno 117 item names are available in `en`, `ja`, and `de`.
The TUI's interface language itself remains `en` or `ja`.

### Launch the TUI

```bash
anno-save-analyzer tui sample_anno117.a8s --title anno117 --locale ja
```

- `^X` exit · `^G` help · `^T` switch screen (Overview ⇄ Statistics) · `^L` toggle locale · `^O` export CSVs
- `^R` cycle chart time window · `^P` pick recent-trades history window
- Add `--theme ussr` for the 書記長 palette (☭ title prefix)
- On load, a 5-stage gauge streams to stderr so you can see what's happening
- Your locale / theme / window picks are saved to `~/.config/anno-save-analyzer/config.toml` so subsequent launches remember them

### Inspect trades from the CLI

```bash
# Every TradeEvent as JSON
anno-save-analyzer trade list sample_anno117.a8s --title anno117

# Use German item names
anno-save-analyzer trade list sample_anno117.a8s --title anno117 --locale de

# List participants first to find the profile ID
anno-save-analyzer players sample_anno117.a8s

# For saves using OwnerProfile instead of CityName, select the local player
anno-save-analyzer trade list sample_anno117.a8s --player-id 41 --locale ja
anno-save-analyzer tui sample_anno117.a8s --player-id 41

# Per-item / per-route aggregates
anno-save-analyzer trade summary sample_anno117.a8s --title anno117 --by item
anno-save-analyzer trade summary sample_anno117.a8s --title anno117 --by route

# Diff two saves (added / removed / changed / unchanged)
anno-save-analyzer trade diff before.a8s after.a8s --title anno117 --locale ja
anno-save-analyzer trade diff before.a8s after.a8s --by route --show-unchanged

# All ships, including other owners, with German names
anno-save-analyzer ships sample_anno117.a8s --config-rda "<game install>/maindata/config.rda" --locale de

# Saved display texts, including island, ship and other names
anno-save-analyzer user-texts sample_anno117.a8s

# Full interpreted Anno 117 export (choose the correct player ID for the save)
anno-save-analyzer export-json sample_anno117.a8s export.json --config-rda "<game install>/maindata/config.rda" --player-id 41 --locale de
```

The trade, ships and user-texts commands emit JSON to stdout; `export-json`
instead writes a UTF-8 JSON file. The output path must not already exist and
its parent directory must exist.

`export-json` requires Anno 117's `config.rda` to resolve ship and participant
names and `--player-id` to select the player. It exports all sessions, player islands and storage trends, route
definitions, player trade history and summaries, ships, participant records,
and unclassified saved texts. `--locale en|de|ja` selects available translations; island and
product names fall back to English if that locale is unavailable. The player
ID `41` above is an example, not a universal value.

The export contains data interpreted by the current extractors, not all raw
save data. Session names are fixed index-based labels, not read from the save;
route definitions may include other participants. `city_name` and
`island_name` may contain `Island GUID ...` identifiers; their corresponding
`resolved_name` and `resolved_island_name` fields contain known original names
where available. Custom text entries are not classified or matched to islands
or ships. Unknown names can remain unresolved, and trade history is limited
to what the save retains. Treat the exported file as potentially private.

For saves that identify island owners using `OwnerProfile`, supply the local
participant/profile ID with `--player-id` to `trade list`, `trade summary`,
`trade diff` or `tui`. The ID is save-specific; `41` above is only an example.
Use `players <save>` to list participants and their profile IDs before choosing
one. The tool does not guess which participant is local. Older saves
using `CityName` can still be read without this option. The Python extraction
API accepts `player_id` and `locale` keyword arguments. Original city names use
the requested locale when available, falling back to English; TUI island names
are selected when the save is loaded.

See the [export data model](docs/export-datenmodell.md) for an ER diagram and
the limitations of relationships between exported records.

`user-texts` reads `MetaUserGeneratedTextManager` directly from the save. Each
entry contains `text` (the saved display text) and `key` (the eight saved key
bytes as hexadecimal, in stored order). Entries are not classified or matched
to islands: the table also includes ship and other names, including names
generated by the game. Duplicate texts with different keys remain separate.

`ships` supports `--locale en|de|ja` (default `en`) and requires the Anno 117
installation's `config.rda`. Each result includes the session, object ID,
asset GUID, owner profile ID and localized owner name, metadata ID, name GUID
and name iterator. `route_id` is the current assignment recorded in
`PropertyTradeRouteVehicle`, or `null` if absent; match it to a route only
within the same owner's profile. Ownership is read from the object or its `MetaID` record;
conflicting IDs are reported as an error. An unknown owner or unresolved name
is `null`. This is a list of ship objects
in the save, not just ships belonging to the player. A human profile name does
not by itself identify the local player in multiplayer saves.
Route summaries group by route ID across sessions, so use `--session` when
you need a session-specific name or totals.

### Use from another Python project

Install this fork's local checkout in the other project's Python 3.12+
environment. For example, from that project's directory on Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -e "C:\path\to\anno-save-analyzer"
```

Replace the path with the folder containing this fork's `pyproject.toml`.
An editable install uses the current local source, including uncommitted changes.
The upstream release installation commands above do not include fork-only changes.

For trade extraction, pass the desired locale both when loading the item
dictionary and to the extraction function. The English dictionary is loaded as
the base so missing translations can fall back to English:

```python
from pathlib import Path

from anno_save_analyzer.trade import GameTitle, ItemDictionary
from anno_save_analyzer.trade.extract import extract

locale = "de"
items = ItemDictionary.load(GameTitle.ANNO_117, locales=("en", locale))
events = extract(
    Path("sample_anno117.a8s"),
    title=GameTitle.ANNO_117,
    items=items,
    locale=locale,
)

for event in events:
    print(event.item.display_name(locale))
```

`export_save` and `lookup_city_name` also accept a `locale` argument. For
example, `lookup_city_name(guid, locale="de")` looks up the original island
name in `city_names_anno117.de.yaml`. Extraction and export fall back to
English when a translation is missing; unknown IDs remain unresolved.
Custom island names are not yet matched to their original names.

Use the Anno 117 export function directly, without invoking the CLI:

```python
from pathlib import Path

from anno_save_analyzer.trade.save_export import export_save

data = export_save(
    Path(r"C:\path\to\save.a8s"),
    Path(r"C:\path\to\Anno 117 - Pax Romana\maindata\config.rda"),
    player_id=41,  # Example only: use the profile ID for this save.
    locale="de",
)

print(len(data["ships"]))
print(data["participants"])
print(data["sessions"])
```

`export_save` returns a dictionary; it does not write a file. Its top-level
keys include `sessions`, `trade_events`, `trade_summary_by_item`,
`trade_summary_by_route`, `ships`, `participants` and `user_texts`. The same
data limitations described for `export-json` above apply. `locale` defaults
to `en` and accepts `en`, `de`, or `ja`. The API is not yet stable.

To write the result as JSON yourself:

```python
import json

with Path("export.json").open("x", encoding="utf-8") as output:
    json.dump(data, output, ensure_ascii=False, indent=2)
```

The `"x"` mode prevents overwriting an existing file.

### Get help

```bash
anno-save-analyzer --help
anno-save-analyzer trade --help
anno-save-analyzer tui --help
```

## Roadmap

| Version | Scope | Status |
|---|---|---|
| v0.1.0 | RDA V2.2 native parser | ✅ done |
| v0.2.x | FileDB V3 parser, recursive SessionData, island metadata | ✅ done (rolled into 0.3.0) |
| v0.3.0 | Trade history viewer: Textual TUI + CLI + snapshot diff | ✅ released |
| v0.4.0 | Per-island inventory (StorageTrends) + Tree filter + responsive layout | ✅ released |
| v0.4.1 | Inventory chart x-axis as relative time | ✅ released |
| **v0.4.2** | **Custom route names + chart time window (`^R`) + recent-trades pane (`^P`) + settings persistence** | ✅ **released** |
| v0.4+ | Data-volume progress gauge ([#26](https://github.com/yuuka-dev/anno-save-analyzer/issues/26)), Anno 1800 parity ([#24](https://github.com/yuuka-dev/anno-save-analyzer/issues/24)) | planned |
| v0.5 | OR-Tools MILP route optimizer | planned |
| v0.6 | Typed Pydantic models across the DOM (Island / Building / Population) | planned |
| v1.0 | PyPI publish, English docs, stable API | planned |

See [docs/ROADMAP.md](docs/ROADMAP.md) (English) / [docs/ROADMAP.ja.md](docs/ROADMAP.ja.md) (Japanese) for detailed milestones.

## Tech stack

| Category | Choice |
|---|---|
| Language | Python 3.12+ |
| Package manager | uv (recommended), pip compatible |
| CLI framework | typer |
| XML parser | lxml (`huge_tree=True`, `recover=True`) |
| Data models | pydantic v2 |
| Aggregation | pandas |
| TUI | [Textual](https://github.com/Textualize/Textual) + [textual-plotext](https://github.com/Textualize/textual-plotext) |
| Optimization (optional, v0.5) | OR-Tools |
| Notebook (optional) | JupyterLab (for `notebooks/island_inventory.ipynb`) |
| CI | GitHub Actions, pytest-cov, Codecov |
| Lint / format | ruff |

## Architecture

```text
sample_anno117.a8s  (RDA V2.2 container)
└─ data.a7s  (zlib stream inside RDA)
   └─ outer FileDB V3
      ├─ <SessionData><BinaryData>  (one per game session, recursively another FileDB V3)
      │  ├─ AreaInfo > <1> > AreaEconomy > StorageTrends  (inventory time series — v0.4)
      │  ├─ AreaInfo > <1> > PassiveTrade > History > TradeRouteEntries / PassiveTradeEntries > …
      │  └─ ConstructionAI > TradeRoute > TradeRoutes > <1>  (idle route definitions)
      └─ meta / header / gamesetup.a7s  (handled by RDAArchive)
```

See [docs/rda_format_spec.md](docs/rda_format_spec.md) and [docs/filedb_format_investigation.md](docs/filedb_format_investigation.md) for the write-ups.

## Testing / development

```bash
uv run pytest --cov=anno_save_analyzer --cov-branch --cov-config=pyproject.toml
uv run ruff check src tests
uv run ruff format --check src tests
```

``fail_under`` is read from ``pyproject.toml`` (currently 90 %).

Tests that need a real save are auto-skipped if none is present. Drop a save as `sample.a7s` or `sample_anno117.a8s` at the repo root, or set `SAMPLE_A7S` / `SAMPLE_A8S`.

## Contributing

Pull requests welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch strategy, commit conventions (English-subject + optional Japanese body block), Copilot review policy, and 100 % coverage expectation. In short:

- Feature work on `feature/*` → `dev` → (release branch) → `main`.
- Every PR requests Copilot review and must keep CI green with coverage at 100 %.
- Parser additions should cite a format reference in `docs/`.

## Disclaimer

This project is **not affiliated** with Ubisoft, Blue Byte, or the Anno franchise. It is a third-party, read-only analysis tool. *Anno*, *Anno 1800*, *Anno 117: Pax Romana*, *Ubisoft*, *Blue Byte* are trademarks of their respective owners.

## Acknowledgements

- RDA V2.2 format: [@lysannschlegel/RDAExplorer](https://github.com/lysannschlegel/RDAExplorer).
- FileDB format: [anno-mods/FileDBReader](https://github.com/anno-mods/FileDBReader).
- Prior art: [Anno1800SavegameVisualizer](https://github.com/NiHoel/Anno1800SavegameVisualizer), [AnnoSavegameViewer](https://github.com/Veraatversus/AnnoSavegameViewer), [anno1800-save-game-explorer](https://github.com/RobertLeePrice/anno1800-save-game-explorer).

## License

MIT — see [LICENSE](LICENSE) (to be added).
