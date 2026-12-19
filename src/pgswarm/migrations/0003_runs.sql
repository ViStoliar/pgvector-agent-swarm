CREATE TABLE runs (
    id          TEXT PRIMARY KEY,
    question    TEXT NOT NULL,
    with_code   BOOLEAN NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',
    report      TEXT,
    error       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE run_events (
    id          SERIAL PRIMARY KEY,
    run_id      TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    agent       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    name        TEXT NOT NULL,
    detail      TEXT NOT NULL,
    start_ms    INT NOT NULL,
    duration_ms INT NOT NULL
);

CREATE INDEX run_events_run_id ON run_events (run_id);
REVOKE ALL ON runs, run_events FROM pgswarm_sandbox;
