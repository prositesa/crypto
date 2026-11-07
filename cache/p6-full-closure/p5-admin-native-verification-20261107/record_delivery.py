from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-admin-native-verification'
result = json.loads((Q / 'RESULT.json').read_text(encoding='utf-8'))
pref = json.loads((Q / 'CALLER_PREFLIGHT.json').read_text(encoding='utf-8'))
assert result['qualified'] is True and result['actual_report']['outcomes'] == {'passed': 15}
assert result['after'] == result['own_remaining_containers'] == []
label = 'P5-ADMIN-SAFETY-FIRST15-E06-B'
raw_path = Q / 'frozen-source' / (label + '-result.json')
raw = json.loads(raw_path.read_text(encoding='utf-8'))
assert raw['selectors'] == pref['literal_immutable_selectors']
assert raw['argv'][raw['argv'].index('--') + 1:] == pref['literal_immutable_selectors']
assert result['raw_result_sha256'] == hashlib.sha256(raw_path.read_bytes()).hexdigest()
review = {
    'reviewer': 'Root01a187fc / nonauthor / win-naji', 'author': 'UID',
    'original_source': 'fa631a3ede3e371de8b556f6ac44f8de22cf2a46',
    'dependency_source': 'f51bb9bd5bb5095130cdf7d0635373b780c981c9',
    'verified_head': result['source_head'],
    'scope': list(pref['four_source_hashes']),
    'source_review': [
        'Actual native StateDirectory parent/child custody distinguishes genuine double-ENOENT absence from all existing/partial/corrupt/foreign failures. No broad catch converts corruption into ordinary absence.',
        'Original shared metadata constructor remains retained/off-loop. Actual physical Safety owner is captured before fallible native FD cleanup; API publication is separate. No second control/financial owner or readiness flag.',
        'Actual restored LIVE financial root requires the SAME completed Safety owner before original ExecutionFactory.create. Pending/absent/corrupt cannot release LIVE creation; independent missing root/public READ retains STARTING.',
        'Same original startup task is shielded; canceled observers cannot kill native open. Integrity withdraws/revokes/halt immediately; retained void/close and actual physical jobs precede Store/key disposal.',
        'Root read actual production four-file delta, actual constructor/getter/close contracts and all seven selected test functions. Original custom/legacy call bodies and assertions are retained outside explicit claimed native binding/barrier.',
        'Actual SystemClock native persisted/restored UNRESTORED financial root witness observes ORIGINAL factory.create: zero creation with Safety absent/pending, not a false pass from missing later registry. Same actual publication supplies honest risk.status.',
        'Original CoreServer/_accept processes real native Root0 positivePID abstract frames; actual UID1000 filesystem peer is refused before frames. No authorized filesystem custody or deployed runtime claim.',
    ],
    'execution': {'literal_functions': 7, 'literal_cases': 15, 'passed': 15, 'failed': 0, 'deselected': 0, 'skips': {}, 'seconds_pytest': 37.43, 'raw_log_sha256': result['raw_log_sha256'], 'archive_sha256': raw['archive_sha256'], 'files': raw['file_count'], 'source_index_allphysical_caller_image': 'HELD', 'own_remaining_containers': []},
    'legacy_outer_field_note': 'Copied outer field minimum_test_functions=15 is a legacy case-count label. AST and actual exact selection are seven functions/fifteen cases; no claim of fifteen distinct functions.',
    'result': 'CLOSED_0_BLOCKING_BOUNDED_SOURCE_AND_FOCUSED_INPUTS_ONLY',
    'not_accepted': ['actual complete E17/default aggregate/PAPER', 'real credentials/vault or active slot', 'native global recovery producer/persistent-history outstanding work', 'current ARM/full gates/merge/deployment', 'fullphase5/6'],
}
ir_path = Q / 'ROOT_INDEPENDENT_ADMIN_SAFETY_REVIEW.json'
ir_path.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
ir_sha = hashlib.sha256(ir_path.read_bytes()).hexdigest()
body = ('DELIVERED bounded actual Admin/Safety binding sourcefa631, exact four pins carried in sourcef51/doc1c24 and Root immutable verificatione06b73f9201a78c2efa4bb1bf5bf356e2c70f40c. '
        'FIRST original frozen Linux B exact7 functions/15 cases strict15PASS in37.43s, raw10a78b4bf95b32cf942df36de7f2e9d1d066eb4078aa0040a5e15f86f94f3e72, full2476/ZIP8170149e. '
        'Actual selected argv equals pinned immutable tuple; no skip/deselect/failure, source/index/allphysical/archive/caller/image held/ownCID0. '
        'Genuine absent state keeps publicREAD/STARTING; corrupt/partial/foreign state revokes/halt. Actual restored UNRESTORED LIVE financial-root witness proves SAME Safety awaited before original factory.create; independent missing root/public READ stays lawful. '
        'Actual live.status and same-publication risk.status binding, original native positiveRoot0 abstract peer/negativefilesystem1000, integrity reaction and canceled/open/FDcleanup/physicalretirement are qualified within declared DATA/peer limits. '
        'Root nonauthor source review CLOSED0 SHA' + ir_sha + '. No status25+1/profile16+2/history19 replay. Handback UID SAMEPR134, four paths released for coherent integration. '
        'Full aggregate/PAPER, persisted control-prefix recovery supplier, actual filesystem/installed/ARM/fullgates/merge/deploy/phase5/6 remain OPEN. Evidence p5-admin-native-verification-20261107/INTEGRATION_HANDBACK.json.')

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

def record(work, main):
    assert git(work, 'status', '--porcelain') == ''
    path = work / 'docs/HANDOFF.md'
    prior = path.read_bytes()
    text = prior.decode('utf-8')
    text, n = re.subn(r'^- \*\*P5 actual Admin source verification CURRENT:\*\* .*$', '- **P5 actual Admin source verification CURRENT:** ' + body, text, flags=re.M)
    assert n == 1
    lines = text.splitlines()
    rows = [i for i, line in enumerate(lines) if line.startswith('| P5 actual Admin source verification |')]
    assert len(rows) == 1
    lines[rows[0]] = '| P5 actual Admin source verification | Root nonauthor verifier / UID author / win-naji | ' + body + ' |'
    text = '\n'.join(lines) + '\n'
    if main:
        old = 'Root استلم أول تحقق١٥ لربط Safety والقراءة الفعلية'
        assert old in text
        text = text.replace(old, 'ربط Safety والقراءة الفعلية اجتاز أول١٥ حالة ومراجعة Root')
    else:
        anchor = '## Summary for the user\n\n'
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor + '- ربط Safety وقراءتي الحالة بالملاك الفعليين اجتاز١٥ حالة أصلية ومراجعة Root؛ التسليم إلى UID، والمصنع الكامل والخزنة والقبول والنشر ما زالت مفتوحة.\n', 1)
    assert path.read_bytes() == prior
    path.write_text(text, encoding='utf-8', newline='\n')
    branch = 'main' if main else 'codex/p5-admin-native-verification'
    for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: deliver reviewed actual Admin and Safety binding after first15 pass'], ['git', 'push', 'origin', branch]]:
        subprocess.run(args, cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

delivery = record(WORK, False)
main = record(ROOT, True)
handback = {'source_fa631': review['original_source'], 'verified_dependency_f51': review['dependency_source'], 'verified_head': result['source_head'], 'delivery_head': delivery, 'main': main, 'exact_cases': 15, 'raw_log_sha256': result['raw_log_sha256'], 'review_sha256': ir_sha, 'receiver': 'UID SAMEPR134; Source already on its branch, reuse exact evidence and port only needed root report, no duplicate native15', 'source_lease': 'four paths RELEASED for coherent integration', 'phase_accepted': False}
(Q / 'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback, indent=2) + '\n', encoding='utf-8')
print(json.dumps(handback), flush=True)
