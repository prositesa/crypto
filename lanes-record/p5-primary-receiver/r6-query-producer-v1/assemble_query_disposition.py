"""Text-only accepted QUERY physical markers in original NativeWork/FULL."""

disposition = (E / "query_disposition.py.txt").read_text(encoding="utf-8")
split = disposition.index("_QUERY_DISPOSITIONS:")
classes, helpers = disposition[:split], disposition[split:]
native = once(native, "_JOURNAL_DATA_ORIGINALS = tuple(\n", classes + "_JOURNAL_DATA_ORIGINALS = tuple(\n")
native = once(native, "        PaperPrimaryEffectDebt,\n", "        PaperPrimaryEffectDebt,\n        _QueryDisposition,\n        PaperPrimaryQueryDisposition,\n")
native = once(native, "\n\n_JOURNAL_INPUT_CLASS", "\n\n" + helpers + "\n\n_JOURNAL_INPUT_CLASS")
native = once(native, "    async def commit_system_async(self, system: object) -> bool:\n", (E / "query_disposition_methods.py.txt").read_text(encoding="utf-8") + "\n    async def commit_system_async(self, system: object) -> bool:\n")
query_commit = node_text(native, ["NativePaperRiskRepository", "commit_primary_query_async"])
changed = once(query_commit, "        journal = captured\n", '''        if handle in _QUERY_DISPOSITIONS:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ONCE_DISPOSITION_REQUIRED")
        disposition = _QueryDisposition(captured, _QUERY_INPUTS[captured])
        _QUERY_DISPOSITIONS[handle] = disposition
        journal = captured
''')
changed = once(changed,
    '            raise InvalidCommit("PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE")\n',
    '            raise NativePaperPrimaryQueryPreQueueDeadlineError("PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE")\n')
changed = once(changed,
    '        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.\n',
    '        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.\n'
    '        disposition.work = work\n')
native = once(native, query_commit, changed)
native = once(native, '        "commit_primary_query_async",\n', '        "commit_primary_query_async",\n        "primary_query_disposition",\n        "release_primary_query_disposition",\n')

store = once(store, "    prepare_native_paper_query,\n", "    prepare_native_paper_query,\n    native_paper_query_disposition_writer,\n")
query_publish = node_text(store, ["PaperRepository", "_publish_native_primary_query"])
changed = once(query_publish, "        owner, financial, clock = self.owner, self.financial, self.owner.clock\n", "        owner, financial, clock = self.owner, self.financial, self.owner.clock\n        disposition = native_paper_query_disposition_writer(work, captured)\n")
begin = changed.index("            with writer.transaction():\n")
end = changed.index("            post_source: NativePaperSourceV2 | None = None\n", begin)
body = changed[begin:end]
body = body.replace("            with writer.transaction():\n", "            with writer.transaction():\n                disposition.markers += (\"ENTERED\",)\n                try:\n", 1)
body_start = body.index('                with writer.read_budget(check):\n')
inner = body[body_start:]
inner = "".join("    " + line if line.strip() else line for line in inner.splitlines(keepends=True))
body = body[:body_start] + inner + '''                    disposition.markers += ("BODY_DONE",)
                except BaseException as body_error:  # noqa: BLE001 -- Keep the exact FULL-body exception for rollback identity.
                    disposition.body_error = body_error
                    raise
'''
body = "".join("    " + line if line.strip() else line for line in body.splitlines(keepends=True))
changed = changed[:begin] + '''            try:
''' + body + '''            except BaseException as full_error:  # noqa: BLE001 -- Distinguish actual body rollback from unproved COMMIT outcome.
                if (
                    full_error is disposition.body_error and not writer.transaction_active
                    and disposition.markers == ("ENTERED",)
                ):
                    disposition.markers += ("ROLLED_BACK",)
                raise
            else:
                disposition.markers += ("COMMITTED",)
''' + changed[end:]
changed = once(changed,
    '            _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.\n',
    '            disposition.markers += ("RECEIPT",)\n'
    '            _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.\n')
store = once(store, query_publish, changed)
outputs.update({np_name:native,store_name:store})
