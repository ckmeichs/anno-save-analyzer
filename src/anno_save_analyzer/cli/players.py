"""CLI for listing player profiles in an Anno 117 save."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from anno_save_analyzer.trade.extract import load_outer_filedb
from anno_save_analyzer.trade.participants import list_participants


def list_players(
    save: Annotated[Path, typer.Argument(help="Anno 117 save file.")],
) -> None:
    """List player profile IDs and company names from an Anno 117 save as JSON."""
    participants = list_participants(load_outer_filedb(save))
    payload = json.dumps([asdict(player) for player in participants], ensure_ascii=False, indent=2)
    typer.echo(payload)
