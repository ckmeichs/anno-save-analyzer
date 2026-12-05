"""Ship extraction and CLI integration."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
from typer.testing import CliRunner

from anno_save_analyzer.cli import app
from anno_save_analyzer.trade import ships
from tests.parser.filedb.conftest import Event, minimal_v3


def _inner() -> bytes:
    tags = {
        2: "AreaObjectManager",
        3: "GameObject",
        4: "objects",
        5: "ShipModuleOwner",
        6: "Nameable",
        7: "MetaPersistent",
        8: "PropertyTradeRouteVehicle",
    }
    attrs = {
        0x8001: "ID",
        0x8002: "guid",
        0x8003: "OwnerProfile",
        0x8004: "VehicleTextGuid",
        0x8005: "VehicleTextIterator",
        0x8006: "MetaID",
        0x8007: "TradeRouteID",
    }
    events: list[Event] = [
        ("T", 2),
        ("T", 3),
        ("T", 4),
        ("T", 1),
        ("A", 0x8001, struct.pack("<Q", 2**32 + 7)),
        ("A", 0x8002, struct.pack("<I", 123)),
        ("A", 0x8003, struct.pack("<I", 42)),
        ("T", 7),
        ("A", 0x8006, struct.pack("<Q", 555)),
        ("X",),
        ("T", 8),
        ("A", 0x8007, struct.pack("<i", 7)),
        ("X",),
        ("T", 6),
        ("A", 0x8004, struct.pack("<q", -1234)),
        ("A", 0x8005, struct.pack("<I", 2)),
        ("X",),
        ("T", 5),
        ("X",),
        ("X",),
        ("T", 1),
        ("A", 0x8007, struct.pack("<i", 99)),
        ("T", 5),
        ("X",),
        ("T", 7),
        ("A", 0x8006, struct.pack("<Q", 556)),
        ("X",),
        ("T", 6),
        ("A", 0x8004, struct.pack("<q", -9999)),
        ("X",),
        ("X",),
        ("T", 1),
        ("T", 5),
        ("X",),
        ("X",),
        ("T", 1),
        ("T", 6),
        ("A", 0x8004, struct.pack("<q", -1234)),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
    ]
    return minimal_v3(tags, attrs, events)


def _outer(*, conflicting_owner: bool = False) -> bytes:
    tags = {4: "SessionData", 2: "MetaGameObjectManager", 3: "MetaObjectMap"}
    attrs = {0x8001: "BinaryData", 0x8002: "ID", 0x8003: "ParticipantGUID"}
    events: list[Event] = []
    for _ in range(2):
        events += [("T", 4), ("A", 0x8001, _inner()), ("X",)]
    events += [("T", 2), ("T", 3)]
    for meta_id, owner in ((555, 41 if conflicting_owner else 42), (556, 41)):
        events += [
            ("T", 1),
            ("A", 0x8002, struct.pack("<Q", meta_id)),
            ("A", 0x8003, struct.pack("<I", owner)),
            ("X",),
        ]
    events += [("X",), ("X",)]
    return minimal_v3(tags, attrs, events)


def test_ship_cli_resolves_names_and_preserves_unknowns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save = tmp_path / "save.bin"
    save.write_bytes(_outer())
    archive_path = tmp_path / "config.rda"
    archive_path.touch()

    class FakeArchive:
        def __init__(self, path: Path) -> None:
            assert path == archive_path

        def __enter__(self) -> FakeArchive:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, path: str) -> bytes:
            if path == "data/base/config/gui/texts_german.xml":
                return (
                    b"<TextExport><Text><LineId>-1234</LineId><Text>Aquila</Text></Text>"
                    b"<Text><LineId>-5678</LineId><Text>Diana</Text></Text>"
                    b"<Text><LineId>-5679</LineId><Text>Human</Text></Text></TextExport>"
                )
            assert path == "data/base/config/export/assets.xml"
            return (
                b"<Assets><Asset><Values><Standard><GUID>42</GUID></Standard>"
                b"<Text><OasisId>-5678</OasisId></Text></Values></Asset>"
                b"<Asset><Values><Standard><GUID>41</GUID></Standard>"
                b"<Text><OasisId>-5679</OasisId></Text></Values></Asset></Assets>"
            )

    monkeypatch.setattr(ships, "RDAArchive", FakeArchive)
    result = CliRunner().invoke(
        app, ["ships", str(save), "--config-rda", str(archive_path), "--locale", "de"]
    )
    assert result.exit_code == 0, result.output
    result_ships = json.loads(result.stdout)
    assert len(result_ships) == 6
    assert result_ships[0] == {
        "session_id": "0",
        "object_id": 2**32 + 7,
        "asset_guid": 123,
        "owner_profile": 42,
        "owner_name": "Diana",
        "meta_id": 555,
        "route_id": 7,
        "name_guid": -1234,
        "name_iterator": 2,
        "name": "Aquila",
    }
    assert result_ships[1]["name"] is None
    assert result_ships[1]["name_guid"] == -9999
    assert result_ships[1]["owner_profile"] == 41
    assert result_ships[1]["owner_name"] == "Human"
    assert result_ships[1]["route_id"] is None
    assert result_ships[2]["owner_profile"] is None
    assert result_ships[2]["owner_name"] is None
    assert result_ships[2]["route_id"] is None
    assert result_ships[3]["session_id"] == "1"


def test_ship_rejects_conflicting_owner_metadata(tmp_path: Path) -> None:
    save = tmp_path / "conflicting.bin"
    save.write_bytes(_outer(conflicting_owner=True))
    with pytest.raises(ValueError, match="Conflicting owners for ship MetaID 555"):
        ships.list_ships(save, tmp_path / "unused.rda", "german")


def test_ship_keeps_direct_owner_when_meta_record_is_missing() -> None:
    records = ships._ship_records(_inner(), "0")
    assert records[0].owner_profile == 42
    assert records[1].owner_profile is None


def test_meta_objects_reject_conflicting_owner_records() -> None:
    tags = {2: "MetaGameObjectManager", 3: "MetaObjectMap"}
    attrs = {0x8001: "ID", 0x8002: "ParticipantGUID"}
    events: list[Event] = [("T", 2), ("T", 3)]
    for owner in (41, 42):
        events += [
            ("T", 1),
            ("A", 0x8001, struct.pack("<Q", 7)),
            ("A", 0x8002, struct.pack("<I", owner)),
            ("X",),
        ]
    events += [("X",), ("X",)]
    with pytest.raises(ValueError, match="Conflicting owners for MetaID 7"):
        ships._meta_owners(minimal_v3(tags, attrs, events))


def test_ship_rejects_malformed_name_guid() -> None:
    tags = {2: "AreaObjectManager", 3: "GameObject", 4: "objects", 5: "Nameable"}
    events: list[Event] = [
        ("T", 2),
        ("T", 3),
        ("T", 4),
        ("T", 1),
        ("T", 5),
        ("A", 0x8001, b"\x01"),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
    ]
    inner = minimal_v3(tags, {0x8001: "VehicleTextGuid"}, events)
    with pytest.raises(ValueError, match="VehicleTextGuid"):
        ships._ship_records(inner, "0")


def test_ship_rejects_malformed_route_id() -> None:
    tags = {2: "AreaObjectManager", 3: "GameObject", 4: "objects", 5: "PropertyTradeRouteVehicle"}
    events: list[Event] = [
        ("T", 2),
        ("T", 3),
        ("T", 4),
        ("T", 1),
        ("T", 5),
        ("A", 0x8001, b"\x01"),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
        ("X",),
    ]
    inner = minimal_v3(tags, {0x8001: "TradeRouteID"}, events)
    with pytest.raises(ValueError, match="TradeRouteID"):
        ships._ship_records(inner, "0")
