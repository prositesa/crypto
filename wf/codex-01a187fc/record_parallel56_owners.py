from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
reviews = [
    (U / 'funding-cut-currentness-v1/RECON_FUNDING_FINAL_SOURCE_REVIEW.json', '0f119d119c543ba3d067f01e0b6aab9442d8d785c1758110747729ecdb007eba'),
    (U / 'default-consumer-v1/RECON_SENTINEL_FIXED_DELTA_REVIEW.json', '677a6b8e01f7339c6eb393a8a0e6d5dc0ed89066f9ec1b546509d47ddb29758a'),
]
for path, digest in reviews:
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    value = json.loads(raw)
    print(path.name, json.dumps(value, ensure_ascii=True)[:1800])

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R)

assert not git('status', '--porcelain')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Reduced-load ownership remains in force: Claude ONLY RouteB/kit and Census S2/S3. Root owns all other remaining 5/6 closure. Funding exact0b1 independent SAMEbatch CLOSED0_SOURCE_ONLY (0f119d11), whole40 still UNRUN. E11 explicitly resumes EXISTING current-consumer integration authoring W at e4, ordinary merge0b1 only, conflict stages preserved, exact incoming/other product tables and current selectors required; no helper PG/native. Root e4 native41 uses a DIFFERENT frozen detached W and remains immutable/running. Sentinel e4 independent fixed-delta CLOSED0_SOURCE_ONLY (677a6b8e), no functional acceptance inferred. UID explicitly takes Root checked-copy authoring W, preserving already authored two-file Field-before-getter delta; update existing claim, freeze successor with six new cold cases/whole37, olde7/FROZEN and OPEN1 preserved, no new design or old pass replay. Recon reviews exact frozen successor. Root coordinates receipt/result, current affected checks and later coherent final gates; all5/6 remain OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
updates = {
    'P5 current PAPER consumer integration': ('Root01a187fc / E11 integration helper / win-naji', 'e4 shared-marker fix source-reviewed; current affected178 STATICGREEN. Root original uncollected41 native .3 RUNNING in immutable detached W. E11 ordinary0b1 funding integration in authoring W; exact source proof then Root checks. Old1152 collection failure/all41 unexecuted retained; default operating and full acceptance OPEN.'),
    'P5 checked terminal market copy': ('Root01a187fc / UID successor helper / Recon review / win-naji', 'e7 source-only/current PG STATICGREEN; original HOST2-to-1 and scoped controls retained. Field class before-getter review issue caught before native; existing two-file successor now UID-owned, six new cold cases/whole37 UNRUN. Freeze/review/current checks/native and actual E2E performance sufficiency OPEN.'),
    'P5 funding issued-cut/current-root pairing (PR162/final train)': ('Root01a187fc / E11 source+integration / Recon review / win-naji', 'Exact0b1 frozen and independent SAMEbatch source review CLOSED0 (0f119d11); Root/Hub raw body guards and shared bounded runner fixed. Whole40 UNRUN. E11 ordinary merge into currente4, Root owns official affected checks/native and genuine failed Service positive. Original cut0, forecast12, history and Clock bounds held; full acceptance OPEN.'),
}
lines = s.splitlines(keepends=True)
for title, (owner, state) in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1, title
    lines[found[0]] = f'| {title} | {owner} | {state} |\n'
s = ''.join(lines)
old = 'وتبيّن خطأ مقارنة بيانات التمويل الجديدة بوقت اللقطة القديمة؛ تصحيحه جارٍ مع إبقاء قيود الساعة والصلاحية.'
new = 'وتبيّن خطأ مقارنة بيانات التمويل الجديدة بوقت اللقطة القديمة؛ تصحيحه اجتاز مراجعة المصدر ويُجمع الآن مع الخدمة مع إبقاء قيود الساعة والصلاحية. إصلاح جمع الاختبارات اجتاز مراجعة المصدر، وفحص٤١حالة على الراوتر جارٍ؛ لا قبول تشغيلي بعد.'
assert s.count(old) == 1
s = s.replace(old, new, 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Assign current phase closure work within Root team and record source reviews'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('PARALLEL_OWNERS_AND_REVIEW_POINTERS', git('rev-parse', 'HEAD').decode().strip())
