from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/current-0ea-controls'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))
expected = {
    'DIAG-PRIMARY21-0EA-ARM-A': ('98c3c1e2de65435ab34e71635bdba39e4c330fa1edb2b576908bd5af3253f3c0', 21),
    'DIAG-PRIMARY-CF02-0EA-A': ('a71642f4eb0f5e13775afeb3111a59769c978d94d1bd260a42e714f06753567e', 1),
}
for label, (sha, count) in expected.items():
    raw = io(B / label / 'ROOT_ACTUAL_RESULT.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    data = json.loads(raw)
    assert data['head'] == '0ea636689eaad8a26fc6a57eca8d7cab006243fe'
    assert data['exit'] == 0 and data['outcomes'] == {'passed': count}
    assert data['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    if count == 21:
        assert data['router']['removed'] is True
rawlog = io(B / 'DIAG-PRIMARY21-0EA-ARM-A/actual-results/router-pytest-A.log').read_bytes()
log = rawlog.decode('utf-8')
assert 'ExceptionGroup' not in log and 'ResourceWarning' not in log
assert log.count('Timeout (0:02:00)!') == 2
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'ANSWER {stamp} TO ROOT: Actual PRIMARY0ea bounded results terminal: native21 PASS/0others, sourceCLEAN/all2583public+2584metadata held, original physical run removed=true, result98c3c1e2de65435ab34e71635bdba39e4c330fa1edb2b576908bd5af3253f3c0 (670.1s). Original allocator4 ordered recovery, dispatch provenance5, cold-import5, pure historical6 and failed H3one all passed. Raw log retains TWO 120s faulthandler stack dumps; no ExceptionGroup/ResourceWarning. Temporary .3 reservation ENDED; RouteB HOLD restored. Separate original H5CF02 single-row Linux A baseline-mutant-final-baseline strict judge PASS1 on SAME0ea, resulta71642f4eb0f5e13775afeb3111a59769c978d94d1bd260a42e714f06753567e; exact real-fault killed, no broad H replay. Earlier RED/cost reports retained. Archive precondition errors (focused schema mismatch and wrong native path) occurred before archive writes and were corrected without rerunning tests. Evidence under s0b-replay-index-v1/current-0ea-controls. Integrated review of allocator/H5, genuine historical seventh/prefix/HTTP cleanup, R6 producers/default and complete P5/P6 acceptance still OPEN.'
rows = {
    '| P5 native PAPER PRIMARY effect receiver/completion |': '| P5 native PAPER PRIMARY effect receiver/completion | Root01a187fc / win-naji; sole active successor | PRIMARY0ea currentPG207 PASS; native21 PASS/CLEAN/physically removed98c3c1e2, original H5CF02 one-row strict PASSa71642f4. Old failures retained, no broad replay. | Actual R6 callback/V2/capture/QUERY/preS9/default; integrated review and full acceptance OPEN. |',
    '| P5 nonflat S9 position recovery |': '| P5 nonflat S9 position recovery | Root01a187fc / win-naji; successor of quota-stopped s9_completion | Native39 retained. HistoricalR5 pure6 now nativePASS within21; actual completed-debt seventh remains UNRUN. S0b4P1F before real historyREADY retained. | Genuine callback/capture/later-head, HTTP cleanup, QUERY/preS9/nonempty/default remain OPEN. |',
    '| P5 native PAPER protection producer |': '| P5 native PAPER protection producer | Root01a187fc / win-naji; PR174 integrated into PRIMARY | Native retirement5 retained; historical pure6 and defining dispatch provenance5 now nativePASS within21. Exact defining dispatcher remains original. | Real economic/protection dispatch, completion callback/V2/capture/recovery, integrated acceptance OPEN. |',
    '| Phase 5 full closure |': '| Phase 5 full closure | Root01a187fc / win-naji; sole active successor | OPEN. PRIMARY0ea PG207/native21/H5single passed with exact source; native5/39/20 andS0b4 reused. Original RED debt retained. | Actual R6 producers/default/additions, unresolved HTTP history/cleanup; full gates/integrated review/verified merges/deploy/acceptance. |',
}
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout
for root in (W, R):
    h = root / 'docs/HANDOFF.md'
    original = h.read_bytes()
    text = original.decode('utf-8').replace('\r\n', '\n')
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1 and note not in text
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    for prefix, row in rows.items():
        found = [line for line in text.splitlines() if line.startswith(prefix)]
        assert len(found) <= 1
        if found:
            text = text.replace(found[0], row, 1)
    # Superseded current launch statements remain identifiable as historical.
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith('ANSWER 2026-11-13 01:01 UTC TO ROOT:') or line.startswith('ANSWER 2026-11-13 00:58 UTC TO ROOT:'):
            lines[i] = 'HISTORICAL launch checkpoint; superseded by terminal results above: ' + line
    text = ''.join(lines)
    old = '- أثبت فحص مرتب أن اختبار العبث بالمنشئ يفسد عملية الاختبار التالية؛ إصلاح عزل هذا الاختبار جاهز للمراجعة. تصحيح ملكية مسار الأوامر اجتاز الفحص الساكن والمراجعة، وفحص تشغيله باقي. نتائج التقوية الأصلية انتهت وفيها إخفاقات محددة، ولن نعيدها كاملة لمجرد انتقال العمل.'
    new = '- نجحت ٢١ حالة محددة على الراوتر بعد الإصلاحات، تشمل عزل اختبار المنشئ وضوابط الاستيراد ومسار الأوامر واختبار التقوية الفاشل. ونجح اختبار التخريب المصحّح على Linux. النتائج محفوظة بنسخة الكود الدقيقة؛ ربط التشغيل الكامل وبقية عوائق الاستعادة والصورة والقبول ما زالت مفتوحة.'
    if old in text:
        text = text.replace(old, new, 1)
    assert not git(root, 'diff', '--cached', '--name-only')
    assert h.read_bytes() == original
    h.write_bytes(text.encode('utf-8'))
    git(root, 'diff', '--check', '--', 'docs/HANDOFF.md')
    git(root, 'add', '--', 'docs/HANDOFF.md')
    git(root, 'commit', '-m', 'Record native primary controls and repaired mutation result')
    head = git(root, 'rev-parse', 'HEAD').decode().strip()
    branch = git(root, 'branch', '--show-current').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
    print(branch, head)
