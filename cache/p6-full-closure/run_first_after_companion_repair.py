from pathlib import Path
import ast, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'; frozen=base/'native-companion-repair'; m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); assert m['head'].startswith('47fe844d4')
old=json.loads((base/'selector-packet.json').read_text(encoding='utf-8'))
arch=['tests/architecture/test_tripwires.py::'+s for s in ('test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant','test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it','test_si7_local_sql_row_is_identity_owned_and_confined_to_its_validator','test_si7_local_sql_row_cannot_hide_another_delete_context')]
scopes=[('P6-SQL-COMPANION-REPAIR-47f',arch),('P6-INSTALLED-PROJECTION-FIRST-47f',old['image_first']),('P6-CONTROL-CHARTER-BASELINE-47f',old['new_first_with_IR09_causal_negative'])]
for _,selectors in scopes:
 for selector in selectors:
  name,*parts=selector.split('::'); tree=ast.parse((frozen/'source'/name).read_text(encoding='utf-8'))
  for part in parts: assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part for n in tree.body)==1,selector
  for n in ast.walk(tree):
   if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
    arg=n.args[0] if n.args else next(k.value for k in n.keywords if k.arg=='argnames')
    if isinstance(arg,ast.Constant) and isinstance(arg.value,str): assert 'request' not in [s.strip() for s in arg.value.split(',')]
(base/'companion-selector-packet.json').write_text(json.dumps({'head':m['head'],'archive_sha256':m['archive_sha256'],'scopes':scopes,'known_causal_negatives':['test_proposal_expiring_after_actual_audit_append_rolls_back_everything','test_real_unix_cancelled_start_closes_owned_writer_before_test_cleanup'],'claim':'Native first run; original failed scopes preserved. Last cohort is intentionally baseline with expected negative failures, never readiness/wholephase GREEN.'},indent=2)+'\n',encoding='utf-8',newline='\n')
runner=root/'.cache/p6-full-closure/frozen_native.py'
for label,selectors in scopes:
 subprocess.run([sys.executable,'-I',str(runner),'pytest',str(frozen),label,'B',*selectors],cwd=root,check=True)
