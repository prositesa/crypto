-- LE11 memory uses the existing Core FULL writer and specific append-only evidence.

CREATE TABLE "learn_memory_snapshot" (
    snapshot_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    snapshot_json TEXT NOT NULL,
    before_sha256 TEXT CHECK(before_sha256 IS NULL OR length(before_sha256)=64),
    request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(snapshot_id,revision),
    UNIQUE(snapshot_id,request_sha256)
) STRICT;

CREATE TABLE "memory_record" (
    snapshot_id TEXT NOT NULL,
    snapshot_revision INTEGER NOT NULL,
    record_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(snapshot_id,snapshot_revision),
    FOREIGN KEY(snapshot_id,snapshot_revision)
        REFERENCES learn_memory_snapshot(snapshot_id,revision)
) STRICT;

CREATE TABLE "lesson" (
    snapshot_id TEXT NOT NULL,
    snapshot_revision INTEGER NOT NULL,
    lesson_ref TEXT NOT NULL,
    lesson_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(snapshot_id,snapshot_revision,lesson_ref),
    FOREIGN KEY(snapshot_id,snapshot_revision)
        REFERENCES learn_memory_snapshot(snapshot_id,revision)
) STRICT;

CREATE TABLE "hypothesis" (
    snapshot_id TEXT NOT NULL,
    snapshot_revision INTEGER NOT NULL,
    hypothesis_ref TEXT NOT NULL,
    hypothesis_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(snapshot_id,snapshot_revision,hypothesis_ref),
    FOREIGN KEY(snapshot_id,snapshot_revision)
        REFERENCES learn_memory_snapshot(snapshot_id,revision)
) STRICT;

CREATE TRIGGER "learn_memory_snapshot_no_update" BEFORE UPDATE ON "learn_memory_snapshot" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "learn_memory_snapshot_no_delete" BEFORE DELETE ON "learn_memory_snapshot" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "memory_record_no_update" BEFORE UPDATE ON "memory_record" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "memory_record_no_delete" BEFORE DELETE ON "memory_record" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "lesson_no_update" BEFORE UPDATE ON "lesson" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "lesson_no_delete" BEFORE DELETE ON "lesson" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "hypothesis_no_update" BEFORE UPDATE ON "hypothesis" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;

CREATE TRIGGER "hypothesis_no_delete" BEFORE DELETE ON "hypothesis" BEGIN
    SELECT RAISE(ABORT,'append-only learning memory');
END;
