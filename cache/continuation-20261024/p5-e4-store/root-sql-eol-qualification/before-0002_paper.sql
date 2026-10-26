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

CREATE TABLE "paper_order" (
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
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER')),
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

CREATE TRIGGER "paper_order_no_delete" BEFORE DELETE ON "paper_order" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TABLE "paper_fill" (
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER')),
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

CREATE TRIGGER "paper_fill_no_delete" BEFORE DELETE ON "paper_fill" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER "paper_fill_no_update" BEFORE UPDATE ON "paper_fill" BEGIN
    SELECT RAISE(ABORT,'append-only row');
END;

CREATE TABLE "paper_trade" (
    trade_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK (book IN ('BACKTEST','SIMULATION','PAPER')),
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

CREATE TRIGGER "paper_trade_no_delete" BEFORE DELETE ON "paper_trade" BEGIN
    SELECT RAISE(ABORT,'Phase5 rows cannot be deleted');
END;

CREATE TRIGGER audit_gap_free BEFORE INSERT ON audit_log
WHEN NEW.seq != COALESCE((SELECT MAX(seq) FROM audit_log),0)+1
OR NEW.prev_hash != COALESCE((SELECT row_hash FROM audit_log ORDER BY seq DESC LIMIT 1),
'0000000000000000000000000000000000000000000000000000000000000000')
BEGIN SELECT RAISE(ABORT,'audit gap or head mismatch'); END;

CREATE TRIGGER audit_database_identity BEFORE INSERT ON audit_log
WHEN NEW.database_name!='paper.db' BEGIN SELECT RAISE(ABORT,'audit database mismatch'); END;

CREATE TRIGGER audit_paper_book BEFORE INSERT ON audit_log
WHEN NEW.book='LIVE' BEGIN SELECT RAISE(ABORT,'paper audit cannot name LIVE'); END;
CREATE TRIGGER outbox_paper_book BEFORE INSERT ON event_outbox
WHEN NEW.book='LIVE' BEGIN SELECT RAISE(ABORT,'paper outbox cannot name LIVE'); END;
