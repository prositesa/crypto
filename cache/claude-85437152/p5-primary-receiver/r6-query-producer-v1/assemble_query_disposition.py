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
        disposition = _QueryDisposition(captured, _QUERY_INPUTS[captured], Lock())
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
helpers_census = '''_QUERY_DISPOSITION_REGISTRY_ORIGINAL = _QUERY_DISPOSITIONS
_QUERY_DISPOSITION_FUNCTIONS = tuple(
    (name, fn, fn.__code__, fn.__globals__, fn.__closure__,
     tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
    for name, fn in (("_query_disposition_cell", _query_disposition_cell),
                     ("native_paper_query_disposition_writer", native_paper_query_disposition_writer))
)


'''
native = once(native, '_NATIVE_PAPER_JOURNAL_LAYOUT = tuple(\n', helpers_census + '_NATIVE_PAPER_JOURNAL_LAYOUT = tuple(\n')
native = once(native, '    own = object.__getattribute__(repository, "__dict__")\n', '''    if _QUERY_DISPOSITIONS is not _QUERY_DISPOSITION_REGISTRY_ORIGINAL:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REGISTRY_REQUIRED")
    for name, fn, code, namespace, closure, cells, defaults, keywords in _QUERY_DISPOSITION_FUNCTIONS:
        if (
            globals().get(name) is not fn or fn.__code__ is not code or fn.__globals__ is not namespace
            or fn.__closure__ is not closure or fn.__defaults__ is not defaults or fn.__kwdefaults__ is not keywords
            or any(cell.cell_contents is not value for cell, value in zip(closure or (), cells, strict=True))
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
    own = object.__getattribute__(repository, "__dict__")
''')

store = once(store, "    prepare_native_paper_query,\n", "    prepare_native_paper_query,\n    native_paper_query_disposition_writer,\n")
store = once(store, "if TYPE_CHECKING:\n", "if TYPE_CHECKING:\n    from trader.risk.native_paper import _QueryDisposition\n")
store = once(store, "_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()\n", (E / "query_disposition_writer.py.txt").read_text(encoding="utf-8") + "_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()\n")
native = once(native, '        ("_native_primary_query_value", False),\n', '        ("_native_primary_query_value", False),\n        ("_native_query_disposition_writer", False),\n')
native = native.replace('                "_native_system_context",\n', '                "_native_system_context",\n                "_native_query_disposition_writer",\n')
native = once(native, '\n            "_native_system_context",\n', '\n            "_native_system_context",\n            "_native_query_disposition_writer",\n')
query_publish = node_text(store, ["PaperRepository", "_publish_native_primary_query"])
changed = once(query_publish, "        owner, financial, clock = self.owner, self.financial, self.owner.clock\n", "        owner, financial, clock = self.owner, self.financial, self.owner.clock\n        disposition = _native_query_disposition_writer(work, captured)\n")
begin = changed.index("            with writer.transaction():\n")
end = changed.index("            post_source: NativePaperSourceV2 | None = None\n", begin)
body = changed[begin:end]
body = body.replace("            with writer.transaction():\n", "            with writer.transaction():\n                disposition.markers += (\"ENTERED\",)\n                try:\n", 1)
body_start = body.index('                with writer.read_budget(check):\n')
inner = body[body_start:]
inner = "".join("    " + line if line.strip() else line for line in inner.splitlines(keepends=True))
body = body[:body_start] + inner + '''                    disposition.markers += ("BODY_DONE",)
                except BaseException as body_error:  # Keep the exact FULL-body exception for rollback identity.
                    disposition.body_error = body_error
                    raise
'''
body = "".join("    " + line if line.strip() else line for line in body.splitlines(keepends=True))
changed = changed[:begin] + '''            try:
''' + body + '''            except BaseException as full_error:  # Distinguish actual body rollback from unproved COMMIT outcome.
                if (
                    full_error is disposition.body_error and not writer.transaction_active  # type: ignore[redundant-expr]  # The original transaction context changes this property after the pre-FULL check.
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
query_publish = node_text(store, ["PaperRepository", "_publish_native_primary_query"])
changed = query_publish
for marker in ("ENTERED", "BODY_DONE", "COMMITTED", "RECEIPT", "ROLLED_BACK"):
    lines = []
    for line in changed.splitlines(keepends=True):
        if line.strip() == f'disposition.markers += ("{marker}",)':
            prefix = line[:len(line) - len(line.lstrip())]
            lines.append(prefix + 'with disposition.lock:\n')
            lines.append('    ' + line)
        else:
            lines.append(line)
    changed = ''.join(lines)
changed = once(changed, '                        disposition.body_error = body_error\n', '                        with disposition.lock:\n                            disposition.body_error = body_error\n')
store = once(store, query_publish, changed)
outputs.update({np_name:native,store_name:store})
