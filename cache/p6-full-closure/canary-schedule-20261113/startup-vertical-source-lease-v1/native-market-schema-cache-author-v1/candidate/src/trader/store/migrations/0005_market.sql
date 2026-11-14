-- E4/S1 market metadata baseline only; D24 business market data remains in memory.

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

