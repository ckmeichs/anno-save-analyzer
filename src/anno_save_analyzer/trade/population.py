"""Island population and residence need extraction for Anno 117."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from anno_save_analyzer.parser.filedb import (
    EventKind,
    detect_version,
    iter_dom,
    parse_tag_section,
)
from anno_save_analyzer.parser.filedb.session import IslandIdentity
from anno_save_analyzer.parser.rda import RDAArchive

from .city_names import lookup_city_name
from .items import ItemDictionary
from .models import GameTitle


@dataclass
class _Residence:
    guid: int
    owner_profile: int | None
    resident_count: float
    needs: dict[int, tuple[float, float]]


@dataclass
class _Area:
    area_manager_id: int
    residences: list[_Residence]
    city_status_guid: int | None


def _i32(content: bytes) -> int:
    if len(content) != 4:
        raise ValueError("Expected a 4-byte i32")
    return struct.unpack_from("<i", content)[0]


def _i64(content: bytes) -> int:
    if len(content) != 8:
        raise ValueError("Expected an 8-byte i64")
    return struct.unpack_from("<q", content)[0]


def _f32(content: bytes) -> float:
    if len(content) != 4:
        raise ValueError("Expected a 4-byte f32")
    return struct.unpack_from("<f", content)[0]


def _area_names(inner: bytes, player_profile: int, locale: str) -> list[str]:
    version = detect_version(inner)
    section = parse_tag_section(inner, version)
    area_info_id = next(
        (tid for tid, name in section.tags.entries.items() if name == "AreaInfo"), None
    )
    if area_info_id is None:
        return []

    stack_depth = 0
    in_area_info_depth: int | None = None
    entry_depth: int | None = None
    identity = IslandIdentity(player_profile)
    names: list[str] = []

    for event in iter_dom(inner, version, tag_section=section):
        if event.kind is EventKind.TAG:
            stack_depth += 1
            if event.id_ == area_info_id and in_area_info_depth is None:
                in_area_info_depth = stack_depth
            elif (
                in_area_info_depth is not None
                and entry_depth is None
                and stack_depth == in_area_info_depth + 1
            ):
                entry_depth = stack_depth
                identity = IslandIdentity(player_profile)
            continue
        if event.kind is EventKind.ATTRIB:
            if entry_depth is not None and stack_depth == entry_depth:
                identity.observe(event.name, event.content)
                if event.name == "CityNameGuid" and len(event.content) == 8:
                    guid = _i64(event.content)
                    if identity.owner_profile == player_profile:
                        resolved = lookup_city_name(guid, locale)
                        if resolved is None and locale != "en":
                            resolved = lookup_city_name(guid, "en")
                        if resolved:
                            identity.city_name = resolved
            continue
        if stack_depth == 0:
            continue
        if entry_depth is not None and stack_depth == entry_depth:
            name = identity.player_name
            if name:
                names.append(name.replace("\u200b", "").strip())
            entry_depth = None
        if in_area_info_depth is not None and stack_depth == in_area_info_depth:
            in_area_info_depth = None
        stack_depth -= 1
    return names


def _asset_names(config_rda: Path) -> dict[int, tuple[str | None, str | None]]:
    cache: dict[int, tuple[str | None, str | None]] = {}
    if not config_rda.is_file():
        return cache
    with RDAArchive(config_rda) as archive:
        raw = archive.read("data/base/config/export/assets.xml")
    root = etree.fromstring(raw, parser=etree.XMLParser(huge_tree=True, no_network=True))
    for asset in root.xpath(".//Asset"):
        standard = asset.find("./Values/Standard")
        guid_node = standard.find("GUID") if standard is not None else None
        name_node = standard.find("Name") if standard is not None else None
        template_node = asset.find("./Template")
        if guid_node is None or guid_node.text is None:
            continue
        try:
            guid = int(guid_node.text)
        except ValueError:
            continue
        name = name_node.text if name_node is not None else None
        template = template_node.text if template_node is not None else None
        cache[guid] = (name, template)
    return cache


def list_island_population(
    inner: bytes,
    *,
    player_profile: int,
    config_rda: Path,
    locale: str = "en",
) -> tuple[dict, ...]:
    """Extract player-owned island population, residence tiers, and needs."""
    if not inner:
        return ()

    version = detect_version(inner)
    section = parse_tag_section(inner, version)
    stack: list[str] = []
    areas: dict[str, _Area] = {}
    current_area: str | None = None
    object_attrs: dict[str, bytes] = {}
    residence: _Residence | None = None
    need_guid: int | None = None

    for event in iter_dom(inner, version, tag_section=section):
        if event.kind is EventKind.TAG:
            name = event.name or f"<{event.id_}>"
            stack.append(name)
            if name.startswith("AreaManager_"):
                current_area = name
                areas.setdefault(
                    name,
                    _Area(
                        area_manager_id=int(name.removeprefix("AreaManager_")),
                        residences=[],
                        city_status_guid=None,
                    ),
                )
            if stack[-4:] == ["AreaObjectManager", "GameObject", "objects", "<1>"]:
                object_attrs = {}
            if name == "Residence7" and current_area is not None:
                guid = _i32(object_attrs["guid"]) if "guid" in object_attrs else 0
                owner = (
                    _i32(object_attrs["OwnerProfile"])
                    if "OwnerProfile" in object_attrs
                    else None
                )
                residence = _Residence(guid=guid, owner_profile=owner, resident_count=0, needs={})
                areas[current_area].residences.append(residence)
            if name == "ConsumptionStates":
                need_guid = None
            continue

        if event.kind is EventKind.ATTRIB:
            if stack[-4:] == ["AreaObjectManager", "GameObject", "objects", "<1>"]:
                object_attrs[event.name or "<anonymous>"] = event.content
            if (
                current_area is not None
                and stack[-1] == "AreaPopulationManager"
                and event.name == "CurrentCityStatusGUID"
            ):
                areas[current_area].city_status_guid = _i32(event.content)
            if residence is not None and stack[-1] == "Residence7":
                if event.name == "ResidentCount":
                    residence.resident_count = _f32(event.content)
                elif event.name == "AverageNeedSaturation":
                    pass
            if residence is not None and stack[-1] == "ConsumptionStates" and event.name is None:
                need_guid = _i32(event.content)
                residence.needs.setdefault(need_guid, (0.0, 0.0))
            if (
                residence is not None
                and need_guid is not None
                and len(stack) >= 2
                and stack[-2:] == ["ConsumptionStates", "<1>"]
            ):
                if event.name == "CurrentSaturation":
                    current, average = residence.needs[need_guid]
                    residence.needs[need_guid] = (_f32(event.content), average)
                elif event.name == "AverageSaturation":
                    current, _ = residence.needs[need_guid]
                    residence.needs[need_guid] = (current, _f32(event.content))
            continue

        if not stack:
            continue
        closing_name = stack[-1]
        if closing_name == "Residence7":
            residence = None
        if closing_name.startswith("AreaManager_"):
            current_area = None
        stack.pop()

    names = _area_names(inner, player_profile, locale)
    areas_with_residents = [
        area
        for area in areas.values()
        if area.residences
        and (area.residences[0].owner_profile in (None, 0, player_profile))
    ]
    if not names or not areas_with_residents:
        return ()
    if len(names) == len(areas_with_residents):
        paired = zip(names, areas_with_residents, strict=True)
    elif len(names) == 1:
        paired = iter([(names[0], areas_with_residents[0])])
    else:
        paired = zip(names, areas_with_residents, strict=False)

    asset_names = _asset_names(config_rda)
    items = ItemDictionary.load(GameTitle.ANNO_117, locales=("en", locale))
    output: list[dict] = []
    for island_name, area in paired:
        tier_counts: dict[int, list[float]] = {}
        need_totals: dict[int, list[float]] = {}
        population = 0.0
        for residence in area.residences:
            population += residence.resident_count
            tier_counts.setdefault(residence.guid, [0.0, 0.0])
            tier_counts[residence.guid][0] += 1
            tier_counts[residence.guid][1] += residence.resident_count
            for need_guid, (current, average) in residence.needs.items():
                totals = need_totals.setdefault(need_guid, [0.0, 0.0, 0.0])
                totals[0] += current * residence.resident_count
                totals[1] += average * residence.resident_count
                totals[2] += residence.resident_count

        tiers = []
        for guid, (house_count, resident_count) in sorted(tier_counts.items()):
            asset_name, template = asset_names.get(guid, (None, None))
            tiers.append(
                {
                    "residence_guid": guid,
                    "name": asset_name or f"Residence_{guid}",
                    "template": template,
                    "house_count": round(house_count),
                    "population": round(resident_count),
                }
            )
        needs = []
        for guid, (current_weighted, average_weighted, weight) in sorted(need_totals.items()):
            needs.append(
                {
                    "need_guid": guid,
                    "name": items[guid].display_name(locale),
                    "current_saturation": current_weighted / weight if weight else 0.0,
                    "average_saturation": average_weighted / weight if weight else 0.0,
                }
            )

        status_guid = area.city_status_guid
        status_name, status_template = asset_names.get(status_guid or -1, (None, None))
        output.append(
            {
                "area_manager_id": area.area_manager_id,
                "island_name": island_name,
                "owner_profile": player_profile,
                "population": round(population),
                "city_status_guid": status_guid,
                "city_status_name": status_name,
                "tiers": tiers,
                "needs": needs,
            }
        )
    return tuple(output)
