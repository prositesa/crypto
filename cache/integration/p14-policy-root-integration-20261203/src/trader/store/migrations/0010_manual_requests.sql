-- P17 request association only. No row grants paired, risk, send or recovery authority.
CREATE TABLE manual_request (
    request_id TEXT PRIMARY KEY,
    device_digest TEXT NOT NULL CHECK (length(device_digest) = 64),
    form_sha256 TEXT NOT NULL CHECK (length(form_sha256) = 64),
    request_sha256 TEXT NOT NULL CHECK (length(request_sha256) = 64),
    document_json TEXT NOT NULL,
    intent_id TEXT NOT NULL UNIQUE,
    deadline_mono_ns INTEGER NOT NULL CHECK (deadline_mono_ns >= 0),
    claimed_utc_ns INTEGER NOT NULL CHECK (claimed_utc_ns >= 0),
    state TEXT NOT NULL CHECK (state IN ('STARTED','COMPLETE','UNKNOWN')),
    result_json TEXT,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    CHECK ((state = 'STARTED') = (result_json IS NULL))
) STRICT;
CREATE INDEX manual_request_rate ON manual_request(claimed_utc_ns);
CREATE TRIGGER manual_request_identity BEFORE UPDATE ON manual_request
WHEN NEW.request_id IS NOT OLD.request_id
    OR NEW.device_digest IS NOT OLD.device_digest
    OR NEW.form_sha256 IS NOT OLD.form_sha256
    OR NEW.request_sha256 IS NOT OLD.request_sha256
    OR NEW.document_json IS NOT OLD.document_json
    OR NEW.intent_id IS NOT OLD.intent_id
    OR NEW.deadline_mono_ns IS NOT OLD.deadline_mono_ns
    OR NEW.claimed_utc_ns IS NOT OLD.claimed_utc_ns
    OR OLD.state <> 'STARTED'
    OR NEW.state = 'STARTED'
BEGIN SELECT RAISE(ABORT,'manual request progression refused'); END;
CREATE TRIGGER manual_request_retained BEFORE DELETE ON manual_request
BEGIN SELECT RAISE(ABORT,'manual request is retained'); END;
