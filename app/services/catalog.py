"""Model catalog service: listing, upstream refresh alignment, probing, curation.

Platform-agnostic: outbound calls go through the injected HttpClient.
Timestamps are UTC ISO 8601 "Z" strings (models-api.md §3.4).
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from app.core.config import Config
from app.core.errors import (
    ModelNotFound,
    NotFound,
    SelectionInvalid,
    UpstreamKeysEmpty,
    UpstreamUnavailable,
)
from app.core.http_client import HttpClient
from app.repositories.base import Repository
from app.schemas.catalog import (
    CatalogModelVo,
    CatalogProbeAo,
    CatalogProbeVo,
    CatalogQueryAo,
    CatalogRefreshAo,
    CatalogRefreshVo,
    ModelTelemetryVo,
    ProbeStatus,
    SelectionSaveAo,
    SelectionVo,
)

log = logging.getLogger("nim-proxy")

TELEMETRY_WINDOW_DAYS = 7  # telemetry aggregation window (D3 §4.2, server-defined)
_PROBE_TIMEOUT_STATUS = "上游超时或网络错误"


def _now_z() -> str:
    """UTC ISO 8601 Z timestamp, always with microseconds.

    Fixed-width fractional seconds keep `last_seen_at < refreshed_at` (missing
    marker derivation, D3 §4.2) exact even for refreshes in the same second.
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def _translate_entries(data: list) -> tuple[list[dict], int]:
    """ACL translation of the upstream directory; entries without an id are dropped."""
    entries: list[dict] = []
    dropped = 0
    for item in data:
        if not isinstance(item, dict):
            dropped += 1
            continue
        model = item.get("id")
        if not isinstance(model, str) or not model.strip():
            dropped += 1
            continue
        created = item.get("created")
        entries.append(
            {
                "model": model,
                "owned_by": item.get("owned_by") if isinstance(item.get("owned_by"), str) else None,
                "upstream_created": created if isinstance(created, int) else None,
            }
        )
    return entries, dropped


def _probe_error_note(status: int) -> str:
    if status == 429:
        return "上游 429 限速"
    if status in (401, 403):
        return f"上游 {status} 密钥无效"
    return f"上游状态码 {status}"


class CatalogService:
    def __init__(self, repo: Repository, http: HttpClient, config: Config) -> None:
        self._repo = repo
        self._http = http
        self._config = config

    # ---- listing ----

    async def list_catalog(self, ao: CatalogQueryAo) -> list[CatalogModelVo]:
        rows = await self._repo.list_model_catalog(
            probe_status=ao.probe_status.value if ao.probe_status else None,
            selected=ao.selected,
            keyword=ao.keyword,
        )
        try:
            stats = await self._repo.model_telemetry_stats(TELEMETRY_WINDOW_DAYS)
        except Exception:  # noqa: BLE001 - telemetry is derived display data only
            log.exception("model telemetry aggregation failed; showing zeros")
            stats = {}
        return [
            CatalogModelVo(
                id=r["id"],
                model=r["model"],
                owned_by=r.get("owned_by"),
                upstream_created=r.get("upstream_created"),
                selected=bool(r["selected"]),
                probe_status=ProbeStatus(r["probe_status"]),
                probe_latency_ms=r.get("probe_latency_ms"),
                probed_at=r.get("probed_at"),
                probe_key_id=r.get("probe_key_id"),
                probe_key_label=r.get("probe_key_label"),
                probe_note=r.get("probe_note"),
                first_seen_at=r["first_seen_at"],
                last_seen_at=r["last_seen_at"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                telemetry=ModelTelemetryVo(
                    requests=int((stats.get(r["model"]) or {}).get("requests", 0)),
                    errors=int((stats.get(r["model"]) or {}).get("errors", 0)),
                    last_status=(stats.get(r["model"]) or {}).get("last_status"),
                    last_seen_at=(stats.get(r["model"]) or {}).get("last_seen_at"),
                ),
            )
            for r in rows
        ]

    # ---- refresh (F-1 / S-03-01) ----

    async def refresh_catalog(self, ao: CatalogRefreshAo) -> CatalogRefreshVo:
        key = await self._resolve_upstream_key(ao.upstream_key_id)
        url = self._config.upstream + "/v1/models"
        now = _now_z()
        resp = await self._fetch_directory(url, key)
        entries, dropped = _translate_entries(resp)
        if dropped:
            log.warning("upstream catalog: dropped %d invalid entries (missing id)", dropped)
        added, marked_missing = await self._repo.upsert_model_catalog(entries, now)
        total = len(
            await self._repo.list_model_catalog(probe_status=None, selected=None, keyword=None)
        )
        return CatalogRefreshVo(
            total=total,
            added=added,
            marked_missing=marked_missing,
            refreshed_at=now,
            upstream_key_id=key["id"],
        )

    async def _fetch_directory(self, url: str, key: dict) -> list:
        try:
            resp = await self._http.request(
                "GET",
                url,
                # The directory endpoint is public; the key is only a unified
                # outbound channel (models-api.md §4.2 / PRD F-1).
                headers={"authorization": f"Bearer {key['secret']}", "accept": "application/json"},
                content=None,
            )
        except Exception as exc:  # noqa: BLE001 - upstream failures become 503
            log.exception("upstream directory fetch failed")
            raise UpstreamUnavailable("上游目录拉取失败") from exc
        if not 200 <= resp.status < 300:
            raise UpstreamUnavailable(f"上游目录拉取失败（HTTP {resp.status}）")
        try:
            payload = json.loads(resp.content)
            data = payload["data"]
        except (ValueError, KeyError, TypeError) as exc:
            raise UpstreamUnavailable("上游目录响应格式非法") from exc
        if not isinstance(data, list):
            raise UpstreamUnavailable("上游目录响应格式非法")
        return data

    # ---- probe (F-2 / S-03-02) ----

    async def probe_model(self, entry_id: str, ao: CatalogProbeAo) -> CatalogProbeVo:
        entry = await self._repo.get_model_catalog(entry_id)
        if not entry:
            raise ModelNotFound("目录条目不存在")
        key = await self._resolve_upstream_key(ao.upstream_key_id)
        now = _now_z()
        status, latency_ms, note = await self._probe_upstream(entry["model"], key)
        overwrite = status is not ProbeStatus.probe_error
        await self._repo.record_probe(
            entry_id,
            {
                "probe_status": status.value,
                "probe_latency_ms": latency_ms,
                "probed_at": now,
                "probe_key_id": key["id"],
                "probe_note": note,
                "updated_at": now,
            },
            overwrite=overwrite,
        )
        updated = await self._repo.get_model_catalog(entry_id)
        return CatalogProbeVo(
            id=entry_id,
            model=entry["model"],
            probe_status=ProbeStatus(updated["probe_status"]),  # type: ignore[index]
            probe_latency_ms=updated.get("probe_latency_ms"),  # type: ignore[union-attr]
            probed_at=updated.get("probed_at"),  # type: ignore[union-attr]
            probe_key_id=updated.get("probe_key_id"),  # type: ignore[union-attr]
            probe_note=updated.get("probe_note"),  # type: ignore[union-attr]
        )

    async def _probe_upstream(
        self, model: str, key: dict
    ) -> tuple[ProbeStatus, int | None, str | None]:
        """One minimal chat request, timed; classifies per models-api.md §4.2."""
        url = self._config.upstream + "/v1/chat/completions"
        body = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1,  # minimal request to bound quota usage
                "stream": False,
            }
        ).encode("utf-8")
        t0 = time.perf_counter()
        try:
            resp = await self._http.request(
                "POST",
                url,
                headers={
                    "authorization": f"Bearer {key['secret']}",
                    "content-type": "application/json",
                },
                content=body,
            )
        except Exception:  # noqa: BLE001 - timeouts/network errors are probe_error, not HTTP errors
            log.exception("model probe request failed upstream")
            return ProbeStatus.probe_error, None, _PROBE_TIMEOUT_STATUS
        latency_ms = round((time.perf_counter() - t0) * 1000)
        if 200 <= resp.status < 300:
            return ProbeStatus.available, latency_ms, None
        if resp.status in (404, 410):
            return ProbeStatus.unavailable, None, f"上游状态码 {resp.status}"
        # 401/403/429 and other undetermined statuses: key/rate problem, not the model.
        return ProbeStatus.probe_error, None, _probe_error_note(resp.status)

    # ---- selection (F-3 / S-03-03) ----

    async def save_selection(self, ao: SelectionSaveAo) -> SelectionVo:
        unknown = []
        for mid in ao.ids:
            if not await self._repo.get_model_catalog(mid):
                unknown.append(mid)
        if unknown:
            # Whole-batch rejection; nothing is partially saved.
            raise SelectionInvalid(
                "精选集合含未知条目，整批拒绝",
                details=[{"field": "ids", "reason": "未知条目: " + ", ".join(unknown[:10])}],
            )
        now = _now_z()
        count = await self._repo.set_model_selection(list(ao.ids), now)
        return SelectionVo(selected_count=count, updated_at=now)

    # ---- curated read (OHS for Relay C-01-06) ----

    async def curated_models(self) -> list[dict]:
        return await self._repo.list_selected_models()

    async def count_curated(self) -> int:
        return await self._repo.count_selected_models()

    # ---- shared ----

    async def _resolve_upstream_key(self, requested_id: str | None) -> dict:
        if requested_id:
            key = await self._repo.get_upstream_key(requested_id)
            if not key:
                raise NotFound("上游密钥不存在")
            return key
        keys = await self._repo.list_enabled_upstream_keys()
        if not keys:
            raise UpstreamKeysEmpty("无启用的上游密钥")
        return keys[0]
