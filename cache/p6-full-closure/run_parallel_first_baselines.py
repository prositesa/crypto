from pathlib import Path
import ast, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'; frozen=base/'native-first'
m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); assert m['head'].startswith('37c19c6ed')
arch=['tests/architecture/test_tripwires.py::'+s for s in ('test_step_1b_scope_law_holds_in_src','test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','test_the_safe_box_grants_name_a_file_that_exists_and_the_plan','test_the_safe_box_adds_exactly_its_pinned_restricted_grants','test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant','test_every_text_open_and_decode_names_utf8')]
arch+=['tests/safebox/frozen/test_boundary.py::'+s for s in ('test_the_manifest_lists_exactly_the_safe_box_files','test_every_safe_box_file_matches_its_manifest_sha256')]
image=['tests/unit/deploy/test_brain_startup_coordinator.py','tests/unit/service/test_brain_installation.py','tests/unit/deploy/test_entrypoint_static.py::test_image_identities_groups_directory_modes_and_closed_build_context','tests/unit/deploy/test_image_context.py']
charter=json.loads((root/'.cache/p6-full-closure/safebox-charter-v1/selectors.json').read_text(encoding='utf-8'))
new=['tests/unit/brain/test_control_worker.py','tests/safebox/test_charter.py',*charter['affected_existing_selectors']]
for selector in arch+image+new:
 name,*parts=selector.split('::'); tree=ast.parse((frozen/'source'/name).read_text(encoding='utf-8'))
 for part in parts: assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part for n in tree.body)==1,selector
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
   arg=n.args[0] if n.args else next(k.value for k in n.keywords if k.arg=='argnames')
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str): assert 'request' not in [s.strip() for s in arg.value.split(',')]
(base/'selector-packet.json').write_text(json.dumps({'head':m['head'],'archive_sha256':m['archive_sha256'],'arch':arch,'image_first':image,'new_first_with_IR09_causal_negative':new,'expected_IR09':'One new expiry-crossing negative is expected to fail on preserved4fee; never qualified GREEN from expected failure; preserve all actual outcomes and stop dependent steps. Other first scopes unrun, all original failures retained.'},indent=2)+'\n',encoding='utf-8',newline='\n')
runner=root/'.cache/p6-full-closure/frozen_native.py'
for label,selectors in (('P6-SQL-SCOPE-REPAIR-37c',arch),('P6-INSTALLED-PROJECTION-FIRST-37c',image),('P6-CONTROL-CHARTER-BASELINE-37c',new)):
 subprocess.run([sys.executable,'-I',str(runner),'pytest',str(frozen),label,'B',*selectors],cwd=root,check=True)
