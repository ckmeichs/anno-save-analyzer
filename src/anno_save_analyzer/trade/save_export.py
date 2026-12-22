"""Export the currently interpreted Anno 117 save data."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from anno_save_analyzer.parser.filedb import (
    detect_version,
    extract_sessions,
    list_inner_area_managers,
    list_player_islands,
    parse_tag_section,
)

from .aggregate import by_item, by_route
from .city_names import lookup_city_name
from .extract import extract_from_outer, load_outer_filedb
from .interpreter.anno117 import _area_attributes
from .items import ItemDictionary
from .models import GameTitle
from .participants import list_participants
from .population import list_island_population
from .routes import list_global_trade_routes, list_trade_routes
from .sessions import session_key_for
from .ships import ships_and_participant_names
from .storage import list_storage_capacities, list_storage_trends
from .user_texts import extract_user_texts


def _resolved_island_names(inner: bytes, player_id: int, locale: str) -> dict[str, str]:
    if not inner:
        return {}
    version = detect_version(inner)
    section = parse_tag_section(inner, version)
    names: dict[str, str] = {}
    for area in _area_attributes(inner, section):
        guid_raw = area.get("CityNameGuid")
        owner_raw = area.get("OwnerProfile")
        if (
            area.get("CityName") is not None
            or guid_raw is None
            or len(guid_raw) != 8
            or owner_raw is None
            or len(owner_raw) != 4
            or int.from_bytes(owner_raw, "little", signed=True) != player_id
        ):
            continue
        guid = int.from_bytes(guid_raw, "little", signed=True)
        name = lookup_city_name(guid, locale)
        if name is None and locale != "en":
            name = lookup_city_name(guid, "en")
        if name is not None:
            names[f"Island GUID {int.from_bytes(guid_raw, 'little')}"] = name
    return names


def _area_locations(
    sessions: list[bytes], locale: str
) -> dict[int, dict[str, str | None]]:
    candidates: dict[int, list[dict[str, str | None]]] = defaultdict(list)
    for index, inner in enumerate(sessions):
        if not inner:
            continue
        key = session_key_for(GameTitle.ANNO_117, index)
        session_name = key.capitalize() if key is not None else None
        for area in _area_attributes(inner, parse_tag_section(inner, detect_version(inner))):
            area_id_raw = area.get("AreaID")
            if area_id_raw is None or len(area_id_raw) != 2:
                continue
            area_id = int.from_bytes(area_id_raw, "little")
            raw_name = area.get("CityName")
            name = (
                raw_name.decode("utf-16-le", errors="replace")
                .rstrip("\x00")
                .replace("\u200b", "")
                .strip()
                if raw_name is not None
                else None
            )
            guid_raw = area.get("CityNameGuid")
            if not name and guid_raw is not None and len(guid_raw) == 8:
                guid = int.from_bytes(guid_raw, "little", signed=True)
                name = lookup_city_name(guid, locale) or lookup_city_name(guid, "en")
                if name is None:
                    name = f"Island GUID {int.from_bytes(guid_raw, 'little')}"
            candidates[area_id].append(
                {
                    "session_id": str(index),
                    "session_name": session_name,
                    "island_name": name or None,
                }
            )
    return {
        area_id: locations[0]
        for area_id, locations in candidates.items()
        if len(locations) == 1
    }


def export_save(
    save_path: Path, config_rda: Path, *, player_id: int, locale: str = "en"
) -> dict[str, Any]:
    """Return interpreted save data; unresolved relationships remain separate."""
    languages = {"en": "english", "de": "german", "ja": "japanese"}
    if locale not in languages:
        raise ValueError(f"Unsupported export locale: {locale}")
    outer = load_outer_filedb(save_path)
    version = detect_version(outer)
    sessions = extract_sessions(
        outer, version=version, tag_section=parse_tag_section(outer, version)
    )
    locales = ("en",) if locale == "en" else ("en", locale)
    items = ItemDictionary.load(GameTitle.ANNO_117, locales=locales)
    events = list(
        extract_from_outer(
            outer, title=GameTitle.ANNO_117, items=items, locale=locale, player_id=player_id
        )
    )
    participants = list_participants(outer)
    participant_ids = {participant.profile_id for participant in participants}
    participant_ids.update(
        int(event.partner.id)
        for event in events
        if event.partner is not None
        and event.partner.kind == "passive"
        and event.partner.id.isdecimal()
    )
    ships, participant_names = ships_and_participant_names(
        outer, config_rda, languages[locale], participant_ids=participant_ids, sessions=sessions
    )
    area_locations = _area_locations(sessions, locale)
    global_trade_routes = []
    for route in list_global_trade_routes(outer):
        if route.owner != player_id:
            continue
        stations = []
        resolved_session_ids: list[str] = []
        all_stations_resolved = True
        for station in route.stations:
            location = area_locations.get(station.area_id)
            if location is None:
                all_stations_resolved = False
                location = {
                    "session_id": None,
                    "session_name": None,
                    "island_name": None,
                }
            else:
                session_id = location["session_id"]
                if session_id is None:
                    all_stations_resolved = False
                else:
                    resolved_session_ids.append(session_id)
            stations.append({**asdict(station), **location})
        cross_session = (
            len(set(resolved_session_ids)) > 1
            if (
                len(stations) > 1
                and all_stations_resolved
                and len(resolved_session_ids) == len(stations)
            )
            else None
        )
        global_trade_routes.append(
            {
                **asdict(route),
                "stations": stations,
                "cross_session": cross_session,
            }
        )
    trade_events = []
    for event in events:
        row = event.model_dump(mode="json")
        if event.partner is not None and event.partner.kind == "passive":
            partner_id = event.partner.id
            if partner_id.isdecimal() and int(partner_id) in participant_names:
                row["partner"]["display_name"] = participant_names[int(partner_id)]
        trade_events.append(row)
    session_data = []
    for index, inner in enumerate(sessions):
        key = session_key_for(GameTitle.ANNO_117, index)
        island_names = _resolved_island_names(inner, player_id, locale)
        storage_capacities = list_storage_capacities(inner, player_profile=player_id)
        session_data.append(
            {
                "session_id": str(index),
                "name": key.capitalize() if key is not None else None,
                "area_manager_ids": list_inner_area_managers(inner),
                "player_islands": [
                    {
                        **asdict(island),
                        "resolved_name": island_names.get(island.city_name, island.city_name),
                    }
                    for island in list_player_islands(inner, player_profile=player_id)
                ],
                "trade_route_definitions": [
                    {
                        **asdict(route),
                        "tasks": [
                            {
                                **asdict(task),
                                "product_name": items[task.product_guid].display_name(locale),
                            }
                            for task in route.tasks
                        ],
                    }
                    for route in list_trade_routes(inner)
                ],
                "storage_trends": [
                    {
                        **trend.model_dump(mode="json"),
                        "storage_capacity": storage_capacities.get(trend.island_name),
                        "product_name": items[trend.product_guid].display_name(locale),
                        "resolved_island_name": island_names.get(
                            trend.island_name, trend.island_name
                        ),
                    }
                    for trend in list_storage_trends(inner, player_profile=player_id)
                ],
                "population": [
                    row
                    for row in list_island_population(
                        inner,
                        player_profile=player_id,
                        config_rda=config_rda,
                        locale=locale,
                    )
                ],
            }
        )
    return {
        "format_version": 1,
        "game": GameTitle.ANNO_117.value,
        "locale": locale,
        "player_id": player_id,
        "sessions": session_data,
        "global_trade_routes": global_trade_routes,
        "trade_events": trade_events,
        "trade_summary_by_item": [row.model_dump(mode="json") for row in by_item(events)],
        "trade_summary_by_route": [row.model_dump(mode="json") for row in by_route(events)],
        "ships": [asdict(ship) for ship in ships],
        "participants": [
            {**asdict(participant), "name": participant_names.get(participant.profile_id)}
            for participant in participants
        ],
        "user_texts": [asdict(text) for text in extract_user_texts(outer)],
    }
