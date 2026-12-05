"""User-generated text extraction and CLI integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from anno_save_analyzer.cli import app
from anno_save_analyzer.trade.user_texts import extract_user_texts
from tests.parser.filedb.conftest import Event, minimal_v3


def _outer(entries: list[Event]) -> bytes:
    tags = {2: "MetaGameManager", 3: "MetaUserGeneratedTextManager", 4: "UserGeneratedTexts"}
    attrs = {0x8001: "DisplayText", 0x8002: "RawText"}
    return minimal_v3(
        tags,
        attrs,
        [("T", 2), ("T", 3), ("T", 4), *entries, ("X",), ("X",), ("X",)],
    )


def test_user_texts_cli_preserves_keys_and_duplicate_names(tmp_path: Path) -> None:
    entries: list[Event] = []
    for key, text in (
        (b"\x01" * 8, "Ponyhof"),
        (b"\x02" * 8, "Ponyhof"),
        (b"\x03" * 8, "Schiff ä"),
    ):
        entries.extend(
            [
                ("A", 0x8000, key),
                ("T", 1),
                ("A", 0x8002, "Anderer Text".encode("utf-16-le")),
                ("A", 0x8001, (text + "\0").encode("utf-16-le")),
                ("X",),
            ]
        )
    save = tmp_path / "save.bin"
    save.write_bytes(_outer(entries))

    result = CliRunner().invoke(app, ["user-texts", str(save)])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [
        {"key": "0101010101010101", "text": "Ponyhof"},
        {"key": "0202020202020202", "text": "Ponyhof"},
        {"key": "0303030303030303", "text": "Schiff ä"},
    ]


def test_missing_table_returns_empty_list() -> None:
    assert extract_user_texts(minimal_v3({}, {}, [])) == []


@pytest.mark.parametrize(
    "entries, message",
    [
        ([("T", 1), ("A", 0x8001, b"x\0"), ("X",)], "entry has no key"),
        ([("A", 0x8000, b"short")], "Invalid UserGeneratedTexts entry key"),
        ([("A", 0x8000, b"12345678")], "key has no entry"),
        ([("A", 0x8000, b"12345678"), ("T", 1), ("X",)], "entry has no display text"),
    ],
)
def test_malformed_entries_raise(entries: list[Event], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        extract_user_texts(_outer(entries))


def test_invalid_utf16_raises() -> None:
    entries: list[Event] = [
        ("A", 0x8000, b"12345678"),
        ("T", 1),
        ("A", 0x8001, b"\xff"),
        ("X",),
    ]
    with pytest.raises(UnicodeDecodeError):
        extract_user_texts(_outer(entries))
