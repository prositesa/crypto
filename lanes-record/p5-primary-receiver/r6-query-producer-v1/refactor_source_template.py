"""Refactor only the cache Source template into original read/write boundaries."""
from pathlib import Path

E=Path(__file__).parent
p=E/'query_source_methods.py.txt'
text=p.read_text(encoding='utf-8')
start=text.index('    async def _verify_primary_key_owned(')
read_start=text.index('            self._primary_key_current(key, caller=True)\n',start)
write_start=text.index('            await key.resources.enter_async_context(venue._lock)\n',read_start)
except_start=text.index('        except BaseException as failure:\n',write_start)
read=text[read_start:write_start]
read=read[:read.index('            if evidence is None:\n')]+'''            if evidence is None:
                return venue, None, (), source_before
            previous = TypeAdapter(OrderRecord).validate_json(dict(machine.orders)[key.key], strict=True)
            _changed, effects = apply_evidence(previous, evidence)
            return venue, evidence, effects, source_before
'''
read=''.join(line[4:] if line.startswith('    ') else line for line in read.splitlines(keepends=True))
read='''    async def _read_primary_key_owned(self, key: _PrimaryKey) -> tuple[PaperVenue, OrderEvidence | None, tuple[OrderEffect, ...], NativePaperSourceV2]:
        life = key.lifecycle
'''+read+'\n'
write=text[write_start:except_start]
write=''.join(line[4:] if line.startswith('    ') else line for line in write.splitlines(keepends=True))
write='''    async def _write_primary_key_owned(self, key: _PrimaryKey, venue: PaperVenue, evidence: OrderEvidence, effects: tuple[OrderEffect, ...], source_before: NativePaperSourceV2) -> None:
        life = key.lifecycle
        root, machine, record, served = key.root, key.machine, key.record, key.served
        if machine is None or record is None or served is None or key.task is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ORIGINAL_PLAN_REQUIRED")
'''+write+'\n'
replacement='''            venue, evidence, effects, source_before = await self._read_primary_key_owned(key)
            if evidence is None:
                key.state, key.reason = "HELD", "QUERY_NO_NATIVE_FACTS"
            elif any(effect.kind is EffectKind.PROTECT_FILL for effect in effects):
                key.state, key.reason = "HELD", "QUERY_PROTECTION_FORMAT_PENDING"
            else:
                await self._write_primary_key_owned(key, venue, evidence, effects, source_before)
'''
text=text[:read_start]+replacement+text[except_start:]
text=text[:start]+read+write+text[start:]
text=text.replace('except BaseException as failure:\n','except BaseException as failure:  # noqa: BLE001 -- Retain original physical failure through owned barrier and retirement.\n')
text=text.replace('            remaining = tuple()\n','            remaining = ()\n')
p.write_text(text,encoding='utf-8')
print('refactored cache-only Source read/write/retained failure boundaries')
