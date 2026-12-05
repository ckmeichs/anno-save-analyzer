"""Read participant identities from Anno 117 metadata."""

from __future__ import annotations

from dataclasses import dataclass

from anno_save_analyzer.parser.filedb import EventKind, detect_version, iter_dom, parse_tag_section


@dataclass(frozen=True)
class Participant:
    profile_id: int
    meta_id: int | None
    company_name: str | None


def list_participants(outer: bytes) -> list[Participant]:
    """Read participant records; do not infer which participant is local."""
    version = detect_version(outer)
    section = parse_tag_section(outer, version)
    stack: list[str] = []
    entry: dict[str, int | str | None] | None = None
    depth = 0
    has_participant = False
    company_parts: list[bytes] = []
    participants: list[Participant] = []
    for event in iter_dom(outer, version, tag_section=section):
        if event.kind is EventKind.TAG:
            stack.append(event.name or f"<{event.id_}>")
            if stack[-3:] == ["MetaGameObjectManager", "MetaObjectMap", "<1>"]:
                depth = len(stack)
                entry = {"profile_id": None, "meta_id": None, "company_name": None}
                has_participant = False
            elif entry is not None and len(stack) == depth + 1 and stack[-1] == "MetaParticipant":
                has_participant = True
            elif entry is not None and stack[-2:] == ["MetaParticipant", "CustomCompanyName"]:
                company_parts = []
        elif event.kind is EventKind.ATTRIB and entry is not None:
            if len(stack) == depth and event.name in ("ParticipantGUID", "ID"):
                size = 4 if event.name == "ParticipantGUID" else 8
                if len(event.content) != size:
                    raise ValueError(f"{event.name} must contain {size} bytes")
                key = "profile_id" if event.name == "ParticipantGUID" else "meta_id"
                entry[key] = int.from_bytes(event.content, "little")
            elif stack[-2:] == ["MetaParticipant", "CustomCompanyName"] and event.name is None:
                company_parts.append(event.content)
        elif event.kind is EventKind.TERMINATOR and stack:
            if entry is not None and stack[-2:] == ["MetaParticipant", "CustomCompanyName"]:
                if len(company_parts) > 1:
                    entry["company_name"] = company_parts[1].decode("utf-16-le").rstrip("\x00")
            elif entry is not None and len(stack) == depth:
                profile_id = entry["profile_id"]
                meta_id = entry["meta_id"]
                company_name = entry["company_name"]
                if has_participant:
                    if not isinstance(profile_id, int):
                        raise ValueError("MetaParticipant has no ParticipantGUID")
                    participants.append(
                        Participant(
                            profile_id=profile_id,
                            meta_id=meta_id if isinstance(meta_id, int) else None,
                            company_name=company_name if isinstance(company_name, str) else None,
                        )
                    )
                entry = None
            stack.pop()
    return participants
