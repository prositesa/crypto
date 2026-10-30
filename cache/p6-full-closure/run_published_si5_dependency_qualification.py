from pathlib import Path
import ast, hashlib, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/p6-full-closure/published-si5-integration-20261030'; frozen=base/'native-first'
m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); assert m['head'].startswith('4de760cb2')
arch=['tests/architecture/test_tripwires.py::'+s for s in ('test_step_1b_scope_law_holds_in_src','test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','test_the_safe_box_grants_name_a_file_that_exists_and_the_plan','test_the_safe_box_adds_exactly_its_pinned_restricted_grants')]
arch+=['tests/safebox/frozen/test_boundary.py::'+s for s in ('test_the_manifest_lists_exactly_the_safe_box_files','test_every_safe_box_file_matches_its_manifest_sha256','test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock','test_importing_every_safe_box_module_loads_no_trader_and_no_other_package','test_ar_sb_03_keeps_signing_and_mail_inside_the_safe_box')]
affected=['tests/safebox/gate/test_attest.py','tests/safebox/attestd/test_sbox_client.py']
selectors=arch+affected
for selector in selectors:
 name,*parts=selector.split('::'); raw=(frozen/'source'/name).read_text(encoding='utf-8'); t=ast.parse(raw)
 for part in parts: assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part for n in t.body)==1,selector
 for n in ast.walk(t):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
   q=n.args[0] if n.args else next(k.value for k in n.keywords if k.arg=='argnames')
   if isinstance(q,ast.Constant) and isinstance(q.value,str): assert 'request' not in [s.strip() for s in q.value.split(',')]
changed=subprocess.check_output(['git','diff','--name-only','55c3f964c462f647663f09b823ecd2eb48b5fedc',m['head'],'--','src','scripts','tests'],cwd=root/'.claude/worktrees/wf_9d669769-6a3-9',encoding='utf-8').splitlines()
packet={'frozen_head':m['head'],'archive_sha256':m['archive_sha256'],'changed_dependencies':changed,'selectors':selectors,'rationale':'PublishedSI5 changes admission lease/decoder/Ledger/web/sbx +scopegrant/MANIFEST/import closure. Unchanged SI6A function AST is not behavior qualification; rerun actual affected producer/client plus exact changed architecture boundary before later full gates. No other qualified unrelated tests replayed.','source_sha256':{n:m['files'][n] for n in sorted(set(changed)|{s.split('::')[0] for s in selectors}) if n in m['files']}}
(base/'qualification-packet.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n')
runner=root/'.cache/p6-full-closure/frozen_native.py'
for label,scope in (('P6-PUBLISHED-SI5-ARCH-4de',arch),('P6-PUBLISHED-SI5-AFFECTED-4de',affected)):
 subprocess.run([sys.executable,'-I',str(runner),'pytest',str(frozen),label,'B',*scope],cwd=root,check=True)
