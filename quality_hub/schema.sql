PRAGMA user_version = 1;

CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('operator', 'engineer'))
);

CREATE TABLE incidents (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
    note TEXT NOT NULL CHECK (length(note) BETWEEN 1 AND 2000),
    area TEXT NOT NULL CHECK (area IN ('rolling', 'coating', 'inspection', 'utilities', 'data')),
    asset TEXT NOT NULL CHECK (length(asset) BETWEEN 1 AND 40),
    batch TEXT NOT NULL CHECK (length(batch) BETWEEN 1 AND 40),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high')),
    team TEXT CHECK (team IN ('quality', 'maintenance', 'data', 'operations')),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'investigating', 'resolved', 'closed')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    source TEXT NOT NULL CHECK (source IN ('manual', 'inspection')),
    source_digest TEXT UNIQUE,
    source_payload TEXT,
    suggestion_json TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    CHECK ((source = 'manual' AND source_digest IS NULL AND source_payload IS NULL)
        OR (source = 'inspection' AND source_digest IS NOT NULL AND source_payload IS NOT NULL)),
    CHECK ((status IN ('open', 'investigating') AND resolved_at IS NULL)
        OR (status IN ('resolved', 'closed') AND resolved_at IS NOT NULL)),
    CHECK (status = 'open' OR team IS NOT NULL)
);
CREATE INDEX incident_queue ON incidents(status, priority, id);
CREATE INDEX incident_team ON incidents(team, status);

CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK (kind IN ('created', 'assigned', 'transition')),
    old_value TEXT,
    new_value TEXT NOT NULL,
    note TEXT NOT NULL,
    at TEXT NOT NULL,
    incident_version INTEGER NOT NULL CHECK (incident_version >= 1),
    UNIQUE (incident_id, incident_version)
);
CREATE INDEX event_history ON events(incident_id, id);
CREATE TRIGGER events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
