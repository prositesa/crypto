from pathlib import Path
import ast, hashlib, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/p6-full-closure/parallel-closure-20261030/root-adopt-control-charter'; frozen=base/'native-first'; m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); assert m['head'].startswith('de936684f')
control=json.loads((root/'.cache/p6-full-closure/parallel-closure-20261030/control-worker/selectors.json').read_text(encoding='utf-8'))
charter=json.loads((root/'.cache/p6-full-closure/safebox-charter-v1/selectors.json').read_text(encoding='utf-8'))
arch=['tests/architecture/test_tripwires.py::'+s for s in ('test_step_1b_scope_law_holds_in_src','test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','test_the_early_brain_grants_name_a_file_that_exists_and_the_plan','test_the_early_brain_adds_exactly_its_pinned_restricted_grants')]
arch+=['tests/safebox/frozen/test_boundary.py::'+s for s in ('test_the_manifest_lists_exactly_the_safe_box_files','test_every_safe_box_file_matches_its_manifest_sha256','test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock','test_importing_every_safe_box_module_loads_no_trader_and_no_other_package','test_ar_sb_03_keeps_signing_and_mail_inside_the_safe_box')]
focus=['tests/unit/brain/test_control_worker.py','tests/safebox/test_charter.py',*charter['affected_existing_selectors']]
for selector in arch+focus+[r['selector'] for r in control['selectors']]+charter['selectors']:
 name,*parts=selector.split('::'); tree=ast.parse((frozen/'source'/name).read_text(encoding='utf-8'))
 for part in parts:
  assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part for n in tree.body)==1,selector
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
   arg=n.args[0] if n.args else next(k.value for k in n.keywords if k.arg=='argnames')
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str): assert 'request' not in [x.strip() for x in arg.value.split(',')]
packet={'head':m['head'],'files':m['file_count'],'archive_sha256':m['archive_sha256'],'architecture':arch,'focus':focus,'claim':'first new56 AST control cases/new28charter functions +10 actually affected oldLedger/Web selectors; actual collection count determined by pytest','IR09':'negative causal test authored separately; this old frozen charter test set does not cover expiry crossing; production4fee unchanged','all_frozen_source_sha256':m['files']}
(base/'first-selector-packet.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n')
runner=root/'.cache/p6-full-closure/frozen_native.py'
for label,selectors in (('P6-CONTROL-CHARTER-ARCH-de9',arch),('P6-CONTROL-CHARTER-FIRST-de9',focus)):
 subprocess.run([sys.executable,'-I',str(runner),'pytest',str(frozen),label,'B',*selectors],cwd=root,check=True)
