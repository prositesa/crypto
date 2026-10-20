from pathlib import Path
import ast,json,hashlib
from datetime import datetime,timezone
base=Path('.cache/p4-impl/R11/resume-20261019')
receipt=base/'market-source-final-comment-repair/receipt.json'
pins=json.loads(receipt.read_text())['source_pins']
bridge=Path('src/trader/admin/ctl/market_source.py')
current=bridge.read_text(encoding='utf-8')
prior=current.replace('            operation._active  # noqa: SLF001 - fixed native producer/controller private protocol\n            for operation in operations\n','            operation._active\n            for operation in operations  # noqa: SLF001 - fixed native producer/controller private protocol\n').replace('            for symbol, row in self._store()._records.items()  # noqa: SLF001 - fixed native producer/controller private protocol\n            if row.venue is venue\n','            for symbol, row in self._store()._records.items()\n            if row.venue is venue  # noqa: SLF001 - fixed native producer/controller private protocol\n')
priorhash=hashlib.sha256(prior.encode()).hexdigest()
oldpins=json.loads((base/'market-source-statics-repaired/receipt.json').read_text())['source_pins']
assert priorhash==oldpins[str(bridge).replace('\\','/')]
assert ast.dump(ast.parse(prior),include_attributes=False)==ast.dump(ast.parse(current),include_attributes=False)
history=base/'market-source-source-history/final-comment-preimage'
history.mkdir(exist_ok=False)
(history/'market_source.py').write_bytes(prior.encode())
dest=base/'market-source-source-history/final-frozen'
for f,want in pins.items():
    data=Path(f).read_bytes();assert hashlib.sha256(data).hexdigest()==want
    target=dest/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
registry=next(n for n in ast.parse(current).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_CALLSITES' for t in n.targets))
callsite_source=ast.get_source_segment(current,registry)
report={
 'utc':datetime.now(timezone.utc).isoformat(),'status':'SOURCE_FROZEN_RUNTIME_PENDING',
 'source_pins':pins,'static_receipt':str(receipt),'static_receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),
 'mypy_comment_only_preimage':{'path':str(history/'market_source.py'),'sha256':priorhash,'AST_equal':True,'mypy_receipt':'market-source-statics-repaired/receipt.json'},
 'first_draft_history':'market-source-source-history/first-syntax-valid/proof.json',
 'first_actual_static_RED':'market-source-statics-first.json',
 'actual_formatter_static_RED':'market-source-statics-repaired/receipt.json',
 'callsite_table':callsite_source,
 'repairs':[
  'Full native collaborator identity validation and exact class/family/key/callsite/positive-terminal table replaces prefix acceptance.',
  'Actual listing removal emits per-key instrument/book/series deletion patches, preserving unrelated immutable rows.',
  'Current native active BOOK entry and native current LIVE connection are required at completion, with actual terminal references checked around output copies; standby work grants no repair.',
  'Native book transition receipt and facts evaluation times are retained separately from last verification; no collection-now stamp.',
  'PROOF current standing only completes; queued/noncurrent work closes. Actual new request closes host namespace (venue,*), matching (venue,symbol) repair; pending/read-only query is unchanged.',
  'Series terminal retains actual changed aggregate frame keys produced by original aggregation; unchanged coarse graphs are not recopied. Only invoking scope is repaired.',
  'Schedule governing comparison ignores fetched_utc_ns; full original raw observation remains retained.',
  'Private bridge invocation/control metadata prunes ended/aborted entries on next actual operation.',
 ],
 'limits':[
  'No runtime or product import/test executed by this source owner; root owns bounded runtime.',
  'Original legacy quality corrected judgment UTC remains unavailable; no ENTRY/source freshness/complete R11/durability grant.',
  'Schedule child SESSION publication may stale first changed schedule. A later actual unchanged read repairs only where original held-session freshness path skips new child publication. Empty/unrepresented groups can remain conservatively closed; no rebase/hidden retry.',
  'Native standby handover or link-listed work affected by other actual family writes may remain closed until a later real completed native transition.',
  'Private source operations are native in-process bookkeeping, not public caller DTO or token authority.',
 ],
}
out=base/'market-source-source-freeze.json'
with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
print(str(out),hashlib.sha256(out.read_bytes()).hexdigest())
