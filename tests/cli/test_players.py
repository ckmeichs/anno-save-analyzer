"""Player listing CLI."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from anno_save_analyzer.cli import app
from tests.cli.test_save_export import _save


def test_players_command_lists_profile_ids_and_company_names(tmp_path: Path) -> None:
    save = tmp_path / "save.bin"
    save.write_bytes(_save())

    result = CliRunner().invoke(app, ["players", str(save)])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [{"profile_id": 42, "meta_id": 5, "company_name": "Firma"}]
