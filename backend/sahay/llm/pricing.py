"""Model defaults and approximate token pricing loaded from packaged YAML."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from typing import Any

import yaml


@lru_cache(maxsize=1)
def model_config() -> dict[str, Any]:
    resource = files("sahay.llm").joinpath("models.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict):
        raise ValueError("invalid model pricing configuration")
    if data.get("default_model") not in data["models"]:
        raise ValueError("default model must have an explicit price")
    for name, price in data["models"].items():
        if set(price) != {"input_usd_per_million", "output_usd_per_million"}:
            raise ValueError(f"model {name!r} must define input and output prices")
        if any(not isinstance(value, (int, float)) or value < 0 for value in price.values()):
            raise ValueError(f"model {name!r} has an invalid price")
    return data


def model_default(provider: str, tier: str) -> str:
    return str(model_config()["defaults"][provider][tier])


def local_model_default() -> str:
    return str(model_config()["defaults"]["local"])
