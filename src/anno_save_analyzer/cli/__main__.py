"""Top-level CLI entry．サブコマンドを束ねる．"""

from __future__ import annotations

import typer

from .players import list_players
from .save_export import export_json
from .ships import list_ships
from .trade import trade_app
from .tui import register as register_tui
from .user_texts import list_user_texts

app = typer.Typer(
    name="anno-save-analyzer",
    help="Trade history extraction for Anno 117 / Anno 1800 saves.",
    no_args_is_help=True,
)
app.add_typer(trade_app, name="trade")
app.command("players")(list_players)
app.command("ships")(list_ships)
app.command("user-texts")(list_user_texts)
app.command("export-json")(export_json)
register_tui(app)


if __name__ == "__main__":  # pragma: no cover
    app()
