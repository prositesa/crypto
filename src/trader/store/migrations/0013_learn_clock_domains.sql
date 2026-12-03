-- Preserve the two original UTC observations independently. PAPER's saved close
-- and Core's recording time have separate clock histories; their numeric order
-- is not a causal condition. Original audit membership remains unchanged.
-- Rebuild the referencing checkpoint in the same FULL migration transaction.

CREATE TABLE "training_example_clock_domain_v13" (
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
    closed_utc_ns INTEGER NOT NULL CHECK(closed_utc_ns>=0),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(book,trade_id)
) STRICT;

INSERT INTO "training_example_clock_domain_v13" (
    example_id,book,trade_id,example_json,source_event_id,source_sha256,
    source_json,quality_json,exclusions_json,recorded_ns,closed_utc_ns,audit_seq
) SELECT
    example_id,book,trade_id,example_json,source_event_id,source_sha256,
    source_json,quality_json,exclusions_json,recorded_ns,closed_utc_ns,audit_seq
FROM "training_example";

CREATE TABLE "learn_autopsy_checkpoint_clock_domain_v13" (
    example_id TEXT NOT NULL REFERENCES training_example_clock_domain_v13(example_id),
    revision INTEGER NOT NULL CHECK(revision>=1),
    progress_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(example_id,revision)
) STRICT;

INSERT INTO "learn_autopsy_checkpoint_clock_domain_v13" (
    example_id,revision,progress_json,audit_seq
) SELECT example_id,revision,progress_json,audit_seq
FROM "learn_autopsy_checkpoint";

DROP TABLE "learn_autopsy_checkpoint";
DROP TABLE "training_example";
ALTER TABLE "training_example_clock_domain_v13" RENAME TO "training_example";
ALTER TABLE "learn_autopsy_checkpoint_clock_domain_v13" RENAME TO "learn_autopsy_checkpoint";

CREATE TRIGGER "training_example_no_update" BEFORE UPDATE ON "training_example" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "training_example_no_delete" BEFORE DELETE ON "training_example" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_autopsy_checkpoint_no_update" BEFORE UPDATE ON "learn_autopsy_checkpoint" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
CREATE TRIGGER "learn_autopsy_checkpoint_no_delete" BEFORE DELETE ON "learn_autopsy_checkpoint" BEGIN
    SELECT RAISE(ABORT,'append-only learning row');
END;
