"""Create an OFFLINE plan and exact public asset copies; never a router operation."""
from pathlib import Path
import hashlib, json, os, subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-http-cleanup-676'
relative='.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1'
B=Path('\\\\?\\'+str(R/relative));assert not B.exists();B.mkdir()
head='4e84e1947d9e6424f7ff23cc60557fcaa73c85c5'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
assert git('rev-parse','HEAD').decode().strip()==head
assert not git('status','--porcelain','--','.',':(exclude)deploy/router/bootstrap.toml')
names=['scripts/lock.py','pyproject.toml','requirements.lock','requirements-dev.lock',*[f'deps/locks/{name}.lock' for name in ('core','dash','shim','harness','ctl','lab')]]
assert len(names)==10 and len(set(names))==10
rows=[]
target='/data/anyio-416-4e84e1947-20261112'
for name in names:
    raw=(W/name).read_bytes();assert raw==git('show',head+':'+name)
    p=B/'inputs'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    rows.append({'relative':name,'sha256':sha(raw),'bytes':len(raw),'src_state':'cache/'+relative.removeprefix('.cache/')+'/inputs/'+name,'dst':target+'/inputs/'+name,'mode':'0644'})
cli=R/'.claude/worktrees/run-p6-lock3a8-affected-a/scripts/sync_state.py'
assert sha(cli.read_bytes())=='c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247'
default=R/'.cache/sync-router/manifest.json'
plan={
 'format':'anyio.native-maintenance-transport-plan.v1',
 'status':'DRAFT_PLAN_ONLY_NO_REMOTE_EFFECTS_NOT_AN_EXECUTABLE_DEPLOY_MANIFEST',
 'source_head':head,'source_tree':git('rev-parse','HEAD^{tree}').decode().strip(),
 'source_review':'Root closed850 provenance finding SOURCE_ONLY; currentPG/runtime pending',
 'approval':'ANYIO-4.16-20261112; original native transport extension explicitly released by Root',
 'source_change':'Only AnyIO4.15.1->4.16.0, existing other pins/hashes unchanged',
 'target':{'host':'trader@172.31.0.3','port':22,'hostname':'trader-test','uid':[1000,1000,1000],'gid':[1000,1000,1000],'system':'Linux','machine':'aarch64','python':'3.14.8','glibc':'2.41','pip':'26.2.1','data_original_id':[66304,22549396,1000,1000,488],'data_id_semantics':['st_dev','st_ino','st_uid','st_gid','S_IMODE'],'image':'PENDING_CURRENT_ROUTEROS_CONFIG_DIGEST_JOIN_DO_NOT_USE_OLD_BASE_IMAGE_DIGEST'},
 'pr170_api':{'head':'3a8771be7fa963469f81c6db77ff1698cd00fc8e','path':str(cli),'sha256':sha(cli.read_bytes()),'entry':'original held_lock + make_context(canonical R) + locked_command(deploy --yes --manifest selected)','default_manifest_sha256':sha(default.read_bytes()),'default_manifest_changed':False,'selected_manifest_future_path':'.cache/sync-router/anyio-416-4e84e1947-20261112.json','auto_deploy':False,'retry':False,'lock_break':False,'allow_deletions':False},
 'minimum_original_resolver_assets':rows,
 'minimum_original_resolver_asset_count':10,'minimum_original_resolver_asset_bytes':sum(r['bytes'] for r in rows),
 'not_transferred':['deploy/router/bootstrap.toml','any credential/key/env file','product source tree','cached native venv','safebox.lock (unaffected standalone SI0 copied subset)','AnyIO wheel (resolver obtains genuine index result, approved local wheel remains evidence)'],
 'directories_to_create_only_after_root_release':[target,target+'/inputs',target+'/inputs/scripts',target+'/inputs/deps',target+'/inputs/deps/locks',target+'/tmp',target+'/out'],
 'bootstrap_protocol':[
  'Root first closes or explicitly suspends the SI9 protected operation using its original protocol; no overlap or direct cleanup of SI9 files. Root keeps ordinary .3 queue reserved throughout maintenance.',
  'Qualify current native original /data dev/ino/uid/gid/mode against [66304,22549396,1000,1000,488] via held O_DIRECTORY|O_NOFOLLOW FDs before creating anything; exact hostname/Linux/aarch64/Py3.14.8/UID/GID/glibc/pip must match. Never adopt a replacement /data identity.',
  'Require task basename completely absent, including symlink and error cases; a repeated attempt or existing name is HOLD, not idempotent adoption. Create only the seven declared directories via original scoped bootstrap pattern, immediately capture their real dev/ino/mode/owner IDs and persist host receipt before file transport.',
  'Finite native observer records current RouterOS image-config digest outside secret-bearing env-current output. Join that actual config ID to native identity; original resolution image field must truthfully identify current carrier, not historical base manifest.',
 ],
 'deploy_protocol':[
  'Before execution prepare and review a new exact selected manifest and local asset checker. All ten entries share one local checker that verifies current source/bytes, static evidence, actual qualified control receipts, native bootstrap directory IDs and exact pinned default/selected manifests before copy. Original deploy_plan/run_tests executes it, not a hand-built SCP loop.',
  'Each entry uses mode0644, restart=null and a bounded original-API after selfcheck joining recorded parent IDs, exact file SHA/size/uid/gid/mode/nlink1, and unchanged /data ID before/after. A copied script is only compiled/read in selfcheck; resolving is a separate bounded step.',
  'Reuse source-reviewed same-hold API adapter structure, with NEW exact one-shot Root ACK and current public input pins, under original sync mutex. Fresh absence checks for each destination and .sync-new/.sync-prev occur inside the acquired original hold BEFORE one original locked_command(deploy). No lock break/age adoption/retry.',
  'Preserve original tests-before-copy, per-entry after check, rollback and first-failure stop. Original after timeout120s is sufficient for metadata/hash selfchecks; DO NOT run the full resolver as an after command or extend that timeout.',
  'After successful original deploy capture an original-ID join of all ten files and sidecar absence, and preserve any partial transfer exactly. Each failed entry leaves its actual rollback status; no claim that prior successful entries were rolled back.',
 ],
 'native_resolve_protocol':[
  'After transport only, Root reviews a finite maintenance controller; transfer that extra controller through the same deploy API with its own checksum/static/refusal controls and new exact manifest if needed. The ten inputs above are the original resolver minimum, not a claim the controller already exists.',
  'Controller opens the existing /data/test-runs/.runner.lock with O_NOFOLLOW, takes nonblocking flock without truncating/rewriting the original record, and requires its captured record to be empty. Nonempty/unresolved/root-role/stale metadata or held flock means HOLD; do not create/delete/repair it or judge stale by time. Join original runs-dir and lockfile IDs. Keep FD inherited/held until child and process group are reaped; ordinary gate can never overlap resolution.',
  'Revalidate all ten source bytes and original directory IDs before launch and after completion. Driver runs python3 -I -B with the original scripts/lock.py command below, --dry-run inside unchanged resolve_command, no package installation/venv edit. TMPDIR points only to the newly owned task/tmp; PYTHONDONTWRITEBYTECODE=1; pip remains isolated/no-cache/only-binary/quiet.',
  'Use a new owned process session with a600s total resolver cap. Bound captured stdout/stderr and resolution JSON to1MiB each. On cap/failure retain original outcome, terminate only this owned group, wait5s then SIGKILL only if still owned/live, wait5s and drain5s. No success/cleanup claim until group absence and original child reap are observed. Host supervisor timeout must exceed the explicit615s drain bound; overrun/scheduling is reported, not declared a hard wall.',
  'Write actual resolution JSON only from the original CLI. Validate format1/arch aarch64/python3.14.8/pip26.2.1/glibc2.41/actual image/cutoffNov9, exact pin_change, all original closure sets, all other version+wheel hashes, approved AnyIO pure-wheel hash. Root supplies truthful actual image string in argv; no placeholders reach execution.',
 ],
 'native_command_template': ['python3','-I','-B',target+'/inputs/scripts/lock.py','--root',target+'/inputs','resolve','--arch','aarch64','--python','ACTUAL_MEASURED_PYTHON_PATH','--hold-from',target+'/inputs/requirements-dev.lock','--change-pin','anyio==4.16.0','--change-pin-sha256','c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026','--uploaded-prior-to','2026-11-09T00:00:00Z','--image','ACTUAL_CURRENT_ROUTEROS_IMAGE_CONFIG_DIGEST', '--out',target+'/out/resolution-aarch64.json'],
 'capture_and_cleanup_protocol':[
  'Read-only bounded capture returns exact report/log bytes and metadata; host hashes/save them before cleanup, preserves exit/source-before-after/child-reap/group-empty witnesses. No credentials, environment dumps, supout or product data are read.',
  'Cleanup is a separate Root-reviewed scoped action only after output archived and processes confirmed retired. Unlink only exact recorded single-link files (ten installed inputs, explicitly installed controller, own output/logs) joined to original retained parent FDs and captured identities. Do not use broad rm/rmtree/find deletion or delete original .runner.lock/native venv/SI9 paths.',
  'Original resolver and pip normally clean their own TMPDIR children. Any unexpected tmp entry, surviving subprocess, file-ID drift, .sync sidecar or unknown name causes HOLD with explicit leftover census; no invented ownership or blind recursive cleanup. Remove only the seven original empty directories via matching FDs/IDs, deepest first, and verify task basename absent with original /data ID unchanged.',
  'A failed/uncertain cleanup preserves evidence and holds .3. No reuse of this taskdir/label and no second resolution until original failure is diagnosed and Root releases an explicit next attempt.',
 ],
 'offline_join_after_both_real_architectures':[
  'Obtain independent genuine x86_64 resolution using same exact inputs/flags on actual Linux x86 host. No ARM emulation and no reuse of old ARM report as current.',
  'Run original updated scripts/lock.py merge against a separate owned output layout containing only generated groups. Both reports must agree on declared change and actual target rows before writes. Do not call the withdrawn linux_gate lock command.',
  'Verify every unchanged package version, wheel filename/hash and closure against original manifest. Restore standalone safebox.lock and its manifest row by exact byte/row copy only after matching all four unchanged runtime pins, per original SI0 header; no SafeBox source/manifest override.',
  'Move only six affected AnyIO lock rows plus generated manifest/provenance and truthful release-age metadata/policy to source together. Existing3day minimum retained; no supplied lock counts or optimistic phase acceptance. Current authoritative gates/native cancellation target/final train remain required.',
 ],
 'open_before_execution':['Root currentPG and source/control qualification on4e84','Root .3 window disposition after SI9 continuity','Finite bootstrap/check/controller/cleanup implementations and hostile/refusal tests','Current actual directory/runner-lock/image identity receipts','New exact original API selected manifest+one-shot Root release','Native worker output capture and original-owned cleanup acceptance'],
 'remote_operations_performed':[], 'product_install_or_source_lock_change':False,
}
(B/'TRANSPORT_PLAN_DRAFT.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'plan':relative+'/TRANSPORT_PLAN_DRAFT.json','sha256':sha((B/'TRANSPORT_PLAN_DRAFT.json').read_bytes()),'inputs':len(rows),'bytes':sum(r['bytes'] for r in rows),'source_head':head,'status':plan['status']},indent=2))
