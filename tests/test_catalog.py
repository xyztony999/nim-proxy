"""Model catalog: refresh alignment, probing, selection, curated /v1/models + errors."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.core.config import Config
from app.core.errors import NotFound, SelectionInvalid, UpstreamKeysEmpty
from app.repositories.sqlite import SqliteRepository, open_database
from app.schemas.catalog import CatalogProbeAo, CatalogRefreshAo, SelectionSaveAo
from app.services.catalog import CatalogService
from tests.conftest import AUTH, FakeHttp

JSON = {"content-type": "application/json"}

M1 = {"id": "meta/llama-3.3-70b-instruct", "object": "model", "created": 1735689600, "owned_by": "nvidia"}
M2 = {"id": "google/gemma-3-27b-it", "object": "model", "created": 1735689600, "owned_by": "google"}
M3 = {"id": "qwen/qwen3-coder-480b"}  # missing owned_by/created → curated defaults

CHAT_OK = json.dumps({"choices": [{"message": {"role": "assistant", "content": "pong"}}]}).encode()


def directory(*models: object) -> bytes:
    """Upstream /v1/models payload builder (raw ACL source)."""
    return json.dumps({"object": "list", "data": list(models)}).encode()


def _by_model(rows: list[dict], model: str) -> dict:
    return next(r for r in rows if r["model"] == model)


def _run(coro):
    return asyncio.run(coro)


def _make_service() -> tuple[CatalogService, SqliteRepository, FakeHttp]:
    repo = SqliteRepository(open_database(":memory:"))
    _run(repo.migrate())
    _run(repo.seed_keys(["nvapi-" + "x" * 30], []))
    fake = FakeHttp()
    svc = CatalogService(repo, fake, Config(upstream="https://upstream.test"))
    return svc, repo, fake


# ---------------------------------------------------------------------------
# service layer: refresh alignment / probe snapshot / selection semantics
# ---------------------------------------------------------------------------


def test_service_refresh_alignment():
    svc, repo, fake = _make_service()
    fake.queue(200, JSON, directory(M1, M2))
    vo = _run(svc.refresh_catalog(CatalogRefreshAo()))
    assert (vo.total, vo.added, vo.marked_missing) == (2, 2, 0)
    assert vo.refreshed_at.endswith("Z")
    rows = {r["model"]: r for r in _run(repo.list_model_catalog())}
    assert rows[M1["id"]]["first_seen_at"] == vo.refreshed_at

    # second round: M2 disappears (kept, marked), M3 appears, M1 aligned
    fake.queue(200, JSON, directory(M1, M3))
    vo2 = _run(svc.refresh_catalog(CatalogRefreshAo()))
    assert (vo2.added, vo2.marked_missing, vo2.total) == (1, 1, 3)  # 目录不删除
    rows = {r["model"]: r for r in _run(repo.list_model_catalog())}
    assert rows[M2["id"]]["last_seen_at"] == vo.refreshed_at  # stale → 消失标记
    assert rows[M1["id"]]["last_seen_at"] == vo2.refreshed_at


def test_service_refresh_preserves_selection_and_probe():
    svc, repo, fake = _make_service()
    fake.queue(200, JSON, directory(M1))
    _run(svc.refresh_catalog(CatalogRefreshAo()))
    eid = _run(repo.list_model_catalog())[0]["id"]

    fake.queue(200, JSON, CHAT_OK)
    probe = _run(svc.probe_model(eid, CatalogProbeAo()))
    sel = _run(svc.save_selection(SelectionSaveAo(ids=[eid])))
    assert sel.selected_count == 1

    fake.queue(200, JSON, directory(M1, M2))
    _run(svc.refresh_catalog(CatalogRefreshAo()))
    rows = {r["model"]: r for r in _run(repo.list_model_catalog())}
    assert rows[M1["id"]]["selected"] == 1  # 勾选保留
    assert rows[M1["id"]]["probe_status"] == "available"  # 探测快照保留
    assert rows[M1["id"]]["probe_latency_ms"] == probe.probe_latency_ms


def test_service_probe_minimal_request_and_urls():
    svc, repo, fake = _make_service()
    fake.queue(200, JSON, directory(M1))
    _run(svc.refresh_catalog(CatalogRefreshAo()))
    eid = _run(repo.list_model_catalog())[0]["id"]

    fake.queue(200, JSON, CHAT_OK)
    _run(svc.probe_model(eid, CatalogProbeAo()))
    assert fake.calls[0]["url"] == "https://upstream.test/v1/models"
    assert fake.calls[1]["url"] == "https://upstream.test/v1/chat/completions"
    body = json.loads(fake.calls[1]["content"])
    assert body["model"] == M1["id"]
    assert body["max_tokens"] == 1  # minimal request, quota friendly
    assert body["stream"] is False


def test_service_probe_error_preserves_snapshot():
    svc, repo, fake = _make_service()
    fake.queue(200, JSON, directory(M1))
    _run(svc.refresh_catalog(CatalogRefreshAo()))
    eid = _run(repo.list_model_catalog())[0]["id"]

    fake.queue(200, JSON, CHAT_OK)
    ok = _run(svc.probe_model(eid, CatalogProbeAo()))
    assert ok.probe_status == "available"

    fake.queue(429, JSON, b"rate limited")
    err = _run(svc.probe_model(eid, CatalogProbeAo()))
    assert err.probe_status == "probe_error"
    assert err.probe_note == "上游 429 限速"
    assert err.probe_latency_ms == ok.probe_latency_ms  # 上次成功快照保留
    assert err.probed_at == ok.probed_at
    assert err.probe_key_id == ok.probe_key_id

    fake.queue(401, JSON, b"unauthorized")
    err = _run(svc.probe_model(eid, CatalogProbeAo()))
    assert err.probe_note == "上游 401 密钥无效"

    fake.fail_next(RuntimeError("network gone"))
    err = _run(svc.probe_model(eid, CatalogProbeAo()))
    assert err.probe_status == "probe_error"
    assert err.probe_note == "上游超时或网络错误"

    fake.queue(404, JSON, b"gone")
    gone = _run(svc.probe_model(eid, CatalogProbeAo()))
    assert gone.probe_status == "unavailable"
    assert gone.probe_note == "上游状态码 404"
    assert gone.probe_latency_ms is None and gone.probed_at is not None


def test_service_probe_key_resolution_errors():
    repo = SqliteRepository(open_database(":memory:"))
    _run(repo.migrate())
    _run(repo.seed_keys([], []))  # no upstream keys at all
    svc = CatalogService(repo, FakeHttp(), Config(upstream="https://upstream.test"))
    _run(repo.upsert_model_catalog([{"model": M1["id"], "owned_by": None, "upstream_created": None}], "2026-01-01T00:00:00Z"))
    eid = _run(repo.list_model_catalog())[0]["id"]

    with pytest.raises(UpstreamKeysEmpty):
        _run(svc.refresh_catalog(CatalogRefreshAo()))
    with pytest.raises(UpstreamKeysEmpty):
        _run(svc.probe_model(eid, CatalogProbeAo()))
    with pytest.raises(NotFound):
        _run(svc.probe_model(eid, CatalogProbeAo(upstream_key_id="f" * 32)))


def test_service_selection_whole_batch_and_curated_read():
    svc, repo, fake = _make_service()
    fake.queue(200, JSON, directory(M1, M2))
    _run(svc.refresh_catalog(CatalogRefreshAo()))
    rows = {r["model"]: r for r in _run(repo.list_model_catalog())}

    with pytest.raises(SelectionInvalid):
        _run(svc.save_selection(SelectionSaveAo(ids=[rows[M1["id"]]["id"], "0" * 32])))
    assert _run(repo.count_selected_models()) == 0  # 整批拒绝，不部分保存

    sel = _run(svc.save_selection(SelectionSaveAo(ids=[rows[M2["id"]]["id"], rows[M1["id"]]["id"]])))
    assert sel.selected_count == 2
    curated = _run(svc.curated_models())
    assert [c["model"] for c in curated] == sorted([M1["id"], M2["id"]])  # model 升序
    assert _run(svc.count_curated()) == 2

    _run(svc.save_selection(SelectionSaveAo(ids=[])))  # 空集合=清空（回退语义）
    assert _run(svc.count_curated()) == 0


# ---------------------------------------------------------------------------
# API layer: full chain + error paths
# ---------------------------------------------------------------------------


def test_admin_models_requires_token(client):
    assert client.get("/api/v1/admin/models").status_code == 401
    assert client.post("/api/v1/admin/models/refresh").status_code == 401
    assert client.post(f"/api/v1/admin/models/{'a' * 32}/probe").status_code == 401
    assert client.put("/api/v1/admin/models/selection", json={"ids": []}).status_code == 401


def test_catalog_full_chain(relay_client):
    c = relay_client
    fake = c.fake
    kid = c.get("/api/v1/admin/upstream-keys", headers=AUTH).json()[0]["id"]

    # refresh (explicit empty body → default key)
    fake.queue(200, JSON, directory(M1, M2, M3))
    r = c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert (body["total"], body["added"], body["marked_missing"]) == (3, 3, 0)
    assert body["upstream_key_id"] == kid
    assert body["refreshed_at"].endswith("Z")

    # listing with derived fields
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()
    assert len(listed) == 3
    e1 = _by_model(listed, M1["id"])
    assert e1["probe_status"] == "unprobed"
    assert e1["selected"] is False
    assert e1["probe_key_label"] is None
    assert e1["telemetry"] == {"requests": 0, "errors": 0, "last_status": None, "last_seen_at": None}

    # filters
    got = c.get("/api/v1/admin/models", params={"keyword": "gemma"}, headers=AUTH).json()
    assert [x["model"] for x in got] == [M2["id"]]
    assert len(c.get("/api/v1/admin/models", params={"probe_status": "unprobed"}, headers=AUTH).json()) == 3
    assert c.get("/api/v1/admin/models", params={"selected": "true"}, headers=AUTH).json() == []

    # probe → available; probe_key_label joined from upstream key
    fake.queue(200, JSON, CHAT_OK)
    r = c.post(f"/api/v1/admin/models/{e1['id']}/probe", json={}, headers=AUTH)
    assert r.status_code == 200
    probe = r.json()
    assert probe["probe_status"] == "available"
    assert probe["probe_key_id"] == kid
    assert probe["probed_at"].endswith("Z")
    assert probe["probe_latency_ms"] >= 0
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()
    assert _by_model(listed, M1["id"])["probe_key_label"] == "upstream-1"

    # selection → curated /v1/models (built locally, no upstream call)
    e2 = _by_model(listed, M2["id"])
    e3 = _by_model(listed, M3["id"])
    fake.calls.clear()
    r = c.put(
        "/api/v1/admin/models/selection",
        json={"ids": [e1["id"], e2["id"], e3["id"]]},
        headers=AUTH,
    )
    assert r.status_code == 200 and r.json()["selected_count"] == 3
    r = c.get("/v1/models", headers={"Authorization": "Bearer sk-client"})
    assert r.status_code == 200
    payload = r.json()
    assert payload["object"] == "list"
    ids = [d["id"] for d in payload["data"]]
    assert ids == sorted(ids)  # model 升序
    assert all(d["object"] == "model" for d in payload["data"])
    item1 = next(d for d in payload["data"] if d["id"] == M1["id"])
    assert item1["created"] == 1735689600 and item1["owned_by"] == "nvidia"
    item3 = next(d for d in payload["data"] if d["id"] == M3["id"])
    assert item3 == {"id": M3["id"], "object": "model", "created": 0, "owned_by": "nvidia"}
    assert fake.calls == []  # 精选应答不触上游

    # refresh preserves selection + probe; M2 kept but marked missing this round
    fake.queue(200, JSON, directory(M1, M3))
    r = c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    body = r.json()
    assert (body["added"], body["marked_missing"], body["total"]) == (0, 1, 3)
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()
    after = _by_model(listed, M1["id"])
    assert after["selected"] is True
    assert after["probe_status"] == "available" and after["probe_latency_ms"] is not None

    # clear selection → fallback passthrough (upstream bytes verbatim)
    r = c.put("/api/v1/admin/models/selection", json={"ids": []}, headers=AUTH)
    assert r.json()["selected_count"] == 0
    upstream_dir = directory(M1, M2, M3)
    fake.queue(200, JSON, upstream_dir)
    r = c.get("/v1/models", headers={"Authorization": "Bearer sk-client"})
    assert r.status_code == 200
    assert r.content == upstream_dir  # 原样透传


def test_refresh_drops_invalid_entries(relay_client):
    fake = relay_client.fake
    fake.queue(200, JSON, directory(M1, {"owned_by": "no-id"}, "junk", None))
    r = relay_client.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    assert r.status_code == 200
    assert r.json()["added"] == 1  # 非法条目丢弃不判失败
    listed = relay_client.get("/api/v1/admin/models", headers=AUTH).json()
    assert [x["model"] for x in listed] == [M1["id"]]


def test_refresh_upstream_failure_keeps_catalog(relay_client):
    c, fake = relay_client, relay_client.fake
    fake.queue(200, JSON, directory(M1))
    assert c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH).status_code == 200
    before = c.get("/api/v1/admin/models", headers=AUTH).json()

    fake.queue(500, JSON, b"boom")
    r = c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "upstream_unavailable"

    fake.queue(200, JSON, b"not-json")  # 响应非法
    assert c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH).status_code == 503

    fake.queue(200, JSON, b'{"object":"list"}')  # 缺 data
    assert c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH).status_code == 503

    after = c.get("/api/v1/admin/models", headers=AUTH).json()  # 台账不动
    assert [x["last_seen_at"] for x in after] == [x["last_seen_at"] for x in before]


def test_refresh_empty_key_pool(make_app):
    # Isolated app (its own tmp db): no upstream keys seeded at all.
    from fastapi.testclient import TestClient

    app = make_app(nvidia="")
    with TestClient(app) as c:
        r = c.post("/api/v1/admin/models/refresh", headers=AUTH)  # no body at all
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "upstream_keys_empty"
        # entry existence is checked before key resolution (contract order)
        r = c.post(f"/api/v1/admin/models/{'a' * 32}/probe", headers=AUTH)
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "model_not_found"


def test_refresh_explicit_unknown_key(relay_client):
    r = relay_client.post(
        "/api/v1/admin/models/refresh", json={"upstream_key_id": "f" * 32}, headers=AUTH
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_probe_error_paths(relay_client):
    c = relay_client
    r = c.post(f"/api/v1/admin/models/{'a' * 32}/probe", json={}, headers=AUTH)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "model_not_found"
    r = c.post("/api/v1/admin/models/not-a-uuid/probe", json={}, headers=AUTH)
    assert r.status_code == 404  # unknown path id → model_not_found per contract
    assert r.json()["error"]["code"] == "model_not_found"


def test_selection_error_paths(relay_client):
    c, fake = relay_client, relay_client.fake
    fake.queue(200, JSON, directory(M1, M2))
    c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()
    e1 = _by_model(listed, M1["id"])

    assert c.put("/api/v1/admin/models/selection", json={"ids": ["xyz"]}, headers=AUTH).status_code == 422
    r = c.put("/api/v1/admin/models/selection", json={"ids": [e1["id"], e1["id"]]}, headers=AUTH)
    assert r.status_code == 422  # duplicates rejected by validation
    r = c.put(
        "/api/v1/admin/models/selection",
        json={"ids": [_by_model(listed, M2["id"])["id"], "0" * 32]},
        headers=AUTH,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "selection_invalid_model"
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()  # 整批拒绝
    assert _by_model(listed, M1["id"])["selected"] is False
    assert _by_model(listed, M2["id"])["selected"] is False


def test_v1_models_enforced_auth(relay_client):
    c, fake = relay_client, relay_client.fake
    r = c.get("/v1/models")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
    r = c.get("/v1/models", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401
    # correct key + empty selection → passthrough fallback
    upstream_dir = directory(M1)
    fake.queue(200, JSON, upstream_dir)
    r = c.get("/v1/models", headers={"Authorization": "Bearer sk-client"})
    assert r.status_code == 200 and r.content == upstream_dir


def test_v1_models_fail_open_on_storage_error(relay_client):
    c, fake = relay_client, relay_client.fake

    async def boom():
        raise RuntimeError("db gone")

    c.app.state.repo.list_selected_models = boom  # type: ignore[method-assign]
    upstream_dir = directory(M1)
    fake.queue(200, JSON, upstream_dir)
    r = c.get("/v1/models", headers={"Authorization": "Bearer sk-client"})
    assert r.status_code == 200  # fail-open → 回退透传
    assert r.content == upstream_dir


def test_models_telemetry_derived_from_request_log(relay_client):
    c, fake = relay_client, relay_client.fake
    fake.queue(200, JSON, directory(M1))
    c.post("/api/v1/admin/models/refresh", json={}, headers=AUTH)
    fake.queue(200, JSON, b'{"choices":[],"usage":{"prompt_tokens":1,"completion_tokens":1}}')
    r = c.post(
        "/v1/chat/completions",
        json={"model": M1["id"], "stream": False},
        headers={"Authorization": "Bearer sk-client"},
    )
    assert r.status_code == 200
    listed = c.get("/api/v1/admin/models", headers=AUTH).json()
    t = _by_model(listed, M1["id"])["telemetry"]
    assert t["requests"] == 1
    assert t["errors"] == 0
    assert t["last_status"] == 200
    assert t["last_seen_at"] is not None
