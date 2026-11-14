from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'main-current-pointers-v7'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()

def git(*args):
    return subprocess.check_output(['git', *args], cwd=R).decode('utf-8').strip()

assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
head0 = git('rev-parse', 'HEAD')
proposal_raw = (B / 'main-summary-reconciliation-v1/PROPOSAL.json').read_bytes()
assert sha(proposal_raw) == '647782d8ecfd4e710263390a2e77d06edd211641b6c162fee9a302351e58101d'
q = json.loads(proposal_raw)
http = json.loads((B / 'portal-http-runtime-next-v1/role-data-fixture-preservation-v1/RESULT.json').read_bytes())
assert http['head'] == '0e5f8f011fe9b928d407eece3c63c8229194c742'
assert all(sha((R / '.claude/worktrees/p6-portal-http-runtime' / n).read_bytes()) == pin for n, pin in http['source7'].items())
pgpath = B / 'portal-http-runtime-next-v1/role-data-fixture-pregate-v1/RESULT.json'
pg = json.loads(pgpath.read_bytes()) if pgpath.exists() else None
if pg is not None:
    assert pg['head'] == http['head'] and pg['tree'] == http['tree']
    pg_status = f"TERMINAL exit{pg['exit']}/RAWmetadataExact={pg['included_RAW_and_all_metadata_before_after_exact']}/affected{len(pg['actual_affected_paths'])}/RESULTsha{sha(pgpath.read_bytes())}"
else:
    pg_status = 'RUNNING session68132; no terminal verdict yet'
hp = R / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
parts = text.replace('\r\n', '\n').split('\n\n')
summary_end = parts.index('## Closed phases')
remove = []
for row in q['whole_bullet_proposals']:
    ids = [i for i, p in enumerate(parts[:summary_end]) if p.startswith(row['literal_prefix'])]
    assert len(ids) == 1, row['literal_prefix']
    actual = parts[ids[0]]
    assert actual == row['expected_full_bullet']
    assert sha(actual.encode('utf-8')) == row['full_bullet_sha256']
    remove.append(ids[0])
assert len(remove) == len(set(remove)) == 12
protected_tails = []
for row in q['optional_mixed_status_only_edits']:
    ids = [i for i, p in enumerate(parts[:summary_end]) if p.startswith(row['literal_prefix'])]
    assert len(ids) == 1
    original = parts[ids[0]]
    prefix, tail = row['exact_status_prefix_to_remove'], row['protected_tail_must_remain_exact']
    assert original == prefix + tail
    assert sha(tail.encode('utf-8')) == row['protected_tail_sha256']
    parts[ids[0]] = '- ' + tail
    protected_tails.append(tail)
paragraphs = [
    q['replacement_paragraphs']['P1'],
    '- نجحت الرجلA للفحص الأوسع لربط البوابة في١٢٥٣٦ اختبارًا دون تخطٍّ، مع ثبات المصدر ونظافة الموارد؛ الرجلB على المصدر نفسه جارية. فشل اختبار المتصفح الأول أثناء التهيئة؛ حُفظ تصحيح تجهيز الدور واجتاز الفحص الثابت والمراجعة، وفحص مصدره الحالي هو التالي قبل إعادة الحالة الفاشلة وحدها. بقية٥١ حالة و٢٢ ضابطًا معماريًا لم تُشغّل، والأدوار الحقيقية لم تُقبل من تجهيزDATA.',
    q['replacement_paragraphs']['P3'] + ' نتائج الإخفاقات الأصلية محفوظة بأسمائها؛ نجاح إصلاح التهيئة٢٣ لا يغيّر نتيجة فحصها القديم، ونجاحA على مصدره لا يقبل مصدرHTTP الجديد. مراجعP9 وامتدادP17 تبقى بملكية خططها مع إظهار الاعتمادات المشتركة المطلوبة.',
]
first = min(remove)
parts = [p for i, p in enumerate(parts) if i not in set(remove)]
parts[first:first] = paragraphs
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
facts = {
    'PORTALCOREIPC POINTER': (
        'Draft194/codex/p6-portal-core-ipc, source0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/'
        'Td38274903e44b1be4c5f08519b595139ab7d41e0/count2539. FIRST NORMAL64-A actual '
        'GREEN12536PASS/CLEAN/no skips/deselection/2827.9s, ROOT6b5b311a5006e0f12791860a65ddf561fa1d05006a88cdbfa8798ac28f07b791; '
        'recorded and pushed267d2b19 before B. FIRST NORMAL64-B actually RUNNING session47340/'
        'wrapper107540/new container9b1f0398711c0f181820d47d53112a6c583616fd24e35ee6b896d243726a5354, '
        'labelPRE-P6-PORTAL-CORE64-B, same exact originalPG5677 scope64/source and original tools/limits. '
        'B preflight7c284639 and dispatchHF34a82865 pushed/verified; no A replay, fork or overrides. '
        'Gate exclusive PortalW Git/index/HANDOFF through terminal record and explicit clean release; source9 HOLD. '
        'Current37 fixture4/all321/Portal9 source reviews unchanged; old NORMAL54 RED retained. '
        'A alone is not bothlegs/native/fullPhase6 acceptance.'
    ),
    'PORTALHTTPRUNTIME POINTER': (
        'Draft195/codex/p6-portal-http-runtime, preserved source0e5f8f011fe9b928d407eece3c63c8229194c742/'
        'T162ea0da5a208a85695d59c3875e4d3de800d389/count2542. ACTUAL original firsthealthy1 '
        'RED1FAIL/0PASS/CLEAN865ace16 on5f2b retained, beforeHTTP at read original binding. Source diagnosisb0e12 '
        'matches module-load read._PORTAL_UID1002 versus existing lowerUID test-role DATA patch. '
        'BEFOREEDIT claim87d509 and fixture1 CPadd177/source205bfe43/staticexact1PASS84a2fdf6/'
        'independent ROLE_DATA_FIXTURE_DELTA_REVIEW sourceC0 preserved in0e5f; prior typingRED80e3 retained. '
        'Only local test helper/import/setup changes; all52 business bodies/payloads/assertions and other '
        'source6+architecture2/guards/UID constants fixed. Canonical original tuple, one known role DATA '
        'binding only, actual euid equality and original other-object identities, nested prior restoration. '
        'Explicit TESTONLY adapted ROLE DATA gives NO native1001/1002/1003 or pristine production closure credit. '
        'New original default preGate: ' + pg_status + '. Only after currentPG GREEN ->failedhealthy1 alone, '
        'then uncollected51+architecture22. Old PG66aef3/source5C02ad647/architecture55cbb remain source-qualified '
        'historical evidence, not current runtime cure. VERSION contract04f1d84 corrects globalpair proposal '
        'to qualified original transition3refs; no source implementation/reader8 release claim. Compatibility '
        'scope preflight is active before a separate concrete producer+durable-admission claim.'
    ),
}
common = (
    ' SameRootCodex01a1d35d-6f16/win-naji. Actual native cohort/defaultIMAGE/TLS/provision/errorlog '
    'traceback+cause redaction/SSE/Arabicassets/owned early L12-B11 consumers/VERSION/readercohort/'
    'authoritative gates/integrated acceptance/verifiedmerges/release/deploy/full6 OPEN; P9 producers and '
    'P17 extension not blanket6 scope. Real provider signins/Kimi/captures/canaries/probes BLOCKED until '
    'P7P8 acceptance, no waiver. Selected GitHub references retained/no freeze/newpackage adoption. '
    'Original sync session20616/PID44552 actually running, no terminal or mirror credit/no lock break; '
    'source/docs ordinarypushed. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy action.'
)
for key, value in facts.items():
    ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and key in p]
    assert len(ids) == 1
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: {key}; ' + value + common
lines = '\n\n'.join(parts).splitlines()
rows = {
    '| P6 private portal Core IPC consumer |': ' RootCodex01a1d35d-6f16 / Gate exclusive PortalGitHF +Root / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | POINTER0ab/2539: NORMAL64-A GREEN12536PASS/CLEAN6b5b, recorded267d. FIRST B RUNNING47340/107540 on SAMEsource/scope; dispatch34a8/preflight7c28. Source9HOLD; no A replay or full6/native claim. |',
    '| P6 actual browser HTTP pairing and private read |': ' RootCodex01a1d35d-6f16 / source7HOLD +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | POINTER0e5f/2542: fixture1 CPadd177/source205bfe/static84a2 PASS/independent source deltaC0; originalhealthy1 RED865ace retained. TESTONLY roleDATA, no native/pristineclosure credit; all52 bodies/product guards fixed. CurrentPG68132 then onlyfailedhealthy1, uncollected51+architecture22. Native/default/SSE/assets/VERSION/gates/release/full6 OPEN. |',
}
for prefix, value in rows.items():
    ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids) == 1
    lines[ids[0]] = prefix + value
new = (nl.join(lines) + nl).encode('utf-8')
assert all(tail in new.decode('utf-8') for tail in protected_tails)
assert hp.read_bytes() == raw and git('rev-parse', 'HEAD') == head0
assert not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
hp.write_bytes(new)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): reconcile current status and preserve original failures'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({
    'head': head, 'before': head0, 'source_worktrees_untouched': True,
    'superseded_Root_P6_summary_bullets_consolidated': 12,
    'replacement_paragraphs': 3, 'protected_tails_exact': True,
    'other_owner_sections_unchanged': True, 'phase6_OPEN': True,
    'sync_terminal_and_mirror_UNCONFIRMED': True,
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('MAIN_P6_CURRENT_SUMMARY_V7_PUSHED', head)
