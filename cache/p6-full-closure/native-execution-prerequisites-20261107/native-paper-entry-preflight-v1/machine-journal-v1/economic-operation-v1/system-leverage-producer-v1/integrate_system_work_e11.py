from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings")
p = W / "src/trader/risk/native_paper.py"
s = p.read_text(encoding="utf-8")
s = s.replace("    seal: object\n\n\nclass NativePaperWork:", "    seal: object\n    system: object | None = None\n    system_owners: tuple[object, ...] = ()\n\n\nclass NativePaperWork:", 1)
s = s.replace("        journal: object | None = None,\n        read_deadline_ns:", "        journal: object | None = None,\n        system: object | None = None,\n        read_deadline_ns:", 1)
anchor = "        self._journal_owners = journal_owners\n"
assert s.count(anchor) == 1
block = '''        system_owners: tuple[object, ...] = ()
        if system is not None:
            captured_system = _check_native_paper_system(system, caller=True)
            actor, engine = captured_system.actor(), captured_system.engine()
            if (
                actor is None or engine is None
                or captured_system.repository is not owner
                or captured_system.root is not before
                or captured_system.task() is not task
                or any(value is not None for value in (unit, expiry, initial_state, entry, journal))
            ):
                raise InvalidCommit("PAPER_SYSTEM_SAME_ORIGINAL_WORK_REQUIRED")
            system_owners = (actor, engine, captured_system.lease)
        self._system, self._system_owners = system, system_owners
'''
s = s.replace(anchor, block + anchor, 1)
s = s.replace("        self._kind = (\n            NativePaperWorkKind.JOURNAL", "        self._kind = (\n            NativePaperWorkKind.SYSTEM\n            if system is not None\n            else NativePaperWorkKind.JOURNAL", 1)
s = s.replace("NativePaperPhysicalCommit | NativePaperJournalPhysicalCommit | None\n        ) = None", "NativePaperPhysicalCommit | NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt | None\n        ) = None", 1)
s = s.replace("            journal_owners=journal_owners,\n", "            journal_owners=journal_owners,\n            system=system,\n            system_owners=system_owners,\n", 1)
s = s.replace("            or self._journal_owners is not captured.journal_owners\n", "            or self._journal_owners is not captured.journal_owners\n            or self._system is not captured.system\n            or self._system_owners is not captured.system_owners\n", 1)
s = s.replace("        owner = self._owner\n        owner._store.check_metadata()", "        if self._kind is NativePaperWorkKind.SYSTEM:\n            _check_native_paper_system(self._capture.system, caller=caller, current=self._accounted_root is None)\n        owner = self._owner\n        owner._store.check_metadata()", 1)
s = s.replace("def _check_native_paper_system(value: object, *, caller: bool) -> _NativePaperSystemInput:", "def _check_native_paper_system(value: object, *, caller: bool, current: bool = True) -> _NativePaperSystemInput:", 1)
s = s.replace('    _system_actor_operation("_system_capture_current")(captured, caller=caller)', '    _system_actor_operation("_system_capture_current")(captured, caller=caller, current=current)', 1)
# Reuse the existing registered physical machine installation algorithm. Only
# the distinct receipt kind/seal admission changes; no math/reducer is copied.
s = s.replace("        self, work: NativePaperWork, receipt: NativePaperJournalPhysicalCommit\n    ) -> None:\n        \"\"\"Install", "        self, work: NativePaperWork, receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt\n    ) -> None:\n        \"\"\"Install", 1)
old = '''        _journal_receipt_originals()
        if (
            type(work) is not NativePaperWork
            or type(receipt) is not NativePaperJournalPhysicalCommit
        ):
            raise InvalidCommit("native PAPER exact JOURNAL accounting receipt required")
'''
new = '''        system = type(receipt) is NativePaperSystemCommitReceipt
        if system:
            _system_receipt_originals()
        else:
            _journal_receipt_originals()
        if (
            type(work) is not NativePaperWork
            or type(receipt) not in (NativePaperJournalPhysicalCommit, NativePaperSystemCommitReceipt)
            or (work._kind is NativePaperWorkKind.SYSTEM) != system  # noqa: SLF001 -- Exact original receipt/work variant.
        ):
            raise InvalidCommit("native PAPER exact JOURNAL accounting receipt required")
'''
assert old in s;s = s.replace(old, new, 1)
s = s.replace('''            receipt._seal is not _NATIVE_PAPER_JOURNAL_COMMIT_SEAL  # noqa: SLF001
            or receipt.work is not work''','''            receipt._seal is not (  # noqa: SLF001 -- Distinct actual FULL seals, same installer.
                _NATIVE_PAPER_SYSTEM_COMMIT_SEAL if system else _NATIVE_PAPER_JOURNAL_COMMIT_SEAL
            )
            or receipt.work is not work''',1)
s = s.replace('''        self, work: NativePaperWork, receipt: NativePaperJournalPhysicalCommit
    ) -> None:
        _journal_receipt_originals()
        if work._accounted_root is None:''','''        self, work: NativePaperWork, receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt
    ) -> None:
        if type(receipt) is NativePaperSystemCommitReceipt:
            _system_receipt_originals()
        else:
            _journal_receipt_originals()
        if work._accounted_root is None:''',1)
s = s.replace('''            _account_native_paper_journal(self, work, receipt)
        receipt.capture.backend.verify_physical''','''            if type(receipt) is NativePaperSystemCommitReceipt:
                _account_native_paper_system(self, work, receipt)
            else:
                _account_native_paper_journal(self, work, receipt)
        receipt.capture.backend.verify_physical''',1)
s = s.replace('''        _finish_native_paper_journal(work._capture.journal)  # noqa: SLF001 -- Original physical loan remains retained until actual reap/accounting.
        del self._works[work]''','''        if type(receipt) is NativePaperSystemCommitReceipt:
            _finish_native_paper_system(work._capture.system)  # noqa: SLF001 -- Actual completed physical SYSTEM loan.
        else:
            _finish_native_paper_journal(work._capture.journal)  # noqa: SLF001 -- Original physical loan remains retained until actual reap/accounting.
        del self._works[work]''',1)
s = s.replace('''            if type(receipt) is NativePaperJournalPhysicalCommit:
                _retire_native_paper_journal(self, work, receipt)''','''            if type(receipt) is NativePaperSystemCommitReceipt:
                _retire_native_paper_system(self, work, receipt)
            elif type(receipt) is NativePaperJournalPhysicalCommit:
                _retire_native_paper_journal(self, work, receipt)''',1)
s += '''

def _account_native_paper_system(
    repository: NativePaperRiskRepository, work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    _system_receipt_originals()
    if type(receipt) is not NativePaperSystemCommitReceipt:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACCOUNTING_RECEIPT_REQUIRED")
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_ACCOUNT(repository, work, receipt)


def _finish_native_paper_system(value: object) -> None:
    captured = _check_native_paper_system(value, caller=False, current=False)
    _system_actor_operation("_finish_system_capture")(captured)


def _retire_native_paper_system(
    repository: NativePaperRiskRepository, work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    _system_receipt_originals()
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_RETIRE(repository, work, receipt)
'''
# The same exact backend callback receipt union describes every current variant.
s = s.replace("NativePaperPhysicalCommit | NativePaperJournalPhysicalCommit", "NativePaperPhysicalCommit | NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt")
s = s.replace("| NativePaperSystemCommitReceipt | NativePaperSystemCommitReceipt", "| NativePaperSystemCommitReceipt")
p.write_text(s, encoding="utf-8", newline="\n")
print("SYSTEM capture/work/physical accounting integrated; actor/publisher observer path remains WIP")
