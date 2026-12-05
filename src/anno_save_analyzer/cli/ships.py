"""CLI for Anno 117 ship names."""

from __future__ import annotations

import json
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from anno_save_analyzer.trade.ships import list_ships as extract_ships


class ShipLocale(StrEnum):
    EN = "en"
    DE = "de"
    JA = "ja"


def list_ships(
    save: Annotated[Path, typer.Argument(help="Anno 117 save file.")],
    config_rda: Annotated[
        Path,
        typer.Option(
            "--config-rda",
            exists=True,
            dir_okay=False,
            help="Game installation's maindata/config.rda.",
        ),
    ],
    locale: Annotated[ShipLocale, typer.Option(help="Ship name language.")] = ShipLocale.EN,
) -> None:
    """List all Anno 117 ships, including other owners, as JSON."""
    language = {ShipLocale.EN: "english", ShipLocale.DE: "german", ShipLocale.JA: "japanese"}
    ships = extract_ships(save, config_rda, language[locale])
    typer.echo(json.dumps([asdict(ship) for ship in ships], ensure_ascii=False, indent=2))
