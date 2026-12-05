"""CLI for Anno 117 user-generated texts."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from anno_save_analyzer.trade.user_texts import list_user_texts as extract_user_texts


def list_user_texts(
    save: Annotated[Path, typer.Argument(help="Anno 117 save file.")],
) -> None:
    """List unclassified saved texts, including island and other names, as JSON."""
    texts = extract_user_texts(save)
    typer.echo(json.dumps([asdict(text) for text in texts], ensure_ascii=False, indent=2))
