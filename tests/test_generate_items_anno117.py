from pathlib import Path

import yaml

from scripts.generate_items_anno117 import extract_city_name_ids, write_city_names_yaml


def test_extract_city_names_including_first_human_city() -> None:
    assets = b"""
    <Assets><Region>
      <CityNames><Item><Name>-1</Name></Item></CityNames>
      <FirstHumanCityName>-2</FirstHumanCityName>
    </Region></Assets>
    """
    assert extract_city_name_ids(assets) == [-2, -1]


def test_regeneration_preserves_known_ids_outside_assets(tmp_path: Path) -> None:
    output = tmp_path / "city_names_anno117.de.yaml"
    output.write_text('-3: "Existing"\n-2: "Old"\n', encoding="utf-8")

    write_city_names_yaml([-1], {-1: "New", -2: "Updated"}, output, "de")

    assert yaml.safe_load(output.read_text(encoding="utf-8")) == {
        -3: "Existing",
        -2: "Updated",
        -1: "New",
    }
