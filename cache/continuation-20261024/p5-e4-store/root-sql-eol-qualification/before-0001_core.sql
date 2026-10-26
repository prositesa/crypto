-- Phase5E4: numbered, STRICT, per-file atomic history; no authority restoration.

CREATE TABLE "schema_migrations" (
    version INTEGER NOT NULL CHECK (version>=0),
    name TEXT NOT NULL UNIQUE,
    checksum TEXT NOT NULL CHECK (length(checksum)=64 AND checksum NOT GLOB '*[^0-9a-f]*'),
    schema_sha256 TEXT NOT NULL CHECK (length(schema_sha256)=64 AND schema_sha256 NOT GLOB '*[^0-9a-f]*'),
    applied_utc_ns INTEGER NOT NULL CHECK (applied_utc_ns>=0),
    PRIMARY KEY(version)
) STRICT;

CREATE TRIGGER "schema_migrations_no_delete" BEFORE DELETE ON "schema_migrations" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "schema_migrations_no_update" BEFORE UPDATE ON "schema_migrations" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "audit_log" (
    seq INTEGER PRIMARY KEY CHECK(seq>=1),
    database_name TEXT NOT NULL CHECK (database_name IN ('core.db','paper.db')),
    book TEXT CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    ts_ns INTEGER NOT NULL CHECK (ts_ns=ts_utc_ns),
    actor TEXT NOT NULL,
    component TEXT NOT NULL,
    user TEXT,
    ai_provider TEXT,
    ai_model TEXT,
    action TEXT NOT NULL,
    input_ref TEXT,
    decision TEXT,
    risk_result TEXT,
    execution_result TEXT,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL CHECK (length(payload_hash)=64 AND payload_hash NOT GLOB '*[^0-9a-f]*'),
    prev_hash TEXT NOT NULL CHECK (length(prev_hash)=64 AND prev_hash NOT GLOB '*[^0-9a-f]*'),
    row_hash TEXT NOT NULL UNIQUE CHECK(length(row_hash)=64 AND row_hash NOT GLOB '*[^0-9a-f]*'),
    risk_record_hash TEXT UNIQUE CHECK(risk_record_hash IS NULL OR (length(risk_record_hash)=64 AND risk_record_hash NOT GLOB '*[^0-9a-f]*'))
) STRICT;

CREATE TRIGGER "audit_log_no_delete" BEFORE DELETE ON "audit_log" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "audit_log_no_update" BEFORE UPDATE ON "audit_log" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "event_outbox" (
    seq INTEGER PRIMARY KEY CHECK(seq>=1),
    event_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    book TEXT CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT,
    symbol TEXT,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL CHECK (length(payload_hash)=64 AND payload_hash NOT GLOB '*[^0-9a-f]*'),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "event_outbox_no_delete" BEFORE DELETE ON "event_outbox" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "event_outbox_no_update" BEFORE UPDATE ON "event_outbox" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "event_cursor" (
    consumer TEXT PRIMARY KEY,
    last_seq INTEGER NOT NULL CHECK (last_seq>=0),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "event_cursor_no_delete" BEFORE DELETE ON "event_cursor" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "audit_anchor" (
    anchor_id TEXT PRIMARY KEY,
    database_name TEXT NOT NULL CHECK (database_name IN ('core.db','paper.db')),
    anchored_seq INTEGER NOT NULL CHECK (anchored_seq>=0),
    anchored_hash TEXT NOT NULL CHECK (length(anchored_hash)=64 AND anchored_hash NOT GLOB '*[^0-9a-f]*'),
    file_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL CHECK (length(file_sha256)=64 AND file_sha256 NOT GLOB '*[^0-9a-f]*'),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(database_name,anchored_seq)
) STRICT;

CREATE TRIGGER "audit_anchor_no_delete" BEFORE DELETE ON "audit_anchor" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "audit_anchor_no_update" BEFORE UPDATE ON "audit_anchor" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "trade_intent" (
    intent_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    reference_symbol TEXT NOT NULL,
    origin TEXT NOT NULL,
    action TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('RECEIVED','REJECTED','APPROVED','DISPATCHED','COMPLETED','FAILED','EXPIRED')),
    strategy_version_id TEXT NOT NULL,
    decision_id TEXT,
    trade_ref TEXT NOT NULL,
    target_ref TEXT NOT NULL,
    trigger_ref TEXT NOT NULL,
    leg INTEGER NOT NULL CHECK (leg>=0),
    order_kind TEXT,
    entry_price TEXT CHECK (entry_price IS NULL OR (typeof(entry_price)='text' AND length(entry_price) BETWEEN 1 AND 1024
        AND entry_price NOT GLOB '*[^0-9.-]*' AND entry_price NOT IN ('-','-0')
        AND instr(substr(entry_price,2),'-')=0 AND entry_price NOT LIKE '%.%.%'
        AND (instr(entry_price,'.')=0 OR (substr(entry_price,-1) NOT IN ('0','.')))
        AND (entry_price='0' OR entry_price GLOB '[1-9]*' OR entry_price GLOB '-[1-9]*'
             OR entry_price GLOB '0.[0-9]*' OR entry_price GLOB '-0.[0-9]*'))),
    time_in_force TEXT,
    sizing_json TEXT,
    reduce_fraction TEXT CHECK (reduce_fraction IS NULL OR (typeof(reduce_fraction)='text' AND length(reduce_fraction) BETWEEN 1 AND 1024
        AND reduce_fraction NOT GLOB '*[^0-9.-]*' AND reduce_fraction NOT IN ('-','-0')
        AND instr(substr(reduce_fraction,2),'-')=0 AND reduce_fraction NOT LIKE '%.%.%'
        AND (instr(reduce_fraction,'.')=0 OR (substr(reduce_fraction,-1) NOT IN ('0','.')))
        AND (reduce_fraction='0' OR reduce_fraction GLOB '[1-9]*' OR reduce_fraction GLOB '-[1-9]*'
             OR reduce_fraction GLOB '0.[0-9]*' OR reduce_fraction GLOB '-0.[0-9]*'))),
    leverage_request TEXT CHECK (leverage_request IS NULL OR (typeof(leverage_request)='text' AND length(leverage_request) BETWEEN 1 AND 1024
        AND leverage_request NOT GLOB '*[^0-9.-]*' AND leverage_request NOT IN ('-','-0')
        AND instr(substr(leverage_request,2),'-')=0 AND leverage_request NOT LIKE '%.%.%'
        AND (instr(leverage_request,'.')=0 OR (substr(leverage_request,-1) NOT IN ('0','.')))
        AND (leverage_request='0' OR leverage_request GLOB '[1-9]*' OR leverage_request GLOB '-[1-9]*'
             OR leverage_request GLOB '0.[0-9]*' OR leverage_request GLOB '-0.[0-9]*'))),
    margin_type_pref TEXT,
    protection_json TEXT,
    invalidation_price TEXT CHECK (invalidation_price IS NULL OR (typeof(invalidation_price)='text' AND length(invalidation_price) BETWEEN 1 AND 1024
        AND invalidation_price NOT GLOB '*[^0-9.-]*' AND invalidation_price NOT IN ('-','-0')
        AND instr(substr(invalidation_price,2),'-')=0 AND invalidation_price NOT LIKE '%.%.%'
        AND (instr(invalidation_price,'.')=0 OR (substr(invalidation_price,-1) NOT IN ('0','.')))
        AND (invalidation_price='0' OR invalidation_price GLOB '[1-9]*' OR invalidation_price GLOB '-[1-9]*'
             OR invalidation_price GLOB '0.[0-9]*' OR invalidation_price GLOB '-0.[0-9]*'))),
    timeframe TEXT,
    raw_confidence TEXT CHECK (raw_confidence IS NULL OR (typeof(raw_confidence)='text' AND length(raw_confidence) BETWEEN 1 AND 1024
        AND raw_confidence NOT GLOB '*[^0-9.-]*' AND raw_confidence NOT IN ('-','-0')
        AND instr(substr(raw_confidence,2),'-')=0 AND raw_confidence NOT LIKE '%.%.%'
        AND (instr(raw_confidence,'.')=0 OR (substr(raw_confidence,-1) NOT IN ('0','.')))
        AND (raw_confidence='0' OR raw_confidence GLOB '[1-9]*' OR raw_confidence GLOB '-[1-9]*'
             OR raw_confidence GLOB '0.[0-9]*' OR raw_confidence GLOB '-0.[0-9]*'))),
    risk_reward TEXT CHECK (risk_reward IS NULL OR (typeof(risk_reward)='text' AND length(risk_reward) BETWEEN 1 AND 1024
        AND risk_reward NOT GLOB '*[^0-9.-]*' AND risk_reward NOT IN ('-','-0')
        AND instr(substr(risk_reward,2),'-')=0 AND risk_reward NOT LIKE '%.%.%'
        AND (instr(risk_reward,'.')=0 OR (substr(risk_reward,-1) NOT IN ('0','.')))
        AND (risk_reward='0' OR risk_reward GLOB '[1-9]*' OR risk_reward GLOB '-[1-9]*'
             OR risk_reward GLOB '0.[0-9]*' OR risk_reward GLOB '-0.[0-9]*'))),
    expected_value_r TEXT CHECK (expected_value_r IS NULL OR (typeof(expected_value_r)='text' AND length(expected_value_r) BETWEEN 1 AND 1024
        AND expected_value_r NOT GLOB '*[^0-9.-]*' AND expected_value_r NOT IN ('-','-0')
        AND instr(substr(expected_value_r,2),'-')=0 AND expected_value_r NOT LIKE '%.%.%'
        AND (instr(expected_value_r,'.')=0 OR (substr(expected_value_r,-1) NOT IN ('0','.')))
        AND (expected_value_r='0' OR expected_value_r GLOB '[1-9]*' OR expected_value_r GLOB '-[1-9]*'
             OR expected_value_r GLOB '0.[0-9]*' OR expected_value_r GLOB '-0.[0-9]*'))),
    evidence_refs_json TEXT NOT NULL,
    authority_ref TEXT,
    authority_kind TEXT,
    authority_valid_until_utc_ns INTEGER CHECK (authority_valid_until_utc_ns>=0),
    authority_scope_json TEXT,
    opportunity_id TEXT,
    created_utc_ns INTEGER NOT NULL CHECK (created_utc_ns>=0),
    content_hash TEXT NOT NULL CHECK (length(content_hash)=64 AND content_hash NOT GLOB '*[^0-9a-f]*'),
    intent_json TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "trade_intent_no_delete" BEFORE DELETE ON "trade_intent" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "dispatch" (
    dk TEXT PRIMARY KEY,
    client_id TEXT UNIQUE,
    intent_id TEXT NOT NULL,
    purpose TEXT NOT NULL,
    attempt INTEGER NOT NULL CHECK (attempt>=0),
    slice INTEGER NOT NULL CHECK (slice>=0),
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    family TEXT NOT NULL CHECK (family IN ('CRYPTO_PERPETUAL','QUARTERLY_DELIVERY','TRADIFI_PERPETUAL','COIN_M_PERPETUAL','COIN_M_DELIVERY','UNKNOWN')),
    kind TEXT CHECK (kind IN ('ORDER','ALGO')),
    side TEXT,
    qty TEXT CHECK (qty IS NULL OR (typeof(qty)='text' AND length(qty) BETWEEN 1 AND 1024
        AND qty NOT GLOB '*[^0-9.-]*' AND qty NOT IN ('-','-0')
        AND instr(substr(qty,2),'-')=0 AND qty NOT LIKE '%.%.%'
        AND (instr(qty,'.')=0 OR (substr(qty,-1) NOT IN ('0','.')))
        AND (qty='0' OR qty GLOB '[1-9]*' OR qty GLOB '-[1-9]*'
             OR qty GLOB '0.[0-9]*' OR qty GLOB '-0.[0-9]*'))),
    reduce_only INTEGER NOT NULL CHECK (reduce_only IN (0,1)),
    origin TEXT NOT NULL,
    trade_id TEXT,
    safety_exit INTEGER NOT NULL CHECK (safety_exit IN (0,1)),
    canonical_request TEXT NOT NULL,
    request_hash TEXT NOT NULL CHECK (length(request_hash)=64 AND request_hash NOT GLOB '*[^0-9a-f]*'),
    sign_ts_ms INTEGER CHECK (sign_ts_ms>=0),
    sign_ts INTEGER CHECK (sign_ts IS NULL OR sign_ts=sign_ts_ms),
    recv_window_ms INTEGER NOT NULL CHECK (recv_window_ms>=0),
    horizon_local_ns INTEGER NOT NULL CHECK (horizon_local_ns>=0),
    state TEXT NOT NULL CHECK (state IN ('CREATED','SENT','NOT_SENT','OUTCOME')),
    outcome_class TEXT,
    exchange_id TEXT,
    journal_source TEXT NOT NULL CHECK (journal_source IN ('DB','EMERGENCY','VOLATILE')),
    gate_request_sha256 TEXT NOT NULL CHECK (length(gate_request_sha256)=64 AND gate_request_sha256 NOT GLOB '*[^0-9a-f]*'),
    tx2_boot_id TEXT NOT NULL,
    record_json TEXT NOT NULL,
    reserved_utc_ns INTEGER NOT NULL CHECK (reserved_utc_ns>=0),
    sent_utc_ns INTEGER CHECK (sent_utc_ns>=0),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "dispatch_no_delete" BEFORE DELETE ON "dispatch" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "order" (
    client_id TEXT PRIMARY KEY,
    intent_id TEXT NOT NULL,
    order_id TEXT,
    algo_id TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('ORDER','ALGO')),
    side TEXT CHECK (side IN ('BUY','SELL')),
    type TEXT,
    tif TEXT,
    qty TEXT CHECK (qty IS NULL OR (typeof(qty)='text' AND length(qty) BETWEEN 1 AND 1024
        AND qty NOT GLOB '*[^0-9.-]*' AND qty NOT IN ('-','-0')
        AND instr(substr(qty,2),'-')=0 AND qty NOT LIKE '%.%.%'
        AND (instr(qty,'.')=0 OR (substr(qty,-1) NOT IN ('0','.')))
        AND (qty='0' OR qty GLOB '[1-9]*' OR qty GLOB '-[1-9]*'
             OR qty GLOB '0.[0-9]*' OR qty GLOB '-0.[0-9]*'))),
    price TEXT CHECK (price IS NULL OR (typeof(price)='text' AND length(price) BETWEEN 1 AND 1024
        AND price NOT GLOB '*[^0-9.-]*' AND price NOT IN ('-','-0')
        AND instr(substr(price,2),'-')=0 AND price NOT LIKE '%.%.%'
        AND (instr(price,'.')=0 OR (substr(price,-1) NOT IN ('0','.')))
        AND (price='0' OR price GLOB '[1-9]*' OR price GLOB '-[1-9]*'
             OR price GLOB '0.[0-9]*' OR price GLOB '-0.[0-9]*'))),
    trigger TEXT CHECK (trigger IS NULL OR (typeof(trigger)='text' AND length(trigger) BETWEEN 1 AND 1024
        AND trigger NOT GLOB '*[^0-9.-]*' AND trigger NOT IN ('-','-0')
        AND instr(substr(trigger,2),'-')=0 AND trigger NOT LIKE '%.%.%'
        AND (instr(trigger,'.')=0 OR (substr(trigger,-1) NOT IN ('0','.')))
        AND (trigger='0' OR trigger GLOB '[1-9]*' OR trigger GLOB '-[1-9]*'
             OR trigger GLOB '0.[0-9]*' OR trigger GLOB '-0.[0-9]*'))),
    reduce_only INTEGER NOT NULL CHECK (reduce_only IN (0,1)),
    close_position INTEGER CHECK (close_position IN (0,1)),
    state TEXT NOT NULL CHECK (state IN ('CREATED','SENT','ACKED','PARTIALLY_FILLED','FILLED','CANCELED','EXPIRED','REJECTED','UNKNOWN','ABSENT','ACCEPTED_PENDING','TRIGGERED')),
    pending_op TEXT NOT NULL CHECK (pending_op IN ('NONE','CANCEL')),
    cum_qty TEXT NOT NULL CHECK (typeof(cum_qty)='text' AND length(cum_qty) BETWEEN 1 AND 1024
        AND cum_qty NOT GLOB '*[^0-9.-]*' AND cum_qty NOT IN ('-','-0')
        AND instr(substr(cum_qty,2),'-')=0 AND cum_qty NOT LIKE '%.%.%'
        AND (instr(cum_qty,'.')=0 OR (substr(cum_qty,-1) NOT IN ('0','.')))
        AND (cum_qty='0' OR cum_qty GLOB '[1-9]*' OR cum_qty GLOB '-[1-9]*'
             OR cum_qty GLOB '0.[0-9]*' OR cum_qty GLOB '-0.[0-9]*')),
    avg_price TEXT CHECK (avg_price IS NULL OR (typeof(avg_price)='text' AND length(avg_price) BETWEEN 1 AND 1024
        AND avg_price NOT GLOB '*[^0-9.-]*' AND avg_price NOT IN ('-','-0')
        AND instr(substr(avg_price,2),'-')=0 AND avg_price NOT LIKE '%.%.%'
        AND (instr(avg_price,'.')=0 OR (substr(avg_price,-1) NOT IN ('0','.')))
        AND (avg_price='0' OR avg_price GLOB '[1-9]*' OR avg_price GLOB '-[1-9]*'
             OR avg_price GLOB '0.[0-9]*' OR avg_price GLOB '-0.[0-9]*'))),
    terminal_unfilled_qty TEXT CHECK (terminal_unfilled_qty IS NULL OR (typeof(terminal_unfilled_qty)='text' AND length(terminal_unfilled_qty) BETWEEN 1 AND 1024
        AND terminal_unfilled_qty NOT GLOB '*[^0-9.-]*' AND terminal_unfilled_qty NOT IN ('-','-0')
        AND instr(substr(terminal_unfilled_qty,2),'-')=0 AND terminal_unfilled_qty NOT LIKE '%.%.%'
        AND (instr(terminal_unfilled_qty,'.')=0 OR (substr(terminal_unfilled_qty,-1) NOT IN ('0','.')))
        AND (terminal_unfilled_qty='0' OR terminal_unfilled_qty GLOB '[1-9]*' OR terminal_unfilled_qty GLOB '-[1-9]*'
             OR terminal_unfilled_qty GLOB '0.[0-9]*' OR terminal_unfilled_qty GLOB '-0.[0-9]*'))),
    er TEXT,
    last_source TEXT CHECK (last_source IN ('R','S','Q','L','T')),
    last_exchange_T INTEGER CHECK (last_exchange_T>=0),
    origin TEXT NOT NULL CHECK (origin IN ('AI','MANUAL','SYSTEM')),
    purpose TEXT NOT NULL,
    attempt INTEGER NOT NULL CHECK (attempt>=0),
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    family TEXT NOT NULL CHECK (family IN ('CRYPTO_PERPETUAL','QUARTERLY_DELIVERY','TRADIFI_PERPETUAL','COIN_M_PERPETUAL','COIN_M_DELIVERY','UNKNOWN')),
    margin_asset TEXT,
    limit_set_hash TEXT CHECK (length(limit_set_hash)=64 AND limit_set_hash NOT GLOB '*[^0-9a-f]*'),
    verdict_id TEXT CHECK (length(verdict_id)=64 AND verdict_id NOT GLOB '*[^0-9a-f]*'),
    reservation_id TEXT,
    strategy_version_id TEXT,
    decision_id TEXT,
    live_stage TEXT CHECK (live_stage IN ('CONTROLLED','FULL')),
    journal_source TEXT NOT NULL CHECK (journal_source IN ('DB','EMERGENCY','VOLATILE')),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "order_no_delete" BEFORE DELETE ON "order" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "order_event" (
    event_id TEXT PRIMARY KEY,
    dispatch_key TEXT,
    client_id TEXT,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    source TEXT,
    event_kind TEXT NOT NULL,
    exchange_T INTEGER CHECK (exchange_T>=0),
    evidence_json TEXT NOT NULL,
    evidence_hash TEXT NOT NULL CHECK (length(evidence_hash)=64 AND evidence_hash NOT GLOB '*[^0-9a-f]*'),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "order_event_no_delete" BEFORE DELETE ON "order_event" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "order_event_no_update" BEFORE UPDATE ON "order_event" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "fill" (
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    client_id TEXT,
    trade_ref TEXT,
    side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
    qty TEXT NOT NULL CHECK (typeof(qty)='text' AND length(qty) BETWEEN 1 AND 1024
        AND qty NOT GLOB '*[^0-9.-]*' AND qty NOT IN ('-','-0')
        AND instr(substr(qty,2),'-')=0 AND qty NOT LIKE '%.%.%'
        AND (instr(qty,'.')=0 OR (substr(qty,-1) NOT IN ('0','.')))
        AND (qty='0' OR qty GLOB '[1-9]*' OR qty GLOB '-[1-9]*'
             OR qty GLOB '0.[0-9]*' OR qty GLOB '-0.[0-9]*') AND qty NOT LIKE '-%' AND qty<>'0'),
    price TEXT NOT NULL CHECK (typeof(price)='text' AND length(price) BETWEEN 1 AND 1024
        AND price NOT GLOB '*[^0-9.-]*' AND price NOT IN ('-','-0')
        AND instr(substr(price,2),'-')=0 AND price NOT LIKE '%.%.%'
        AND (instr(price,'.')=0 OR (substr(price,-1) NOT IN ('0','.')))
        AND (price='0' OR price GLOB '[1-9]*' OR price GLOB '-[1-9]*'
             OR price GLOB '0.[0-9]*' OR price GLOB '-0.[0-9]*') AND price NOT LIKE '-%' AND price<>'0'),
    commission TEXT CHECK (commission IS NULL OR (typeof(commission)='text' AND length(commission) BETWEEN 1 AND 1024
        AND commission NOT GLOB '*[^0-9.-]*' AND commission NOT IN ('-','-0')
        AND instr(substr(commission,2),'-')=0 AND commission NOT LIKE '%.%.%'
        AND (instr(commission,'.')=0 OR (substr(commission,-1) NOT IN ('0','.')))
        AND (commission='0' OR commission GLOB '[1-9]*' OR commission GLOB '-[1-9]*'
             OR commission GLOB '0.[0-9]*' OR commission GLOB '-0.[0-9]*'))),
    commission_asset TEXT,
    realized_pnl TEXT CHECK (realized_pnl IS NULL OR (typeof(realized_pnl)='text' AND length(realized_pnl) BETWEEN 1 AND 1024
        AND realized_pnl NOT GLOB '*[^0-9.-]*' AND realized_pnl NOT IN ('-','-0')
        AND instr(substr(realized_pnl,2),'-')=0 AND realized_pnl NOT LIKE '%.%.%'
        AND (instr(realized_pnl,'.')=0 OR (substr(realized_pnl,-1) NOT IN ('0','.')))
        AND (realized_pnl='0' OR realized_pnl GLOB '[1-9]*' OR realized_pnl GLOB '-[1-9]*'
             OR realized_pnl GLOB '0.[0-9]*' OR realized_pnl GLOB '-0.[0-9]*'))),
    event_time_ms INTEGER NOT NULL CHECK (event_time_ms>=0),
    ownership TEXT NOT NULL CHECK (ownership IN ('OWN','FOREIGN','EXCHANGE_LIQUIDATION','EXCHANGE_ADL','EXCHANGE_SETTLEMENT')),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(venue_id,venue,symbol,trade_id)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "fill_no_delete" BEFORE DELETE ON "fill" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "fill_no_update" BEFORE UPDATE ON "fill" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "protection_check" (
    check_id TEXT PRIMARY KEY,
    trade_id TEXT,
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    stop_client_id TEXT,
    stop_order_id TEXT,
    required_qty TEXT NOT NULL CHECK (typeof(required_qty)='text' AND length(required_qty) BETWEEN 1 AND 1024
        AND required_qty NOT GLOB '*[^0-9.-]*' AND required_qty NOT IN ('-','-0')
        AND instr(substr(required_qty,2),'-')=0 AND required_qty NOT LIKE '%.%.%'
        AND (instr(required_qty,'.')=0 OR (substr(required_qty,-1) NOT IN ('0','.')))
        AND (required_qty='0' OR required_qty GLOB '[1-9]*' OR required_qty GLOB '-[1-9]*'
             OR required_qty GLOB '0.[0-9]*' OR required_qty GLOB '-0.[0-9]*')),
    covered_qty TEXT NOT NULL CHECK (typeof(covered_qty)='text' AND length(covered_qty) BETWEEN 1 AND 1024
        AND covered_qty NOT GLOB '*[^0-9.-]*' AND covered_qty NOT IN ('-','-0')
        AND instr(substr(covered_qty,2),'-')=0 AND covered_qty NOT LIKE '%.%.%'
        AND (instr(covered_qty,'.')=0 OR (substr(covered_qty,-1) NOT IN ('0','.')))
        AND (covered_qty='0' OR covered_qty GLOB '[1-9]*' OR covered_qty GLOB '-[1-9]*'
             OR covered_qty GLOB '0.[0-9]*' OR covered_qty GLOB '-0.[0-9]*')),
    declared_stop TEXT CHECK (declared_stop IS NULL OR (typeof(declared_stop)='text' AND length(declared_stop) BETWEEN 1 AND 1024
        AND declared_stop NOT GLOB '*[^0-9.-]*' AND declared_stop NOT IN ('-','-0')
        AND instr(substr(declared_stop,2),'-')=0 AND declared_stop NOT LIKE '%.%.%'
        AND (instr(declared_stop,'.')=0 OR (substr(declared_stop,-1) NOT IN ('0','.')))
        AND (declared_stop='0' OR declared_stop GLOB '[1-9]*' OR declared_stop GLOB '-[1-9]*'
             OR declared_stop GLOB '0.[0-9]*' OR declared_stop GLOB '-0.[0-9]*'))),
    observed_stop TEXT CHECK (observed_stop IS NULL OR (typeof(observed_stop)='text' AND length(observed_stop) BETWEEN 1 AND 1024
        AND observed_stop NOT GLOB '*[^0-9.-]*' AND observed_stop NOT IN ('-','-0')
        AND instr(substr(observed_stop,2),'-')=0 AND observed_stop NOT LIKE '%.%.%'
        AND (instr(observed_stop,'.')=0 OR (substr(observed_stop,-1) NOT IN ('0','.')))
        AND (observed_stop='0' OR observed_stop GLOB '[1-9]*' OR observed_stop GLOB '-[1-9]*'
             OR observed_stop GLOB '0.[0-9]*' OR observed_stop GLOB '-0.[0-9]*'))),
    verified INTEGER NOT NULL CHECK (verified IN (0,1)),
    reason TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "protection_check_no_delete" BEFORE DELETE ON "protection_check" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "protection_check_no_update" BEFORE UPDATE ON "protection_check" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "guard_job" (
    job_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    trade_id TEXT,
    state TEXT NOT NULL,
    quantity TEXT CHECK (quantity IS NULL OR (typeof(quantity)='text' AND length(quantity) BETWEEN 1 AND 1024
        AND quantity NOT GLOB '*[^0-9.-]*' AND quantity NOT IN ('-','-0')
        AND instr(substr(quantity,2),'-')=0 AND quantity NOT LIKE '%.%.%'
        AND (instr(quantity,'.')=0 OR (substr(quantity,-1) NOT IN ('0','.')))
        AND (quantity='0' OR quantity GLOB '[1-9]*' OR quantity GLOB '-[1-9]*'
             OR quantity GLOB '0.[0-9]*' OR quantity GLOB '-0.[0-9]*'))),
    deadline_utc_ns INTEGER NOT NULL CHECK (deadline_utc_ns>=0),
    reason TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "guard_job_no_delete" BEFORE DELETE ON "guard_job" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "position" (
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    family TEXT NOT NULL CHECK (family IN ('CRYPTO_PERPETUAL','QUARTERLY_DELIVERY','TRADIFI_PERPETUAL','COIN_M_PERPETUAL','COIN_M_DELIVERY','UNKNOWN')),
    signed_qty TEXT NOT NULL CHECK (typeof(signed_qty)='text' AND length(signed_qty) BETWEEN 1 AND 1024
        AND signed_qty NOT GLOB '*[^0-9.-]*' AND signed_qty NOT IN ('-','-0')
        AND instr(substr(signed_qty,2),'-')=0 AND signed_qty NOT LIKE '%.%.%'
        AND (instr(signed_qty,'.')=0 OR (substr(signed_qty,-1) NOT IN ('0','.')))
        AND (signed_qty='0' OR signed_qty GLOB '[1-9]*' OR signed_qty GLOB '-[1-9]*'
             OR signed_qty GLOB '0.[0-9]*' OR signed_qty GLOB '-0.[0-9]*')),
    qty_unit TEXT NOT NULL,
    entry_price TEXT CHECK (entry_price IS NULL OR (typeof(entry_price)='text' AND length(entry_price) BETWEEN 1 AND 1024
        AND entry_price NOT GLOB '*[^0-9.-]*' AND entry_price NOT IN ('-','-0')
        AND instr(substr(entry_price,2),'-')=0 AND entry_price NOT LIKE '%.%.%'
        AND (instr(entry_price,'.')=0 OR (substr(entry_price,-1) NOT IN ('0','.')))
        AND (entry_price='0' OR entry_price GLOB '[1-9]*' OR entry_price GLOB '-[1-9]*'
             OR entry_price GLOB '0.[0-9]*' OR entry_price GLOB '-0.[0-9]*'))),
    mark_price TEXT CHECK (mark_price IS NULL OR (typeof(mark_price)='text' AND length(mark_price) BETWEEN 1 AND 1024
        AND mark_price NOT GLOB '*[^0-9.-]*' AND mark_price NOT IN ('-','-0')
        AND instr(substr(mark_price,2),'-')=0 AND mark_price NOT LIKE '%.%.%'
        AND (instr(mark_price,'.')=0 OR (substr(mark_price,-1) NOT IN ('0','.')))
        AND (mark_price='0' OR mark_price GLOB '[1-9]*' OR mark_price GLOB '-[1-9]*'
             OR mark_price GLOB '0.[0-9]*' OR mark_price GLOB '-0.[0-9]*'))),
    liquidation_price TEXT CHECK (liquidation_price IS NULL OR (typeof(liquidation_price)='text' AND length(liquidation_price) BETWEEN 1 AND 1024
        AND liquidation_price NOT GLOB '*[^0-9.-]*' AND liquidation_price NOT IN ('-','-0')
        AND instr(substr(liquidation_price,2),'-')=0 AND liquidation_price NOT LIKE '%.%.%'
        AND (instr(liquidation_price,'.')=0 OR (substr(liquidation_price,-1) NOT IN ('0','.')))
        AND (liquidation_price='0' OR liquidation_price GLOB '[1-9]*' OR liquidation_price GLOB '-[1-9]*'
             OR liquidation_price GLOB '0.[0-9]*' OR liquidation_price GLOB '-0.[0-9]*'))),
    leverage TEXT CHECK (leverage IS NULL OR (typeof(leverage)='text' AND length(leverage) BETWEEN 1 AND 1024
        AND leverage NOT GLOB '*[^0-9.-]*' AND leverage NOT IN ('-','-0')
        AND instr(substr(leverage,2),'-')=0 AND leverage NOT LIKE '%.%.%'
        AND (instr(leverage,'.')=0 OR (substr(leverage,-1) NOT IN ('0','.')))
        AND (leverage='0' OR leverage GLOB '[1-9]*' OR leverage GLOB '-[1-9]*'
             OR leverage GLOB '0.[0-9]*' OR leverage GLOB '-0.[0-9]*'))),
    margin_type TEXT NOT NULL,
    margin_asset TEXT NOT NULL,
    unrealized_pnl TEXT CHECK (unrealized_pnl IS NULL OR (typeof(unrealized_pnl)='text' AND length(unrealized_pnl) BETWEEN 1 AND 1024
        AND unrealized_pnl NOT GLOB '*[^0-9.-]*' AND unrealized_pnl NOT IN ('-','-0')
        AND instr(substr(unrealized_pnl,2),'-')=0 AND unrealized_pnl NOT LIKE '%.%.%'
        AND (instr(unrealized_pnl,'.')=0 OR (substr(unrealized_pnl,-1) NOT IN ('0','.')))
        AND (unrealized_pnl='0' OR unrealized_pnl GLOB '[1-9]*' OR unrealized_pnl GLOB '-[1-9]*'
             OR unrealized_pnl GLOB '0.[0-9]*' OR unrealized_pnl GLOB '-0.[0-9]*'))),
    update_time_ms INTEGER CHECK (update_time_ms>=0),
    owned_trade_id TEXT,
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(book,venue_id,venue,symbol)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "position_no_delete" BEFORE DELETE ON "position" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "trade" (
    trade_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('LONG','SHORT')),
    family TEXT NOT NULL CHECK (family IN ('CRYPTO_PERPETUAL','QUARTERLY_DELIVERY','TRADIFI_PERPETUAL','COIN_M_PERPETUAL','COIN_M_DELIVERY','UNKNOWN')),
    opened_qty TEXT NOT NULL CHECK (typeof(opened_qty)='text' AND length(opened_qty) BETWEEN 1 AND 1024
        AND opened_qty NOT GLOB '*[^0-9.-]*' AND opened_qty NOT IN ('-','-0')
        AND instr(substr(opened_qty,2),'-')=0 AND opened_qty NOT LIKE '%.%.%'
        AND (instr(opened_qty,'.')=0 OR (substr(opened_qty,-1) NOT IN ('0','.')))
        AND (opened_qty='0' OR opened_qty GLOB '[1-9]*' OR opened_qty GLOB '-[1-9]*'
             OR opened_qty GLOB '0.[0-9]*' OR opened_qty GLOB '-0.[0-9]*')),
    closed_qty TEXT NOT NULL CHECK (typeof(closed_qty)='text' AND length(closed_qty) BETWEEN 1 AND 1024
        AND closed_qty NOT GLOB '*[^0-9.-]*' AND closed_qty NOT IN ('-','-0')
        AND instr(substr(closed_qty,2),'-')=0 AND closed_qty NOT LIKE '%.%.%'
        AND (instr(closed_qty,'.')=0 OR (substr(closed_qty,-1) NOT IN ('0','.')))
        AND (closed_qty='0' OR closed_qty GLOB '[1-9]*' OR closed_qty GLOB '-[1-9]*'
             OR closed_qty GLOB '0.[0-9]*' OR closed_qty GLOB '-0.[0-9]*')),
    entry_price TEXT CHECK (entry_price IS NULL OR (typeof(entry_price)='text' AND length(entry_price) BETWEEN 1 AND 1024
        AND entry_price NOT GLOB '*[^0-9.-]*' AND entry_price NOT IN ('-','-0')
        AND instr(substr(entry_price,2),'-')=0 AND entry_price NOT LIKE '%.%.%'
        AND (instr(entry_price,'.')=0 OR (substr(entry_price,-1) NOT IN ('0','.')))
        AND (entry_price='0' OR entry_price GLOB '[1-9]*' OR entry_price GLOB '-[1-9]*'
             OR entry_price GLOB '0.[0-9]*' OR entry_price GLOB '-0.[0-9]*'))),
    exit_price TEXT CHECK (exit_price IS NULL OR (typeof(exit_price)='text' AND length(exit_price) BETWEEN 1 AND 1024
        AND exit_price NOT GLOB '*[^0-9.-]*' AND exit_price NOT IN ('-','-0')
        AND instr(substr(exit_price,2),'-')=0 AND exit_price NOT LIKE '%.%.%'
        AND (instr(exit_price,'.')=0 OR (substr(exit_price,-1) NOT IN ('0','.')))
        AND (exit_price='0' OR exit_price GLOB '[1-9]*' OR exit_price GLOB '-[1-9]*'
             OR exit_price GLOB '0.[0-9]*' OR exit_price GLOB '-0.[0-9]*'))),
    realized_pnl TEXT CHECK (realized_pnl IS NULL OR (typeof(realized_pnl)='text' AND length(realized_pnl) BETWEEN 1 AND 1024
        AND realized_pnl NOT GLOB '*[^0-9.-]*' AND realized_pnl NOT IN ('-','-0')
        AND instr(substr(realized_pnl,2),'-')=0 AND realized_pnl NOT LIKE '%.%.%'
        AND (instr(realized_pnl,'.')=0 OR (substr(realized_pnl,-1) NOT IN ('0','.')))
        AND (realized_pnl='0' OR realized_pnl GLOB '[1-9]*' OR realized_pnl GLOB '-[1-9]*'
             OR realized_pnl GLOB '0.[0-9]*' OR realized_pnl GLOB '-0.[0-9]*'))),
    fees TEXT CHECK (fees IS NULL OR (typeof(fees)='text' AND length(fees) BETWEEN 1 AND 1024
        AND fees NOT GLOB '*[^0-9.-]*' AND fees NOT IN ('-','-0')
        AND instr(substr(fees,2),'-')=0 AND fees NOT LIKE '%.%.%'
        AND (instr(fees,'.')=0 OR (substr(fees,-1) NOT IN ('0','.')))
        AND (fees='0' OR fees GLOB '[1-9]*' OR fees GLOB '-[1-9]*'
             OR fees GLOB '0.[0-9]*' OR fees GLOB '-0.[0-9]*'))),
    funding TEXT CHECK (funding IS NULL OR (typeof(funding)='text' AND length(funding) BETWEEN 1 AND 1024
        AND funding NOT GLOB '*[^0-9.-]*' AND funding NOT IN ('-','-0')
        AND instr(substr(funding,2),'-')=0 AND funding NOT LIKE '%.%.%'
        AND (instr(funding,'.')=0 OR (substr(funding,-1) NOT IN ('0','.')))
        AND (funding='0' OR funding GLOB '[1-9]*' OR funding GLOB '-[1-9]*'
             OR funding GLOB '0.[0-9]*' OR funding GLOB '-0.[0-9]*'))),
    margin_asset TEXT NOT NULL,
    state TEXT NOT NULL,
    opened_utc_ns INTEGER NOT NULL CHECK (opened_utc_ns>=0),
    closed_utc_ns INTEGER CHECK (closed_utc_ns>=0),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "trade_no_delete" BEFORE DELETE ON "trade" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "trade_leg" (
    leg_id TEXT PRIMARY KEY,
    trade_id TEXT NOT NULL REFERENCES trade(trade_id),
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    client_id TEXT,
    kind TEXT NOT NULL,
    qty TEXT NOT NULL CHECK (typeof(qty)='text' AND length(qty) BETWEEN 1 AND 1024
        AND qty NOT GLOB '*[^0-9.-]*' AND qty NOT IN ('-','-0')
        AND instr(substr(qty,2),'-')=0 AND qty NOT LIKE '%.%.%'
        AND (instr(qty,'.')=0 OR (substr(qty,-1) NOT IN ('0','.')))
        AND (qty='0' OR qty GLOB '[1-9]*' OR qty GLOB '-[1-9]*'
             OR qty GLOB '0.[0-9]*' OR qty GLOB '-0.[0-9]*')),
    price TEXT CHECK (price IS NULL OR (typeof(price)='text' AND length(price) BETWEEN 1 AND 1024
        AND price NOT GLOB '*[^0-9.-]*' AND price NOT IN ('-','-0')
        AND instr(substr(price,2),'-')=0 AND price NOT LIKE '%.%.%'
        AND (instr(price,'.')=0 OR (substr(price,-1) NOT IN ('0','.')))
        AND (price='0' OR price GLOB '[1-9]*' OR price GLOB '-[1-9]*'
             OR price GLOB '0.[0-9]*' OR price GLOB '-0.[0-9]*'))),
    fee TEXT CHECK (fee IS NULL OR (typeof(fee)='text' AND length(fee) BETWEEN 1 AND 1024
        AND fee NOT GLOB '*[^0-9.-]*' AND fee NOT IN ('-','-0')
        AND instr(substr(fee,2),'-')=0 AND fee NOT LIKE '%.%.%'
        AND (instr(fee,'.')=0 OR (substr(fee,-1) NOT IN ('0','.')))
        AND (fee='0' OR fee GLOB '[1-9]*' OR fee GLOB '-[1-9]*'
             OR fee GLOB '0.[0-9]*' OR fee GLOB '-0.[0-9]*'))),
    fee_asset TEXT,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "trade_leg_no_delete" BEFORE DELETE ON "trade_leg" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "trade_leg_no_update" BEFORE UPDATE ON "trade_leg" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "account_snapshot" (
    snapshot_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    margin_asset TEXT NOT NULL,
    wallet_balance TEXT NOT NULL CHECK (typeof(wallet_balance)='text' AND length(wallet_balance) BETWEEN 1 AND 1024
        AND wallet_balance NOT GLOB '*[^0-9.-]*' AND wallet_balance NOT IN ('-','-0')
        AND instr(substr(wallet_balance,2),'-')=0 AND wallet_balance NOT LIKE '%.%.%'
        AND (instr(wallet_balance,'.')=0 OR (substr(wallet_balance,-1) NOT IN ('0','.')))
        AND (wallet_balance='0' OR wallet_balance GLOB '[1-9]*' OR wallet_balance GLOB '-[1-9]*'
             OR wallet_balance GLOB '0.[0-9]*' OR wallet_balance GLOB '-0.[0-9]*')),
    available_balance TEXT CHECK (available_balance IS NULL OR (typeof(available_balance)='text' AND length(available_balance) BETWEEN 1 AND 1024
        AND available_balance NOT GLOB '*[^0-9.-]*' AND available_balance NOT IN ('-','-0')
        AND instr(substr(available_balance,2),'-')=0 AND available_balance NOT LIKE '%.%.%'
        AND (instr(available_balance,'.')=0 OR (substr(available_balance,-1) NOT IN ('0','.')))
        AND (available_balance='0' OR available_balance GLOB '[1-9]*' OR available_balance GLOB '-[1-9]*'
             OR available_balance GLOB '0.[0-9]*' OR available_balance GLOB '-0.[0-9]*'))),
    unrealized_pnl TEXT CHECK (unrealized_pnl IS NULL OR (typeof(unrealized_pnl)='text' AND length(unrealized_pnl) BETWEEN 1 AND 1024
        AND unrealized_pnl NOT GLOB '*[^0-9.-]*' AND unrealized_pnl NOT IN ('-','-0')
        AND instr(substr(unrealized_pnl,2),'-')=0 AND unrealized_pnl NOT LIKE '%.%.%'
        AND (instr(unrealized_pnl,'.')=0 OR (substr(unrealized_pnl,-1) NOT IN ('0','.')))
        AND (unrealized_pnl='0' OR unrealized_pnl GLOB '[1-9]*' OR unrealized_pnl GLOB '-[1-9]*'
             OR unrealized_pnl GLOB '0.[0-9]*' OR unrealized_pnl GLOB '-0.[0-9]*'))),
    maker_fee TEXT CHECK (maker_fee IS NULL OR (typeof(maker_fee)='text' AND length(maker_fee) BETWEEN 1 AND 1024
        AND maker_fee NOT GLOB '*[^0-9.-]*' AND maker_fee NOT IN ('-','-0')
        AND instr(substr(maker_fee,2),'-')=0 AND maker_fee NOT LIKE '%.%.%'
        AND (instr(maker_fee,'.')=0 OR (substr(maker_fee,-1) NOT IN ('0','.')))
        AND (maker_fee='0' OR maker_fee GLOB '[1-9]*' OR maker_fee GLOB '-[1-9]*'
             OR maker_fee GLOB '0.[0-9]*' OR maker_fee GLOB '-0.[0-9]*'))),
    taker_fee TEXT CHECK (taker_fee IS NULL OR (typeof(taker_fee)='text' AND length(taker_fee) BETWEEN 1 AND 1024
        AND taker_fee NOT GLOB '*[^0-9.-]*' AND taker_fee NOT IN ('-','-0')
        AND instr(substr(taker_fee,2),'-')=0 AND taker_fee NOT LIKE '%.%.%'
        AND (instr(taker_fee,'.')=0 OR (substr(taker_fee,-1) NOT IN ('0','.')))
        AND (taker_fee='0' OR taker_fee GLOB '[1-9]*' OR taker_fee GLOB '-[1-9]*'
             OR taker_fee GLOB '0.[0-9]*' OR taker_fee GLOB '-0.[0-9]*'))),
    fee_tier INTEGER CHECK (fee_tier>=0),
    exchange_time_ms INTEGER CHECK (exchange_time_ms>=0),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "account_snapshot_no_delete" BEFORE DELETE ON "account_snapshot" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "account_snapshot_no_update" BEFORE UPDATE ON "account_snapshot" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "income" (
    income_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT,
    transaction_id TEXT NOT NULL,
    income_type TEXT NOT NULL,
    asset TEXT NOT NULL,
    amount TEXT NOT NULL CHECK (typeof(amount)='text' AND length(amount) BETWEEN 1 AND 1024
        AND amount NOT GLOB '*[^0-9.-]*' AND amount NOT IN ('-','-0')
        AND instr(substr(amount,2),'-')=0 AND amount NOT LIKE '%.%.%'
        AND (instr(amount,'.')=0 OR (substr(amount,-1) NOT IN ('0','.')))
        AND (amount='0' OR amount GLOB '[1-9]*' OR amount GLOB '-[1-9]*'
             OR amount GLOB '0.[0-9]*' OR amount GLOB '-0.[0-9]*')),
    event_time_ms INTEGER NOT NULL CHECK (event_time_ms>=0),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(venue_id,venue,transaction_id,income_type,asset)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "income_no_delete" BEFORE DELETE ON "income" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "income_no_update" BEFORE UPDATE ON "income" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "quarantine" (
    quarantine_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    reason TEXT NOT NULL,
    state TEXT NOT NULL,
    report_id TEXT,
    opened_utc_ns INTEGER NOT NULL CHECK (opened_utc_ns>=0),
    closed_utc_ns INTEGER CHECK (closed_utc_ns>=0),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(book,venue_id,venue,symbol,reason)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "quarantine_no_delete" BEFORE DELETE ON "quarantine" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "exchange_cursor" (
    cursor_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT,
    kind TEXT NOT NULL,
    cursor_value TEXT NOT NULL,
    covered_until_ms INTEGER CHECK (covered_until_ms>=0),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(book,venue_id,venue,symbol,kind)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "exchange_cursor_no_delete" BEFORE DELETE ON "exchange_cursor" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "reconciliation_run" (
    report_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    trigger TEXT NOT NULL,
    scope TEXT NOT NULL,
    result TEXT NOT NULL,
    exchange_as_of_utc_ns INTEGER NOT NULL CHECK (exchange_as_of_utc_ns>=0),
    ntc_json TEXT NOT NULL,
    instructions_json TEXT NOT NULL,
    report_json TEXT NOT NULL,
    report_hash TEXT NOT NULL CHECK (length(report_hash)=64 AND report_hash NOT GLOB '*[^0-9a-f]*'),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "reconciliation_run_no_delete" BEFORE DELETE ON "reconciliation_run" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "reconciliation_run_no_update" BEFORE UPDATE ON "reconciliation_run" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "recon_finding" (
    finding_id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL REFERENCES reconciliation_run(report_id),
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT,
    drift TEXT NOT NULL,
    severity TEXT NOT NULL,
    action TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "recon_finding_no_delete" BEFORE DELETE ON "recon_finding" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "recon_finding_no_update" BEFORE UPDATE ON "recon_finding" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "security_event" (
    event_id TEXT PRIMARY KEY,
    severity TEXT NOT NULL,
    kind TEXT NOT NULL,
    refs_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "security_event_no_delete" BEFORE DELETE ON "security_event" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "security_event_no_update" BEFORE UPDATE ON "security_event" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "system_state_log" (
    state_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    ceiling TEXT NOT NULL,
    aal TEXT NOT NULL,
    reason TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "system_state_log_no_delete" BEFORE DELETE ON "system_state_log" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "system_state_log_no_update" BEFORE UPDATE ON "system_state_log" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "ntc_window" (
    window_id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    book TEXT CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT,
    start_utc_ns INTEGER NOT NULL CHECK (start_utc_ns>=0),
    end_utc_ns INTEGER CHECK (end_utc_ns>=0),
    reason TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "ntc_window_no_delete" BEFORE DELETE ON "ntc_window" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "ntc_window_no_update" BEFORE UPDATE ON "ntc_window" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "phase_gate" (
    gate_id TEXT PRIMARY KEY,
    phase INTEGER NOT NULL CHECK (phase>=0),
    name TEXT NOT NULL,
    passed INTEGER NOT NULL CHECK (passed IN (0,1)),
    source_commit TEXT NOT NULL,
    evidence_hash TEXT NOT NULL CHECK (length(evidence_hash)=64 AND evidence_hash NOT GLOB '*[^0-9a-f]*'),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(phase,name,source_commit,evidence_hash)
) STRICT;

CREATE TRIGGER "phase_gate_no_delete" BEFORE DELETE ON "phase_gate" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "phase_gate_no_update" BEFORE UPDATE ON "phase_gate" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "live_authorization" (
    authorization_id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    boot_id TEXT NOT NULL,
    limit_set_hash TEXT NOT NULL CHECK (length(limit_set_hash)=64 AND limit_set_hash NOT GLOB '*[^0-9a-f]*'),
    scope_json TEXT NOT NULL,
    expires_utc_ns INTEGER NOT NULL CHECK (expires_utc_ns>=0),
    history_state TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "live_authorization_no_delete" BEFORE DELETE ON "live_authorization" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "live_authorization_no_update" BEFORE UPDATE ON "live_authorization" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "config" (
    key TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version>=1),
    class_tag TEXT NOT NULL,
    value_json TEXT NOT NULL,
    value_hash TEXT NOT NULL CHECK (length(value_hash)=64 AND value_hash NOT GLOB '*[^0-9a-f]*'),
    actor TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(key,version)
) STRICT;

CREATE TRIGGER "config_no_delete" BEFORE DELETE ON "config" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "config_no_update" BEFORE UPDATE ON "config" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "risk_limit_set" (
    limit_set_hash TEXT NOT NULL,
    version INTEGER CHECK (version>=0),
    status TEXT,
    label TEXT,
    object_hash TEXT NOT NULL CHECK (length(object_hash)=64 AND object_hash NOT GLOB '*[^0-9a-f]*'),
    limits_json TEXT NOT NULL,
    record_hash TEXT PRIMARY KEY,
    record_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "risk_limit_set_no_delete" BEFORE DELETE ON "risk_limit_set" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "risk_limit_set_no_update" BEFORE UPDATE ON "risk_limit_set" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "risk_check" (
    check_id TEXT PRIMARY KEY,
    verdict_id TEXT,
    intent_id TEXT NOT NULL,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT,
    decision TEXT,
    effect TEXT,
    inputs_hash TEXT CHECK (length(inputs_hash)=64 AND inputs_hash NOT GLOB '*[^0-9a-f]*'),
    limit_set_hash TEXT CHECK (length(limit_set_hash)=64 AND limit_set_hash NOT GLOB '*[^0-9a-f]*'),
    reservation_id TEXT,
    limit_set_version INTEGER CHECK(limit_set_version>=0),
    valid_until_utc_ns INTEGER CHECK (valid_until_utc_ns>=0),
    intent_json TEXT NOT NULL,
    verdict_json TEXT NOT NULL,
    record_hash TEXT NOT NULL UNIQUE,
    record_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "risk_check_no_delete" BEFORE DELETE ON "risk_check" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "risk_check_no_update" BEFORE UPDATE ON "risk_check" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "risk_event" (
    event_id TEXT PRIMARY KEY,
    book TEXT CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT,
    kind TEXT NOT NULL,
    event_json TEXT NOT NULL,
    record_hash TEXT NOT NULL UNIQUE,
    record_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "risk_event_no_delete" BEFORE DELETE ON "risk_event" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "risk_event_no_update" BEFORE UPDATE ON "risk_event" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "risk_state" (
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    scope_key TEXT NOT NULL,
    scope_kind TEXT NOT NULL CHECK (scope_kind IN ('VENUE','AGGREGATE')),
    venue_id TEXT,
    durable INTEGER NOT NULL CHECK (durable IN (0,1)),
    status TEXT NOT NULL,
    equity TEXT NOT NULL CHECK (typeof(equity)='text' AND length(equity) BETWEEN 1 AND 1024
        AND equity NOT GLOB '*[^0-9.-]*' AND equity NOT IN ('-','-0')
        AND instr(substr(equity,2),'-')=0 AND equity NOT LIKE '%.%.%'
        AND (instr(equity,'.')=0 OR (substr(equity,-1) NOT IN ('0','.')))
        AND (equity='0' OR equity GLOB '[1-9]*' OR equity GLOB '-[1-9]*'
             OR equity GLOB '0.[0-9]*' OR equity GLOB '-0.[0-9]*')),
    reference_capital TEXT NOT NULL CHECK (typeof(reference_capital)='text' AND length(reference_capital) BETWEEN 1 AND 1024
        AND reference_capital NOT GLOB '*[^0-9.-]*' AND reference_capital NOT IN ('-','-0')
        AND instr(substr(reference_capital,2),'-')=0 AND reference_capital NOT LIKE '%.%.%'
        AND (instr(reference_capital,'.')=0 OR (substr(reference_capital,-1) NOT IN ('0','.')))
        AND (reference_capital='0' OR reference_capital GLOB '[1-9]*' OR reference_capital GLOB '-[1-9]*'
             OR reference_capital GLOB '0.[0-9]*' OR reference_capital GLOB '-0.[0-9]*')),
    nav_num TEXT NOT NULL,
    nav_den TEXT NOT NULL,
    hwm_nav_num TEXT NOT NULL,
    hwm_nav_den TEXT NOT NULL,
    hwm_closed_num TEXT NOT NULL,
    hwm_closed_den TEXT NOT NULL,
    day_latched INTEGER NOT NULL CHECK (day_latched IN (0,1)),
    day_key INTEGER NOT NULL CHECK (day_key>=0),
    risk_per_trade TEXT NOT NULL CHECK (typeof(risk_per_trade)='text' AND length(risk_per_trade) BETWEEN 1 AND 1024
        AND risk_per_trade NOT GLOB '*[^0-9.-]*' AND risk_per_trade NOT IN ('-','-0')
        AND instr(substr(risk_per_trade,2),'-')=0 AND risk_per_trade NOT LIKE '%.%.%'
        AND (instr(risk_per_trade,'.')=0 OR (substr(risk_per_trade,-1) NOT IN ('0','.')))
        AND (risk_per_trade='0' OR risk_per_trade GLOB '[1-9]*' OR risk_per_trade GLOB '-[1-9]*'
             OR risk_per_trade GLOB '0.[0-9]*' OR risk_per_trade GLOB '-0.[0-9]*')),
    daily_loss TEXT NOT NULL CHECK (typeof(daily_loss)='text' AND length(daily_loss) BETWEEN 1 AND 1024
        AND daily_loss NOT GLOB '*[^0-9.-]*' AND daily_loss NOT IN ('-','-0')
        AND instr(substr(daily_loss,2),'-')=0 AND daily_loss NOT LIKE '%.%.%'
        AND (instr(daily_loss,'.')=0 OR (substr(daily_loss,-1) NOT IN ('0','.')))
        AND (daily_loss='0' OR daily_loss GLOB '[1-9]*' OR daily_loss GLOB '-[1-9]*'
             OR daily_loss GLOB '0.[0-9]*' OR daily_loss GLOB '-0.[0-9]*')),
    drawdown TEXT NOT NULL CHECK (typeof(drawdown)='text' AND length(drawdown) BETWEEN 1 AND 1024
        AND drawdown NOT GLOB '*[^0-9.-]*' AND drawdown NOT IN ('-','-0')
        AND instr(substr(drawdown,2),'-')=0 AND drawdown NOT LIKE '%.%.%'
        AND (instr(drawdown,'.')=0 OR (substr(drawdown,-1) NOT IN ('0','.')))
        AND (drawdown='0' OR drawdown GLOB '[1-9]*' OR drawdown GLOB '-[1-9]*'
             OR drawdown GLOB '0.[0-9]*' OR drawdown GLOB '-0.[0-9]*')),
    fast TEXT NOT NULL CHECK (typeof(fast)='text' AND length(fast) BETWEEN 1 AND 1024
        AND fast NOT GLOB '*[^0-9.-]*' AND fast NOT IN ('-','-0')
        AND instr(substr(fast,2),'-')=0 AND fast NOT LIKE '%.%.%'
        AND (instr(fast,'.')=0 OR (substr(fast,-1) NOT IN ('0','.')))
        AND (fast='0' OR fast GLOB '[1-9]*' OR fast GLOB '-[1-9]*'
             OR fast GLOB '0.[0-9]*' OR fast GLOB '-0.[0-9]*')),
    f_cert TEXT NOT NULL CHECK(f_cert=fast),
    trips_json TEXT NOT NULL,
    consecutive_losses INTEGER NOT NULL CHECK (consecutive_losses>=0),
    state_json TEXT NOT NULL,
    state_hash TEXT NOT NULL CHECK (length(state_hash)=64 AND state_hash NOT GLOB '*[^0-9a-f]*'),
    record_hash TEXT NOT NULL,
    record_json TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(book,scope_key)
) STRICT;

CREATE TRIGGER "risk_state_no_delete" BEFORE DELETE ON "risk_state" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "risk_reservation" (
    reservation_id TEXT PRIMARY KEY,
    intent_id TEXT NOT NULL,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER','LIVE')),
    venue_id TEXT NOT NULL CHECK (venue_id IN ('BINANCE','BYBIT','OKX','KRAKEN')),
    venue TEXT NOT NULL CHECK (venue IN ('USD_M','COIN_M','BYBIT_LINEAR','OKX_SWAP','KRAKEN_PF')),
    symbol TEXT NOT NULL,
    client_id TEXT,
    quantity TEXT NOT NULL CHECK (typeof(quantity)='text' AND length(quantity) BETWEEN 1 AND 1024
        AND quantity NOT GLOB '*[^0-9.-]*' AND quantity NOT IN ('-','-0')
        AND instr(substr(quantity,2),'-')=0 AND quantity NOT LIKE '%.%.%'
        AND (instr(quantity,'.')=0 OR (substr(quantity,-1) NOT IN ('0','.')))
        AND (quantity='0' OR quantity GLOB '[1-9]*' OR quantity GLOB '-[1-9]*'
             OR quantity GLOB '0.[0-9]*' OR quantity GLOB '-0.[0-9]*')),
    filled_quantity TEXT CHECK (filled_quantity IS NULL OR typeof(filled_quantity)='text' AND length(filled_quantity) BETWEEN 1 AND 1024
        AND filled_quantity NOT GLOB '*[^0-9.-]*' AND filled_quantity NOT IN ('-','-0')
        AND instr(substr(filled_quantity,2),'-')=0 AND filled_quantity NOT LIKE '%.%.%'
        AND (instr(filled_quantity,'.')=0 OR (substr(filled_quantity,-1) NOT IN ('0','.')))
        AND (filled_quantity='0' OR filled_quantity GLOB '[1-9]*' OR filled_quantity GLOB '-[1-9]*'
             OR filled_quantity GLOB '0.[0-9]*' OR filled_quantity GLOB '-0.[0-9]*')),
    retained_quantity TEXT CHECK (retained_quantity IS NULL OR typeof(retained_quantity)='text' AND length(retained_quantity) BETWEEN 1 AND 1024
        AND retained_quantity NOT GLOB '*[^0-9.-]*' AND retained_quantity NOT IN ('-','-0')
        AND instr(substr(retained_quantity,2),'-')=0 AND retained_quantity NOT LIKE '%.%.%'
        AND (instr(retained_quantity,'.')=0 OR (substr(retained_quantity,-1) NOT IN ('0','.')))
        AND (retained_quantity='0' OR retained_quantity GLOB '[1-9]*' OR retained_quantity GLOB '-[1-9]*'
             OR retained_quantity GLOB '0.[0-9]*' OR retained_quantity GLOB '-0.[0-9]*')),
    worst_loss TEXT CHECK (worst_loss IS NULL OR typeof(worst_loss)='text' AND length(worst_loss) BETWEEN 1 AND 1024
        AND worst_loss NOT GLOB '*[^0-9.-]*' AND worst_loss NOT IN ('-','-0')
        AND instr(substr(worst_loss,2),'-')=0 AND worst_loss NOT LIKE '%.%.%'
        AND (instr(worst_loss,'.')=0 OR (substr(worst_loss,-1) NOT IN ('0','.')))
        AND (worst_loss='0' OR worst_loss GLOB '[1-9]*' OR worst_loss GLOB '-[1-9]*'
             OR worst_loss GLOB '0.[0-9]*' OR worst_loss GLOB '-0.[0-9]*')),
    notional TEXT CHECK (notional IS NULL OR typeof(notional)='text' AND length(notional) BETWEEN 1 AND 1024
        AND notional NOT GLOB '*[^0-9.-]*' AND notional NOT IN ('-','-0')
        AND instr(substr(notional,2),'-')=0 AND notional NOT LIKE '%.%.%'
        AND (instr(notional,'.')=0 OR (substr(notional,-1) NOT IN ('0','.')))
        AND (notional='0' OR notional GLOB '[1-9]*' OR notional GLOB '-[1-9]*'
             OR notional GLOB '0.[0-9]*' OR notional GLOB '-0.[0-9]*')),
    state TEXT NOT NULL CHECK (state IN ('RESERVED','DISPATCHED','UNKNOWN','TERMINAL_PENDING_RECONCILIATION','RELEASED','EXPIRED')),
    valid_until_utc_ns INTEGER NOT NULL CHECK (valid_until_utc_ns>=0),
    ledger_revision INTEGER NOT NULL CHECK(ledger_revision>=0),
    entry_price TEXT NOT NULL CHECK (typeof(entry_price)='text' AND length(entry_price) BETWEEN 1 AND 1024
        AND entry_price NOT GLOB '*[^0-9.-]*' AND entry_price NOT IN ('-','-0')
        AND instr(substr(entry_price,2),'-')=0 AND entry_price NOT LIKE '%.%.%'
        AND (instr(entry_price,'.')=0 OR (substr(entry_price,-1) NOT IN ('0','.')))
        AND (entry_price='0' OR entry_price GLOB '[1-9]*' OR entry_price GLOB '-[1-9]*'
             OR entry_price GLOB '0.[0-9]*' OR entry_price GLOB '-0.[0-9]*')),
    stop_price TEXT NOT NULL CHECK (typeof(stop_price)='text' AND length(stop_price) BETWEEN 1 AND 1024
        AND stop_price NOT GLOB '*[^0-9.-]*' AND stop_price NOT IN ('-','-0')
        AND instr(substr(stop_price,2),'-')=0 AND stop_price NOT LIKE '%.%.%'
        AND (instr(stop_price,'.')=0 OR (substr(stop_price,-1) NOT IN ('0','.')))
        AND (stop_price='0' OR stop_price GLOB '[1-9]*' OR stop_price GLOB '-[1-9]*'
             OR stop_price GLOB '0.[0-9]*' OR stop_price GLOB '-0.[0-9]*')),
    margin TEXT NOT NULL CHECK (typeof(margin)='text' AND length(margin) BETWEEN 1 AND 1024
        AND margin NOT GLOB '*[^0-9.-]*' AND margin NOT IN ('-','-0')
        AND instr(substr(margin,2),'-')=0 AND margin NOT LIKE '%.%.%'
        AND (instr(margin,'.')=0 OR (substr(margin,-1) NOT IN ('0','.')))
        AND (margin='0' OR margin GLOB '[1-9]*' OR margin GLOB '-[1-9]*'
             OR margin GLOB '0.[0-9]*' OR margin GLOB '-0.[0-9]*')),
    margin_asset TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('LONG','SHORT')),
    trade_ref TEXT,
    scope_kind TEXT NOT NULL CHECK(scope_kind IN ('VENUE','AGGREGATE')),
    scope_venue_id TEXT,
    filled_num TEXT NOT NULL,
    filled_den TEXT NOT NULL,
    retained_num TEXT NOT NULL,
    retained_den TEXT NOT NULL,
    reservation_json TEXT NOT NULL,
    reservation_hash TEXT NOT NULL CHECK (length(reservation_hash)=64 AND reservation_hash NOT GLOB '*[^0-9a-f]*'),
    revision INTEGER NOT NULL CHECK (revision>=1),
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
,
    CHECK (venue_id IS NULL OR venue IS NULL OR (venue_id='BINANCE' AND venue IN ('USD_M','COIN_M')) OR (venue_id='BYBIT' AND venue='BYBIT_LINEAR') OR (venue_id='OKX' AND venue='OKX_SWAP') OR (venue_id='KRAKEN' AND venue='KRAKEN_PF'))
) STRICT;

CREATE TRIGGER "risk_reservation_no_delete" BEFORE DELETE ON "risk_reservation" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "scenario_set" (
    scenario_set_hash TEXT PRIMARY KEY,
    version INTEGER CHECK (version>=0),
    scenarios_json TEXT NOT NULL,
    record_hash TEXT NOT NULL UNIQUE,
    record_json TEXT NOT NULL,
    ts_utc_ns INTEGER NOT NULL CHECK (ts_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "scenario_set_no_delete" BEFORE DELETE ON "scenario_set" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "scenario_set_no_update" BEFORE UPDATE ON "scenario_set" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TRIGGER audit_gap_free BEFORE INSERT ON audit_log
WHEN NEW.seq != COALESCE((SELECT MAX(seq) FROM audit_log),0)+1
OR NEW.prev_hash != COALESCE((SELECT row_hash FROM audit_log ORDER BY seq DESC LIMIT 1),
'0000000000000000000000000000000000000000000000000000000000000000')
BEGIN SELECT RAISE(ABORT,'audit gap or head mismatch'); END;

CREATE TRIGGER audit_database_identity BEFORE INSERT ON audit_log
WHEN NEW.database_name!='core.db' BEGIN SELECT RAISE(ABORT,'audit database mismatch'); END;

CREATE VIEW config_current AS SELECT c.* FROM config AS c WHERE c.version=(SELECT MAX(n.version) FROM config AS n WHERE n.key=c.key);
