from pathlib import Path

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
p=W/'src/trader/risk/native_paper.py'
text=p.read_text(encoding='utf-8')
anchor='    async def commit_entry_async(self, entry: object) -> EntryCommitted:'
assert text.count(anchor)==1 and 'async def commit_system_async(' not in text
addition='''    async def commit_system_async(self, system: object) -> bool:
        """Retain the actual no-order SYSTEM FULL through the existing publisher."""
        _journal_repository_definition(self)
        captured = _check_native_paper_system(system, caller=True)
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("PAPER_SYSTEM_ACTUAL_PUBLISHER_UNAVAILABLE")
        publisher.check(self)
        now = self._clock_controller._clock.monotonic_ns()  # noqa: SLF001 -- Same captured original owner Clock.
        if type(now) is not int or now < 0 or now >= captured.deadline_ns:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_HORIZON_EXPIRED")
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            system=system,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued physical capture before the existing queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained publication worker and physical reaper.
            work._issued()  # noqa: SLF001
            backend._returned(work, result)  # noqa: SLF001 -- Actual backend return registry, never a supplied acknowledgement.
            work.check(caller=True)
            publisher.check(self)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperSystemCalculation or result.before is not captured.root:
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED")  # noqa: TRY301 -- Keep original physical retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
                _system_receipt_originals()
                if (
                    type(receipt) is not NativePaperSystemCommitReceipt
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("PAPER_SYSTEM_FULL_NOT_ACCOUNTED")  # noqa: TRY301 -- Same original physical result/retirement boundary.
                backend.verify_physical(work, receipt)
            elif receipt is not None:
                raise InvalidCommit("PAPER_SYSTEM_NO_EFFECT_CANNOT_HIDE_FULL")  # noqa: TRY301
            work._consumed = True  # noqa: SLF001 -- Same original observing Task consumes one actual return.
            backend._retire(work, receipt)  # noqa: SLF001
            _finish_native_paper_system(system)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.applied

'''
text=text.replace(anchor,addition+anchor,1)
text=text.replace('        "commit_journal_async",\n','        "commit_journal_async",\n        "commit_system_async",\n',1)
p.write_text(text,encoding='utf-8',newline='\n')
p=W/'src/trader/sys/service/paper_runtime.py'
text=p.read_text(encoding='utf-8')
text=text.replace('    PaperStateCalculation,\n','    PaperStateCalculation,\n    PaperSystemCalculation,\n',1)
text=text.replace('    _check_native_paper_journal,\n','    _check_native_paper_journal,\n    _check_native_paper_system,\n',1)
anchor='        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.READ:'
assert text.count(anchor)==1
text=text.replace(anchor,'''        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001 -- Distinct actual no-order SYSTEM capture.
            system = _check_native_paper_system(work._capture.system, caller=True)  # noqa: SLF001 -- Authentic original actor capture, not a donated horizon.
            deadline = min(deadline, system.deadline_ns)
'''+anchor,1)
text=text.replace('                | PaperJournalCalculation,\n','                | PaperJournalCalculation\n                | PaperSystemCalculation,\n',1)
p.write_text(text,encoding='utf-8',newline='\n')
print('Actual SYSTEM uses the existing retained publisher/worker, original receipt accounting and retirement')
