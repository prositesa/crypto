from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')

def checked(work, *args):
    return subprocess.check_output(args, cwd=work, encoding='utf-8').strip()

def update(work, expected, title, replacements, summary, cleanup_root_summaries=False):
    assert checked(work, 'git', 'rev-parse', 'HEAD') == expected
    assert not checked(work, 'git', 'status', '--porcelain')
    path = work/'docs/HANDOFF.md'
    # Read the shared document immediately before writing; retain every other line.
    original = path.read_text(encoding='utf-8')
    lines = original.splitlines()
    for prefix, text in replacements:
        indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indices) == 1, (prefix, indices)
        lines[indices[0]] = text
    mark = '## ملخص للمستخدم (Arabic summary for the user)'
    i = lines.index(mark)
    if cleanup_root_summaries:
        end = next(j for j in range(i + 1, len(lines)) if lines[j].startswith('## '))
        lines[i + 1:end] = [line for line in lines[i + 1:end] if not line.startswith('- ROOT ')]
    lines.insert(i + 2, summary)
    lines.insert(i + 3, '')
    assert path.read_text(encoding='utf-8') == original, 'shared HANDOFF changed during preparation'
    assert checked(work, 'git', 'rev-parse', 'HEAD') == expected, 'HEAD changed during preparation'
    path.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    assert checked(work, 'git', 'diff', '--name-only') == 'docs/HANDOFF.md'
    checked(work, 'git', 'diff', '--check')
    subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=work, check=True)
    subprocess.run(['git', 'commit', '-m', title], cwd=work, check=True)
    branch = checked(work, 'git', 'branch', '--show-current')
    subprocess.run(['git', 'push', 'origin', branch], cwd=work, check=True)
    head = checked(work, 'git', 'rev-parse', 'HEAD')
    assert checked(work, 'git', 'ls-remote', 'origin', 'refs/heads/'+branch).split()[0] == head
    print(json.dumps({'branch': branch, 'head': head, 'result': 'COMMITTED_PUSH_VERIFIED'}), flush=True)
    return head

ledger = ('Frozen cb1a3e853 / 2054 files / ZIP306dc49d: authoritative FULL-R1 is RED, '
          'log ff7c48ebd23c74cf4f066bb566edd82633bfeda14d926ce24e648e5c5f9f38fd, source identity held. '
          'Tools GREEN; A47512PASS2FAIL and B47511PASS3FAIL, each with the exact documented SI5 target-only skip. '
          'Both legs fail the two test_single_writer database-owner/pinned-safe-box checks; B also fails crash_points CP-3-host-reboot. '
          'Original raw summary/logs remain in .cache/continuation-20261024/linux-archives/P6-LEDGER-CURRENT-RESUME-20261105. '
          'UID agent owns read-only exact-source diagnosis; CP3 cause remains UNKNOWN. No unchanged full-gate replay. '
          'Own60 and affected architecture6 EACH remain bounded historical passes; they do not upgrade this RED. '
          'SI9 root.sock-only STUCK/UNRESTORED/init, genesis-to-vault binding, current-main qualification, review/verified merge and full P6 remain OPEN. '
          'P0 hardware is separately formally accepted (8638579d7), PA-1 selected; product deployment remains incomplete.')
snapshot = ('Original whole gate94173 remains RED3 / log06d8eb0d on source13c330c6, with original raw evidence preserved. '
            'Passive diagnostic overlay only (2050 files / ZIPca4efaef / unchanged plugin198cda) now finished: '
            'A-R1 actual failed case1PASS / log42b559ea; B-R1 other failed cases2PASS / log69756899b91f19eb2ae9d8efd0fc73d923d8139b6f5b9851f761c4f35a0d50cf. '
            'Every source/archive/manifest identity held, exception contexts EMPTY. Classification NONREPRODUCTION_CONTEXT_UNKNOWN, authority DIAGNOSTIC_UNQUALIFIED; '
            'no established Snapshot, Store, fixture or environment cause and no whole-gate upgrade. '
            'Original own13 EACH and architecture1386 EACH remain bounded evidence. '
            'Next: inspect actual normalized Store failure and native fixture lifecycle under the existing owner before any new diagnostic/source lease. '
            'Current-main/dependency qualification, authoritative acceptance, integrated review, verified merge and full5/6 remain OPEN; no retries, budget increases or assertion drops.')
integrated = ('Original 9eb067bf1 / 2271 files / ZIP21ec integrated286 is now terminal RED on BOTH hosts: ARM278PASS8FAIL / log8195de44; '
              'x86 also278PASS8FAIL / logad08d2e3ec2898e3945917373241acb9de3a9d81cc9d487c6420b4066102dba3, source identity held. '
              'The same five legacy R7 and three Safety-binding fixture failures are preserved. '
              'After independent fixture reviews b343/2156, only two WHOLE fixture files0094/ebdf changed at d5d2b00ce; production remains EXACT9eb. '
              'Failed8-only remedy ARM8PASS / a58a20dc, strict router cleanup and identities held; x86 failed8 remains RUNNING. '
              'All original131 Assert AST plus deadlines/native guards/no-heal/no-wire-success checks retained. '
              'Unchanged278 are not replayed; these results are not a fresh286 GREEN or full gate. '
              'H1 Root baseline b724 failed before DAC at bundle qualification; fixture v2 4cdc awaits independent review and genuine old-production DAC witness. '
              'Genuine LOGOUT/REMOVE contract, TW1/manifest/container13 repairs, current-main architecture/full gates, mutations, actual factory/release/deploy and full5/6 remain OPEN.')

if __name__ == '__main__':
    out = {}
    out['ledger'] = update(ROOT/'.claude/worktrees/existing-ledger-startup',
        'cb1a3e8538f6d50ac1a823d377173c19505cec34', 'docs: preserve ledger full-gate RED and assign exact failure diagnosis', [
        ('- **P6 existing ledger startup precondition CURRENT', '- **P6 existing ledger startup precondition CURRENT (Root01a187fc / win-naji; PR106DRAFT):** '+ledger),
        ('| P6 existing ledger startup precondition |', '| P6 existing ledger startup precondition | Root01a187fc / UID diagnosis / win-naji; PR106DRAFT | '+ledger+' |')],
        '- ROOT نتيجة PR106: البوابة الكاملة حمراء؛ إخفاقان في كل ساق لفحوص ملكية قواعد البيانات، وإخفاق إضافي لإعادة التشغيل في الساق الثانية. حُفظت الأدلة، والتشخيص المحدد جارٍ؛ لا قبول أو نشر للمنتج بعد.')
    out['snapshot'] = update(ROOT/'.claude/worktrees/snapshot-replay-scope',
        '38fb636a4c2d5215bc603742a20b89e3f559e450', 'docs: record both snapshot diagnostic legs without upgrading original RED', [
        ('- **P5 owned snapshot replay scope CURRENT', '- **P5 owned snapshot replay scope CURRENT (Root01a187fc / win-naji; PR100DRAFT):** '+snapshot),
        ('| P5 owned full-snapshot replay scope |', '| P5 owned full-snapshot replay scope | Root01a187fc / win-naji; PR100DRAFT | '+snapshot+' |')],
        '- ROOT تشخيص PR100 انتهى في الساقين: لم تتكرر الإخفاقات الثلاثة في التشغيل المحدد، ولم يُكشف سببها. نتيجة البوابة الأصلية باقية حمراء؛ لا إعادة تصنيف إلى نجاح.')
    out['integrated'] = update(ROOT/'.claude/worktrees/p6-attestd-runkinds',
        '3cb9f4f653bcd1e4b8e9567581588db73890812c', 'docs: preserve integrated x86 failures and bounded native fixture remedy', [
        ('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT', '- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT (Root01a187fc / win-naji):** '+integrated),
        ('| P6 integrated high-priority fixture regressions |', '| P6 integrated high-priority fixture regressions | Root01a187fc / win-naji | '+integrated+' |')],
        '- ROOT النطاق المتكامل انتهى على الجهازين بنفس النتيجة278 نجاحًا و8 إخفاقات محفوظة. تصحيح fixtures وحدها اجتاز الثماني على الراوتر؛ نتيجة الثماني على اللابتوب مستمرة. البوابة الكاملة لم تُقبل.')
    out['main'] = update(ROOT, checked(ROOT, 'git', 'rev-parse', 'HEAD'),
        'docs: reconcile terminal ledger snapshot and integrated gate evidence', [
        ('- **P6 existing ledger startup precondition CURRENT', '- **P6 existing ledger startup precondition CURRENT (Root01a187fc / win-naji; PR106DRAFT):** '+ledger+' Branch record '+out['ledger']+'.'),
        ('| P6 existing ledger startup precondition |', '| P6 existing ledger startup precondition | Root01a187fc / UID diagnosis / win-naji; PR106DRAFT | '+ledger+' |'),
        ('- **P5 owned snapshot replay scope CURRENT', '- **P5 owned snapshot replay scope CURRENT (Root01a187fc / win-naji; PR100DRAFT):** '+snapshot+' Branch record '+out['snapshot']+'.'),
        ('| P5 owned full-snapshot replay scope |', '| P5 owned full-snapshot replay scope | Root01a187fc / win-naji; PR100DRAFT | '+snapshot+' |'),
        ('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT', '- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT (Root01a187fc / win-naji):** '+integrated+' Branch record '+out['integrated']+'.'),
        ('| P6 integrated high-priority fixture regressions |', '| P6 integrated high-priority fixture regressions | Root01a187fc / win-naji | '+integrated+' |')],
        '- ROOT النتائج الجديدة محفوظة: PR106 بوابته الكاملة حمراء وجارٍ تشخيصها؛ PR100 لم تتكرر إخفاقاته في التشخيص لكن سببه مجهول ونتيجته الأصلية حمراء؛ إصلاح الثماني اجتاز الراوتر وما زال تشغيل اللابتوب مستمرًا. لا إغلاق أو نشر نهائي بعد.')
    (ROOT/'.cache/continuation-20261024/TERMINAL_RECORDS_20261105.json').write_text(json.dumps(out, indent=2)+'\n', encoding='utf-8')
