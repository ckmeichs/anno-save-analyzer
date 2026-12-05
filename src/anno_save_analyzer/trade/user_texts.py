"""Read the unclassified user-generated text table from an Anno 117 save."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from anno_save_analyzer.parser.filedb import (
    EventKind,
    detect_version,
    iter_dom,
    parse_tag_section,
)

from .extract import load_outer_filedb


@dataclass(frozen=True)
class UserText:
    key: str
    text: str


def extract_user_texts(outer: bytes) -> list[UserText]:
    """Return display texts with their eight-byte keys in stored byte order."""
    version = detect_version(outer)
    section = parse_tag_section(outer, version)
    stack: list[str] = []
    texts: list[UserText] = []
    pending_key: str | None = None
    entry_key: str | None = None
    text: str | None = None
    table_path = ["MetaGameManager", "MetaUserGeneratedTextManager", "UserGeneratedTexts"]

    for event in iter_dom(outer, version, tag_section=section):
        if event.kind is EventKind.TAG:
            stack.append(event.name or f"<{event.id_}>")
            if stack[-4:] == [*table_path, "<1>"]:
                if pending_key is None:
                    raise ValueError("UserGeneratedTexts entry has no key")
                entry_key, pending_key = pending_key, None
                text = None
        elif event.kind is EventKind.ATTRIB:
            if stack[-3:] == table_path and event.id_ == 0x8000 and event.name is None:
                if pending_key is not None or len(event.content) != 8:
                    raise ValueError("Invalid UserGeneratedTexts entry key")
                pending_key = event.content.hex()
            elif stack[-4:] == [*table_path, "<1>"] and event.name == "DisplayText":
                if text is not None:
                    raise ValueError("Duplicate UserGeneratedTexts DisplayText")
                text = event.content.decode("utf-16-le").rstrip("\x00")
        elif event.kind is EventKind.TERMINATOR and stack:
            if stack[-4:] == [*table_path, "<1>"]:
                if entry_key is None or text is None:
                    raise ValueError("UserGeneratedTexts entry has no display text")
                texts.append(UserText(key=entry_key, text=text))
                entry_key = None
            elif stack[-3:] == table_path and pending_key is not None:
                raise ValueError("UserGeneratedTexts key has no entry")
            stack.pop()
    return texts


def list_user_texts(save_path: Path) -> list[UserText]:
    """Load an Anno 117 save and return its unclassified display texts."""
    return extract_user_texts(load_outer_filedb(save_path))
