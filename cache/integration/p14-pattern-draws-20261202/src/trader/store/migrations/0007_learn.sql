-- P14 learning observations and custody; the existing Core FULL writer owns all effects.

CREATE TABLE "training_example" (
    example_id TEXT PRIMARY KEY,
    book TEXT NOT NULL CHECK(book='PAPER'),
    trade_id TEXT NOT NULL,
    example_json TEXT NOT NULL,
    source_event_id TEXT NOT NULL UNIQUE,
    source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
    source_json TEXT NOT NULL,
    quality_json TEXT NOT NULL,
    exclusions_json TEXT NOT NULL,
    recorded_ns INTEGER NOT NULL CHECK(recorded_ns>=0),
    closed_utc_ns INTEGER NOT NULL CHECK(closed_utc_ns>=0 AND closed_utc_ns<=recorded_ns),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(book,trade_id)
) STRICT;

CREATE TRIGGER "training_example_no_update" BEFORE UPDATE ON "training_example" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "training_example_no_delete" BEFORE DELETE ON "training_example" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_gate_state" (
    run_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    state_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(run_id,revision)
) STRICT;

CREATE TRIGGER "learn_gate_state_no_update" BEFORE UPDATE ON "learn_gate_state" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_gate_state_no_delete" BEFORE DELETE ON "learn_gate_state" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_gate_epoch" (
    epoch_key TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    state_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(epoch_key,revision)
) STRICT;

CREATE TRIGGER "learn_gate_epoch_no_update" BEFORE UPDATE ON "learn_gate_epoch" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_gate_epoch_no_delete" BEFORE DELETE ON "learn_gate_epoch" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_gate_operation" (
    operation_id TEXT PRIMARY KEY,
    request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
    result_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "learn_gate_operation_no_update" BEFORE UPDATE ON "learn_gate_operation" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_gate_operation_no_delete" BEFORE DELETE ON "learn_gate_operation" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_gate_input" (
    input_id TEXT PRIMARY KEY,
    input_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "learn_gate_input_no_update" BEFORE UPDATE ON "learn_gate_input" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_gate_input_no_delete" BEFORE DELETE ON "learn_gate_input" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_adapt_set" (
    adapt_set_id TEXT PRIMARY KEY,
    manifest_hash TEXT NOT NULL UNIQUE,
    manifest_json TEXT NOT NULL,
    rule_version_json TEXT,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "learn_adapt_set_no_update" BEFORE UPDATE ON "learn_adapt_set" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_adapt_set_no_delete" BEFORE DELETE ON "learn_adapt_set" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;

CREATE TABLE "learn_adapt_event" (
    event_id TEXT PRIMARY KEY,
    sequence INTEGER NOT NULL UNIQUE CHECK(sequence>=1),
    kind TEXT NOT NULL,
    event_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TRIGGER "learn_adapt_event_no_update" BEFORE UPDATE ON "learn_adapt_event" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_adapt_event_no_delete" BEFORE DELETE ON "learn_adapt_event" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;


CREATE TABLE "learn_autopsy_checkpoint" (
    example_id TEXT NOT NULL REFERENCES training_example(example_id),
    revision INTEGER NOT NULL CHECK(revision>=1),
    progress_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(example_id,revision)
) STRICT;
CREATE TRIGGER "learn_autopsy_checkpoint_no_update" BEFORE UPDATE ON "learn_autopsy_checkpoint" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_autopsy_checkpoint_no_delete" BEFORE DELETE ON "learn_autopsy_checkpoint" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
