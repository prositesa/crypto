

### L10 planned Core-owned schema export (cache proposal, 2026-11-14)

The proposed `release.schemas` is a NEW Root UID0-only READ on the existing Core1001 `core.sock`, using AdminWire v1. Its exact reply is ordered `core.db`, `market.db`, each with database_name, version, migration_name, checksum, schema_sha256 and observed_utc_ns. The values are original current SchemaFact observations, not source versions, SQLite PRAGMA epochs, paper.db substitutes, absent-file zeroes or manifest compatibility ranges. Missing or uncertain owners answer UNAVAILABLE; the current Native release path remains schemas=None/HOLD.

The Core observation borrows the existing async read_snapshot/ReaderThread. The original Market metadata getter runs through a service-owned RetainedJob. One registered outer Clock deadline bounds acceptance of the pair; existing relative native waits may leave late work, which stays retained and physically retired through the existing factory before Store disposal. No Root SQLite reader, Writer, financial operation or authority is introduced. The exact metadata10 dependency is a separate UNQUALIFIED cache overlay; conflicting current P5 retained startup/app tests are unapplied. This proposal is not a development merge, installed/native fact, default-PAPER proof or B12/L10/Phase6 acceptance.
