"""Independent E4/E5 mutant catalogue (Claude 85437152 review, 2026-10-29). Test-only scratch."""

S = "src/trader/store/"
X = "src/trader/execution/"
A = "src/trader/admin/audit/"

MUTANTS = [
    # ---- plan-named E4 mutations -----------------------------------------------------------
    {
        "id": "M01-M5-07-dispatch-dk-not-unique",
        "file": S + "migrations/0001_core.sql",
        "old": 'CREATE TABLE "dispatch" (\n    dk TEXT PRIMARY KEY,\n',
        "new": 'CREATE TABLE "dispatch" (\n    dk TEXT NOT NULL,\n',
        "witness": "tests/unit/store/test_e4_journal.py::test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate",
    },
    {
        "id": "M02-M5-08-repository-replace-blind-update",
        "file": S + "repos/base.py",
        "old": (
            "                    + \" AND \".join('\"' + name + '\"=?' for name in primary)\n"
            "                    + \" AND revision=?\"\n"
            "                )\n"
            "                result = writer.execute(sql, (*changed.values(), *key, expected_revision))\n"
        ),
        "new": (
            "                    + \" AND \".join('\"' + name + '\"=?' for name in primary)\n"
            "                )\n"
            "                result = writer.execute(sql, (*changed.values(), *key))\n"
        ),
        "witness": "tests/unit/store/test_e4_repositories.py::test_cas_loser_cannot_overwrite_or_leave_audit",
    },
    {
        "id": "M03-M5-85-audit-after-effect",
        "file": S + "repos/base.py",
        "old": (
            "                audit = Audit(writer, self.clock).append_pending(\n"
            "                    \"ROW_INSERT\", payload, self.context\n"
            "                )\n"
            "                insert_pending(writer, record, audit.sequence)\n"
        ),
        "new": (
            "                next_sequence = Audit(writer, self.clock).head().sequence + 1\n"
            "                insert_pending(writer, record, next_sequence)\n"
            "                audit = Audit(writer, self.clock).append_pending(\n"
            "                    \"ROW_INSERT\", payload, self.context\n"
            "                )\n"
        ),
        "witness": "tests/unit/store/test_e4_repositories.py::test_audit_is_inserted_before_materialized_effect",
    },
    {
        "id": "M04-E4-audit-update-trigger-removed",
        "file": S + "migrations/0001_core.sql",
        "old": (
            'CREATE TRIGGER "audit_log_no_update" BEFORE UPDATE ON "audit_log" BEGIN\n'
            "    SELECT RAISE(ABORT,'append-only row');\n"
            "END;\n"
        ),
        "new": "",
        "witness": "tests/unit/store/test_e4_journal.py::test_native_audit_triggers_refuse_raw_sql_without_writer_authorizer",
    },
    {
        "id": "M05-E4-core-synchronous-normal-accepted",
        "file": S + "migrate.py",
        "old": (
            "    if writer.settings.synchronous is not SynchronousMode.FULL:\n"
            "        raise MigrationError(\"FULL_WRITER_REQUIRED\")\n"
            "    if writer.query(\"PRAGMA synchronous\") != [(FULL_CODE,)] or writer.pragma_problems():\n"
            "        raise MigrationError(\"FULL_WRITER_PRAGMAS_REFUSED\")\n"
        ),
        "new": "",
        "witness": "tests/unit/store/test_e4_migrate.py::test_normal_is_refused_for_core_migrations",
    },
    # ---- independent E4 mutants -------------------------------------------------------------
    {
        "id": "M06-audit-verify-skips-row-hash",
        "file": S + "audit_db.py",
        "old": (
            "                if digest != row[\"row_hash\"]:\n"
            "                    raise AuditIntegrityError(\"AUDIT_ROW_CHANGED\")\n"
        ),
        "new": "",
    },
    {
        "id": "M07-schema-digest-not-checked",
        "file": S + "migrate.py",
        "old": "    if schema_hash != schema_digest(handle):\n",
        "new": "    if False:\n",
    },
    {
        "id": "M08-migration-script-outside-transaction",
        "file": S + "migrate.py",
        "old": (
            "        with writer.transaction():\n"
            "            for statement in statements(item.text):\n"
        ),
        "new": (
            "        if True:\n"
            "            for statement in statements(item.text):\n"
        ),
    },
    {
        "id": "M09-claim-sent-not-exclusive",
        "file": S + "journal_db.py",
        "old": (
            "                if old.state != \"CREATED\":\n"
            "                    return False\n"
        ),
        "new": "",
        "extra": ["tests/unit/execution/test_dispatch_runtime.py"],
    },
    {
        "id": "M10-mark-sent-from-any-state",
        "file": S + "journal_db.py",
        "old": (
            "        if old.state != \"CREATED\":\n"
            "            raise JournalConflictError(\"DB_NOT_SENDABLE\")\n"
        ),
        "new": "",
        "extra": ["tests/unit/execution/test_dispatch_runtime.py"],
    },
    {
        "id": "M11-anchor-file-fsync-skipped",
        "file": A + "anchor.py",
        "old": "        os.fsync(descriptor)\n        os.fsync(parent)\n",
        "new": "        os.fsync(parent)\n",
    },
    {
        "id": "M12-anchor-history-not-bound-to-database",
        "file": A + "anchor.py",
        "old": "            if carried[\"row_hash\"] != observed_hash(current):\n",
        "new": "            if False:\n",
    },
    {
        "id": "M13-reservation-ledger-cas-dropped",
        "file": S + "repos/reservations.py",
        "old": (
            "    elif previous.get(\"ledger_revision\") != expected_revision:\n"
            "        raise RepositoryConflictError(\"RESERVATION_LEDGER_CAS_LOST\")\n"
        ),
        "new": "",
        "extra": ["tests/unit/execution/test_reservations_handoff.py"],
    },
    {
        "id": "M14-tx1-durable-risk-check-not-required",
        "file": S + "repos/execution.py",
        "old": "                    raise RepositoryConflictError(\"DURABLE_RISK_CHECK_REQUIRED\")\n",
        "new": "                    pass\n",
        "extra": ["tests/unit/execution/test_native_tx1.py"],
    },
    # ---- plan-named E5 mutations -------------------------------------------------------------
    {
        "id": "M15-E5-ej-append-fsync-skipped",
        "file": X + "ejournal.py",
        "old": "            self._write_all(encoded)\n            os.fsync(self._file)\n",
        "new": "            self._write_all(encoded)\n",
        "witness": "tests/unit/execution/test_ejournal.py::test_reserve_and_mark_sent_are_real_fsynced_chain_before_a_send_witness",
    },
    {
        "id": "M16-E5-replay-twice-reaudits",
        "file": A + "replay.py",
        "old": (
            "            if (row.ej_file, row.ej_seq) in known:\n"
            "                continue\n"
        ),
        "new": "",
        "witness": "tests/unit/execution/test_ej_replay.py::test_merge_twice_is_idempotent_in_real_sql_and_keeps_original_source_immutable",
    },
    {
        "id": "M17-E5-entry-allowed-to-fall-back",
        "file": X + "ejournal.py",
        "old": "            if index and not safety_record(record):\n",
        "new": "            if False:\n",
        "witness": "tests/unit/execution/test_ejournal.py::test_entries_and_every_ai_action_never_fall_back",
    },
    # ---- independent E5 mutants -------------------------------------------------------------
    {
        "id": "M18-ej-torn-tail-accepted-on-reopen",
        "file": X + "ejournal.py",
        "old": "        if not checked.verified or checked.torn_tail:\n",
        "new": "        if not checked.verified:\n",
    },
    {
        "id": "M19-ej-new-file-directory-fsync-skipped",
        "file": X + "ejournal.py",
        "old": (
            "            os.posix_fallocate(descriptor, 0, self.capacity)\n"
            "            os.fsync(descriptor)\n"
            "            os.fsync(self._directory.fd)\n"
        ),
        "new": (
            "            os.posix_fallocate(descriptor, 0, self.capacity)\n"
            "            os.fsync(descriptor)\n"
        ),
    },
    {
        "id": "M20-safety-record-accepts-non-reduce-only-exit",
        "file": X + "ejournal.py",
        "old": "            record.reduce_only\n            or record.key.purpose\n",
        "new": "            True\n            or record.key.purpose\n",
    },
    {
        "id": "M21-emergency-config-directory-fsync-skipped",
        "file": X + "emergency_config.py",
        "old": "                pending = None\n                os.fsync(self._directory.fd)\n",
        "new": "                pending = None\n",
    },
    {
        "id": "M22-emergency-config-equal-generation-overwrite",
        "file": X + "emergency_config.py",
        "old": "snapshot.generation <= current[1].generation",
        "new": "snapshot.generation < current[1].generation",
    },
    {
        "id": "M23-chain-conflict-becomes-io-fallback",
        "file": X + "ejournal.py",
        "old": (
            "            try:\n"
            "                sink.reserve(routed)\n"
            "            except SinkFailureError:\n"
        ),
        "new": (
            "            try:\n"
            "                sink.reserve(routed)\n"
            "            except (SinkFailureError, JournalConflictError):\n"
        ),
    },
    {
        "id": "M24-volatile-accepts-non-safety-record",
        "file": X + "volatile.py",
        "old": "        if record.journal_source != self.name or not safety_record(record):\n",
        "new": "        if record.journal_source != self.name:\n",
    },
]
