"""Keep Source execution and physical reap as separate original methods."""
from pathlib import Path

E=Path(__file__).parent
p=E/'query_source_methods.py.txt'
t=p.read_text(encoding='utf-8')
start=t.index('    async def _verify_primary_key_owned(')
begin=t.index('        finally:\n            try:\n                await life.paper.owner.run',start)
end=t.index('        return outcome\n',begin)
cleanup=t[begin+len('        finally:\n'):end]
cleanup=''.join(line[4:] if line.startswith('    ') else line for line in cleanup.splitlines(keepends=True))
cleanup='''    async def _finish_primary_key_owned(self, key: _PrimaryKey, outcome: _EconomicOutcome) -> None:
        life = key.lifecycle
'''+cleanup+'\n'
t=t[:begin]+'        finally:\n            await self._finish_primary_key_owned(key, outcome)\n'+t[end:]
end=t.index('    def _fault_primary_key(',start)
t=t[:end]+cleanup+t[end:]
p.write_text(t,encoding='utf-8')
p=E/'query_store_methods.py.txt'
t=p.read_text(encoding='utf-8')
t=t.replace('def publish(writer: WriterConnection) -> PaperObservedCalculation:  # noqa: PLR0915', 'def publish(writer: WriterConnection) -> PaperObservedCalculation:  # noqa: C901, PLR0912, PLR0915')
t=t.replace('raise RepositoryConflictError("PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT")\n','raise RepositoryConflictError("PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT")  # noqa: TRY301 -- Preserve original FULL-body exception for rollback identity.\n')
t=t.replace('raise RepositoryConflictError("PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD")\n','raise RepositoryConflictError("PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD")  # noqa: TRY301 -- Preserve original FULL-body exception for rollback identity.\n')
p.write_text(t,encoding='utf-8')
p=E/'assemble_query_disposition.py'
t=p.read_text(encoding='utf-8')
t=t.replace('except BaseException as body_error:  # noqa: BLE001 -- Keep the exact FULL-body exception for rollback identity.', 'except BaseException as body_error:  # Keep the exact FULL-body exception for rollback identity.')
t=t.replace('except BaseException as full_error:  # noqa: BLE001 -- Distinguish actual body rollback from unproved COMMIT outcome.', 'except BaseException as full_error:  # Distinguish actual body rollback from unproved COMMIT outcome.')
p.write_text(t,encoding='utf-8')
print('cache Source cleanup split; coherent Writer FULL marker comments retained')
