-- 003_model_catalog.sql — models 模型目录与精选（服务器 SQLite 与 Workers D1 共用）
-- 主键 TEXT(32) uuid4().hex；时间 ISO 8601 UTC 文本（Z 格式）。

CREATE TABLE IF NOT EXISTS np_model_catalog (
    id                TEXT PRIMARY KEY,
    model             TEXT NOT NULL,
    owned_by          TEXT,
    upstream_created  INTEGER,
    selected          INTEGER NOT NULL DEFAULT 0,
    probe_status      TEXT NOT NULL DEFAULT 'unprobed',
    probe_latency_ms  INTEGER,
    probed_at         TEXT,
    probe_key_id      TEXT(32),
    probe_note        TEXT,
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_model_catalog_model ON np_model_catalog (model);
CREATE INDEX IF NOT EXISTS idx_model_catalog_selected ON np_model_catalog (selected);
