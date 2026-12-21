"""Model catalog schemas (Ao = request input, Vo = response output)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

# Catalog entry ids are TEXT(32) uuid4().hex (stack convention, D3 §3.4).
HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class ProbeStatus(StrEnum):
    """probe_status enum (04-business-enum.md, models D3 定稿引用)."""

    unprobed = "unprobed"
    available = "available"
    unavailable = "unavailable"
    probe_error = "probe_error"


class CatalogQueryAo(BaseModel):
    """GET /api/v1/admin/models query filters (all optional, full-array listing)."""

    probe_status: ProbeStatus | None = None
    selected: bool | None = None
    keyword: str | None = Field(default=None, max_length=128)


class ModelTelemetryVo(BaseModel):
    """Derived (not stored) request aggregation per model, best effort."""

    requests: int = 0
    errors: int = 0
    last_status: int | None = None
    last_seen_at: str | None = None


class CatalogModelVo(BaseModel):
    id: str
    model: str
    owned_by: str | None = None
    upstream_created: int | None = None
    selected: bool
    probe_status: ProbeStatus
    probe_latency_ms: int | None = None
    probed_at: str | None = None
    probe_key_id: str | None = None
    probe_key_label: str | None = None
    probe_note: str | None = None
    first_seen_at: str
    last_seen_at: str
    created_at: str
    updated_at: str
    telemetry: ModelTelemetryVo


class CatalogRefreshAo(BaseModel):
    upstream_key_id: str | None = None  # 缺省取一把启用密钥


class CatalogRefreshVo(BaseModel):
    total: int
    added: int
    marked_missing: int
    refreshed_at: str
    upstream_key_id: str


class CatalogProbeAo(BaseModel):
    upstream_key_id: str | None = None  # 缺省取一把启用密钥


class CatalogProbeVo(BaseModel):
    id: str
    model: str
    probe_status: ProbeStatus
    probe_latency_ms: int | None = None
    probed_at: str | None = None
    probe_key_id: str | None = None
    probe_note: str | None = None


class SelectionSaveAo(BaseModel):
    """Full-set overwrite of the curated collection; empty list = clear (fallback)."""

    ids: list[HexId]

    @field_validator("ids")
    @classmethod
    def _no_duplicates(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("ids contains duplicate entries")
        return v


class SelectionVo(BaseModel):
    selected_count: int
    updated_at: str
