"""Bind the current source-only integration delivery without granting phase acceptance."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
H='59016bd750c82c31467cf7a4bf73207fda908a67'
O=C/'.cache/integration/p6-phase-join-01a20b61/p5-integration-delivery-59016-v1'
def git(*args):
    return subprocess.check_output(['git','-C',str(R),*args])
if O.exists() or git('rev-parse','HEAD').decode().strip()!=H or git('status','--porcelain') or git('rev-parse','refs/remotes/origin/codex/p6-phase-join-01a20b61').decode().strip()!=H:
    raise RuntimeError('Require unused delivery and exact clean pushed carrier')
if git('diff','--name-only','a4ab09c10644d54434e234ac699ab24e96ff8d07',H,'--','src','deploy','scripts','tests'):
    raise RuntimeError('Evidence successor changed product/tests')
source43=json.loads((C/'.cache/integration/p6-activation-pipeline-01a20b61/final43-followup-repair-v1/source-guard.json').read_bytes())
source8=json.loads((C/'.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2/delivery/MANIFEST.json').read_bytes())
schema=git('show','--format=','--name-only','bab07127620ae9b45578fc8d181a54daa7e03b84').decode().splitlines()
public=git('show','--format=','--name-only','6d869b2c874ebd57a7b82a99771d0123403f3068').decode().splitlines()
code=lambda paths: sorted(p for p in paths if p.startswith(('src/','deploy/','scripts/','tests/')))
groups={
 'released_bounded_metadata':code([*schema,'src/trader/store/migrate.py']),
 'released_public_r3':code(public),
 'actual_activation_source43_plus_relay':sorted(source43['files']),
 'actual_native_case_union_source8':[row['path'] for row in source8['source_paths']],
 'actual_disposition_clock_and_observer':['scripts/linux_cli_incident_retire.py','scripts/linux_gate.py','tests/unit/scaffold/test_linux_cli_incident_retire.py','tests/unit/ctl/risk_gate_observer.py'],
}
paths=sorted({p for group in groups.values() for p in group})
rows={}
for path in paths:
    if not path.startswith(('src/','deploy/','scripts/','tests/')) or path.startswith(('config/','deploy/router/bootstrap')) or '..' in Path(path).parts:
        raise RuntimeError('Refuse unexpected or private bootstrap path before object read')
    raw=git('show',f'{H}:{path}')
    rows[path]={'git_blob':git('rev-parse',f'{H}:{path}').decode().strip(),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
inputs={
 'activation_terminal':('.cache/integration/p6-activation-pipeline-01a20b61/MILESTONE-TERMINAL-RECEIPT.json','2bd3ee765a594b59af387cd6c46a516260e2d561dddce38898bf7ea67bd5c924'),
 'activation_review':('.cache/integration/p6-activation-pipeline-01a20b61/final43-followup-repair-v1/independent-review.json','e449603b91789983c837884925b18f98b4e4bb828009836bf9f38641fc4779dc'),
 'native_source8_review':('.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2/independent-review.json','750b325e6b05f5869060b6e208a2a5bbd43c520ad0cec6dcc20085f39927ab60'),
 'current_native_binding':('.cache/integration/p6-core-trade-native-01a20b61/e900-binding-audit-v1/REPORT.json','b27bdb283472d06f9ef6d3e00f9d05a6780ab7bec43faa56ef1e69287963c422'),
 'native_binding_manifest':('.cache/integration/p6-core-trade-native-01a20b61/e900-binding-audit-v1/MANIFEST.json','a86745d7db5108723ed2b16705e79432ec98b6ec69c785b23eeb6f7ff5ab5217'),
 'actual_clock_review':('.cache/integration/p6-cli-disposition-adoption-01a20b61/central-clock-v1/independent-review.json','07f076f4045b39cfc9a7310c1137bc1d9ed35576eb9015bf51fcc753ce929699'),
 'literal_repair_proof':('.cache/integration/p6-phase-join-01a20b61/literal-oracle-repair-v1/SOURCE-PROOF.json',None),
 'frozen_full_static_terminal':('.cache/integration/p6-phase-join-01a20b61/a4ab-static-v1/TERMINAL.json',None),
 'light_oracle_diagnostic_archive':('.cache/integration/diagnostics/DIAG-P6-A4AB-ORACLES-B/archive-proof.json',None),
}
evidence={}
for label,(path,expected) in inputs.items():
    raw=(C/path).read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if expected is not None and digest!=expected:
        raise RuntimeError('Changed delivered evidence: '+label)
    evidence[label]={'path':path,'sha256':digest,'bytes':len(raw)}
scope={}
for line in (C/'.cache/integration/p6-phase-join-01a20b61/a4ab-static-v1/pregate.stdout.txt').read_text().splitlines():
    for prefix,key in [('PREGATE-AFFECTED ','B'),('PREGATE-LEG-A ','A')]:
        if line.startswith(prefix): scope[key]=json.loads(line[len(prefix):])
if set(scope)!={'A','B'}:
    raise RuntimeError('Missing actual complete tool-selected scope')
manifest={
 'format':'p6.current-coherent-p5-integration-delivery.v1',
 'status':'CLEAN_PUSHED_CURRENT_RELEASED_SOURCE_INPUTS_NOT_FINAL_TRAIN_OR_PHASE_ACCEPTANCE',
 'owner':'Root Codex01a20b61 / win-naji',
 'head':H,'branch':'codex/p6-phase-join-01a20b61','tree':git('rev-parse',H+'^{tree}').decode().strip(),
 'shared_p5_source_base':'6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b',
 'qualified_static_source':'a4ab09c10644d54434e234ac699ab24e96ff8d07',
 'delivery_product_and_tests_identical_to_static_source':True,
 'groups':groups,'current_git_object_file_pins':rows,'evidence':evidence,
 'full_current_selected_scope':scope,
 'accepted_here':{'full_static_python_files':49,'light_diagnostic_passed':64,'source43_final_focused_passed':8,'source43_mutants_killed':6,'current_native_input_static_binding_only':True},
 'not_accepted':{'whole_affected_B_A':True,'whole_native':True,'default_portal_ca':True,'whole_hub_core_portal':True,'PAPER_durable_restart':True,'phase_exits_11':True,'release_or_deployment':True},
 'adoption_contract':[
  'Ordinary exact-source merges/contextual ownership review only; no stale whole-file copy over current P5 financial or private Brain source.',
  'Current public server preserves original private Brain/peer suffix; execution_bootstrap changes only released current metadata composition plus ONE display_rest=bundle.market join.',
  'Market schema 0005_market is separately registered; keep current core0005_order_machine and existing financial guards.',
  'Current native55/current closed cases preserve original historical80573/8bcc, Clock2 helper72f, original vendor approval, generic limits/deadlines/targets and actual ownership cleanup.',
  'Artifact file pins describe the actual source inputs; they do not grant permission to overwrite other active owners or imply runtime acceptance.',
 ],
 'true_remaining_dependencies':[
  'P5 current2142/source8314 financial presend native predecessor/recheck repair and actual PAPER order/durability/restart/recovery remain P5-owned; reconcile latest actual carrier before final qualification.',
  'Protected five market/scope assertions, original paper_guard_source collection and H3 schema fixture need P5 adoption/bounded release. Concrete remaining5/H3 cache proposals are already delivered, not adopted.',
  'Protected P5 same-five-edge native_configuration import-cycle candidate requires P5 ownership/independent financial typing review and every real affected importer/PAPER gate; do not copy into older VERSION.',
  'Source16 original DEFAULT Portal CA/Root0600 CSR/privateFD7/renewal/urgent Outbox implementation active on separate owner branch; NOT in this carrier.',
  'Graph8 actual Hub/Core1001/Portal1002/deploy1003 native case/profile/metadata window implementation active separately; NOT in this carrier.',
  'P7 sole actualb9 B2705/skip1 GREEN/A[] not required; incident transport identity profile failed before census, test2 HELD; no Root ACK/retire or borrowing. P6 test remains independently assigned.',
  'Do not replay current full selected scope while original architecture/hardening known causes remain unfixed. Reuse unchanged GREEN, rerun changed inputs and required final whole gates/native after coherent current P5/P6 source.',
  'All11 phase exits and applicable17-project obligations remain; final integrated review/one train/exact accepted image/release/deploy/startup verification required. Provider live user acts keep P7/P8 timing.',
 ],
 'runtime_launched_by_delivery':False,
}
O.mkdir(parents=True)
(O/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
(O/'README.txt').write_text('Actual clean pushed P6 carrier '+H+' for P5 source integration.\nUse the exact current manifest and ordinary contextual merges; no stale whole-file adoption.\nThis is a bounded source-input handoff, not final-train readiness, phase acceptance or deployment.\nSource16/Graph8, P5 PAPER/recheck/collection/remaining5/H3 and complete native/default/final gates remain explicit dependencies in MANIFEST.json.\n',encoding='utf-8')
(O/'phase-6-report.md').write_bytes(git('show',H+':docs/evidence/phase-6/report.md'))
files={p.name:p.read_bytes() for p in O.iterdir()}
archive=O/'P6-COHERENT-59016-P5-INTEGRATION.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in sorted(files.items()):z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=raw for n,raw in files.items()):
        raise RuntimeError('Archive byte/CRC mismatch')
result={'head':H,'manifest_sha256':hashlib.sha256(files['MANIFEST.json']).hexdigest(),'source_files':len(rows),'tool_B_paths':len(scope['B']),'tool_A_paths':len(scope['A']),'archive':str(archive),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_byte_crc_members':len(files),'phase_acceptance':False,'final_train_ready':False}
(O/'DELIVERY.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
