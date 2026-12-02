-- P10 conditional PAPER plans. Existing PAPER single writer and FULL transactions own these rows.
CREATE TABLE "plan" (
    "plan_id" TEXT PRIMARY KEY NOT NULL,
    "book" TEXT NOT NULL CHECK ("book" = 'PAPER'),
    "revision" INTEGER NOT NULL CHECK ("revision" >= 0),
    "status" TEXT NOT NULL,
    "request_json" BLOB NOT NULL,
    "record_json" BLOB NOT NULL,
    "observed_utc_ns" INTEGER NOT NULL CHECK ("observed_utc_ns" >= 0)
) STRICT;
CREATE TABLE "plan_event" (
    "plan_id" TEXT NOT NULL REFERENCES "plan" ("plan_id"),
    "revision" INTEGER NOT NULL CHECK ("revision" >= 0),
    "status" TEXT NOT NULL,
    "reason" TEXT,
    "record_json" BLOB NOT NULL,
    "observed_utc_ns" INTEGER NOT NULL CHECK ("observed_utc_ns" >= 0),
    PRIMARY KEY ("plan_id", "revision")
) STRICT;
CREATE INDEX "plan_status_index" ON "plan" ("book", "status", "plan_id");
