-- D1 migration 003 (Workers target). Mirrors app/repositories/migrations/003_model_catalog.sql
-- minus schema_migrations (D1 tracks applied migrations itself).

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
