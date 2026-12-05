"""Anno 117 の島 (city) 名辞書．

セーブには島名の文字列ではなく ``AreaInfo > <1> > CityNameGuid`` (int64 LE) が入っていて，
これは texts_<lang>.xml の LineId を指す．``data/city_names_anno117.<locale>.yaml`` は
``scripts/generate_items_anno117.py`` が assets.xml の ``CityNames`` から生成する．
"""

from __future__ import annotations

from functools import cache
from importlib import resources

import yaml

from .models import Locale

_DATA_PACKAGE = "anno_save_analyzer.data"


@cache
def _load(locale: Locale) -> dict[int, str]:
    try:
        raw = (resources.files(_DATA_PACKAGE) / f"city_names_anno117.{locale}.yaml").read_text(
            encoding="utf-8"
        )
    except (FileNotFoundError, ModuleNotFoundError):
        return {}
    parsed = yaml.safe_load(raw) or {}
    return {int(k): str(v).strip() for k, v in parsed.items()}


def lookup_city_name(guid: int, locale: Locale = "en") -> str | None:
    """``CityNameGuid`` から島名を引く．未登録なら ``None``．"""
    return _load(locale).get(guid)
