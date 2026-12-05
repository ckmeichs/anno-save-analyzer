"""``trade`` CLI subcommand のテスト．"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from anno_save_analyzer.cli import app
from tests.trade.conftest import make_inner_filedb, make_profiled_inner, wrap_as_outer

runner = CliRunner()


def test_profile_and_locale_options_for_island_names(tmp_path: Path) -> None:
    save = tmp_path / "profiled.bin"
    save.write_bytes(wrap_as_outer([make_profiled_inner(order="after_trade")]))
    result = runner.invoke(app, ["trade", "list", str(save), "--player-id", "77", "--locale", "ja"])
    assert result.exit_code == 0, result.output
    rows = json.loads(result.stdout)
    assert [(row["route_id"], row["island_name"]) for row in rows] == [("7", "ペンテシレイア")]

    missing = runner.invoke(app, ["trade", "list", str(save)])
    assert missing.exit_code != 0
    assert "--player-id" in missing.output

    summary = runner.invoke(
        app,
        [
            "trade",
            "summary",
            str(save),
            "--by",
            "route",
            "--player-id",
            "77",
            "--locale",
            "ja",
            "--island",
            "ペンテシレイア",
        ],
    )
    assert summary.exit_code == 0, summary.output
    assert [row["route_id"] for row in json.loads(summary.stdout)] == ["7"]

    diff = runner.invoke(
        app,
        ["trade", "diff", str(save), str(save), "--player-id", "77", "--show-unchanged"],
    )
    assert diff.exit_code == 0, diff.output
    assert len(json.loads(diff.stdout)) == 1


def test_japanese_json_with_non_unicode_stdout(tmp_path: Path) -> None:
    save = tmp_path / "profiled.bin"
    save.write_bytes(wrap_as_outer([make_profiled_inner()]))
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "anno_save_analyzer.cli",
            "trade",
            "list",
            str(save),
            "--player-id",
            "77",
            "--locale",
            "ja",
        ],
        capture_output=True,
        text=True,
        encoding="ascii",
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        check=True,
    )
    assert json.loads(result.stdout)[0]["island_name"] == "ペンテシレイア"


def _make_save(tmp_path: Path) -> Path:
    inner = make_inner_filedb(
        {
            "route": [(7, 2088, 5, 0), (7, 2073, -3, 0)],
            "passive": [(99, 2142, 1, -10)],
        }
    )
    outer = wrap_as_outer([inner])
    save = tmp_path / "fake.bin"
    save.write_bytes(outer)
    return save


class TestTradeListCommand:
    def test_outputs_json_array_with_events(self, tmp_path: Path) -> None:
        save = _make_save(tmp_path)
        result = runner.invoke(app, ["trade", "list", str(save)])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert isinstance(payload, list)
        assert len(payload) == 3
        first = payload[0]
        assert "item" in first
        assert first["item"]["guid"] in {2088, 2073, 2142}

    def test_locale_changes_item_name(self, tmp_path: Path) -> None:
        # packaged ja yaml で 2088=イワシ (GUID 2088 は Sardines)
        save = _make_save(tmp_path)
        result = runner.invoke(
            app, ["trade", "list", str(save), "--title", "anno117", "--locale", "ja"]
        )
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        sardines = next(p for p in payload if p["item"]["guid"] == 2088)
        assert sardines["item"]["name"] == "イワシ"


class TestTradeSummaryCommand:
    def test_summary_by_item(self, tmp_path: Path) -> None:
        save = _make_save(tmp_path)
        result = runner.invoke(app, ["trade", "summary", str(save), "--by", "item"])
        assert result.exit_code == 0
        rows = json.loads(result.stdout)
        guids = {r["guid"] for r in rows}
        assert guids == {2088, 2073, 2142}

    def test_summary_by_route(self, tmp_path: Path) -> None:
        save = _make_save(tmp_path)
        result = runner.invoke(app, ["trade", "summary", str(save), "--by", "route"])
        assert result.exit_code == 0
        rows = json.loads(result.stdout)
        kinds = {r["partner_kind"] for r in rows}
        assert "route" in kinds
        assert "passive" in kinds


def test_route_names_in_list_and_summary(tmp_path: Path) -> None:
    inner = make_inner_filedb(
        {"route": [(7, 2088, 5, 0)], "passive": [(99, 2142, 1, -10)]},
        route_names={7: "Olivenöl-Route"},
    )
    save = tmp_path / "named.bin"
    save.write_bytes(wrap_as_outer([inner]))
    for args in (["trade", "list"], ["trade", "summary", "--by", "route"]):
        result = runner.invoke(app, [*args, str(save)])
        assert result.exit_code == 0, result.output
        rows = json.loads(result.stdout)
        assert next(row for row in rows if row["route_id"] == "7")["route_name"] == "Olivenöl-Route"
        assert next(row for row in rows if row["route_id"] is None)["route_name"] is None


class TestUnsupportedFormatYet:
    """v0.3.0 Week 1 では JSON のみ対応．他は明示的に NotImplementedError．"""

    def test_csv_format_not_yet_supported_for_list(self, tmp_path: Path) -> None:
        save = _make_save(tmp_path)
        result = runner.invoke(app, ["trade", "list", str(save), "--format", "csv"])
        assert result.exit_code != 0
        # typer は exception 発生時に非 0 で exit．exception 内容は exception 経由で取れる
        assert result.exception is not None
        assert isinstance(result.exception, NotImplementedError)

    def test_html_format_not_yet_supported_for_summary(self, tmp_path: Path) -> None:
        save = _make_save(tmp_path)
        result = runner.invoke(app, ["trade", "summary", str(save), "--format", "html"])
        assert result.exit_code != 0
        assert isinstance(result.exception, NotImplementedError)


class TestTradeDiffCommand:
    def _make_before_after(self, tmp_path: Path) -> tuple[Path, Path]:
        before_inner = make_inner_filedb(
            {
                "route": [(7, 2088, 5, 0), (7, 2073, -3, 0)],
                "passive": [(99, 2142, 1, -10)],
            }
        )
        after_inner = make_inner_filedb(
            {
                "route": [
                    (7, 2088, 8, 0),
                    (7, 2073, -3, 0),
                    (7, 2174, 2, 0),
                ],  # 2088 changed, 2174 added
                "passive": [],  # 2142 removed
            }
        )
        before = tmp_path / "before.bin"
        before.write_bytes(wrap_as_outer([before_inner]))
        after = tmp_path / "after.bin"
        after.write_bytes(wrap_as_outer([after_inner]))
        return before, after

    def test_diff_by_item_hides_unchanged_by_default(self, tmp_path: Path) -> None:
        before, after = self._make_before_after(tmp_path)
        result = runner.invoke(
            app, ["trade", "diff", str(before), str(after), "--title", "anno117"]
        )
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        guids = {row["guid"]: row for row in payload}
        # 2088 changed, 2174 added, 2142 removed, 2073 unchanged は hidden
        assert 2088 in guids and guids[2088]["status"] == "changed"
        assert 2174 in guids and guids[2174]["status"] == "added"
        assert 2142 in guids and guids[2142]["status"] == "removed"
        assert 2073 not in guids

    def test_diff_show_unchanged_includes_all(self, tmp_path: Path) -> None:
        before, after = self._make_before_after(tmp_path)
        result = runner.invoke(
            app,
            [
                "trade",
                "diff",
                str(before),
                str(after),
                "--title",
                "anno117",
                "--show-unchanged",
            ],
        )
        payload = json.loads(result.stdout)
        guids = {row["guid"] for row in payload}
        # unchanged 含むので 2073 も登場
        assert 2073 in guids

    def test_diff_by_route(self, tmp_path: Path) -> None:
        before, after = self._make_before_after(tmp_path)
        result = runner.invoke(
            app,
            ["trade", "diff", str(before), str(after), "--title", "anno117", "--by", "route"],
        )
        payload = json.loads(result.stdout)
        # route 7 は changed (amount 増)，passive partner 99 は removed
        by_route = {(row["route_id"], row["partner_kind"]): row for row in payload}
        assert ("7", "route") in by_route
        assert by_route[("7", "route")]["status"] == "changed"
        assert (None, "passive") in by_route
        assert by_route[(None, "passive")]["status"] == "removed"

    def test_diff_by_route_show_unchanged(self, tmp_path: Path) -> None:
        """same before/after で route 差分，show_unchanged で unchanged 行も出す．"""
        same_inner = make_inner_filedb({"route": [(7, 2088, 5, 0)]})
        save = tmp_path / "same.bin"
        save.write_bytes(wrap_as_outer([same_inner]))
        result = runner.invoke(
            app,
            [
                "trade",
                "diff",
                str(save),
                str(save),
                "--title",
                "anno117",
                "--by",
                "route",
                "--show-unchanged",
            ],
        )
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        # 同じセーブ同士なので全 unchanged．--show-unchanged で出る．
        assert len(payload) >= 1
        assert all(row["status"] == "unchanged" for row in payload)

    def test_diff_respects_locale(self, tmp_path: Path) -> None:
        before, after = self._make_before_after(tmp_path)
        result = runner.invoke(
            app,
            [
                "trade",
                "diff",
                str(before),
                str(after),
                "--title",
                "anno117",
                "--locale",
                "ja",
            ],
        )
        payload = json.loads(result.stdout)
        # 2088=イワシ (Sardines) should show Japanese name
        sardines = next(row for row in payload if row["guid"] == 2088)
        assert sardines["name"] == "イワシ"

    def test_diff_csv_format_not_supported(self, tmp_path: Path) -> None:
        before, after = self._make_before_after(tmp_path)
        result = runner.invoke(
            app,
            ["trade", "diff", str(before), str(after), "--title", "anno117", "--format", "csv"],
        )
        assert result.exit_code != 0
        assert isinstance(result.exception, NotImplementedError)


class TestIslandAndSessionFilters:
    """#29 Phase 1: ``--island`` / ``--session`` filter を受ける．"""

    def _save_with_islands(self, tmp_path: Path) -> Path:
        # conftest の make_inner_filedb は `プレイヤー島` 一律で付くので
        # それを使って全イベントに island_name="プレイヤー島" が載る前提．
        save = _make_save(tmp_path)
        return save

    def test_list_with_island_filter_returns_subset(self, tmp_path: Path) -> None:
        save = self._save_with_islands(tmp_path)
        # fixture は全件 "プレイヤー島" なので指定で全件残る
        r = runner.invoke(
            app, ["trade", "list", str(save), "--title", "anno117", "--island", "プレイヤー島"]
        )
        assert r.exit_code == 0, r.output
        payload = json.loads(r.stdout)
        assert len(payload) == 3
        # 存在しない島を指定すると空
        r2 = runner.invoke(
            app, ["trade", "list", str(save), "--title", "anno117", "--island", "存在しない島"]
        )
        assert r2.exit_code == 0
        assert json.loads(r2.stdout) == []

    def test_list_exposes_island_name_in_json(self, tmp_path: Path) -> None:
        save = self._save_with_islands(tmp_path)
        r = runner.invoke(app, ["trade", "list", str(save), "--title", "anno117"])
        assert r.exit_code == 0
        payload = json.loads(r.stdout)
        assert all(p["island_name"] == "プレイヤー島" for p in payload)

    def test_summary_respects_island(self, tmp_path: Path) -> None:
        save = self._save_with_islands(tmp_path)
        r = runner.invoke(
            app,
            [
                "trade",
                "summary",
                str(save),
                "--title",
                "anno117",
                "--by",
                "item",
                "--island",
                "存在しない島",
            ],
        )
        assert r.exit_code == 0
        # 指定島に該当なし → 空集計
        assert json.loads(r.stdout) == []

    def test_summary_by_route_with_session(self, tmp_path: Path) -> None:
        save = self._save_with_islands(tmp_path)
        # session_id 0 だけ指定．fixture は 1 session なので全件保持．
        r = runner.invoke(
            app,
            [
                "trade",
                "summary",
                str(save),
                "--title",
                "anno117",
                "--by",
                "route",
                "--session",
                "0",
            ],
        )
        assert r.exit_code == 0
        rows = json.loads(r.stdout)
        assert len(rows) >= 1

    def test_diff_respects_island_filter(self, tmp_path: Path) -> None:
        (tmp_path / "b").mkdir(exist_ok=True)
        before = self._save_with_islands(tmp_path / "b")
        # 同じ save を 2 つ渡すと全 unchanged．island 一致なら行が出る (--show-unchanged)．
        r = runner.invoke(
            app,
            [
                "trade",
                "diff",
                str(before),
                str(before),
                "--title",
                "anno117",
                "--island",
                "プレイヤー島",
                "--show-unchanged",
            ],
        )
        assert r.exit_code == 0
        rows = json.loads(r.stdout)
        assert len(rows) >= 1
        # 違う島だと空
        r2 = runner.invoke(
            app,
            [
                "trade",
                "diff",
                str(before),
                str(before),
                "--title",
                "anno117",
                "--island",
                "存在しない島",
                "--show-unchanged",
            ],
        )
        assert r2.exit_code == 0
        assert json.loads(r2.stdout) == []


class TestTopLevelHelp:
    def test_no_args_shows_help_and_exits_nonzero(self) -> None:
        result = runner.invoke(app, [])
        # typer の no_args_is_help=True は非 0 で help 表示
        assert result.exit_code != 0
