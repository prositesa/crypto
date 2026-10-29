"""E4/E5 fix re-trial catalogue (Claude 85437152, 2026-10-29). Test-only scratch.

The 9 survivors of e45-mut-campaign/rerun-v2 (same old/new text) plus 5 new mutants
of the finding-1/2 code. Each runs only its new witness test(s).
"""

S = "src/trader/store/"
X = "src/trader/execution/"
A = "src/trader/admin/audit/"
T = "tests/unit/"

MUTANTS = [
    {
        "id": "M06-audit-verify-skips-row-hash",
        "file": S + "audit_db.py",
        "old": (
            "                if digest != row[\"row_hash\"]:\n"
            "                    raise AuditIntegrityError(\"AUDIT_ROW_CHANGED\")\n"
        ),
        "new": "",
        "witness": [T + "store/test_e4_audit.py::test_tampered_head_row_body_or_hash_never_verifies"],
    },
    {
        "id": "M11-anchor-file-fsync-skipped",
        "file": A + "anchor.py",
        "old": "        os.fsync(descriptor)\n        os.fsync(parent)\n",
        "new": "        os.fsync(parent)\n",
        "witness": [
            T + "store/test_e4_audit.py::"
            "test_external_anchor_is_real_fsynced_bytes_bound_to_database_head"
        ],
    },
    {
        "id": "M12-anchor-history-not-bound-to-database",
        "file": A + "anchor.py",
        "old": "            if carried[\"row_hash\"] != observed_hash(current):\n",
        "new": "            if False:\n",
        "witness": [
            T + "store/test_e4_audit.py::"
            "test_anchor_detects_a_swapped_database_history_and_writes_no_receipt"
        ],
    },
    {
        "id": "M13-reservation-ledger-cas-dropped",
        "file": S + "repos/reservations.py",
        "old": (
            "    elif previous.get(\"ledger_revision\") != expected_revision:\n"
            "        raise RepositoryConflictError(\"RESERVATION_LEDGER_CAS_LOST\")\n"
        ),
        "new": "",
        "witness": [
            T + "store/test_e4_risk.py::"
            "test_native_reservation_ledger_stale_writer_loses_whole_book_cas"
        ],
    },
    {
        "id": "M14-tx1-durable-risk-check-not-required",
        "file": S + "repos/execution.py",
        "old": "                    raise RepositoryConflictError(\"DURABLE_RISK_CHECK_REQUIRED\")\n",
        "new": "                    pass\n",
        "witness": [
            T + "store/test_e4_tx1.py::"
            "test_tx1_refuses_self_consistent_verdict_that_was_never_durably_recorded"
        ],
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
        "witness": [
            T + "execution/test_ejournal.py::"
            "test_new_active_journal_entry_is_directory_fsynced_even_when_no_spare_can_allocate"
        ],
    },
    {
        "id": "M20-safety-record-accepts-non-reduce-only-exit",
        "file": X + "ejournal.py",
        "old": "            record.reduce_only\n            or record.key.purpose\n",
        "new": "            True\n            or record.key.purpose\n",
        "witness": [
            T + "execution/test_ejournal.py::"
            "test_entries_and_every_ai_action_never_fall_back[non-reducing-excess-close]"
        ],
    },
    {
        "id": "M21-emergency-config-directory-fsync-skipped",
        "file": X + "emergency_config.py",
        "old": "                pending = None\n                os.fsync(self._directory.fd)\n",
        "new": "                pending = None\n",
        "witness": [
            T + "execution/test_emergency_config.py::test_slot_rename_is_followed_by_a_directory_fsync"
        ],
    },
    {
        "id": "M22-emergency-config-equal-generation-overwrite",
        "file": X + "emergency_config.py",
        "old": "snapshot.generation <= current[1].generation",
        "new": "snapshot.generation < current[1].generation",
        "witness": [
            T + "execution/test_emergency_config.py::"
            "test_snapshot_generations_are_idempotent_but_never_regress"
        ],
    },
    # ---- new code of findings 1 and 2 ----------------------------------------------------
    {
        "id": "N1-generic-repository-allow-list-dropped",
        "file": S + "repos/base.py",
        "old": (
            "    if table not in GENERIC_WRITE_TABLES:\n"
            "        raise RepositoryError(\"OWNED_WRITER_REQUIRED\")\n"
        ),
        "new": "",
        "witness": [
            T + "store/test_e4_repositories.py::"
            "test_generic_repository_refuses_every_owned_state_or_authority_table"
        ],
    },
    {
        "id": "N2-dispatch-state-progression-unchecked",
        "file": S + "migrations/0004_dispatch_order_guards.sql",
        "old": "    OR NOT (\n        NEW.state = OLD.state\n",
        "new": "    OR NOT (\n        1\n",
        "witness": [
            T + "store/test_e4_journal.py::"
            "test_sent_dispatch_cannot_be_rearmed_or_rebound_by_any_sql_writer"
        ],
    },
    {
        "id": "N3-order-cum-qty-may-decrease",
        "file": S + "migrations/0004_dispatch_order_guards.sql",
        "old": "    OR CAST(NEW.cum_qty AS REAL) < CAST(OLD.cum_qty AS REAL)\n",
        "new": "",
        "witness": [
            T + "store/test_e4_journal.py::"
            "test_order_state_regression_or_identity_change_is_refused_by_sql"
        ],
    },
    {
        "id": "N4-emergency-claim-not-exclusive",
        "file": X + "ejournal.py",
        "old": (
            "            if record.key in self._sent:\n"
            "                return False  # Durable DISPATCH row, this boot or reloaded after a restart.\n"
        ),
        "new": "",
        "witness": [
            T + "execution/test_ejournal.py::"
            "test_emergency_claim_is_exclusive_and_a_reloaded_dispatch_is_already_handed"
        ],
    },
    {
        "id": "N5-chain-ignores-other-sinks",
        "file": X + "ejournal.py",
        "old": "            if key in self._sent or self._handed_elsewhere(key, index, routed):\n",
        "new": "            if key in self._sent:\n",
        "witness": [
            T + "execution/test_ejournal.py::"
            "test_key_sent_through_the_emergency_journal_before_a_restart_is_already_handed_after"
        ],
    },
]
