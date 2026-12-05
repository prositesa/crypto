-- Original LE6 observations, realism outputs and step receipts on the Core FULL writer.

CREATE TABLE "exec_step" (
    sequence INTEGER NOT NULL UNIQUE CHECK(sequence>=1),
    batch_ref TEXT PRIMARY KEY,
    request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
    batch_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;

CREATE TABLE "learn_obs" (
    source_ref TEXT PRIMARY KEY,
    step_sequence INTEGER NOT NULL REFERENCES exec_step(sequence),
    ordinal INTEGER NOT NULL CHECK(ordinal>=0),
    observation_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    UNIQUE(step_sequence,ordinal)
) STRICT;

CREATE TABLE "learn_realism" (
    step_sequence INTEGER NOT NULL REFERENCES exec_step(sequence),
    ordinal INTEGER NOT NULL CHECK(ordinal>=0),
    update_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(step_sequence,ordinal)
) STRICT;

CREATE TRIGGER "exec_step_no_update" BEFORE UPDATE ON "exec_step" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;

CREATE TRIGGER "exec_step_no_delete" BEFORE DELETE ON "exec_step" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;

CREATE TRIGGER "learn_obs_no_update" BEFORE UPDATE ON "learn_obs" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;

CREATE TRIGGER "learn_obs_no_delete" BEFORE DELETE ON "learn_obs" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;

CREATE TRIGGER "learn_realism_no_update" BEFORE UPDATE ON "learn_realism" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;

CREATE TRIGGER "learn_realism_no_delete" BEFORE DELETE ON "learn_realism" BEGIN
    SELECT RAISE(ABORT,'append-only learning realism');
END;
