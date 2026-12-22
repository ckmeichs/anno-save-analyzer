"""Full interpreted save export through the CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from anno_save_analyzer.cli import app
from anno_save_analyzer.trade import save_export, ships
from tests.cli.test_ships import _inner as ship_session
from tests.parser.filedb.conftest import Event, minimal_v3
from tests.trade.conftest import make_inner_filedb, make_profiled_inner, wrap_as_outer
from tests.trade.test_routes import _ATTRIBS, _TAGS, _route, _task, _wrap_ca
from tests.trade.test_storage import _capacity_fixture


def _save() -> bytes:
    tags = {
        2: "SessionData",
        3: "MetaGameManager",
        4: "MetaUserGeneratedTextManager",
        5: "UserGeneratedTexts",
        6: "MetaGameObjectManager",
        7: "MetaObjectMap",
        8: "MetaParticipant",
        9: "CustomCompanyName",
    }
    attrs = {
        0x8001: "BinaryData",
        0x8002: "DisplayText",
        0x8003: "ID",
        0x8004: "ParticipantGUID",
    }
    sessions = [
        make_profiled_inner(order="after_trade"),
        _capacity_fixture([(15, "Lager", 77)], {15: [75, 0]}),
        ship_session(),
        make_inner_filedb({"passive": [(42, 2088, -1, 10)]}),
        minimal_v3(_TAGS, _ATTRIBS, _wrap_ca([_route(tasks=[_task(1, 2, 2088, 3)])])),
    ]
    events: list[Event] = []
    for session in sessions:
        events.extend([("T", 2), ("A", 0x8001, session), ("X",)])
    events.extend(
        [
            ("T", 3),
            ("T", 4),
            ("T", 5),
            ("A", 0x8000, b"12345678"),
            ("T", 1),
            ("A", 0x8002, "Ponyhof".encode("utf-16-le")),
            ("X",),
            ("X",),
            ("X",),
            ("T", 6),
            ("T", 7),
            ("T", 1),
            ("A", 0x8003, (5).to_bytes(8, "little")),
            ("A", 0x8004, (42).to_bytes(4, "little")),
            ("T", 8),
            ("T", 9),
            ("A", 0x8000, b"\x01"),
            ("A", 0x8000, "Firma".encode("utf-16-le")),
            ("X",),
            ("X",),
            ("X",),
            ("X",),
            ("X",),
            ("X",),
        ]
    )
    return minimal_v3(tags, attrs, events)


def test_export_json_combines_interpreted_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeArchive:
        def __init__(self, path: Path) -> None:
            pass

        def __enter__(self) -> FakeArchive:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, path: str) -> bytes:
            if path.endswith("texts_english.xml"):
                return (
                    b"<TextExport><Text><LineId>-1234</LineId><Text>Aquila</Text></Text>"
                    b"<Text><LineId>-5678</LineId><Text>Diana</Text></Text></TextExport>"
                )
            assert path == "data/base/config/export/assets.xml"
            return (
                b"<Assets><Asset><Values><Standard><GUID>42</GUID></Standard>"
                b"<Text><OasisId>-5678</OasisId></Text></Values></Asset></Assets>"
            )

    monkeypatch.setattr(ships, "RDAArchive", FakeArchive)
    save = tmp_path / "save.bin"
    save.write_bytes(_save())
    config = tmp_path / "config.rda"
    config.touch()
    output = tmp_path / "output.json"
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["export-json", str(save), str(output), "--config-rda", str(config), "--player-id", "77"],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["format_version"] == 1
    assert data["player_id"] == 77
    assert [s["name"] for s in data["sessions"]] == ["Latium", "Albion", "Aegyptus", None, None]
    assert data["trade_events"][0]["island_name"] == "Penthesilea"
    assert data["trade_events"][0]["route_id"] == "7"
    assert data["trade_summary_by_item"][0]["event_count"] == 2
    assert any(row["route_id"] == "7" for row in data["trade_summary_by_route"])
    assert data["sessions"][0]["player_islands"][0]["resolved_name"] == "Penthesilea"
    assert data["sessions"][1]["storage_trends"][0]["points"]["samples"] == [30]
    assert data["sessions"][1]["storage_trends"][0]["points"]["capacity"] == 120
    assert data["sessions"][1]["storage_trends"][0]["storage_capacity"] == 75
    assert data["sessions"][1]["storage_trends"][0]["product_name"] == "Sardines"
    assert (
        data["sessions"][4]["trade_route_definitions"][0]["tasks"][0]["product_name"] == "Sardines"
    )
    assert data["ships"][0]["name"] == "Aquila"
    assert data["ships"][0]["owner_name"] == "Diana"
    assert data["participants"] == [
        {"profile_id": 42, "meta_id": 5, "company_name": "Firma", "name": "Diana"}
    ]
    assert data["trade_events"][1]["partner"]["display_name"] == "Diana"
    assert data["user_texts"] == [{"key": "3132333435363738", "text": "Ponyhof"}]

    previous = output.read_bytes()
    exists = runner.invoke(
        app,
        ["export-json", str(save), str(output), "--config-rda", str(config), "--player-id", "77"],
    )
    assert exists.exit_code != 0
    assert output.read_bytes() == previous


def test_export_failure_does_not_create_output(tmp_path: Path) -> None:
    save = tmp_path / "save.bin"
    save.write_bytes(_save())
    config = tmp_path / "config.rda"
    config.touch()
    output = tmp_path / "output.json"
    result = CliRunner().invoke(
        app, ["export-json", str(save), str(output), "--config-rda", str(config)]
    )
    assert result.exit_code != 0
    assert "--player-id" in result.output
    assert not output.exists()


@pytest.mark.parametrize(
    ("city_guid", "locale", "expected"),
    [
        (-6906940481622024315, "de", "Sepat der Platanenwurzel"),
        (-6899684776879136908, "de", "Sepat der Löwin"),
        (-6907565412597162403, "de", "Nilopolis"),
        (-6899684776879136908, "en", "Lioness-Fire Nome"),
        (-6899684776879136908, "ja", "雌獅子の炎のノモス"),
    ],
)
def test_export_resolves_aegyptus_island_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, city_guid: int, locale: str, expected: str
) -> None:
    inner = make_profiled_inner(city_guid=city_guid)
    save = tmp_path / "save.bin"
    save.write_bytes(wrap_as_outer([inner, inner, inner]))
    monkeypatch.setattr(save_export, "ships_and_participant_names", lambda *args, **kwargs: ([], {}))

    data = save_export.export_save(save, tmp_path / "config.rda", player_id=77, locale=locale)

    assert data["sessions"][2]["name"] == "Aegyptus"
    assert data["sessions"][2]["player_islands"][0]["resolved_name"] == expected
    assert data["trade_events"][2]["island_name"] == expected
