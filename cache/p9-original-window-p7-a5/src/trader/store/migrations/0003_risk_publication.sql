-- E4/E11 forward core migration: complete native financial publication history.
-- The original core/paper scripts and existing data are retained byte for byte.
CREATE TABLE "risk_publication" (
    seq INTEGER PRIMARY KEY CHECK (seq > 0),
    book TEXT NOT NULL CHECK (book = 'LIVE'),
    snapshot_json TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL UNIQUE CHECK (length(snapshot_sha256) = 64),
    previous_snapshot_sha256 TEXT CHECK (previous_snapshot_sha256 IS NULL OR length(previous_snapshot_sha256) = 64),
    risk_head TEXT NOT NULL CHECK (length(risk_head) = 64),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns >= 0)
) STRICT;
CREATE TRIGGER risk_publication_no_update BEFORE UPDATE ON risk_publication
BEGIN SELECT RAISE(ABORT, 'risk_publication is append-only'); END;
CREATE TRIGGER risk_publication_no_delete BEFORE DELETE ON risk_publication
BEGIN SELECT RAISE(ABORT, 'risk_publication is append-only'); END;
