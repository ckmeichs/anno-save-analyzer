"""CLI for exporting interpreted Anno 117 data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from anno_save_analyzer.trade.interpreter.anno117 import PlayerIdRequiredError
from anno_save_analyzer.trade.save_export import export_save

from .ships import ShipLocale


def export_json(
    save: Annotated[Path, typer.Argument(help="Anno 117 save file.")],
    output: Annotated[Path, typer.Argument(help="Output JSON file (must not already exist).")],
    config_rda: Annotated[
        Path,
        typer.Option("--config-rda", exists=True, dir_okay=False, help="Game maindata/config.rda."),
    ],
    player_id: Annotated[
        int, typer.Option("--player-id", help="Local player participant/profile ID.")
    ],
    locale: Annotated[ShipLocale, typer.Option(help="Display language.")] = ShipLocale.EN,
) -> None:
    """Export interpreted Anno 117 data to a new UTF-8 JSON file."""
    if output.exists():
        raise typer.BadParameter(f"Output file already exists: {output}", param_hint="output")
    try:
        data = export_save(save, config_rda, locale=locale.value, player_id=player_id)
    except PlayerIdRequiredError as exc:
        raise typer.BadParameter(str(exc)) from exc
    with output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    typer.echo("JSON export complete.")
