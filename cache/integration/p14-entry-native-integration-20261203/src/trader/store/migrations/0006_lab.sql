-- BT8: core is the sole writer; the lab worker receives only immutable job/bundle files.
-- Append-only rows preserve registrations, every terminal trial and recovery progress.
CREATE TABLE lab_registration (
    experiment_ref TEXT PRIMARY KEY,
    registration_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TABLE lab_batch (
    batch_id TEXT PRIMARY KEY CHECK(length(batch_id)=64),
    experiment_ref TEXT NOT NULL REFERENCES lab_registration(experiment_ref),
    batch_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TABLE lab_batch_event (
    batch_id TEXT NOT NULL REFERENCES lab_batch(batch_id),
    stage TEXT NOT NULL CHECK(stage IN ('SPOOLED','DONE','RETIRED')),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(batch_id,stage)
) STRICT;
CREATE TABLE lab_trial (
    trial_id TEXT PRIMARY KEY CHECK(length(trial_id)=64),
    key_json TEXT NOT NULL,
    family_sha256 TEXT NOT NULL CHECK(length(family_sha256)=64),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TABLE lab_trial_event (
    event_id TEXT PRIMARY KEY,
    trial_id TEXT NOT NULL REFERENCES lab_trial(trial_id),
    entry_json TEXT NOT NULL,
    outcome_json TEXT,
    statistics_json TEXT,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TABLE lab_ingest (
    batch_id TEXT PRIMARY KEY REFERENCES lab_batch(batch_id),
    outcomes_sha256 TEXT NOT NULL CHECK(length(outcomes_sha256)=64),
    result_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE INDEX lab_trial_event_latest ON lab_trial_event(trial_id,audit_seq,event_id);
CREATE TABLE lab_result_record (
    batch_id TEXT NOT NULL REFERENCES lab_ingest(batch_id),
    job_sha256 TEXT NOT NULL CHECK(length(job_sha256)=64),
    sequence INTEGER NOT NULL CHECK(sequence>=0),
    record_json TEXT NOT NULL,
    PRIMARY KEY(batch_id,job_sha256,sequence)
) STRICT;
