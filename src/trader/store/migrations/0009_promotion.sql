-- P16 PromotionDesk. All effects belong to the existing Core FULL writer.
CREATE INDEX promotion_approval_audit_by_proposal ON audit_log(action,input_ref,seq);
CREATE TABLE strategy_version (
    strategy_version_id TEXT PRIMARY KEY,
    content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64),
    definition_bytes BLOB NOT NULL CHECK(length(definition_bytes)>0),
    registration_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL UNIQUE REFERENCES audit_log(seq)
) STRICT;
CREATE TRIGGER strategy_version_no_update BEFORE UPDATE ON strategy_version BEGIN
    SELECT RAISE(ABORT,'immutable strategy version');
END;
CREATE TRIGGER strategy_version_no_delete BEFORE DELETE ON strategy_version BEGIN
    SELECT RAISE(ABORT,'immutable strategy version');
END;
CREATE TABLE promotion_state (
    version_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    state_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(version_id,revision)
) STRICT;
CREATE TABLE promotion_niche (
    niche_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    niche_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(niche_id,revision)
) STRICT;
CREATE TABLE promotion_record (
    operation_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
    input_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL UNIQUE REFERENCES audit_log(seq)
) STRICT;
CREATE INDEX promotion_record_by_version ON promotion_record(version_id,audit_seq);
CREATE TABLE evidence_snapshot (
    snapshot_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq)
) STRICT;
CREATE TABLE stage_history (
    operation_id TEXT NOT NULL REFERENCES promotion_record(operation_id),
    version_id TEXT NOT NULL,
    from_stage TEXT NOT NULL CHECK(from_stage IN ('LAB','OBSERVE','PAPER','SHADOW','CONTROLLED_LIVE','FULL_LIVE','RETIRED')),
    to_stage TEXT NOT NULL CHECK(to_stage IN ('LAB','OBSERVE','PAPER','SHADOW','CONTROLLED_LIVE','FULL_LIVE','RETIRED')),
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(operation_id,version_id)
) STRICT;
CREATE TABLE demotion_pin (
    version_id TEXT NOT NULL,
    pin_id TEXT NOT NULL,
    pin_json TEXT NOT NULL,
    audit_seq INTEGER NOT NULL REFERENCES audit_log(seq),
    PRIMARY KEY(version_id,pin_id)
) STRICT;
CREATE TRIGGER promotion_state_no_update BEFORE UPDATE ON promotion_state BEGIN
    SELECT RAISE(ABORT,'append-only promotion state');
END;
CREATE TRIGGER promotion_state_no_delete BEFORE DELETE ON promotion_state BEGIN
    SELECT RAISE(ABORT,'append-only promotion state');
END;
CREATE TRIGGER promotion_niche_no_update BEFORE UPDATE ON promotion_niche BEGIN
    SELECT RAISE(ABORT,'append-only promotion niche');
END;
CREATE TRIGGER promotion_niche_no_delete BEFORE DELETE ON promotion_niche BEGIN
    SELECT RAISE(ABORT,'append-only promotion niche');
END;
CREATE TRIGGER promotion_record_no_update BEFORE UPDATE ON promotion_record BEGIN
    SELECT RAISE(ABORT,'append-only promotion record');
END;
CREATE TRIGGER promotion_record_no_delete BEFORE DELETE ON promotion_record BEGIN
    SELECT RAISE(ABORT,'append-only promotion record');
END;
CREATE TRIGGER evidence_snapshot_no_update BEFORE UPDATE ON evidence_snapshot BEGIN
    SELECT RAISE(ABORT,'append-only evidence snapshot');
END;
CREATE TRIGGER evidence_snapshot_no_delete BEFORE DELETE ON evidence_snapshot BEGIN
    SELECT RAISE(ABORT,'append-only evidence snapshot');
END;
CREATE TRIGGER stage_history_no_update BEFORE UPDATE ON stage_history BEGIN
    SELECT RAISE(ABORT,'append-only stage history');
END;
CREATE TRIGGER stage_history_no_delete BEFORE DELETE ON stage_history BEGIN
    SELECT RAISE(ABORT,'append-only stage history');
END;
CREATE TRIGGER demotion_pin_no_update BEFORE UPDATE ON demotion_pin BEGIN
    SELECT RAISE(ABORT,'append-only demotion pin');
END;
CREATE TRIGGER demotion_pin_no_delete BEFORE DELETE ON demotion_pin BEGIN
    SELECT RAISE(ABORT,'append-only demotion pin');
END;
