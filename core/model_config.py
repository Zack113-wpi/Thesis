"""Typed view of config/models.yaml: which model, host and key variable each agent uses."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.config import load_yaml


class StructuredMode(StrEnum):
    json_schema = "json_schema"
    json_object = "json_object"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Provider(_Strict):
    base_url: str
    api_key_env: str
    structured_mode: StructuredMode


class Tier(_Strict):
    provider: str
    model: str
    params: dict[str, Any] = Field(default_factory=dict)


class AgentModel(_Strict):
    """Everything needed to call one agent's model."""

    base_url: str
    model: str
    api_key_env: str
    structured_mode: StructuredMode
    params: dict[str, Any] = Field(default_factory=dict)


class EmbeddingsConfig(_Strict):
    provider: str
    model: str
    batch_size: int = Field(ge=1)


class RequestConfig(_Strict):
    timeout_s: float = Field(gt=0)
    max_api_retries: int = Field(ge=0)


class Price(_Strict):
    input: float
    cached_input: float
    output: float


class ModelsConfig(_Strict):
    providers: dict[str, Provider]
    tiers: dict[str, Tier]
    agents: dict[str, str | AgentModel]
    embeddings: EmbeddingsConfig
    request: RequestConfig
    prices_usd_per_1m: dict[str, Price]

    @model_validator(mode="after")
    def _references_exist(self) -> "ModelsConfig":
        for name, tier in self.tiers.items():
            if tier.provider not in self.providers:
                raise ValueError(f"tier {name!r} uses unknown provider {tier.provider!r}")
        for agent, spec in self.agents.items():
            if isinstance(spec, str) and spec not in self.tiers:
                raise ValueError(f"agent {agent!r} uses unknown tier {spec!r}")
        if self.embeddings.provider not in self.providers:
            raise ValueError(f"embeddings use unknown provider {self.embeddings.provider!r}")
        return self

    def resolve(self, agent: str) -> AgentModel:
        if agent not in self.agents:
            raise KeyError(f"no model configured for agent {agent!r} in config/models.yaml")
        spec = self.agents[agent]
        if isinstance(spec, AgentModel):
            return spec
        tier = self.tiers[spec]
        provider = self.providers[tier.provider]
        return AgentModel(base_url=provider.base_url, model=tier.model, api_key_env=provider.api_key_env,
                          structured_mode=provider.structured_mode, params=tier.params)

    def embedding_provider(self) -> Provider:
        return self.providers[self.embeddings.provider]

    def price(self, model: str) -> Price | None:
        """Price for a model ID; a dated snapshot (gpt-x-2026-01-01) falls back to its base name."""
        if model in self.prices_usd_per_1m:
            return self.prices_usd_per_1m[model]
        matches = [name for name in self.prices_usd_per_1m if model.startswith(name + "-")]
        return self.prices_usd_per_1m[max(matches, key=len)] if matches else None


def load_models_config(path: str | Path = "models.yaml") -> ModelsConfig:
    return ModelsConfig.model_validate(load_yaml(path))
