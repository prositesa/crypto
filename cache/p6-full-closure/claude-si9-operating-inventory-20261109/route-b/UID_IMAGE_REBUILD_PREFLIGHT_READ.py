import ast
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');B=Path(__file__).parent
HEAD='8c13362bbb7af8f33f0a16103cc9c5a1e84a4346'
def show(path):return subprocess.check_output(['git','-c','core.fsmonitor=false','show',HEAD+':'+path],cwd=R)
sha=lambda raw:hashlib.sha256(raw).hexdigest()
table_path=B/'E11_P6_CONTEXT_INPUT_TABLE.json';table=json.loads(table_path.read_text(encoding='utf-8'))
assert sha(table_path.read_bytes())=='0634f2f97e86cff522f62c92758641ccea612077b56358165777f4fc8a74dd67'
held={}
for path,digest in table['held_inputs'].items():
    actual=sha(show(path));assert actual==digest;held[path]=actual
direct=[]
for row in table['direct_router_changed']:
    path='deploy/router/'+row['context_name'];current=show(path)
    assert sha(current)==row['si8_sha256']
    direct.append({'path':path,'current_sha256':sha(current),'old_sha256':row['old_sha256']})
context=Path(table['actual_retained_context'])
wheel_path=context/'sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl'
members=[]
with zipfile.ZipFile(wheel_path) as wheel:
    for name in table['bootstrap']['actual_original_wheel_members_verified_equal_init_and_unequal_si8']:
        old=wheel.read(name);current=show('src/'+name);assert old!=current
        members.append({'member':name,'old_sha256':sha(old),'current_sha256':sha(current)})
sources={p:sha(show(p)) for p in ['deploy/router/Dockerfile','deploy/router/README.md','scripts/router_test_image.py','scripts/container_checks.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_safebox_bootstrap_context.py','tests/unit/deploy/test_image_release_coupling.py','tests/unit/deploy/test_image_role_kernel_view.py','tests/unit/deploy/test_safebox_pair_client.py','tests/safebox/approve/test_pairing_root_reference.py']}
cache_sources={name:sha((B/name).read_bytes()) for name in ('si9b_build.py','si9b_image_census.py','si9b_image_census_s1.py','si9b_census_s1_controls.py','IMAGE_BUILD_RECORD.json','IMAGE_CENSUS_SIDECAR.json','IMAGE_BUILD_RUN1_NOTE.txt')}
context_tool=ast.parse(show('scripts/deploy/build_image_context.py').decode('utf-8'))
router_files=next(ast.literal_eval(n.value) for n in context_tool.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ROUTER_FILES')
assert len(router_files)==24 and len(table['actual_all_32_rows'])==32
record=json.loads((B/'IMAGE_BUILD_RECORD.json').read_text(encoding='utf-8'))
candidate=R/'.claude/worktrees/run-si9b-image-8c13362b'
result={
'format':'uid.current-p6-image-rebuild-readonly-preflight.v1','source_head':HEAD,'status':'READONLY_RECIPE_NO_BUILD_OR_RUN_NOT_READY','table_sha256':sha(table_path.read_bytes()),'old_image_not_reusable':{'tar_sha256':record['steps']['7_export']['sha256'],'bytes':record['steps']['7_export']['bytes'],'reason':'Measured current2directCOPY inputs and3bootstrap package members differ. Kernel equality is not image equality.','direct':direct,'wheel_members':members},
'actual_existing_paths':{'old_builder':str(B/'si9b_build.py'),'corrected_static_reader':str(B/'si9b_image_census_s1.py'),'corrected_reader_controls':str(B/'si9b_census_s1_controls.py'),'old_record':str(B/'IMAGE_BUILD_RECORD.json'),'old_context':str(context),'retained_wheels':str(R/'.cache/claude-85437152/si9-context-3a37/wheels'),'source_context_tool':'scripts/deploy/build_image_context.py','source_bootstrap_tool':'scripts/deploy/build_sbox_bootstrap.py'},'cache_evidence_hashes':cache_sources,'current_source_hashes':sources,'held_source_inputs':held,
'input_closure':{'router_allowlist_count':24,'router_allowlist':list(router_files),'context_payload_files_excluding_manifest':32,'context_manifest_additional_file':True,'locked_wheels':record['steps']['3_wheels'],'lock_sha256':table['held_inputs']['deps/locks/safebox.lock'],'bootstrap':'Regenerate deterministic trader_safebox_bootstrap-0-py3-none-any.whl +source.json from EVERY current src/trader_safebox byte, embedded census and RECORD. No old wheel/source.json reuse or candidate SHA invented.','core_subset':'Original closed AST-only decoder over exact three venue trade_endpoints.py; no Core imports/evaluation.','base_manifest_digest':'sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604','reviewed_first_RUN_layer':'sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63'},
'finite_sequence':[
'Root fixes one immutable coherent source identity (8c code or explicitly qualified doc-only successor), claims its own clean DETACHED build W, complete RAW Gitblob/SHA256 inventory before/after. Existing author W/doc union not a moving build input. GIT_OPTIONAL_LOCKS=0 avoids old own index refresh; never relabel the retained run1 UNQUALIFIED.',
'Run CURRENT canonical default pregate on that exact frozen W; consume actual affected paths including architecture and image/context/bootstrap/release/role contracts before costly build. Reuse exact prior qualified inputs only; no baseoverride or forced scope. This preflight runs none.',
'Use existing builder sequence: git archive exact HEAD -> complete frozen context-input and inventory; copy exactly retained four wheels only after current locked hashes/RECORD/platform checks. No downloads or credentials for pure context generation.',
'Invoke current frozen build_image_context.py CLI below; it independently rechecks source/wheels before+after, rejects symlinks/special/unlisted/private paths, publishes only new owned output. Regenerated32 payload entries plus manifest must be fully measured and linked to source inventory.',
'Root creates a bounded SUCCESSOR of existing hardcoded si9b_build.py with ONLY exact chosen HEAD/frozen W/new output/tag/record constants; preserve old driver/record/context/tars. Do NOT run old hardcoded8e driver as if current; do not overwrite stable old upload-copy. Same actual recipe, no new builder/framework.',
'Use existing buildx build command with linux/arm64 --provenance=false --sbom=false --load; base/cache/dependencies must match original. No --no-cache/no blind package refresh acceptance. If reviewed layer606 differs, STOP/quarantine built output before export/transport; never repin the layer to pass.',
'Inspect image config/layers/architecture/entrypoint/volumes, export NEW tar, stream actual SHA256/size/R8 and compare unique upload candidate byte-for-byte. Tag/paths include source head, tar-derived R8 is measured separately. No new tar SHA or size guessed.',
'Run governed successor of CORRECTED S1 static census, using actual new record/tar/context/readers/source, preserving existing checks and hostile return-code controls. Static archive/wheel/layer/MF/ownership/ABI/KAT-text census only; unchanged reader bytes may reuse mechanism evidence but new image output must be read.',
'Only after Root reviews measured image/census: release finite native-table/image-record/expected-imagehash/R8-prefix/probe-pin/oracleAST and KIT stage1/final rebind successor. Derive actual changed pins; not global52a substitution or metadata-only image acceptance. Qualify affected source/protocol controls first.',
'Actual U0 APIs/getters/log configuration/carrier and U1 IDs/modes remain measured prerequisites. Root-owned staged ACK follows those actual captures, never an already-approved initial ACK. No transport/role/user effects or protected .3 window are authorized by this recipe.'
],
'existing_commands_not_executed':{
'freeze_candidate':['git','-c','core.fsmonitor=false','worktree','add','--detach',str(candidate),HEAD],
'default_pg':['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/pregate.py'),str(candidate)],
'context_template':'C:/Python314/python.exe -I <FROZEN_W>/scripts/deploy/build_image_context.py --source <NEW_WORK>/context-input --inventory <NEW_WORK>/context-inventory.json --wheelhouse <NEW_WORK>/wheels --output <NEW_WORK>/context --platform manylinux_2_41_aarch64',
'build_template':'docker buildx build --platform linux/arm64 --provenance=false --sbom=false --load -t trader-vps:0.2.1-si9b-8c13362b <NEW_WORK>/context',
'inspect_template':'docker image inspect trader-vps:0.2.1-si9b-8c13362b',
'export_template':'docker save trader-vps:0.2.1-si9b-8c13362b -o <NEW_CANDIDATE>/trader-vps-0.2.1-si9b-8c13362b-arm64.tar',
'candidate_not_created':not candidate.exists(),
'next_command_condition':'Root claim/final-source/defaultPG qualification first; these are existing-command candidates, NOT executed or released build instructions.'},
'native_test_boundary':{
'host_pure_data':'Context/wheel ZIP/RECORD/core subset assembly, full byte inventories, hash checks and S1 archive/layer census can run offline on development host; no project product imports or image entrypoint.',
'build_only':'Dockerfile RUN performs OS account/package provisioning and venv/pip --no-index --no-deps --no-compile installation. Cross-platform build utilities are BUILD, not product tests; no RUN pytest/trader selftest/role command exists. Prefer reviewed cached package layer; actual layer must hold.',
'forbidden':'Never docker run --platform linux/arm64 pytest/smoke/product import/role selftest on laptop; no emulated ARM acceptance.',
'actual_required':'Changed Python/runtime/FD/Root socket/UID/role/filesystem semantics require native Linux x86 development and official native aarch64 trader-test .3 run through canonical wrapper; actual RouterOS role/image/getter/mode/log requirements require governed user captures, not Docker or source inference. Reuse old passes only if actual inputs unchanged.',
'current_reusable':'Exact e277exec4 local+ARM4 and SI8pair98/health18 receipts remain bounded component evidence; not automatically acceptance of new wheel/image or full cohort.'},
'finite_pin_boundaries':{'kernel':'supervisor.py exact8aa667 unchanged; no automatic Kernel SHA change from IMAGE/wheel delta.','bootstrap':'new wheel, source.json and embedded MF/current package census; no active release/slot permission from bootstrap version0.','image_version':'Existing Dockerfile label0.2.1 and source-head suffixed tag recipe; official release/version disposition remains Root-owned.','transport':'Use NEW unique host tar/upload directory, keep original trader-vps-si9b-arm64.tar basename only as governed transport ABI; preserve old52a bytes. Optional to_docker_archive fallback only after actual RouterOS refusal/Root disposition, hash/R8/review changes again.','source':'Actual R8-linked opaque_root and hardcoded cleanup/transition paths in native table helpers plus DATA fixtures, actual tool hashes and native oracleAST require per-node source proof; oldda70 cannot be assumed if native literals change.','KIT':'Measured new image/archive/census expected hashes, paths, source HEAD/tree/file table and stage manifests; old2adc/52a artifacts remain historical, no user macros/unreviewed final stage.'},
'holds':['No build/import/tests/gates/worktree/source edits/router/deploy/image/device acts by reviewer.','Old builder hardcodes record and stable upload outputs: preserve before any governed successor, no rerun-overwrite.','Reviewed base digest does not pin newly fetched apt packages; package-layer mismatch is STOP, not acceptance.','Image runtime/API/getters/modes/log/whole-container exit/carrier/current actual ACK size and protected window remain HOLD.','No full5/6 or performance/readiness claim.']}
target=B/'UID_CURRENT_IMAGE_REBUILD_PREFLIGHT.json';target.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(sha(target.read_bytes()))
