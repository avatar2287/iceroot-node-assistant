from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files


SUPPORTED = {"en", "ru"}


@lru_cache(maxsize=4)
def _catalog(language: str) -> dict[str, str]:
    language = language if language in SUPPORTED else "en"
    path = files("iceroot_assistant.locales").joinpath(f"{language}.json")
    return json.loads(path.read_text(encoding="utf-8"))


def tr(language: str, key: str, **values: object) -> str:
    catalog = _catalog(language)
    template = catalog.get(key) or _catalog("en").get(key) or key
    return template.format(**values)

