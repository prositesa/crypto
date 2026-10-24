from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
delivery = root / '.claude/worktrees/codex-phase4-integration'

def git(tree, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True, encoding='utf-8').strip()

claims = {
    'handoff_audit': [
        'src/trader_domain/risk_replay.py',
        'tests/unit/risk/test_r10_replay_context.py',
        'tests/unit/risk/test_r11_context_v2.py',
        'tests/unit/risk/test_inputs.py',
        'tests/unit/risk/test_risk_aggregate.py',
    ],
    'mv14c_review': [
        'tests/unit/risk/test_verify_independence.py',
        'src/trader_safebox/data/allowlist/__init__.py',
        'src/trader_safebox/data/MANIFEST.toml',
    ],
    'ROOT': [
        'src/trader_domain/risk_state.py',
        'src/trader/risk/settlement.py',
        'tests/unit/risk/test_kr12_composition.py',
    ],
    'kr4_review': [
        'tests/unit/ctl/test_risk_command.py',
        'tests/unit/ctl/risk_support.py',
    ],
}
assert len({path for group in claims.values() for path in group}) == 13
assert git(delivery, 'rev-parse', 'HEAD') == 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
assert not git(delivery, 'status', '--porcelain=v1')
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: CLAIM actual A70 whole-gate repair13 disjoint paths.
  A70 P4-H4-V1 finished NATURALLY RED EXIT1, logc9d43878; all1278source unchanged.
  Eachleg33429PASS/22FAIL/3knowncollect/115knownskip; known5FAIL preserved, new17distinct
  failures/34legfindings. No cancellation ran; approvalrejection93bd1d65 stayszeroactions.
  Mostcauses also apply frozenDDD:10WLWassertions from SettlementDriver._transitions direct
  RiskState.model_validate outsideR8; newpure SettlementPool import absenttest's data-type
  whitelist; missinginert safebox/allowlist package marker; two explicitNone-context inventory
  omissions; two exactaggregate importconstant/helpers notsizing; REAL replaypolicygap drops
  KR12 settlement_limits/settlement_total_loss_fraction; R12one-win catalogpositive alsofails,
  actualretry/deadline cause UNKNOWN (computedunmappedrefusal, notclockNone). No greenclaim.
  OWNERS beforecode: handoff_audit risk_replay.py +test_r10_replay_context.py +test_r11_context_v2.py
  +test_inputs.py +test_risk_aggregate.py. PreserveV1bytes/typedV2metadata andactualchecks; no
  skippingpolicyfields tohidebug. mv14c_review test_verify_independence.py (ONLYSettlementPool
  rawinputmodel), new src/trader_safebox/data/allowlist/__init__.py +data/MANIFEST.toml appendrow,
  originalrows/locks retained. ROOT risk_state.py +trader/risk/settlement.py +test_kr12_composition.py:
  move pre-flow ledger mark into narrowR8owned helper preservingworking/allotherstatefields,
  removeoutsideR8 reconstruction, no scannerallowlist relaxation. kr4_review risk_support.py
  +test_risk_command.py ONLY: diagnose exactdeadline/root/retry readsinfailedparam, no product
  deadline/clock/caps changes or acceptingrefusalaspositive. Syncsuccessrequired beforeedits.
  CurrentDDD gate74198/88293 stillrunning with nowknownsharedfailures; no newwholegate until
  coherentrepairs+meaningfulfocusedchecks. THOROUGH23033 untouched. Reopenaffectedbatch/source
  binding only; preserveall prior native outcomes and1005/1031, no blindcampaignreplays.
  PR10audit9d8ea7dc:12uniqueownpaths absentmain/PR9, exactnative1175adblobs. OnlyHANDOFF merge
  conflict; prep scopefullKR6notrequired, butno authoritativefinalsourcegate. AfterPR9eligiblemerge,
  ordinarymain→PR10 with12blobspreserved, narrowreview+gate thenagentmerge; no languishing draft.
  Phase4 remainsOPEN. SAMEthreadheartbeatautomation10min mustreadthislatestNowbeforeaction.
'''
rows = [
    '| P4 whole-gate KR12 replay/schema repair | win-naji; Codex01a16a93 / handoff_audit; PR9 | CLAIMED exact5 paths in Now; real typed replay repair, exact input/import inventories. Sync before code. |',
    '| P4 whole-gate guard package/import metadata | win-naji; Codex01a16a93 / mv14c_review; PR9 | CLAIMED exact3 paths in Now; pure SettlementPool type + inert package/MANIFEST row. Sync before code. |',
    '| P4 whole-gate R8 pre-flow ledger ownership | win-naji; Codex01a16a93 ROOT; PR9 | CLAIMED risk_state.py/settlement.py/test_kr12_composition.py; no working-limit authority relaxation. Sync before code. |',
    '| P4 whole-gate catalog retry fixture diagnosis | win-naji; Codex01a16a93 / kr4_review; PR9 | CLAIMED test_risk_command.py/risk_support.py; actual failure/deadline/root evidence; no product deadline change. Sync before code. |',
]
heads = {}
for tree, branch in [(delivery, 'codex/phase4-integration'), (root, 'claude/project-status-remaining-dd262f')]:
    assert git(tree, 'branch', '--show-current') == branch
    assert not git(tree, 'diff', '--cached', '--name-only')
    assert 'docs/HANDOFF.md' not in git(tree, 'diff', '--name-only').splitlines()
    path = tree/'docs/HANDOFF.md'
    before = path.read_text(encoding='utf-8')
    marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
    assert 'CLAIM actual A70 whole-gate repair13 disjoint paths.' not in before
    after = before.replace(marker, marker + block, 1)
    row = next(line for line in after.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    after = after.replace(row, row+'\n'+'\n'.join(rows), 1)
    assert path.read_text(encoding='utf-8') == before
    path.write_text(after, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git(tree, 'diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', 'docs/HANDOFF.md', '-m', 'docs: claim disjoint repairs for actual phase4 full-gate failures'], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    heads[branch] = git(tree, 'rev-parse', 'HEAD')
(root/'.cache/continuation-20261024/gate-closure-A70').mkdir(exist_ok=True)
with (root/'.cache/continuation-20261024/gate-closure-A70/claimed-paths.json').open('x', encoding='utf-8') as stream:
    json.dump({'heads': heads, 'paths': claims, 'code_release': 'WAIT_SUCCESSFUL_SYNC'}, stream, indent=2)
print(json.dumps({'heads': heads, 'code_release': 'WAIT_SUCCESSFUL_SYNC'}), flush=True)
