"""Bind the strict archived original terminal result to its source and HANDOFF event."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'normal66-final-doccarrier-v1'
assert sys.argv[1:] in (['A'], ['B'])
LEG = sys.argv[1]
O = E / ('leg-' + LEG.lower() + '-v1')
pf = json.loads((O / 'PREFLIGHT.json').read_bytes())
N = O / pf['label']
P = Q / 'final-doccarrier-pregate-v1'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def put(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


try:
    actualpath = N / 'ROOT_ACTUAL_RESULT.json'
    actual = json.loads(actualpath.read_bytes())
    assert actual['head'] == pf['head'] and actual['tree'] == pf['tree'] and actual['label'] == pf['label']
    assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
    artifacts = actual['actual_artifacts']
    receiptpath = N / 'actual-results/receipt.json'
    summarypath = N / 'actual-results/summary.json'
    rawpath = N / ('actual-results/pytest-' + LEG + '.log')
    for path in [receiptpath, summarypath, rawpath]:
        assert SHA(path.read_bytes()) == artifacts[path.name]['sha256']
    receipt = json.loads(receiptpath.read_bytes())
    summary = json.loads(summarypath.read_bytes())
    report = summary['steps']['pytest-' + LEG]['report']
    assert receipt['scope'] == actual['scope'] and receipt['exit'] == actual['exit']
    assert receipt['command'][:4] == ['scripts/linux_gate.py', 'pytest', '--leg', LEG]
    assert receipt['command'][receipt['command'].index('--') + 1:] == pf['actual66']
    assert not any(arg == '--diagnostic' or arg.startswith(('--delta-base', '--base', '--scope')) for arg in receipt['command'])
    assert actual['scope']['required'] == pf['actual66'] and actual['scope']['delta'] is False
    assert actual['scope']['base'] == pf['original_default_merge_base']
    assert report['outcomes'] == actual['outcomes'] and report['failures'] == actual['failures'] and report['skips'] == actual['skips']
    assert SHA((P / 'RESULT.json').read_bytes()) == pf['pg_result_sha256']
    assert SHA((P / 'AFTER.json').read_bytes()) == pf['pg_after_sha256']
    before = json.loads((N / 'BEFORE.json').read_bytes())
    after = json.loads((N / 'AFTER.json').read_bytes())
    assert before == after == json.loads((P / 'AFTER.json').read_bytes())
    assert before['git_metadata_count'] == before['physical_included_count'] == 2542 and 'deploy/router/bootstrap.toml' not in before['files']
    assert all(after['files'][name]['sha256'] == pin == SHA((W / name).read_bytes()) for name, pin in pf['source50'].items())
    effective = {name: SHA(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in pf['effective6']}
    tools = {name: SHA((R / name).read_bytes()) for name in pf['tool_pins']}
    issues = []
    if effective != pf['effective6']:
        issues.append('Effective6 drifted; actual terminal preserved, qualification held.')
    if tools != pf['tool_pins']:
        issues.append('Prepared tool bytes drifted; actual terminal preserved, qualification held.')
    prior = None
    if LEG == 'B':
        apath = E / 'leg-a-v1/PRE-P6-PORTAL-HTTP66-A/ROOT_ACTUAL_RESULT.json'
        prior = json.loads(apath.read_bytes())
        assert SHA(apath.read_bytes()) == pf['source_A_if_B']['A_result_sha256']
        assert prior['head'] == actual['head'] and prior['tree'] == actual['tree'] and prior['scope'] == actual['scope']
        assert prior['exit'] == 0 and prior['verdict'] == 'GREEN' and prior['identity'] == actual['identity']
        if sum(prior['outcomes'].values()) != sum(actual['outcomes'].values()):
            issues.append('Measured A/B counts differ on identical source/scope; Root must qualify, no joint acceptance.')
    green = actual['exit'] == 0 and actual['verdict'] == 'GREEN' and not actual['failures'] and not actual['skips'] and actual['deselected'] == 0 and not issues
    disposition = {'head': actual['head'], 'tree': actual['tree'], 'tracked_count': 2542, 'leg': LEG,
                   'actual_result_sha256': SHA(actualpath.read_bytes()), 'receipt_sha256': SHA(receiptpath.read_bytes()), 'raw_sha256': SHA(rawpath.read_bytes()),
                   'exit': actual['exit'], 'verdict': actual['verdict'], 'scope': actual['scope'], 'identity': actual['identity'],
                   'outcomes': actual['outcomes'], 'failures': actual['failures'], 'skips': actual['skips'], 'skip_ids': report['skip_ids'],
                   'deselected': actual['deselected'], 'seconds': actual['seconds'], 'original_gate_findings': summary['findings'],
                   'source50_after': pf['source50'], 'effective6_after': effective, 'tool_pins_after': tools,
                   'all2542_PG_before_after_exact': True, 'input_issues': issues, 'qualified_original_complete66_this_leg_only': green,
                   'positive_node_ID_list_invented': False, 'positive_evidence': 'Original measured count and exact frozen66 scope; no positive IDs fabricated.',
                   'phase_acceptance': False,
                   'next': 'STOP and exact owner diagnosis, no remedy/replay.' if not green else ('Record/push A terminal, fresh original input preflight then first B only.' if LEG == 'A' else 'Record/push B terminal then explicit HTTPW clean release to Root; no further run.')}
    put(O / 'TERMINAL_DISPOSITION.json', disposition)
    joint_sha = None
    if LEG == 'B':
        joint = {'head': actual['head'], 'tree': actual['tree'], 'count': 2542, 'normal_scope': actual['scope'],
                 'A_ROOT': pf['source_A_if_B']['A_result_sha256'], 'A_outcomes': prior['outcomes'], 'A_seconds': prior['seconds'],
                 'B_ROOT': SHA(actualpath.read_bytes()), 'B_outcomes': actual['outcomes'], 'B_seconds': actual['seconds'],
                 'all_A_B_PG_source_RAW_metadata_before_after_exact': True, 'source50': pf['source50'], 'input_issues': issues,
                 'both_actual_original_NORMAL66_legs_GREEN_only': green, 'not_a_synthetic_combined_gate_receipt': True, 'phase_acceptance': False}
        jp = E / 'A_B_SOURCE_BOUND_RESULTS.json'
        put(jp, joint)
        joint_sha = SHA(jp.read_bytes())
    record_leaf = 'leg-a-dispatch-commit-v2' if LEG == 'A' else 'leg-b-dispatch-commit-v1'
    record = json.loads((E / record_leaf / 'RESULT.json').read_bytes())
    head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=ENV).decode().strip()
    assert head == record['head'] and record['remote_verified']
    assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml'], cwd=W, env=ENV)
    status = ('Actual first original complete66 leg' + LEG + ' qualifies GREEN/CLEAN on its exact source only.' if green else
              'STOP actual failure/refusal/input issue preserved; exact owner diagnosis required, no next leg/remedy/replay.')
    state = (f"FIRST original NORMAL completeactual66 leg{LEG} TERMINAL exit={actual['exit']}/verdict={actual['verdict']}/outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
             f"skips={json.dumps(actual['skips'], sort_keys=True)}/deselected={actual['deselected']}/seconds={actual['seconds']}. "
             f"SourceH{actual['head']}/T{actual['tree']}/all2542RAW+Gitmetadata beforeafter exact==originalPG97e2; CLEAN/{actual['identity']}, source50/source7/effective6/tools/MF321/7locks/package/grant/config held, inputissues={json.dumps(issues)}. "
             f"ROOT{SHA(actualpath.read_bytes())}/receipt{SHA(receiptpath.read_bytes())}/raw{SHA(rawpath.read_bytes())}/disposition{SHA((O / 'TERMINAL_DISPOSITION.json').read_bytes())}; "
             + (f"A separately recordedROOT{pf['source_A_if_B']['A_result_sha256']}/outcomes{json.dumps(prior['outcomes'], sort_keys=True)}, joint-source record{joint_sha} is not a synthetic whole-gate receipt. " if prior else '')
             + status + ' '
             + "Original845 NORMAL/2c570697/c48, exactPG66 containing original64, same defaultbase/deltafalse; no diagnostic/base/delta/scope/resource/timeout changes or canonicalfork. "
             "Full original failed/skip IDs and traceback/raw are retained in actual archived summary/ROOT; positive count+frozen scope only, no positive-ID list invented. "
             "ActualHTTPhealthy1cf1ff+uncollected73b015 on0e5f and Portal64A/B12536 each on0ab remain separate, not replayed or retagged. OriginalhealthyRED865ace, Portal74RED95c6, Currentnormal54REDce905/23FAIL11764PASS, failed23PASS2049, oldinterrupted243/strictsummaryABSENT and all source/static/workflow refusals retained. "
             "Docs-only workflow preparation count2vs3 refusal665edfad and leadingLF helper refusale6f6a85a were preserved before tracked writes; corrected finite helper25ef3608 retains exact owned whitespace/guards, no product credit. "
             + ('NEXT record/push this actualA terminal, then fresh input preflight and first originalB ONLY ifGREEN/CLEAN/sourceheld; no A replay. ' if green and LEG == 'A' else
                'NEXT record/push actual terminal then explicit clean HTTPW Git/index/HF release to Root; any actualRED goes to exact owner, no automatic further run/remedy. ')
             + "Source7HOLD; delegated HTTPW records-only. AdaptedROLE DATA grants no pristineclosure/nativeUID1001/1002/1003/cohort authority. Native/defaultIMAGE/TLS/provision/redaction/SSE/Arabicassets/otherB11/VERSION/history/fullphasegates/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN regardless these legs. "
             "RealaccountsBLOCKEDP7P8; no Router/.3/roles/paid/LIVE/source/main/PRmerge/automerge/deploy action. Originalsync20616partial0/51615LOCKHELD1/no repeatSync/no break/cache-memory mirrorUNCONFIRMED.")
    event = {'expected_head': head, 'evidence_leaf': 'leg-' + LEG.lower() + '-terminal-commit-v1', 'stage_files': [], 'source_pins': pf['source50'],
             'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / HTTP OWNERS: PORTALHTTPRUNTIME ' + state,
             'row': '| P6 actual browser HTTP pairing and private read | Root01a1d35d-6f16 / delegated Gate HTTPGitHF records only / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | ' + state + ' |',
             'summary_prefix': '- نجح الفحص السابق للتشغيل على مصدرHTTP النهائي' if LEG == 'A' else '- وُثّق نجاح الجزءA من نطاقHTTP الكامل',
             'summary': (f"- نجح الجزءA من نطاقHTTP الكامل بـ{actual['outcomes'].get('passed', 0)} اختبارًا، مع ثبات المصدر٢٥٤٢ ونظافة الموارد. التالي فحص المدخلات ثم أول جزءB بالنطاق نفسه دون إعادةA؛ الأدوار الحقيقية وVERSION والقبول الكامل باقية." if green and LEG == 'A' else
                         f"- نجح نطاقHTTP المتأثر٦٦ في الجزأينA وB على المصدر النهائي نفسه، مع حفظ الإيصالين والعدد الفعلي لكل جزء وثبات الملفات٢٥٤٢. الأدوار الحقيقية والتشغيل الافتراضي وVERSION والفحوص الشاملة والقبول الكامل باقية." if green else
                         f"- انتهى الجزء{LEG} من فحصHTTP بنتيجة غير مؤهلة للنجاح، وحُفظت الأعداد والإخفاقات والإيصال والمصدر. توقف التسلسل لتشخيص المالك دون إعادة الناجح أو تغيير الشروط؛ المرحلة٦ مفتوحة."),
             'commit_message': 'docs(p6): preserve first HTTP normal66 leg' + LEG + ' actual terminal and source identity',
             'scope': 'ACTUAL_ORIGINAL_NORMAL_HTTP66_' + LEG + '_TERMINAL_ONLY_NO_PHASE_ACCEPTANCE'}
    ep = R / ('_wf/codex-01a187fc/http_final_normal66_' + LEG.lower() + '_terminal_event_20261114.json')
    put(ep, event)
    print(json.dumps({'event': str(ep), 'event_sha256': SHA(ep.read_bytes()), 'ROOT': SHA(actualpath.read_bytes()),
                      'outcomes': actual['outcomes'], 'green_this_leg_only': green, 'input_issues': issues, 'joint_source_sha256': joint_sha}))
except BaseException as exc:
    put(O / 'TERMINAL_PREPARATION_FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'status': 'STOP_DEPENDENTS_PRESERVE_ACTUAL_ORIGINAL_NO_UPGRADE'})
    raise
