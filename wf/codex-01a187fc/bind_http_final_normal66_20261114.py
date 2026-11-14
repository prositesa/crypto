"""Root-released finite actual66 input/AST binding and docs event, without runtime launch."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1'
P = Q / 'final-doccarrier-pregate-v1'
E = Q / 'normal66-final-doccarrier-v1'
CONTROL = Q / 'final-doccarrier-run-control-v1'
assert sys.argv[1:] in (['A'], ['B'])
LEG = sys.argv[1]
O = E / ('leg-' + LEG.lower() + '-v1')
LABEL = 'PRE-P6-PORTAL-HTTP66-' + LEG
WORK_NAME = 'p6-http-final-normal66-' + LEG.lower()
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=ENV)


def put(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


try:
    pq = json.loads((CONTROL / 'PG_QUALIFIED.json').read_bytes())
    pre = json.loads((CONTROL / 'PRE_PG_PREFLIGHT.json').read_bytes())
    pgraw = (P / 'RESULT.json').read_bytes()
    assert SHA(pgraw) == pq['pg_result_sha256'] == '97e2aa0720249d182541eebe7cfba7f9afeb07d048f288ac37c6980ca2be1e45'
    pg = json.loads(pgraw)
    H, T = pq['head'], pq['tree']
    assert H == 'eac16910fcc11937737b91b04b05c3be77bc7161' and T == '02de727b1d2d6037ed7565a31139b5a19edb4be9'
    assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
    assert pg['git_metadata_count'] == pg['physical_included_count'] == 2542
    afterraw = (P / 'AFTER.json').read_bytes()
    assert SHA(afterraw) == pg['after_sha256'] == pq['pg_after_sha256']
    after = json.loads(afterraw)
    assert json.loads((P / 'BEFORE.json').read_bytes()) == after and 'deploy/router/bootstrap.toml' not in after['files']
    F = Path(pg['worktree'])
    assert F == R / '.claude/worktrees/p6-http-final-doccarrier-pg'
    assert git(F, 'rev-parse', 'HEAD').decode().strip() == H and git(F, 'rev-parse', 'HEAD^{tree}').decode().strip() == T
    head = git(W, 'rev-parse', 'HEAD').decode().strip()
    assert not git(W, 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
    assert not git(W, 'diff', '--cached', '--name-only', '-z')
    assert git(W, 'branch', '--show-current').decode().strip() == 'codex/p6-portal-http-runtime'
    assert set(git(W, 'diff', '--name-only', H, head).decode().splitlines()) <= {'docs/HANDOFF.md'}
    assert LEG != 'A' or head == H
    pins = pq['source50']
    assert len(pins) == 50 and all(after['files'][name]['sha256'] == pin == SHA((W / name).read_bytes()) == SHA((F / name).read_bytes()) for name, pin in pins.items())
    assert {name: SHA(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in pq['effective6']} == pq['effective6']
    assert {name: SHA((W / name).read_bytes()) for name in pre['authority_docs']} == pre['authority_docs']
    tools = dict(pre['tool_pins'])
    tools['_wf/codex-01a187fc/commit_http_normal66_handoff_event_20261114.py'] = '680275f3b3140e28628fef202b6b16fe04f8515535e611e7629a2a299c24f89d'
    assert all(SHA((R / name).read_bytes()) == pin for name, pin in tools.items())
    new = (R / '_wf/codex-01a187fc/run_portal_http_full_actual66_20261114.py').read_bytes()
    old = (R / '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py').read_bytes()
    anchor = b"assert mode == 'pytest' and selectors == pg['actual_affected_paths'] and len(selectors) == 66"
    assert new.count(anchor) == 1 and new.replace(anchor, anchor.replace(b'== 66', b'== 64')) == old
    paths = pg['actual_affected_paths']
    assert len(paths) == len(set(paths)) == 66
    old64raw = (B / 'portal-runtime-next-v1/fixture4-pregate-v1/RESULT.json').read_bytes()
    assert SHA(old64raw) == '5677b94c295931603200a3f7ca0f782c605e23c6e752f7ffad6a65e6d1360e89'
    old64 = json.loads(old64raw)['actual_affected_paths']
    assert len(old64) == 64 and set(old64) <= set(paths)
    stdout = (P / 'PREGATE.stdout.log').read_bytes()
    assert SHA(stdout) == pg['stdout_sha256']
    base_lines = [line for line in stdout.decode().splitlines() if line.startswith('base origin/main merge-base ')]
    assert len(base_lines) == 1
    match = re.fullmatch(r'base origin/main merge-base ([0-9a-f]{9}), HEAD ([0-9a-f]{9}), .*', base_lines[0])
    assert match and H.startswith(match.group(2))
    base = git(F, 'rev-parse', match.group(1) + '^{commit}').decode().strip()
    assert git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip() == base
    # Every changed package/grant/config input is already within the exact0e5f→doccarrier identity proof.
    previous = json.loads((Q / 'role-data-fixture-pregate-v1/AFTER.json').read_bytes())
    assert set(previous['files']) == set(after['files'])
    changed = [name for name in after['files'] if previous['files'][name] != after['files'][name]]
    assert set(changed) <= {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md'}, changed
    package_inputs = {name: row['sha256'] for name, row in after['files'].items() if name.startswith(('tests/architecture/', 'src/trader_safebox/data/', 'deploy/router/brain_root_policy.py')) or name.endswith(('/__init__.py', '.lock')) or name in {'pyproject.toml', 'pytest.ini', 'mypy.ini', 'ruff.toml', '.python-version'}}
    assert all(previous['files'][name]['sha256'] == pin for name, pin in package_inputs.items())
    mf = tomllib.loads((F / 'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
    assert len(mf['file']) == 321 and all(row['path'] != 'deploy/router/bootstrap.toml' for row in mf['file'])
    assert all(after['files'][row['path']]['sha256'] == row['sha256'] for row in mf['file'])
    lockpins = json.loads((B / 'root-manifest-denied-v2/PROOF.json').read_bytes())['all7_locks_exact']
    assert len(lockpins) == 7 and all(after['files'][name]['sha256'] == pin for name, pin in lockpins.items())
    literal_files = set()
    for selector in paths:
        assert isinstance(selector, str) and selector.startswith('tests/') and '::' not in selector and '[' not in selector and '..' not in selector.split('/')
        chosen = [selector] if selector.endswith('.py') else [name for name in after['files'] if name.startswith(selector + '/') and name.endswith('.py')]
        assert chosen
        literal_files.update(chosen)
    for name in literal_files:
        raw = (F / name).read_bytes()
        assert SHA(raw) == after['files'][name]['sha256']
        for node in ast.walk(ast.parse(raw.decode('utf-8'), filename=name)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    assert 'request' not in {value.strip() for value in arg.value.split(',')}
                elif isinstance(arg, (ast.List, ast.Tuple)):
                    assert all(not (isinstance(value, ast.Constant) and value.value == 'request') for value in arg.elts)
    prior = {}
    if LEG == 'B':
        a = E / 'leg-a-v1/PRE-P6-PORTAL-HTTP66-A'
        actual = json.loads((a / 'ROOT_ACTUAL_RESULT.json').read_bytes())
        assert actual['head'] == H and actual['tree'] == T and actual['exit'] == 0 and actual['verdict'] == 'GREEN'
        assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
        assert actual['scope']['required'] == paths and actual['scope']['delta'] is False and actual['scope']['base'] == base
        assert not actual['failures'] and not actual['skips'] and actual['deselected'] == 0
        assert json.loads((a / 'BEFORE.json').read_bytes()) == json.loads((a / 'AFTER.json').read_bytes()) == after
        terminal = json.loads((E / 'leg-a-terminal-commit-v1/RESULT.json').read_bytes())
        assert head == terminal['head'] and terminal['remote_verified'] and terminal['source_pins_after_exact']
        prior = {'A_result_sha256': SHA((a / 'ROOT_ACTUAL_RESULT.json').read_bytes()), 'A_outcomes': actual['outcomes'], 'A_HF_commit': head}
    assert not O.exists() and not (R / '.claude/worktrees' / WORK_NAME).exists()
    assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
    O.mkdir()
    selector_raw = (json.dumps(paths, indent=2) + '\n').encode()
    (O / 'SELECTORS.json').write_bytes(selector_raw)
    bound = {'status': 'ROOT_RELEASED_FIRST_NORMAL66_' + LEG + '_BOUND_NO_RUNTIME_RESULT_YET', 'head': H, 'tree': T, 'count': 2542,
             'pg_result_sha256': SHA(pgraw), 'pg_after_sha256': SHA(afterraw), 'actual66': paths, 'original64_subset': old64,
             'source50': pins, 'source7': pre['source7'], 'effective6': pq['effective6'], 'authority_docs': pre['authority_docs'], 'tool_pins': tools,
             'original_default_merge_base': base, 'observed_origin_main': git(F, 'rev-parse', 'origin/main').decode().strip(),
             'package_grant_config_inputs_fixed': package_inputs, 'all321_manifest_physical_hashes_match_capture': True, 'all7_locks': lockpins,
             'only_doc_delta_since_source0e5f': changed, 'literal_AST_files': sorted(literal_files), 'no_reserved_literal_request': True,
             'normal66_sole_guard_inverse_exact': True, 'normal_modes_original_no_diagnostic_or_scope_base_delta_timeout_override': True,
             'source_A_if_B': prior, 'label': LABEL, 'work_name': WORK_NAME, 'selectors_sha256': SHA(selector_raw), 'phase_acceptance': False}
    put(O / 'PREFLIGHT.json', bound)
    state = (f"Actual exact-head originalPG GREEN66/all2542RAW+Gitmetadata beforeafter EXACT on H{H}/T{T}, RESULT{SHA(pgraw)}. "
             f"FIRST original NORMAL completeactual66 leg{LEG} RELEASED/PENDING, label{LABEL}/work{WORK_NAME}/preflight{SHA((O / 'PREFLIGHT.json').read_bytes())}/selectors{SHA(selector_raw)}. "
             f"Same frozen runtime source remainsPGhead; HTTPW newerHF is a docs-only record. defaultbase{base}; actual66 contains prior64, source50/source7/effective6/master/readme2b73/precedence/dev-error/package/grant/config/MF321/7locks held. "
             + (f"A actualGREEN/CLEAN {json.dumps(prior['A_outcomes'], sort_keys=True)}/ROOT{prior['A_result_sha256']} already recorded/pushedHF{prior['A_HF_commit']}; no A replay. " if prior else "No actualnormal66A/B result yet; authoritative collection/count/outcomes will be measured. ")
             + "Original845 normal/approved2c570697 completeactual66, no diagnostic/base/delta/scope/resource/timeout override or canonical fork; c48 strict archive required. "
             "Actualhealthy1 cf1ff and uncollected73 b015 alreadyPASS/CLEAN on0e5f, no replay/syntheticwhole74. Portal64A/B12536 each on0ab remain separate; originalnormal54REDce905/23FAIL11764PASS, failed23PASS2049, oldHTTPRED865ace/old74RED and interrupted243 strictsummaryABSENT preserved. "
             "Workflow helper preparation first safely refused guessed2 vs actual3 count literals before tracked writes; original/refusal665edfad retained, exact finite correction/proof0a73c6dd keeps all guards and changes only HTTP ownership/path/count. "
             + ("NEXT same originalA terminal/strictarchive/sourcebeforeafter/resultHF samecommit-push; ONLY actualGREEN/CLEAN/sourceheld then fresh input preflight and firstB. " if LEG == 'A' else "NEXT same originalB terminal/strictarchive/resultHF samecommit-push then explicit cleanrelease. ")
             + "Any FAIL/collection/identity/source error stops dependents for exact-owner cause diagnosis; no automatic remedy/replay. Source7HOLD; delegated HTTPW Git/index/HF records-only, PortalWParentRoot. "
             "AdaptedROLE DATA tests grant no pristineclosure/nativeUID1001/1002/1003/cohort credit. Native/defaultIMAGE/TLS/provision/redaction/SSE/assets/otherB11/VERSION/history/requiredfullgates/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN. "
             "RealaccountsBLOCKEDP7P8; noRouter/.3/roles/paid/LIVE/deploy/main/PRmerge/automerge/sourceactions. Originalsync20616 partial0/refuseddeletions and51615LOCK_HELD1 preserved; no repeatSync/no lockbreak/cache-memory mirrorUNCONFIRMED.")
    event = {'expected_head': head, 'evidence_leaf': 'leg-' + LEG.lower() + '-dispatch-commit-v1', 'stage_files': [], 'source_pins': pins,
             'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / HTTP OWNERS: PORTALHTTPRUNTIME ' + state,
             'row': '| P6 actual browser HTTP pairing and private read | Root01a1d35d-6f16 / delegated Gate HTTPGitHF records only / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | ' + state + ' |',
             'summary_prefix': '- نجح فحص ربط البوابة في الجزأينA وB' if LEG == 'A' else '- نجح الجزءA من نطاقHTTP الكامل',
             'summary': ('- نجح الفحص السابق للتشغيل على مصدرHTTP النهائي وثبتت مساراته٦٦؛ أُجيز أول تشغيل للجزءA ولا توجد نتيجته بعد. نتائجHTTP السابقة١+٧٣ ونتيجتاالبوابةA/B محفوظة على مصادرها دون إعادة. إثبات الأدوار الحقيقية وVERSION وبقية قبول٦ باقية.' if LEG == 'A' else
                         '- وُثّق نجاح الجزءA من نطاقHTTP الكامل على مصدره النهائي، ثم أُجيز أول تشغيل للجزءB بالنطاق والمصدر نفسيهما دون إعادةA. لا توجد نتيجةB بعد؛ الأدوار الحقيقية والتشغيل الافتراضي وVERSION والقبول الكامل باقية.'),
             'commit_message': 'docs(p6): record final HTTP preGate66 and dispatch first normal leg' + LEG,
             'scope': 'FIRST_ORIGINAL_NORMAL_HTTP_ACTUAL66_LEG_' + LEG + '_NO_PHASE_ACCEPTANCE'}
    ep = R / ('_wf/codex-01a187fc/http_final_normal66_' + LEG.lower() + '_dispatch_event_20261114.json')
    put(ep, event)
    print(json.dumps({'event': str(ep), 'event_sha256': SHA(ep.read_bytes()), 'preflight_sha256': SHA((O / 'PREFLIGHT.json').read_bytes()),
                      'actual_paths': len(paths), 'AST_files': len(literal_files), 'label': LABEL, 'work_name': WORK_NAME}))
except BaseException as exc:
    put(CONTROL / ('BIND_' + LEG + '_FAILURE.json'), {'type': type(exc).__name__, 'message': str(exc), 'status': 'STOP_DEPENDENTS_PRESERVE_NO_RUNTIME_LAUNCH'})
    raise
