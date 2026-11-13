"""Claim two disjoint bounded continuations; no product execution."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
PE = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1'
E = Path('\\\\?\\' + str(PE.resolve()))
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

assert sha((R / '.cache/p5-design/PLAN.md').read_bytes()) == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
vf = E / 'DIAG-MODELS-ARCH-65E-A/ven-current-branches-preflight-v1/CASE_BY_CASE_RECOMMENDATION.json'
assert sha(vf.read_bytes()) == '9c45084d65eb96732d82105fe55300d5e4a30078d11aa3f03e32d595ce49922f'
ven = json.loads(vf.read_bytes())
paths = list(ven['source_proposal_scope']['production_files'])
for case in ven['case_by_case']:
    assert sha((W / case['source']['path']).read_bytes()) == case['source']['current_file_sha256']
paths += ['tests/architecture/test_venue_static.py']
ven_tests = ['tests/unit/domain/test_usdm_funding_history.py', 'tests/unit/paper/test_native_flat_pool.py', 'tests/unit/service/test_binance_capabilities.py', 'tests/unit/service/test_paper_profiles.py']
claim = {
    'at': datetime.now(timezone.utc).isoformat(), 'owner': 'RootCodex01a1d35d/win-naji/PR181',
    'plan_sha256': 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2',
    'effective_scope': 'Original seven architecture causes in PR181; MV0 exact confinement/MV20-21/FV all-products preserved',
    'VEN': {'author': 'recovery_source', 'mode': 'CACHE_CANDIDATE_ONLY_ROOT_PHYSICAL_INTEGRATION', 'files': paths + ven_tests,
        'allowed': '11 real same-operand original Binance guards and exact11 registration rows, two recon discriminators through original total typed MarginModel table; preserve all original first failures and supplier custody',
        'forbidden': ['scanner algorithm waiver', 'global Binance restriction on shared recon', 'source authority donation', 'time/financial/UNKNOWN policy changes', 'new files/branches/Git/runtime by author']},
    'E2': {'author': 'maintenance_recovery', 'mode': 'READONLY_TIMELINE_FIRST_CACHE_PROPOSAL_ONLY',
        'files': ['tests/unit/service/test_native_paper_primary_observed.py', 'tests/unit/service/test_native_paper_primary_effect_receiver.py'],
        'actual': 'DIAG-E2-COST-OFF-ONE-R11-A RED1/CLEAN original funding ages4.5058/4.5012s>3s; not cured',
        'allowed': 'Trace exact refresh-return, conservation proof, original evaluate and original funding capture. Propose only bounded original Clock deltas around existing observations if no existing causal timeline; no new refresh/getter/capture/deadline sampling or oracle removal.'},
    'HYG': 'postcommit_controls remains READONLY; no overlapping source lease',
    'source': git(W, 'rev-parse', 'HEAD'), 'phase5': 'OPEN', 'runtime_gates_review_merge_release_deploy': 'OPEN',
}
out = TA / 'REMAINING_ARCH_AND_E2_SOURCE_CLAIM_R12.json'
assert not out.exists()
out.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
pin = sha(out.read_bytes())
commits = {}
for root in [W, R]:
    assert not git(root, 'status', '--porcelain'), str(root)
    f = root / 'docs/HANDOFF.md'
    before = f.read_bytes()
    text = before.decode('utf-8')
    lines = text.splitlines()
    cold = next(i for i,line in enumerate(lines) if line.startswith('| P5 cold public CLI dry-run mapping |'))
    lines[cold] = '| P5 cold public CLI dry-run mapping | RootCodex01a1d35d / maintenance_recovery / win-naji; PR181 | READONLY causal preflight e497 complete: original INSTRUMENT_UNMAPPED cannot distinguish absent StageA from a present failed mapping predicate; no repair justified. Cold diagnostic remains unimplemented; author now prioritizes actual E2 freshness timeline under R12 cache lease. |'
    vi = next(i for i,line in enumerate(lines) if line.startswith('| P5 venue branch confinement |'))
    lines[vi] = '| P5 venue branch confinement | RootCodex01a1d35d / recovery_source / win-naji; PR181 | SOURCE CACHE LEASE R12 ' + pin[:12] + ': 13 current branch AST exact, recommendation9c45084d; 11 real original guards+exact rows and two typed total-model recon discriminators. Fixed file list/pins; no scanner waiver or global other-venue rejection. Root integrates/reviews/runs only after candidate freeze; actual qualification OPEN. |'
    ni = next(i for i,line in enumerate(lines) if line.startswith('ANSWER 2026-11-13T16:02:19.882715+00:00 TO ROOT / CODEX-P6 / CLAUDE: Phase5 remains OPEN'))
    lines[ni] += ' UPDATE ' + claim['at'] + ': Composed095d defaultPG GREEN0/207/all2589meta2588RAW held. E2costOFF ONEcommit terminalRED1/CLEAN/original funding event4.5058s receipt4.5012s>3s, before E2 body; optional cost OFF is NOT cure. FirstR8 changed6 RUNNING97610 on same qualified source. R12 claim' + pin[:12] + ' releases exact VEN cache candidate to recovery_source and E2 bounded timeline proposal to maintenance_recovery; HYG remains readonly. Coldpreflight e497/ven9c45 completed with no runtime pass inferred. No73/Clock/native6 replay.'
    summary = next(i for i,line in enumerate(lines) if line.startswith('- نجح إصلاح تنظيف التنفيذ والحماية في٧٣'))
    lines[summary] = '- بقيت حالةQUERY الواحدة فاشلة قبل الإكمال بسبب حداثة التمويل؛ تعطيل قياس التكلفة الاختياري لم يعالجها. حالاتPAPER الست المعدّلة قيد التشغيل. أُسند إصلاح مخالفات المنصات الثلاثة عشر في ملفاتها المحددة، مع بقاء فاحص المعمارية ودعم المنصات الأخرى. نجاحات٧٣ وHTTP٦ والساعة محفوظة، والمرحلة٥ مفتوحة.'
    result = '\n'.join(lines) + '\n'
    assert f.read_bytes() == before
    f.write_text(result, encoding='utf-8', newline='\n')
    git(root, 'add', '--', 'docs/HANDOFF.md')
    git(root, 'commit', '-m', 'docs(p5): claim remaining venue repair and actual E2 timeline')
    branch = git(root, 'branch', '--show-current')
    git(root, 'push', 'origin', 'HEAD:' + branch)
    commits[str(root)] = git(root, 'rev-parse', 'HEAD')
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as stream:
    stream.write(json.dumps({'at': claim['at'], 'action': 'R12remainingVENcachelease_actualE2timeline', 'claim': pin, 'commits': commits, 'next': 'Root archive actualR11; firstR8six97610 pending; VEN source candidate static then integrated review, HYG readonly.'}) + '\n')
print(json.dumps({'claim': str(out), 'sha256': pin, 'commits': commits}, ensure_ascii=False))
