-- E4 forward core migration: native dispatch/order progression guards.
-- The original 0001/0003 scripts and existing data are retained byte for byte.
-- TX2's CREATED->SENT CAS is the only duplicate-send fence, so no writer (typed or raw
-- SQL) may re-arm a dispatch, rebind its request or regress an order (PLAN section 5).
CREATE TRIGGER "dispatch_progression_guard" BEFORE UPDATE ON "dispatch"
WHEN NEW.dk IS NOT OLD.dk
    OR NEW.client_id IS NOT OLD.client_id
    OR NEW.intent_id IS NOT OLD.intent_id
    OR NEW.purpose IS NOT OLD.purpose
    OR NEW.attempt IS NOT OLD.attempt
    OR NEW.slice IS NOT OLD.slice
    OR NEW.book IS NOT OLD.book
    OR NEW.venue_id IS NOT OLD.venue_id
    OR NEW.venue IS NOT OLD.venue
    OR NEW.symbol IS NOT OLD.symbol
    OR NEW.family IS NOT OLD.family
    OR NEW.kind IS NOT OLD.kind
    OR NEW.side IS NOT OLD.side
    OR NEW.qty IS NOT OLD.qty
    OR NEW.reduce_only IS NOT OLD.reduce_only
    OR NEW.origin IS NOT OLD.origin
    OR NEW.trade_id IS NOT OLD.trade_id
    OR NEW.safety_exit IS NOT OLD.safety_exit
    OR NEW.canonical_request IS NOT OLD.canonical_request
    OR NEW.request_hash IS NOT OLD.request_hash
    OR NEW.sign_ts_ms IS NOT OLD.sign_ts_ms
    OR NEW.sign_ts IS NOT OLD.sign_ts
    OR NEW.recv_window_ms IS NOT OLD.recv_window_ms
    OR NEW.horizon_local_ns IS NOT OLD.horizon_local_ns
    OR NEW.journal_source IS NOT OLD.journal_source
    OR NEW.gate_request_sha256 IS NOT OLD.gate_request_sha256
    OR NEW.tx2_boot_id IS NOT OLD.tx2_boot_id
    OR NEW.record_json IS NOT OLD.record_json
    OR NEW.reserved_utc_ns IS NOT OLD.reserved_utc_ns
    OR NEW.revision IS NOT OLD.revision + 1
    OR NOT (
        NEW.state = OLD.state
        OR (OLD.state = 'CREATED' AND NEW.state IN ('SENT', 'NOT_SENT'))
        OR (OLD.state = 'SENT' AND NEW.state = 'OUTCOME')
    )
    OR (NEW.state = 'SENT' AND NEW.sent_utc_ns IS NULL)
    OR (OLD.sent_utc_ns IS NOT NULL AND NEW.sent_utc_ns IS NOT OLD.sent_utc_ns)
BEGIN
    SELECT RAISE(ABORT,'dispatch progression refused');
END;

-- Order identity is immutable, CREATED is entered only by insert, a terminal state other
-- than ABSENT never changes (only O18 leaves ABSENT) and cum_qty never decreases. The
-- REAL comparison rounds monotonically, so it never refuses a non-decreasing exact text.
CREATE TRIGGER "order_progression_guard" BEFORE UPDATE ON "order"
WHEN NEW.client_id IS NOT OLD.client_id
    OR NEW.intent_id IS NOT OLD.intent_id
    OR NEW.kind IS NOT OLD.kind
    OR NEW.side IS NOT OLD.side
    OR NEW.reduce_only IS NOT OLD.reduce_only
    OR NEW.origin IS NOT OLD.origin
    OR NEW.purpose IS NOT OLD.purpose
    OR NEW.attempt IS NOT OLD.attempt
    OR NEW.book IS NOT OLD.book
    OR NEW.venue_id IS NOT OLD.venue_id
    OR NEW.venue IS NOT OLD.venue
    OR NEW.symbol IS NOT OLD.symbol
    OR NEW.family IS NOT OLD.family
    OR NEW.journal_source IS NOT OLD.journal_source
    OR NEW.revision IS NOT OLD.revision + 1
    OR (NEW.state = 'CREATED' AND OLD.state <> 'CREATED')
    OR (OLD.state IN ('FILLED', 'CANCELED', 'EXPIRED', 'REJECTED') AND NEW.state IS NOT OLD.state)
    OR CAST(NEW.cum_qty AS REAL) < CAST(OLD.cum_qty AS REAL)
BEGIN
    SELECT RAISE(ABORT,'order progression refused');
END;
