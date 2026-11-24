import hashlib,json,pathlib,shutil,zipfile
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61');proposal=b/'proposal-v1';delivery=proposal/'delivery';static=delivery/'static';static.mkdir(exist_ok=True)
for source,name in [('static-first-results.json','ruff-format-final3.json'),('mypy-normal.txt','strict-mypy-final3.txt'),('wheel-static-validation.json','wheel-zip-elf-data.json'),('dependency-metadata-closure.json','wheel-metadata-closure.json'),('dependency-wheels.json','wheel-provenance.json'),('import-closure-81dd.json','PROVISIONAL-import-readers-81dd.json')]:shutil.copyfile(b/'prep'/source,static/name)
errors={'kind':'observed first errors, retained; development only, no product tests','observations':[{'operation':'start sync','result':'LOCK_HELD exit1, no override'},{'operation':'AST parse active joined WT','result':'SyntaxError at brain_current_status.py83 conflict marker; stopped read, no import/execution/edit'},{'operation':'git reader short ref7199','result':'unresolved exit128; then exact7199ce179dd07f99a7b2a889dd6ae715e57195c7 used successfully'},{'operation':'C:/Python314/python.exe -m ruff','result':'No module named ruff; used existing canonical .venv tool'},{'operation':'ruff from inherited old default cwd','result':'cache access refused; switched canonical cwd + no-cache, no override'},{'operation':'new module Ruff first','result':'style/private-helper/retirement exception annotations fixed; raw ruff-first/second JSON retained in prep'},{'operation':'gate first Ruff','result':'PLR0912 branches14>12 at original closed retirement scope; narrow existing scope annotation expanded'},{'operation':'strictMypy follow-imports=skip first','result':'3 errors:2 unresolved imported helper-return Any +1 new case-return Any. New return cast explicit; final strict normal imports with actual81dd MYPYPATH GREEN3.'}],'runtime':'UNRUN'}
(delivery/'INITIAL-ERRORS.json').write_text(json.dumps(errors,indent=2)+'\n',encoding='utf-8')
readme='''PREPARED_NOT_ADOPTABLE_UNTIL_CLEAN_COHORT_PINS

This cache packet proposes ONE closed official linux_gate Root-role case, core-trade,
for Phase6 target test only, legB only, empty pytest args. It invokes exactly the
10 existing SCENARIOS unchanged with native=True. No product tests, Docker, native,
SSH, tracked source, branch pointers or active P7 packet were changed.

The existing UID broker start_sender does not return response bytes and cannot prove
this round-trip. Existing cli-installed has only five pure pytest wheels and a
closed installer fixture. Its module, behavior and original Root program strings,
S2/S3 reader implementations, OS/parent/FD/timer/cleanup protections are retained.
The additive precondition row is DATA; all existing root-control functions are held.

Case resources: only protected /scratch/linux-gate-installed-role/<nonce>/
core-trade-native/{packages,run}. Root controller owns the existing FD3 180-second
kernel timer, signal scope and subreaper. One own-session child keeps actual UID/GID0
(already in Core's production allowset), drops every capability/bounding/ambient set,
clears supplementary groups, sets no-new-privileges and parent-death SIGKILL, closes
inherited FDs except stdio/report4, checks actual parent/starttime/session/credentials,
and starts actual CoreServer/native SO_PEERCRED. No peer or allowed_uids patch.
The existing functional wait30s remains imported from FUNCTIONAL_JOURNAL_WAIT_MS.
Exhausting the existing total180s budget means failure, never partial success.

Exactly20 copied hash-pinned wheels resolve the conservative actual Core/test-helper
import surface: pydantic(+nativecore), cryptography/cffi, websockets, httpx2 and their
lockfile dependencies, plus existing five pytest wheels. Native ELF ARM bytes are
validated and unpacked privately, not mislabelled as pure ZIPs and not loaded on
Windows. No existing uid1000 venv, pip/build hooks, .pth or network install is used.
Static ZIP/ELF+METADATA inspection is DATA validation, not native acceptance.

NOT ADOPTABLE: gate/declaration preimages are exact81dd5fdb01092ad4d593bc51253680e5f6a1044a.
The final joined source head and public R3 contract hashes are deliberately UNBOUND.
The conservative reader closure uses81dd+known captured page fixtures; it is not a
claim about the final cohort. After clean joined public/source arrives, rebind every
actual required source/helper/data reader, re-evaluate closure, refresh exact patch
hunks, adopt the existing directtests-v1 paths, claim/commit/sync the three new paths,
and obtain one integrated exact-source review plus official selected gates. Never
copy this whole cached gate over a newer shared gate or alter an active P7 packet.

Only after that, the official invocation is:
python -I scripts/linux_gate.py router-pytest --leg B --label <exact-clean-head-label>
  --root-control core-trade --target test
No test selectors or arbitrary runner arguments are accepted. Archive actual outcome
and owned namespace cleanup through the existing official runner; preserve failure.

A future pass proves Core component request/stream/cleanup at actual allowed UID0
with minimal immutable domain input DATA. It does not prove production Core1001 to
Portal1002 separation, actual MarketHub ownership/refcounts/transports, real Portal
TLS/pairing/HTTP/SSE/default rendering, PAPER durable restart/recovery, full phase,
release/deploy or whole native acceptance. Those exit rows remain open.
'''
(delivery/'README.txt').write_text(readme,encoding='utf-8')
proof=json.loads((delivery/'STATIC-SOURCE-PROOF.json').read_text(encoding='utf-8'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest={'status':'PREPARED_NOT_ADOPTABLE_UNTIL_CLEAN_COHORT_PINS','owner':'Codex /root/p6_trade_server_controls; session01a20b61 win-naji','infrastructure_base':'81dd5fdb01092ad4d593bc51253680e5f6a1044a','target_cohort_head':None,'target_public_source_sha256':None,'case':'core-trade','scenario_count':10,'scenarios':proof['scenarios'],'scenario_module_sha256':'366a6a4fede9f106eca45c9987640df1583134f945c1dcff91c7ce2dcdf26f05','source_files':proof['files'],'patch':{'path':'core-trade-native-prebinding.patch','sha256':sha(delivery/'core-trade-native-prebinding.patch'),'git_apply_check_and_byte_roundtrip':'CACHE-PATCH-ROUNDTRIP.json'},'static':{'ruff_and_format':'GREEN3','strict_mypy':'GREEN3 with normal imports; MYPYPATH exact81dd reader','wheel_zip_elf':'20 exact hashes; static data only;1028 merged members;31340505 expanded bytes','wheel_metadata':'Linux aarch64 CPython3.14.8 dependency closure complete for20 pinned distributions; no extras','target_import_closure':'UNBOUND; provisional245 reader modules are not final joined-source acceptance','root_programs_byteheld':proof['root_role_programs_and_constants_all_byteheld'],'legacy_cli_module_byteheld_sha256':proof['legacy_cli_module_held_sha256'],'product_tests_windows':False,'runtime_runs':0},'resources':{'target':'test /172.31.0.3 only','leg':'B only','public_args':'none','child_uid_gid':[0,0,0],'peer_admission':'actual CoreServer.start/_serve/SO_PEERCRED; default allowset unchanged','caps':['CapInh=0','CapPrm=0','CapEff=0','CapBnd=0','CapAmb=0','NNP=1','groups=[]'],'parent':'PDEATHSIG SIGKILL + observed parent PID/starttime from existing bootstrap owner','process':'single owned child session + existing Root subreaper, wait/reap before removal','fds':'existing outer timer3; child stdio+report4 only; actual per-scenario FD equality','deadline':'existing kernel180s + existing cleanup2s unchanged; functional waits existing30s only','namespace':'protected nonce/core-trade-native/{packages,run}; held root directory identity; no global role prefix','report_bound':32768,'wheel_bound':33554432,'expanded_bound':134217728,'cleanup':'all descendants retired before held owned subtree unlink; uncertainty keeps fence'},'adoption_requirements':['exact clean joined cohort head/publicR3 and all required fixture/data/importer pins','re-evaluate actual joined import closure and ABI source contracts','adopt unchanged existing directtests-v1 after own source claims/sync','reconcile only exact additive gate hunks against newer shared infra; no whole-file replacement','one integrated independent exact source review and official selected qualifying gates','official Phase6 targettest runtime only after allocated capacity'],'active_P7_packet':'NOT_OPENED_OR_MODIFIED','runtime_acceptance':{'core_component':'UNRUN','production_cross_UID_role_split':'UNRUN','real_Hub':'UNRUN','full_Portal_default_UI':'UNRUN','PAPER_durable_restart_recovery':'UNRUN','whole_phase':'UNRUN','release_deploy':'UNRUN'},'proof_files':[]}
for p in sorted(delivery.rglob('*')):
 if p.is_file() and p.name!='MANIFEST.json':manifest['proof_files'].append({'path':p.relative_to(delivery).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size})
(delivery/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
archive=b/'core-trade-native-prebinding-v1.zip';entries={}
for p in sorted(proposal.rglob('*')):
 if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':entries['proposal-v1/'+p.relative_to(proposal).as_posix()]=p
for p in sorted((b/'wheels').glob('*.whl')):entries['wheels/'+p.name]=p
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
 for name,p in entries.items():z.write(p,name)
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None and set(z.namelist())==set(entries)
 for name,p in entries.items():assert z.read(name)==p.read_bytes()
receipt={'status':manifest['status'],'manifest_path':str(delivery/'MANIFEST.json'),'manifest_sha256':sha(delivery/'MANIFEST.json'),'patch_sha256':sha(delivery/'core-trade-native-prebinding.patch'),'archive_path':str(archive),'archive_sha256':sha(archive),'archive_bytes':archive.stat().st_size,'archive_entries':len(entries),'archive_CRC_and_all_bytes_readback':True,'source_files':proof['files'],'scenario_count':10,'wheels':20,'static':'Ruff/format/strictMypy3 GREEN; ZIP/ELF/METADATA as DATA only','runtime':'UNRUN','sync_start':'LOCK_HELD exit1 preserved'}
(b/'PREBINDING-RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps(receipt,indent=2))
