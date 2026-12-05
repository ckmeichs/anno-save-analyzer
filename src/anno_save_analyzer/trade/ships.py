"""Extract named ship objects from Anno 117 sessions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from lxml import etree

from anno_save_analyzer.parser.filedb import (
    EventKind,
    detect_version,
    extract_sessions,
    iter_dom,
    parse_tag_section,
)
from anno_save_analyzer.parser.rda import RDAArchive

from .extract import load_outer_filedb


@dataclass(frozen=True)
class Ship:
    session_id: str
    object_id: int | None
    asset_guid: int | None
    owner_profile: int | None
    owner_name: str | None
    meta_id: int | None
    route_id: int | None
    name_guid: int | None
    name_iterator: int | None
    name: str | None


@dataclass
class _ShipRecord:
    is_ship: bool = False
    object_id: int | None = None
    asset_guid: int | None = None
    owner_profile: int | None = None
    meta_id: int | None = None
    route_id: int | None = None
    name_guid: int | None = None
    name_iterator: int | None = None


def _integer(content: bytes, size: int, field: str, *, signed: bool = False) -> int:
    if len(content) != size:
        raise ValueError(f"{field}: expected {size} bytes, got {len(content)}")
    return int.from_bytes(content, "little", signed=signed)


def _meta_owners(outer: bytes) -> dict[int, int]:
    version = detect_version(outer)
    section = parse_tag_section(outer, version)
    stack: list[str] = []
    entry: dict[str, int] | None = None
    depth = 0
    owners: dict[int, int] = {}
    for event in iter_dom(outer, version, tag_section=section):
        if event.kind is EventKind.TAG:
            stack.append(event.name or f"<{event.id_}>")
            if stack[-3:] == ["MetaGameObjectManager", "MetaObjectMap", "<1>"]:
                entry = {}
                depth = len(stack)
        elif event.kind is EventKind.ATTRIB and entry is not None and len(stack) == depth:
            if event.name == "ID":
                entry["id"] = _integer(event.content, 8, event.name)
            elif event.name == "ParticipantGUID":
                entry["owner"] = _integer(event.content, 4, event.name)
        elif event.kind is EventKind.TERMINATOR and stack:
            if entry is not None and len(stack) == depth:
                if "id" in entry and "owner" in entry:
                    old = owners.get(entry["id"])
                    if old is not None and old != entry["owner"]:
                        raise ValueError(f"Conflicting owners for MetaID {entry['id']}")
                    owners[entry["id"]] = entry["owner"]
                entry = None
            stack.pop()
    return owners


def _ship_records(
    inner: bytes, session_id: str, meta_owners: dict[int, int] | None = None
) -> list[Ship]:
    version = detect_version(inner)
    section = parse_tag_section(inner, version)
    stack: list[str] = []
    records: list[Ship] = []
    obj: _ShipRecord | None = None
    depth = 0
    for event in iter_dom(inner, version, tag_section=section):
        if event.kind is EventKind.TAG:
            stack.append(event.name or f"<{event.id_}>")
            if stack[-4:] == ["AreaObjectManager", "GameObject", "objects", "<1>"]:
                obj = _ShipRecord()
                depth = len(stack)
            elif obj is not None and len(stack) == depth + 1 and stack[-1] == "ShipModuleOwner":
                obj.is_ship = True
        elif event.kind is EventKind.ATTRIB and obj is not None:
            if len(stack) == depth:
                if event.name == "ID":
                    obj.object_id = _integer(event.content, 8, event.name)
                elif event.name == "guid":
                    obj.asset_guid = _integer(event.content, 4, event.name)
                elif event.name == "OwnerProfile":
                    obj.owner_profile = _integer(event.content, 4, event.name)
            elif len(stack) == depth + 1 and stack[-1] == "Nameable":
                if event.name == "VehicleTextGuid":
                    obj.name_guid = _integer(event.content, 8, event.name, signed=True)
                elif event.name == "VehicleTextIterator":
                    obj.name_iterator = _integer(event.content, 4, event.name)
            elif (
                len(stack) == depth + 1 and stack[-1] == "MetaPersistent" and event.name == "MetaID"
            ):
                obj.meta_id = _integer(event.content, 8, event.name)
            elif (
                len(stack) == depth + 1
                and stack[-1] == "PropertyTradeRouteVehicle"
                and event.name == "TradeRouteID"
            ):
                obj.route_id = _integer(event.content, 4, event.name, signed=True)
        elif event.kind is EventKind.TERMINATOR and stack:
            if obj is not None and len(stack) == depth:
                if obj.is_ship:
                    meta_owner = (
                        meta_owners.get(obj.meta_id)
                        if meta_owners is not None and obj.meta_id is not None
                        else None
                    )
                    if (
                        obj.owner_profile is not None
                        and meta_owner is not None
                        and obj.owner_profile != meta_owner
                    ):
                        raise ValueError(f"Conflicting owners for ship MetaID {obj.meta_id}")
                    records.append(
                        Ship(
                            session_id=session_id,
                            object_id=obj.object_id,
                            asset_guid=obj.asset_guid,
                            owner_profile=(
                                obj.owner_profile if obj.owner_profile is not None else meta_owner
                            ),
                            owner_name=None,
                            meta_id=obj.meta_id,
                            route_id=obj.route_id,
                            name_guid=obj.name_guid,
                            name_iterator=obj.name_iterator,
                            name=None,
                        )
                    )
                obj = None
            stack.pop()
    return records


def list_ships(save_path: Path, config_rda: Path, language: str) -> list[Ship]:
    """Read all ship objects and resolve their name IDs using the game's text archive."""
    return list_ships_from_outer(load_outer_filedb(save_path), config_rda, language)


def list_ships_from_outer(
    outer: bytes, config_rda: Path, language: str, *, sessions: list[bytes] | None = None
) -> list[Ship]:
    """Resolve ships from a previously decompressed save."""
    ships, _ = ships_and_participant_names(
        outer, config_rda, language, participant_ids=set(), sessions=sessions
    )
    return ships


def ships_and_participant_names(
    outer: bytes,
    config_rda: Path,
    language: str,
    *,
    participant_ids: set[int],
    sessions: list[bytes] | None = None,
) -> tuple[list[Ship], dict[int, str]]:
    """Resolve ships and participant asset names using one archive read."""
    if sessions is None:
        version = detect_version(outer)
        sessions = extract_sessions(
            outer, version=version, tag_section=parse_tag_section(outer, version)
        )
    meta_owners = _meta_owners(outer)
    records = [
        ship
        for index, inner in enumerate(sessions)
        if inner
        for ship in _ship_records(inner, str(index), meta_owners)
    ]
    ids = {ship.name_guid for ship in records if ship.name_guid is not None}
    owner_ids = participant_ids | {
        ship.owner_profile for ship in records if ship.owner_profile is not None
    }
    with RDAArchive(config_rda) as archive:
        data = archive.read(f"data/base/config/gui/texts_{language}.xml")
        assets = archive.read("data/base/config/export/assets.xml")
    asset_root = etree.fromstring(assets, parser=etree.XMLParser(huge_tree=True, no_network=True))
    owner_text_ids: dict[int, int] = {}
    for asset in asset_root.iter("Asset"):
        guid_text = asset.findtext("Values/Standard/GUID")
        if not guid_text or not guid_text.isdecimal() or int(guid_text) not in owner_ids:
            continue
        text_id = asset.findtext("Values/Text/OasisId")
        if text_id:
            owner_text_ids[int(guid_text)] = int(text_id)
    ids.update(owner_text_ids.values())
    root = etree.fromstring(data, parser=etree.XMLParser(huge_tree=True, no_network=True))
    names: dict[int, str] = {}
    for element in root.iter("Text"):
        line_id = element.findtext("LineId")
        text = element.findtext("Text")
        if line_id and text:
            try:
                guid = int(line_id)
            except ValueError:
                continue
            if guid in ids:
                names[guid] = text.replace("\u200b", "").strip()
    resolved_ships = [
        replace(
            ship,
            name=names.get(ship.name_guid) if ship.name_guid is not None else None,
            owner_name=(
                names.get(owner_text_ids[ship.owner_profile])
                if ship.owner_profile is not None and ship.owner_profile in owner_text_ids
                else None
            ),
        )
        for ship in records
    ]
    participant_names = {
        participant_id: names[text_id]
        for participant_id, text_id in owner_text_ids.items()
        if text_id in names
    }
    return resolved_ships, participant_names
