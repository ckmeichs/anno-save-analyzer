"""Anno 117 (Pax Romana) interpreter．

W-1 spike (rev 5 / Appendix B) で確定した抽出規則:

- 内側 Session FileDB の DOM を walk
- ``PassiveTrade > History > TradeRouteEntries > <1> > <1> > TradedGoods`` または
  ``PassiveTrade > History > PassiveTradeEntries > <1> > <1> > TradedGoods`` 配下
  だけを valid な親と認識
- それ以外（``ConstructionAI > EventBuffer`` 等）は skip
- 外側 ``<1>`` の attrib（``RouteID`` / ``TraderGUID`` 等）を route_id / partner_id に
- 内側 ``<1>`` の attrib（タイムスタンプ）を timestamp_tick に
"""

from __future__ import annotations

import struct
from collections.abc import Iterator

from anno_save_analyzer.parser.filedb import (
    EventKind,
    TagSection,
    detect_version,
    extract_sessions,
    iter_dom,
    parse_tag_section,
)

from ..city_names import lookup_city_name
from ..models import GameTitle, PartnerKind
from .base import ExtractionContext, GameInterpreter, RawTradedGoodTriple

_HISTORY_PARENT_TAG = "History"
_PASSIVE_TRADE_ROOT_TAG = "PassiveTrade"
_TRADE_ROUTE_ENTRIES = "TradeRouteEntries"
_PASSIVE_TRADE_ENTRIES = "PassiveTradeEntries"
_TRADED_GOODS_TAG = "TradedGoods"
_AREA_INFO_TAG = "AreaInfo"
_CITY_NAME_ATTRIB = "CityName"
_OWNER_PROFILE_ATTRIB = "OwnerProfile"
_CITY_NAME_GUID_ATTRIB = "CityNameGuid"

# 親階層の attrib name 候補．実測（rev 5 W-1 spike + 続報）に基づく．
# Anno 117 では `Trader` という同名 attrib が文脈によって意味を変える：
# - TradeRouteEntries 配下 → route_id（プレイヤー所有 route の internal ID）
# - PassiveTradeEntries 配下 → partner_id（NPC trader の GUID）
_TRADER_ATTRIB = "Trader"
_ROUTE_ID_ATTRIB = "RouteID"
_ROUTE_NAME_ATTRIB = "RouteName"
_TIMESTAMP_ATTRIB_CANDIDATES = (
    # Anno 117 実測: 内側 <1> の ``ExecutionTime`` (i64 tick) が個別取引の時刻．
    # 1,533 entries 全件に 8B で入ってる．他の候補は 1800 や別パッチ用の保険．
    "ExecutionTime",
    "LastGoodTradeUpdate",
    "Timestamp",
    "TradeTime",
    "Tick",
)


class PlayerIdRequiredError(ValueError):
    """The save does not identify which owner is the local player."""


class Anno117Interpreter(GameInterpreter):
    """Anno 117 用 trade extractor．"""

    title = GameTitle.ANNO_117

    def __init__(self, *, locale: str = "en", player_id: int | None = None) -> None:
        self.locale = locale
        self.player_id = player_id

    def find_traded_goods(
        self,
        outer_filedb: bytes,
        outer_section: TagSection,
    ) -> Iterator[RawTradedGoodTriple]:
        outer_version = detect_version(outer_filedb)
        sessions = extract_sessions(outer_filedb, version=outer_version, tag_section=outer_section)
        for session_idx, inner in enumerate(sessions):
            if not inner:
                continue
            yield from _walk_inner_session(
                inner, session_idx, locale=self.locale, player_id=self.player_id
            )


def _area_attributes(inner: bytes, section: TagSection) -> list[dict[str, bytes]]:
    """Collect direct island attributes before processing their trade subtrees."""
    stack: list[str] = []
    area_depth = -1
    entry_depth = -1
    pending_area_id: bytes | None = None
    entries: list[dict[str, bytes]] = []
    for event in iter_dom(inner, detect_version(inner), tag_section=section):
        if event.kind is EventKind.TAG:
            stack.append(event.name or f"<{event.id_}>")
            if stack[-1] == _AREA_INFO_TAG and area_depth < 0:
                area_depth = len(stack)
                pending_area_id = None
            elif area_depth >= 0 and entry_depth < 0 and len(stack) == area_depth + 1:
                entry_depth = len(stack)
                entries.append({"AreaID": pending_area_id} if pending_area_id is not None else {})
                pending_area_id = None
        elif event.kind is EventKind.ATTRIB:
            if (
                area_depth >= 0
                and entry_depth < 0
                and len(stack) == area_depth
                and event.name is None
                and len(event.content) == 2
            ):
                pending_area_id = event.content
            elif entry_depth >= 0 and len(stack) == entry_depth and event.name in (
                _CITY_NAME_ATTRIB,
                _OWNER_PROFILE_ATTRIB,
                _CITY_NAME_GUID_ATTRIB,
            ):
                entries[-1][event.name] = event.content
        elif event.kind is EventKind.TERMINATOR and stack:
            if len(stack) == entry_depth:
                entry_depth = -1
            if len(stack) == area_depth:
                area_depth = -1
                pending_area_id = None
            stack.pop()
    return entries


def _walk_inner_session(
    inner: bytes, session_idx: int, *, locale: str = "en", player_id: int | None = None
) -> Iterator[RawTradedGoodTriple]:
    inner_version = detect_version(inner)
    inner_section = parse_tag_section(inner, inner_version)
    areas = _area_attributes(inner, inner_section)

    # tag stack（名前ベース）
    tag_stack: list[str] = []
    # 各 <1> ラッパで集めた attrib（route_id / partner / timestamp 用）
    # 階層ごとに dict のスタックを持つ
    attrib_stack: list[dict[str, bytes]] = []

    # TradedGoods 内部の集計用
    in_traded_goods = False
    traded_goods_depth = 0
    current_triple: dict[str, int | None] = _empty_triple()
    pending_kind: PartnerKind = "unknown"

    # AreaInfo attributes are collected before the walk so their order does not
    # affect ownership or the name attached to trade events.
    in_area_info_depth = -1  # AreaInfo タグに入った時点の tag_stack 長
    area_entry_depth = -1  # 直下 <1> エントリの tag_stack 長
    area_index = -1  # AreaInfo 内の <1> エントリ通し番号
    in_player_island = False
    current_island_name: str | None = None  # 現在の AreaInfo entry の CityName
    unknown_owner = False

    # TradedGoods が置かれる「inner <1> エントリ」の深さ．ここに Trader /
    # ExecutionTime / RouteID 等の attribs が載る．ただし順序的に TradedGoods
    # より **後** に出てくるので，triple yield は entry close まで遅延させる．
    entry_depth = -1
    pending_triples: list[dict[str, int | None]] = []
    pending_kinds: list[PartnerKind] = []

    session_id = str(session_idx)

    for ev in iter_dom(inner, inner_version, tag_section=inner_section):
        if ev.kind is EventKind.TAG:
            name = ev.name or f"<{ev.id_}>"
            tag_stack.append(name)
            attrib_stack.append({})

            # AreaInfo の追跡
            if name == _AREA_INFO_TAG and in_area_info_depth < 0:
                in_area_info_depth = len(tag_stack)
            elif (
                in_area_info_depth >= 0
                and area_entry_depth < 0
                and len(tag_stack) == in_area_info_depth + 1
            ):
                # 新しい AreaInfo > <1> エントリ開始
                area_entry_depth = len(tag_stack)
                area_index += 1
                area = areas[area_index]
                city_raw = area.get(_CITY_NAME_ATTRIB)
                owner_raw = area.get(_OWNER_PROFILE_ATTRIB)
                if owner_raw is not None and len(owner_raw) != 4:
                    raise ValueError("OwnerProfile must contain a 4-byte participant ID")
                owner = _read_int32(owner_raw) if owner_raw is not None else None
                unknown_owner = owner is not None and player_id is None and city_raw is None
                in_player_island = (
                    owner == player_id
                    if owner is not None and player_id is not None
                    else city_raw is not None
                )
                current_island_name = (
                    city_raw.decode("utf-16-le", errors="replace")
                    .rstrip("\x00")
                    .replace("\u200b", "")
                    .strip()
                    if city_raw is not None
                    else None
                )
                if in_player_island and city_raw is None:
                    guid_raw = area.get(_CITY_NAME_GUID_ATTRIB)
                    if guid_raw is not None and len(guid_raw) != 8:
                        raise ValueError("CityNameGuid must contain an 8-byte text ID")
                    guid = _read_int64(guid_raw) if guid_raw is not None else None
                    resolved = lookup_city_name(guid, locale) if guid is not None else None
                    if resolved is None and guid is not None and locale != "en":
                        resolved = lookup_city_name(guid, "en")
                    current_island_name = resolved or f"Island {area_index}"

            if name == _TRADED_GOODS_TAG:
                kind = _classify_parent(tag_stack)
                if kind is not None and unknown_owner:
                    raise PlayerIdRequiredError(
                        "Cannot identify local player; specify --player-id (Python: player_id)."
                    )
                if kind is None or not in_player_island:
                    # ConstructionAI/EventBuffer や，NPC 島の取引は skip
                    continue
                in_traded_goods = True
                traded_goods_depth = 0
                pending_kind = kind
                # TradedGoods の親 = inner <1> エントリ．depth はその位置．
                entry_depth = len(tag_stack) - 1
            elif in_traded_goods:
                traded_goods_depth += 1
                if traded_goods_depth == 1:
                    current_triple = _empty_triple()
            continue

        if ev.kind is EventKind.ATTRIB:
            # FileDB DOM は root レベルにも attrib を持ちうる（例: SessionFileVersion）．
            # その場合 attrib_stack は空のためガードする．
            if attrib_stack:
                attrib_stack[-1][ev.name or f"<{ev.id_}>"] = ev.content

            if in_traded_goods and traded_goods_depth >= 1:
                # TradedGoods 直下の child (<1>) 配下に GoodGuid / GoodAmount / TotalPrice
                attr_name = ev.name
                if attr_name == "GoodGuid":
                    current_triple["good_guid"] = _read_int32(ev.content)
                elif attr_name == "GoodAmount":
                    current_triple["amount"] = _read_int32(ev.content)
                elif attr_name == "TotalPrice":
                    current_triple["total_price"] = _read_int32(ev.content)
            continue

        # Terminator．DOM の終端で root より先に出る余分な terminator は
        # `iter_dom` 側で正規化されているはずだが，安全のためガード付きで pop．
        if not tag_stack:
            continue
        closing_depth = len(tag_stack)
        closing_name = tag_stack[-1]

        # inner entry close は pop **前** に処理する．attrib_stack に entry dict
        # (ExecutionTime / Trader / RouteID 等) が残ってる状態で triple を yield．
        if entry_depth >= 0 and closing_depth == entry_depth:
            for pending, kind in zip(pending_triples, pending_kinds, strict=False):
                triple = _build_triple_if_complete(
                    pending,
                    session_id=session_id,
                    kind=kind,
                    ancestor_attribs=attrib_stack,
                    island_name=current_island_name,
                )
                if triple is not None:
                    yield triple
            pending_triples.clear()
            pending_kinds.clear()
            entry_depth = -1

        # ここで pop
        tag_stack.pop()
        attrib_stack.pop()

        # AreaInfo entry / AreaInfo 自身の close 検出
        if area_entry_depth >= 0 and closing_depth == area_entry_depth:
            area_entry_depth = -1
            in_player_island = False
            current_island_name = None
            unknown_owner = False
        if in_area_info_depth >= 0 and closing_depth == in_area_info_depth:
            in_area_info_depth = -1

        if in_traded_goods and closing_name != _TRADED_GOODS_TAG:
            if traded_goods_depth == 1:
                # inner <1> エントリの attribs (ExecutionTime 等) はこの時点で
                # まだ未収集なので，triple candidate を buffer．entry close で
                # まとめて yield する．filter (GoodGuid / GoodAmount 欠落)
                # は _build_triple_if_complete が行う．
                pending_triples.append(dict(current_triple))
                pending_kinds.append(pending_kind)
            traded_goods_depth -= 1
            continue

        if closing_name == _TRADED_GOODS_TAG and in_traded_goods:
            in_traded_goods = False
            traded_goods_depth = 0


def _empty_triple() -> dict[str, int | None]:
    return {"good_guid": None, "amount": None, "total_price": None}


def _classify_parent(tag_stack: list[str]) -> PartnerKind | None:
    """直前 tag stack から TradedGoods の親種別を判定．有効な親なら kind を返す．"""
    # 想定 stack 例:
    # [..., "PassiveTrade", "History", "TradeRouteEntries", "<1>", "<1>", "TradedGoods"]
    # この時点では "TradedGoods" はまだ stack に積まれてない（ev は OPEN，先に append）．
    # ただし上の処理順では append 後に分類してる．
    # tag_stack[-1] が TradedGoods．その上 5 階層を見る．
    if len(tag_stack) < 6:
        return None
    ancestors = tag_stack[-6:-1]  # TradedGoods の直近 5 個の祖先
    if (
        ancestors[0] == _PASSIVE_TRADE_ROOT_TAG
        and ancestors[1] == _HISTORY_PARENT_TAG
        and ancestors[2] in (_TRADE_ROUTE_ENTRIES, _PASSIVE_TRADE_ENTRIES)
    ):
        return "route" if ancestors[2] == _TRADE_ROUTE_ENTRIES else "passive"
    return None


def _build_triple_if_complete(
    triple: dict[str, int | None],
    *,
    session_id: str,
    kind: PartnerKind,
    ancestor_attribs: list[dict[str, bytes]],
    island_name: str | None = None,
) -> RawTradedGoodTriple | None:
    if triple["good_guid"] is None or triple["amount"] is None:
        return None
    total_price = triple["total_price"] or 0

    # kind ごとに異なる attrib を使う．実測では:
    # - TradeRouteEntries 配下 → inner <1> の ``RouteID`` (4B) が route definition の ID
    #   (``Trader`` は OwnerProfile=プレイヤー ID で全取引で同一 = 識別に使えない)
    # - PassiveTradeEntries 配下 → inner <1> の ``Trader`` (4B) が取引相手 ID
    timestamp_tick = _first_int_attrib(ancestor_attribs, _TIMESTAMP_ATTRIB_CANDIDATES)

    route_id: str | None = None
    route_name: str | None = None
    partner_id: str | None = None
    if kind == "route":
        route_value = _first_int32_attrib(ancestor_attribs, (_ROUTE_ID_ATTRIB,))
        if route_value is not None:
            route_id = str(route_value)
        route_name = _first_utf16_attrib(ancestor_attribs, (_ROUTE_NAME_ATTRIB,))
    elif kind == "passive":
        partner_value = _first_int32_attrib(ancestor_attribs, (_TRADER_ATTRIB,))
        if partner_value is not None:
            partner_id = str(partner_value)

    return RawTradedGoodTriple(
        good_guid=int(triple["good_guid"]),
        amount=int(triple["amount"]),
        total_price=int(total_price),
        context=ExtractionContext(
            session_id=session_id,
            route_id=route_id,
            partner_id=partner_id,
            partner_kind=kind,
            timestamp_tick=timestamp_tick,
            island_name=island_name,
            route_name=route_name,
        ),
    )


def _first_int32_attrib(
    attrib_stack: list[dict[str, bytes]], candidates: tuple[str, ...]
) -> int | None:
    for attribs in reversed(attrib_stack):
        for candidate in candidates:
            if candidate in attribs:
                value = attribs[candidate]
                if len(value) >= 4:
                    return _read_int32(value)
    return None


def _first_int_attrib(
    attrib_stack: list[dict[str, bytes]], candidates: tuple[str, ...]
) -> int | None:
    for attribs in reversed(attrib_stack):
        for candidate in candidates:
            if candidate in attribs:
                value = attribs[candidate]
                if len(value) == 8:
                    return _read_int64(value)
                if len(value) == 4:
                    return _read_int32(value)
    return None


def _first_utf16_attrib(
    attrib_stack: list[dict[str, bytes]], candidates: tuple[str, ...]
) -> str | None:
    """ancestor から UTF-16-LE attrib を拾って文字列に復号．

    空文字や U+200B のみは ``None`` 扱い．``CityName`` で観測した ZWSP の混入と
    同じ処理をして表示に耐える形にする．``RouteName`` 等で使う．
    """
    for attribs in reversed(attrib_stack):
        for candidate in candidates:
            if candidate in attribs:
                raw = attribs[candidate]
                decoded = (
                    raw.decode("utf-16-le", errors="replace")
                    .rstrip("\x00")
                    .replace("\u200b", "")
                    .strip()
                )
                return decoded or None
    return None


def _read_int32(buf: bytes) -> int:
    if len(buf) < 4:
        return 0
    return struct.unpack_from("<i", buf, 0)[0]


def _read_int64(buf: bytes) -> int:
    if len(buf) < 8:
        return 0
    return struct.unpack_from("<q", buf, 0)[0]
