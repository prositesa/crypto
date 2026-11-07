import ast,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
P='tests/unit/execution/test_ownership_supplier.py'
selectors=[P+'::'+n for n in [
'test_position_absence_codec_distinguishes_projection_from_exchange_observation',
'test_position_absence_codec_refuses_donated_exchange_or_foreign_facts',
'test_position_absence_native_sql_pair_is_closed_data_not_adoption',
'test_actual_terminal_filled_reservation_and_order_stop_locking_only_after_audited_close_flat',
'test_ambiguous_or_active_closed_history_still_blocks_the_actual_intake_ownership_boundary',
'test_consecutive_origins_preserve_prior_flat_proof_after_current_position_replacement',
'test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do',
'test_ownership_history_projects_only_audit_rows_after_its_verified_head']]
tree=ast.parse((W/P).read_text(encoding='utf-8'))
count=0
for selector in selectors:
 name=selector.split('::')[1]
 nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name]
 assert len(nodes)==1,name
 cases=1
 for d in nodes[0].decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]); names=names.split(',') if isinstance(names,str) else names
   assert 'request' not in names
   assert isinstance(d.args[1], (ast.List,ast.Tuple))
   cases*=len(d.args[1].elts)
 count+=cases
(Path(__file__).parent/'FIRST_MECHANICS_SELECTION.json').write_text(json.dumps({'selectors':selectors,'literal_cases':count,'new_cases':13,'basis':'position materialization/history validation and absence DATA mechanics; no Source authority'},indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8');a=s.index('P6 is RUNNING, NOT READY. The claimed append-only position-absence');b=s.index('\n\n',a)
s=s[:a]+'P6 is RUNNING, NOT READY. Append-only absence codec/history and the owned FULL row primitive are authored. The primitive checks actual Writer connection, transaction, current row/audit sequence, Clock and adjacent original replace_pending; it does not authorize or commit a native pass. Strict history rejects forged, repeated, borrowed or unmatched full-pass references and materialized-row mismatch. New13 DATA/mechanics cases plus five genuinely affected original closed-position/history reader functions are prepared for first guarded x86 execution. Existing old named nodes remain exact; Ruff, format and strict mypy pass both whole files. No DELETE/schema/base/authorizer/Portfolio/trade_wiring change. Actual Source complete-pass/financial/account/Guard obligations and full publisher remain unfinished. No native acceptance yet. Evidence: native-position-absence-preflight-v1/FIRST_MECHANICS_SELECTION.json. Next: freeze this source and run only this exact scope with original all-source/image/cleanup guards.'+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Append-only absence codec/history and actual FULL row primitive authored; static2 pass. New13 plus five affected original reader/history functions prepared, UNRUN. Complete Source/publisher authorization and integrated acceptance remain open. |'
 elif line.startswith('- P6 authored append-only absence codec/history WIP'):
  lines[i]='- P6 authored append-only absence FULL row mechanics with strict native transaction/CAS and paired replay. Static2 pass; new13 plus affected history/reader scope UNRUN. No Source authority, DELETE/schema or capacity-release claim.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'selectors':len(selectors),'literal_cases':count,'new':13}))
