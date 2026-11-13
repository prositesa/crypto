from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'main-current-pointers-v6'
assert not E.exists()

def git(*args):
    return subprocess.check_output(['git', *args], cwd=R).decode('utf-8').strip()

assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain')
head0 = git('rev-parse', 'HEAD')
hp = R / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
line_end = '\r\n' if '\r\n' in text else '\n'
parts = text.replace('\r\n', '\n').split('\n\n')
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
facts = {
    'CURRENTSTARTUP POINTER ONLY': (
        'Draft193/codex/p6-current-status-startup source8e5724b430cd221eed8c7db43f830cd283858dfd/'
        'T72c2069c12d402828d654561d4201af02d5da94f/count2513; latest terminal HF bbe787f1. '
        'Original NORMAL54 on8fb is RED23FAIL11764PASS/CLEANce905a36; all original failures retained. '
        'Caller fixture repair4 CP715d/staticPASS/independent sourceC0f3c6 preserves all business source33, '
        'old assertions and MF321. Actual failed23 alone now23PASS/CLEAN2049e6f8 on8e57 with current PG54 GREEN; '
        'previous3PASS and11764 not replayed, old NORMAL54 not relabelled GREEN. CurrentW clean/HOLD. '
        'Native/default/VERSION/final train/reviewed verified merge/release/deploy/full6 OPEN.'
    ),
    'PORTALCOREIPC POINTER': (
        'Draft194/codex/p6-portal-core-ipc source0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/'
        'Td38274903e44b1be4c5f08519b595139ab7d41e0/count2539. Current fixture4 ordinary join qualified. '
        'Original default preGate GREEN64/all2539 exact, result5677b94c. FIRST NORMAL original845 actual64 '
        'RUNNING as PRE-P6-PORTAL-CORE64-A, host88756/wrapper63500; terminal pending. Complete original '
        'emitted affected scope and resource limits, no diagnostic/base/delta/scope override. '
        'Gate exclusive PortalW Git/index/HANDOFF until explicit clean release; source9 HOLD. '
        'Source9 C0634590/capdelta08c157/currentfixtureC0f3c6 and prior healthy1+73+cap1 receipts retained; '
        'no new whole75 claim or replay. Native cohort/default/HTTP/HTTPS/SSE/owned early portal consumers/'
        'VERSION/both authoritative legs/integrated acceptance/verified merge/release/deploy/full6 OPEN.'
    ),
    'PORTALHTTPRUNTIME POINTER': (
        'Draft195 https://github.com/prositesa/crypto/pull/195 OPEN/DRAFT/noautoMerge on '
        'codex/p6-portal-http-runtime. Final HTTP5 preserved32922b89 and ordinary Portal194 join1d59796f/'
        'Taa7a6a95/count2542. Final CP7320df07 with52 cases, targeted staticPASS7c8f5069 plus qualified '
        'unchanged3 reuse8c5ef846; independent integrated source review CLOSED C02ad647bc. All52 runtime '
        'cases UNRUN. Original scanner measured exactly5 findings: new FastAPI/Starlette imports2, '
        'inherited POST3 already covered by HTTP7. Composed inputs9ad86d64 qualified, source5/Portal9/'
        'Current37 except reviewed factory held. BEFORE EDIT architecture2 claimf704c8ae active under '
        'actingRoot author: finite APP import2 registry/context controls only; preserve all measured146 '
        'existing definitions, HTTP7/Pair4/Core2 rows and wiring. Historical claim131 is superseded by '
        'actual census146; no scanner fork or new stream/listen/write authority. ParentRoot Git/index/HF. '
        'Next architecture2 checkpoint/static/source delta review/preservation, original default PG2542, '
        'then first actual healthy HTTP case before remaining51. VERSION contract06171 source-event durable '
        'consumption/orphan policy/reader8 cohort unresolved, no source claim. Remaining consumer ownership '
        'qualification956b502b separates shared early L12/B11 prerequisites from P9 producers/P17 extension; '
        'no blanket P17 rewrite or dropped shared debt. Actual UID1002/1003/Core1001 cohort/default/TLS/'
        'provision/error logger cause redaction/SSE/assets/owned early consumers/full gates/release/full6 OPEN.'
    ),
}
common = (
    ' Currentanswers2b73/effective6 held; real provider signins/Kimi renewal/captures/canaries/probes '
    'BLOCKED until P7/P8 acceptance/no early ask/fake GREEN. Selected GitHub reference evidence remains '
    'qualified/no scope freeze/no new package adoption. Source/docs ordinary pushed; original sync7331 '
    'TERMINAL LOCK_HELD/e03c935c, no lock break/cache-memory mirror UNCONFIRMED; shared memory01ea9c3d '
    'updated in place. No P5 app/IMAGE/.3/paid/LIVE/RouterOS/deployment action.'
)
for key, value in facts.items():
    ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and key in p]
    assert len(ids) == 1, (key, ids)
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: {key}; sameRootCodex01a1d35d-6f16/win-naji. ' + value + common
lines = '\n\n'.join(parts).splitlines()
rows = {
    '| P6 genuine current-account STARTUP STATUS vertical |': ' RootCodex01a1d35d-6f16 / source37HOLD +Root / win-naji; [Draft193](https://github.com/prositesa/crypto/pull/193) | POINTER actual failed23 alone23PASS2049/currentPG54 GREEN on8e57/2513. Historical NORMAL54 RED23F11764P retained; no old3/11764 replay. CurrentW cleanbbe787; native/default/VERSION/finaltrain/release/full6 OPEN. |',
    '| P6 private portal Core IPC consumer |': ' RootCodex01a1d35d-6f16 / Gate exclusive PortalGitHF +Root / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | POINTER0ab339/2539/source9HOLD; original PG GREEN64 result5677b94c. FIRST NORMAL64 PRE-P6-PORTAL-CORE64-A RUNNING host88756, terminal pending. Native/default/HTTP/HTTPS/SSE/early consumers/VERSION/both legs/release/full6 OPEN. |',
    '| P6 actual browser HTTP pairing and private read |': ' RootCodex01a1d35d-6f16 / actingRoot architecture2 +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | POINTER32922 final HTTP5 CP7320/C02ad647/52UNRUN, join1d597/2542 qualified9ad86d64. Claimf704 architecture2 ACTIVE: finite APP imports2, inherited HTTP7/Pair4/Core2/all146 originals held. CurrentPG/actual healthy1/native/defaultTLS/errorlogging/SSE/early consumers/assets/full6 OPEN. |',
}
for prefix, value in rows.items():
    ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids) == 1, prefix
    lines[ids[0]] = prefix + value
summary_end = lines.index('## Now (current entries only)')
prefix = '- دُمج تصحيح التهيئة في ربط البوابة،'
ids = [i for i, line in enumerate(lines[:summary_end]) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = '- بدأ الفحص الأوسع لربط البوابة بعد نجاح الفحص السابق له؛ نتيجته النهائية باقية. أُغلقت مراجعة مصدر ربط المتصفح، وحالاته٥٢ لم تُشغّل بعد؛ يجري تأهيل استيرادي إطاره فقط. التشغيل الافتراضي وHTTPS والتحديثات المباشرة والمستهلكات المبكرة وVERSION والقبول على الراوتر وإغلاق٦ باقية.'
new = (line_end.join(lines) + line_end).encode('utf-8')
assert hp.read_bytes() == raw and git('rev-parse', 'HEAD') == head0
assert not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'prior-helper-invocation-refused.json').write_text(json.dumps({
    'kind': 'PowerShell parser refusal before helper creation or tracked file mutation',
    'exit': 1, 'error': 'Unexpected token in long inline Python command',
    'correction': 'file-backed helper via apply_patch; tracked source untouched',
    'subsequent_safe_guard_refusal': 'Paragraph selector failed on CRLF before any tracked write; corrected parse normalization and preserve original line endings.',
}, indent=2) + '\n', encoding='utf-8', newline='\n')
hp.write_bytes(new)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record portal gate and closed HTTP source review'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({
    'main': head, 'previous_main': head0,
    'HF_only': True, 'other_owner_sections_preserved': True,
    'source_worktrees_untouched': True, 'phase6_OPEN': True,
    'sync_mirror_UNCONFIRMED': True,
    'handoff_sha256': hashlib.sha256(new).hexdigest(),
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('CURRENT_MAIN_POINTERS_V6_PUSHED', head)
