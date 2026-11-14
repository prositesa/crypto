"""Root-delegated Disable records only: strict archived healthy1, owned HF, push/clean."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1'
E = Q / 'disable-healthy1-terminal-record-v1'
N = Q / 'disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A'
P = Q / 'disable-current-pregate-v1'
H = '666535529600c3b90718638ba22c14b59cd53d60'
T = 'b2caec98f996309613076fee7ad20febec41bdb3'
OLD_HEAD = '381c10aa2fb7b3830fbb4e7e06ecec9301036f08'
NODE = 'tests/unit/dash/test_http_disable.py::test_paired_disable_uses_original_device_human_journal_and_current_noop'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert not E.exists()
E.mkdir()


def put(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


def call(label, command, root=W):
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        proc = subprocess.Popen(command, cwd=root, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': command, 'cwd': str(root), 'pid': proc.pid, 'workflow_pid': os.getpid()})
        code = proc.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code == 0, (label, code)
    return raw


def git(label, *args):
    return call(label, ['git', '-c', 'core.fsmonitor=false', *args])


def replace_line(lines, predicate, value):
    hits = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(hits) == 1, hits
    lines[hits[0]] = value
    return hits[0] + 1


try:
    actualpath = N / 'ROOT_ACTUAL_RESULT.json'
    assert SHA(actualpath.read_bytes()) == 'fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8'
    actual = json.loads(actualpath.read_bytes())
    assert actual['head'] == H and actual['tree'] == T and actual['exit'] == 0 and actual['verdict'] == 'GREEN'
    assert actual['outcomes'] == {'passed': 1} and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert actual['included_RAW_and_all_metadata_before_after_exact'] and not actual['failures'] and not actual['skips'] and actual['deselected'] == 0
    start = json.loads((N / 'START.json').read_bytes())
    assert start['head'] == H and start['tree'] == T and start['command'][start['command'].index('--') + 1:] == [NODE]
    pg = json.loads((P / 'RESULT.json').read_bytes())
    assert SHA((P / 'RESULT.json').read_bytes()) == '5f63f4c4e8c79e7574ba5cef9c71fc1e47a56d69cd1ffd727743bc32943a8ac5'
    assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and len(pg['actual_affected_paths']) == 67
    assert pg['included_RAW_and_all_metadata_before_after_exact'] and pg['git_metadata_count'] == pg['physical_included_count'] == 2543
    after = json.loads((N / 'AFTER.json').read_bytes())
    assert after == json.loads((N / 'BEFORE.json').read_bytes()) == json.loads((P / 'AFTER.json').read_bytes())
    assert 'deploy/router/bootstrap.toml' not in after['files']
    cp = Q / 'disable-author-v1/checkpoint-003-final-source7/CHECKPOINT.json'
    assert SHA(cp.read_bytes()) == '024f5344e53fce142e7e060ec13bbc70e3077facb7ed0ed886499d199981bceb'
    frozen = json.loads(cp.read_bytes())
    pins = frozen['source_pins']
    assert len(pins) == 7 and all(after['files'][name]['sha256'] == pin == SHA((W / name).read_bytes()) for name, pin in pins.items())
    reviewpath = Q / 'integrated-review-v1/DISABLE_FINAL7_SOURCE_REVIEW.json'
    assert SHA(reviewpath.read_bytes()) == 'd580c537eb85f0ed979448f85b4a84e4f1124a648b576727df9cb62f035ca321'
    assert json.loads(reviewpath.read_bytes())['source_pins'] == pins
    assert git('head-before', 'rev-parse', 'HEAD').decode().strip() == OLD_HEAD
    assert git('branch', 'branch', '--show-current').decode().strip() == 'codex/p6-portal-disable'
    assert not git('status-before', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
    assert not git('index-before', 'diff', '--cached', '--name-only', '-z')
    assert git('carrier-diff', 'diff', '--name-only', H, OLD_HEAD).decode().splitlines() == ['docs/HANDOFF.md']
    receipt = json.loads((N / 'actual-results/receipt.json').read_bytes())
    summary = json.loads((N / 'actual-results/summary.json').read_bytes())
    report = summary['steps']['pytest-A']['report']
    assert report['outcomes'] == actual['outcomes'] and report['failures'] == [] and report['skip_ids'] == {}
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    for filename in ['pytest-A.log', 'summary.json', 'receipt.json']:
        assert SHA((N / 'actual-results' / filename).read_bytes()) == actual['actual_artifacts'][filename]['sha256']
    assert not call('actual-owned-label-absence', ['docker', 'ps', '-a', '--filter', 'label=trader.linux-gate.label=DIAG-P6-DISABLE-HEALTHY1-A', '--format', '{{.ID}} {{.Names}}'], R).strip()
    selectors = json.loads((Q / 'disable-healthy1-preparation-v1/SELECTORS.json').read_bytes())
    assert selectors == [NODE]
    tree = ast.parse((W / NODE.split('::')[0]).read_text(encoding='utf-8'))
    functions = [node for node in tree.body if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.name == NODE.split('::')[1]]
    assert len(functions) == 1
    put(E / 'TERMINAL_DISPOSITION.json', {'status': 'ACTUAL_DISABLE_HEALTHY1_PASS_CLEAN_ONLY_NO_REMAINING_OR_PHASE_ACCEPTANCE',
        'head': H, 'tree': T, 'count': 2543, 'node': NODE, 'outcomes': actual['outcomes'], 'seconds': actual['seconds'],
        'ROOT': SHA(actualpath.read_bytes()), 'raw': actual['actual_artifacts']['pytest-A.log']['sha256'],
        'receipt': actual['actual_artifacts']['receipt.json']['sha256'], 'all2543_RAW_metadata_before_after_PG_exact': True,
        'actual_owned_label_absent': True, 'source7': pins, 'checkpoint': SHA(cp.read_bytes()), 'source_C0': SHA(reviewpath.read_bytes()),
        'actual_runtime_first_error': None, 'native_cohort_or_pristine_closure_credit': False,
        'original_host': 'Root owns scoped host94644 and reported original same process terminal0/chunk892174; child poll refused Unknown process id, no duplicate launch.',
        'preparation_read_refusal': 'A guessed PREPARATION.json under the selector-only directory was absent; actual file inventory confirmed SELECTORS.json, no tracked write/test/source inference.',
        'source_HOLD': True, 'remaining_run': 'HOLD pending Root exact selector/input/dependency qualification, especially actual upstream HTTP architecture2 RED; no new run launched.',
        'phase_native_default_merge_release_deploy': 'OPEN; realaccounts BLOCKED P7P8'})
    hp = W / 'docs/HANDOFF.md'
    old = hp.read_bytes()
    assert b'\r' not in old
    lines = old.decode('utf-8').splitlines()
    state = (f"Actual FIRST healthy1 TERMINAL1PASS/CLEAN/exit0/7.4s, ROOT{SHA(actualpath.read_bytes())}/receipt{actual['actual_artifacts']['receipt.json']['sha256']}/raw{actual['actual_artifacts']['pytest-A.log']['sha256']}. "
             f"FrozenH{H}/T{T}/Gitcount2543, all2543publicRAW+metadata beforeafter EXACT==originalPG67GREEN5f63f4c4; actual owned DIAG-P6-DISABLE-HEALTHY1-A label absent. "
             f"Exact selector{NODE} uses genuine fixture original device/HUMAN journal/current-noop; source7CP024f/static7PASS2452744c/RootfinalC0d580 held, disposition{SHA((E / 'TERMINAL_DISPOSITION.json').read_bytes())}. "
             "Only this1 newly controlled case has actualPASS; remaining new/changed/affected scope has NOT launched and awaits Root selector/dependency qualification. Original54new census retained as source census, not54UNRUN or fresh54pass; old52+19/13 source-preservation unchanged. "
             "Original unchanged4ce1/845/3da/14b8/da27, no source/timeout/scope/grant override or rerun. Host94644 is Root-scoped; child poll safely refused Unknown process id, Root originalpoll terminal0/chunk892174 and actual archived receipts agree, no duplicate run. "
             "Shared HTTP originalNORMAL66-A actual12608PASS2FAIL/CLEAN ROOTf8c61256 on eac169 is retained, B STOP: missing both plan docstrings in init and bare app import-time source check. Root's before-edit repair claim and dependency input qualification must precede further affected Disable work; this healthy1 does not cure/upgrade HTTP wholeRED. "
             "NativeUID1001/1002/1003/pristineclosure/cohort/defaultTLS/SSE/otherconsumers/VERSION/authoritative gates/finaltrain integratedacceptance/verifiedmerge/release/deploy/full6 OPEN. RealaccountsBLOCKEDP7P8/no paid/LIVE/router/.3/source/main/PRmerge actions. "
             "Source7HOLD; delegated Gate DisableW Git/index/HF terminalrecords-only then explicit clean release to Root, no remaining run authorized. Latest originalsync56810LOCKHELD1/no break/deletionwaiver/fullmirrorcredit; no repeatSync. Selector-only artifact guessed-PREPARATION read refusal retained; actual inventory/schema checked before this record.")
    edited = []
    edited.append(replace_line(lines, lambda line: line.startswith('ANSWER ') and 'PORTALDISABLE7 FROZEN CURRENT;' in line,
                              'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / DISABLE OWNERS: PORTALDISABLE7 ' + state))
    edited.append(replace_line(lines, lambda line: line.startswith('| P6 paired provider disable consumer |'),
                              '| P6 paired provider disable consumer | Root01a1d35d-6f16 / delegated Gate records-only / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | ' + state + ' |'))
    edited.append(replace_line(lines, lambda line: line.startswith('- نجح ربط البوابة في الجزأينA وB'),
                              '- نجحت أول حالة للتعطيل مع الإيصال ونظافة الموارد وثبات المصدر٢٥٤٣؛ بقية الجديد والمتأثر تنتظر تأهيلRoot ولا تشغيل آخر. انتهى فحصHTTP الكامل بـ١٢٦٠٨ نجاحات وإخفاقين معماريين، وحُفظ السبب المحدد وتوقفتB. نتيجتاالبوابةA/B السابقتان محفوظتان؛ VERSION وبقية القبول الكامل٦ باقية.'))
    candidate = ('\n'.join(lines) + '\n').encode('utf-8')
    assert len(old.splitlines()) == len(candidate.splitlines()) and sum(a != b for a, b in zip(old.splitlines(), candidate.splitlines())) == 3
    (E / 'HANDOFF.before.raw').write_bytes(old)
    assert hp.read_bytes() == old
    hp.write_bytes(candidate)
    git('stage', 'add', '--', 'docs/HANDOFF.md')
    assert git('staged-path', 'diff', '--cached', '--name-only').decode().splitlines() == ['docs/HANDOFF.md']
    git('commit', 'commit', '-m', 'docs(p6): preserve actual Disable healthy1 pass and hold remaining scope')
    head = git('head-after', 'rev-parse', 'HEAD').decode().strip()
    result_tree = git('tree-after', 'rev-parse', 'HEAD^{tree}').decode().strip()
    rows = git('metadata-after', 'ls-tree', '-r', '-z', 'HEAD').split(b'\0')
    names = [row.split(b'\t', 1)[1].decode() for row in rows if row]
    assert len(names) == 2543 and 'deploy/router/bootstrap.toml' not in names
    assert all(SHA((W / name).read_bytes()) == pin for name, pin in pins.items())
    git('push', 'push', 'origin', 'HEAD:refs/heads/codex/p6-portal-disable')
    assert git('remote-verify', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-disable').decode().split()[0] == head
    assert not git('status-after', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
    put(E / 'RESULT.json', {'status': 'ACTUAL_HEALTHY1_TERMINAL_RECORDED_PUSHED_REMOTE_VERIFIED_CLEAN_RELEASE_TO_ROOT',
         'head': head, 'tree': result_tree, 'count': 2543, 'source_head': H, 'source_tree': T,
         'source7': pins, 'source_pins_after_exact': True, 'ROOT': SHA(actualpath.read_bytes()),
         'disposition_sha256': SHA((E / 'TERMINAL_DISPOSITION.json').read_bytes()), 'owned_HF_lines_changed': edited,
         'remote_verified': True, 'remaining_run_launched': False, 'phase_acceptance': False})
    print(json.dumps({'head': head, 'tree': result_tree, 'count': 2543, 'ROOT': SHA(actualpath.read_bytes()),
                      'record_sha256': SHA((E / 'RESULT.json').read_bytes()), 'status': 'DISABLEW_CLEAN_READY_EXPLICIT_RELEASE'}))
except BaseException as exc:
    put(E / 'FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'status': 'STOP_DEPENDENTS_PRESERVE_ACTUAL_NO_SOURCE_OR_TEST_REMEDY'})
    raise
