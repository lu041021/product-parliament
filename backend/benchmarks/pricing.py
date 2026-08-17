from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


class PricingConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ModelPricing:
    input_per_million: float
    output_per_million: float
    effective_date: str
    source: str


@dataclass(frozen=True)
class PricingConfig:
    currency: str
    models: dict[str, ModelPricing]


def load_pricing(path: Path) -> PricingConfig:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PricingConfigError(f"invalid pricing file: {path}") from exc
    if not isinstance(data, dict):
        raise PricingConfigError("pricing file must be a JSON object")
    currency = data.get("currency")
    raw_models = data.get("models")
    if not isinstance(currency, str) or not currency.strip():
        raise PricingConfigError("pricing currency must be a non-empty string")
    if not isinstance(raw_models, dict):
        raise PricingConfigError("pricing models must be an object")

    models: dict[str, ModelPricing] = {}
    for name, raw_price in raw_models.items():
        if not isinstance(name, str) or not name or not isinstance(raw_price, dict):
            raise PricingConfigError("each pricing model must have an object value")
        input_price = raw_price.get("input_per_million")
        output_price = raw_price.get("output_per_million")
        effective_date = raw_price.get("effective_date")
        source = raw_price.get("source")
        if not isinstance(input_price, (int, float)) or input_price < 0:
            raise PricingConfigError(f"model {name} input_per_million must be non-negative")
        if not isinstance(output_price, (int, float)) or output_price < 0:
            raise PricingConfigError(f"model {name} output_per_million must be non-negative")
        if not isinstance(effective_date, str) or not effective_date:
            raise PricingConfigError(f"model {name} effective_date must be non-empty")
        try:
            date.fromisoformat(effective_date)
        except ValueError as exc:
            raise PricingConfigError(f"model {name} effective_date must be YYYY-MM-DD") from exc
        if not isinstance(source, str) or not source.strip():
            raise PricingConfigError(f"model {name} source must be non-empty")
        models[name] = ModelPricing(float(input_price), float(output_price), effective_date, source)
    return PricingConfig(currency=currency, models=models)


def calculate_cost(
    pricing: PricingConfig | None,
    model: str | None,
    usage: dict[str, Any] | None,
) -> float | None:
    if pricing is None or not model or not isinstance(usage, dict):
        return None
    price = pricing.models.get(model)
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    if price is None or not isinstance(prompt_tokens, int) or not isinstance(completion_tokens, int):
        return None
    if prompt_tokens < 0 or completion_tokens < 0:
        return None
    return round((prompt_tokens * price.input_per_million + completion_tokens * price.output_per_million) / 1_000_000, 12)
