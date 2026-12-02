-- Native PRIMARY machine snapshots share the existing FULL TX1/TX2/OMS transaction.
-- This table grants no send, recovery, absence or financial authority.
CREATE TABLE order_machine (
    dk TEXT PRIMARY KEY REFERENCES dispatch(dk),
    client_id TEXT NOT NULL UNIQUE,
    intent_id TEXT NOT NULL,
    book TEXT NOT NULL CHECK (book = 'LIVE'),
    venue_id TEXT NOT NULL,
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
    boot_id TEXT NOT NULL,
    baseline_json TEXT NOT NULL,
    baseline_hash TEXT NOT NULL CHECK (length(baseline_hash) = 64),
    baseline_financial_head TEXT NOT NULL CHECK (length(baseline_financial_head) = 64),
    reservation_id TEXT NOT NULL,
    current_json TEXT NOT NULL,
    current_hash TEXT NOT NULL CHECK (length(current_hash) = 64),
    stage TEXT NOT NULL CHECK (stage IN ('CREATED','CLAIMED','SIGNED','SETTLED')),
    original_horizon_mono_ns INTEGER NOT NULL CHECK (original_horizon_mono_ns >= 0),
    claim_mono_ns INTEGER CHECK (claim_mono_ns >= 0),
    claim_utc_ns INTEGER CHECK (claim_utc_ns >= 0),
    signed_ts_ms INTEGER CHECK (signed_ts_ms >= 0),
    horizon_mono_ns INTEGER CHECK (horizon_mono_ns >= 0),
    clock_json TEXT,
    financial_head TEXT NOT NULL CHECK (length(financial_head) = 64),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns >= 0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TRIGGER order_machine_identity_guard BEFORE UPDATE ON order_machine
WHEN NEW.dk IS NOT OLD.dk
    OR NEW.client_id IS NOT OLD.client_id
    OR NEW.intent_id IS NOT OLD.intent_id
    OR NEW.book IS NOT OLD.book
    OR NEW.venue_id IS NOT OLD.venue_id
    OR NEW.venue IS NOT OLD.venue
    OR NEW.symbol IS NOT OLD.symbol
    OR NEW.request_hash IS NOT OLD.request_hash
    OR NEW.boot_id IS NOT OLD.boot_id
    OR NEW.baseline_json IS NOT OLD.baseline_json
    OR NEW.baseline_hash IS NOT OLD.baseline_hash
    OR NEW.baseline_financial_head IS NOT OLD.baseline_financial_head
    OR NEW.reservation_id IS NOT OLD.reservation_id
    OR NEW.original_horizon_mono_ns IS NOT OLD.original_horizon_mono_ns
    OR NEW.clock_json IS NOT OLD.clock_json
    OR NEW.revision IS NOT OLD.revision + 1
    OR (OLD.claim_mono_ns IS NOT NULL AND NEW.claim_mono_ns IS NOT OLD.claim_mono_ns)
    OR (OLD.claim_utc_ns IS NOT NULL AND NEW.claim_utc_ns IS NOT OLD.claim_utc_ns)
    OR (OLD.signed_ts_ms IS NOT NULL AND NEW.signed_ts_ms IS NOT OLD.signed_ts_ms)
    OR (NEW.horizon_mono_ns IS NOT NULL AND NEW.horizon_mono_ns > NEW.original_horizon_mono_ns)
    OR (OLD.horizon_mono_ns IS NOT NULL AND (NEW.horizon_mono_ns IS NULL OR NEW.horizon_mono_ns > OLD.horizon_mono_ns))
    OR NOT (NEW.stage = OLD.stage
        OR (OLD.stage = 'CREATED' AND NEW.stage IN ('CLAIMED','SETTLED'))
        OR (OLD.stage = 'CLAIMED' AND NEW.stage IN ('SIGNED','SETTLED'))
        OR (OLD.stage = 'SIGNED' AND NEW.stage = 'SETTLED'))
BEGIN SELECT RAISE(ABORT,'order machine progression refused'); END;
CREATE TRIGGER order_machine_no_delete BEFORE DELETE ON order_machine
BEGIN SELECT RAISE(ABORT,'order machine is retained'); END;
