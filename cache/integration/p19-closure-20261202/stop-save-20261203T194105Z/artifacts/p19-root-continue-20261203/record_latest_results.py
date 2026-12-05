from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess


ROOT = Path('C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO/.cache/integration')
COORD = ROOT / '.cache/p19-coordination-20261203'
EXPECTED = '4f2a3c896ad89cbe15fc3c80fac8d2c35cee8ffe'


def git(*args: str, data: bytes | None = None, env: dict[str, str] | None = None) -> bytes:
    result = subprocess.run(
        ['git', '-c', f'safe.directory={ROOT}', '-C', str(ROOT), *args],
        input=data, capture_output=True, timeout=180, env=env,
    )
    if result.returncode:
        raise RuntimeError((args, result.returncode, result.stderr.decode('utf-8', 'replace')))
    return result.stdout


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=True, indent=2) + '\n', encoding='utf-8', newline='\n')


def diagnostic(label: str, head: str, passed: int) -> dict[str, object]:
    folder = CANON / 'diagnostics' / label
    metadata = json.loads((folder / 'diagnostic.json').read_text(encoding='utf-8'))
    assert metadata['status'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    assert metadata['head'] == metadata['head_after'] == head
    assert metadata['status_before'] == metadata['status_after'] == []
    assert metadata['exit'] == 0
    lines = (folder / 'diagnostic.stdout.txt').read_text(encoding='utf-8').splitlines()
    results = [json.loads(x.removeprefix('LINUX-GATE-RESULT ')) for x in lines if x.startswith('LINUX-GATE-RESULT ')]
    assert len(results) == 1
    step = results[0]['steps']['pytest-B']
    assert step['exit'] == 0 and step['report']['outcomes'] == {'passed': passed}
    assert step['report']['deselected'] == 0 and step['report']['failures'] == []
    return {
        'label': label, 'head': head, 'target': 'x86', 'qualifying': False,
        'passed': passed, 'pytest_seconds': step['seconds'],
        'original_artifacts': [
            {'path': str((folder / name).relative_to(CANON)).replace('\\', '/'), 'sha256': sha(folder / name)}
            for name in ['diagnostic.json', 'diagnostic.stdout.txt']
        ],
        'source_clean_unchanged': True,
    }


assert git('rev-parse', 'HEAD').decode().strip() == EXPECTED
assert git('status', '--porcelain') == b''
paper = diagnostic('DIAG-P19-PAPER-PROCESS-6ED86A18-X86-B-20261203', '6ed86a18cdac01354f9fe5129187d8a39efa1852', 1)
paper['meaning'] = 'Original filled/protected PAPER financial cut survives actual backend pidfd SIGKILL/physical join and same-file restart; no public or physical resend after restart/close.'
paper['limits'] = 'Ordinary-UID component diagnostic; no app.main, S11, S12, PID1, IMAGE, installed role, TLS, native, physical-power, whole-phase or release acceptance.'
paper['preservation'] = 'Historical RED records retained, including 2dbc seed refusal with uncaptured code. Current source adds safe scalar diagnostics only; no entry retry, wait increase or product change.'
premig = diagnostic('DIAG-P19-PREMIG-FIX-F2BE77BD-X86-B-20261203', 'f2be77bdc49cf0c2181027065778543c07b1431f', 9)
premig['association'] = 'Affected eight premigration modes plus inherited unknown-database negative repaired. Product exact 4a82; test-only 8894 fixture corrections and exact 610 E4 case. The other 86 original passing cases retain exact inputs; counts overlap and are not summed as a new run.'
premig['limits'] = 'No native, production scheduling budget, CLI initialization budget, whole-phase, release or deployment acceptance.'
offer = CANON / 'p19-closure-20261202/owner-offers/diagnostic-associations'
save_json(offer / 'paper-process-6ed86a18.json', paper)
save_json(offer / 'premigration-f2be77bd.json', premig)

report_path = ROOT / 'docs/evidence/phase-19/report.md'
report = report_path.read_text(encoding='utf-8')
start = report.index('Status: ')
end = report.index('\n\nAuthority:', start)
report = report[:start] + 'Status: **RESUMED through whole closure; OPEN.** No product decision currently awaits the user. The original snapshot/Reader/Core diagnostic passed168 cases. Actual filled/protected PAPER now passes its complete backend kill/join -> same-file restart -> retained financial/protection cut -> no-resend component case on x86. The affected premigration nine-case repair also passes. These are nonqualifying diagnostics: no native/test7, whole-phase, release or deployment acceptance is claimed.' + report[end:]
start = report.index('| PAPER process sources621/')
end = report.index('\n\nPre-migration successor', start)
report = report[:start] + '| PAPER process `6ed86a18cdac01354f9fe5129187d8a39efa1852` |1PASS/189.3s. Original real FILLED/VERIFIED/FULL, physical PRIMARY1, pidfd SIGKILL/physical join, same-file restart with complete native financial/position/fill/protection retention and public/physical sends0 after restart and close. Genuine fresh QUERY watermark is compared within the actual new lifetime while every other OrderRecord field remains exact; dispatch/state bytes remain exact. Product diff0; no entry retry. |\n\nHistorical PAPER RED records remain under their original labels. The observer-loop misuse, financial mappingproxy serialization, synthetic peer counter reset and genuine QUERY timestamp were measured separately. The later2dbc seed refusal still has uncaptured code and is not relabelled as a product fix;6ed only adds safe finite code/state observation to the same assertion. Ordinary-UID backend evidence is not app.main/S11/S12/PID1/IMAGE/installed-UID/TLS/native evidence.' + report[end:]
start = report.index('Pre-migration successor ')
end = report.index('\n\nThe shared Oracle successor', start)
report = report[:start] + 'Pre-migration product `4a82ce4ecaca7bbc1585569844cc8a6731351c68` is SAME source-C0/static2: fixed copy only for a genuine pending migration, before DDL/Reader, on the original Writer/caller H, and a same-budget recheck after physical Cycle close. Its initial diagnostic was92PASS/3FAIL. Test-only8894 repairs the cold canonical Audit fixture and narrows IO/cancel faults to the actual pending-copy inode;610 repairs the inherited unknown-database refusal expectation. Exact joined source `f2be77bdc49cf0c2181027065778543c07b1431f` now passes all nine affected cases/32.6s; the other86 original passing cases retain exact inputs. No timeout increase, changed product, production schedule budget or formal qualification is inferred.' + report[end:]
old = 'Live assets remain unchanged by P19.'
assert report.count(old) == 1
report = report.replace(old, old + ' New structural type-only child424997 preserves327 literal controls but SAME review found an executed reflection/rebinding escape; the original author is repairing only that boundary before re-review. No delivery/adoption or behavior PASS is claimed for it.')
anchor = '- `diagnostic-associations/power-metadata-a544.json` a6dd31fc17c86962b9d6edec5a5abf9284ce892502b918e1fff3e3c03eb646f8.'
assert report.count(anchor) == 1
report = report.replace(anchor, anchor + '\n- `diagnostic-associations/paper-process-6ed86a18.json` ' + sha(offer / 'paper-process-6ed86a18.json') + '.\n- `diagnostic-associations/premigration-f2be77bd.json` ' + sha(offer / 'premigration-f2be77bd.json') + '.')
report = report.replace('historical e816 x862199PASS/1native-onlyskip is not canonical native/control/inventory adoption.', 'historical e816 x862199PASS/1native-onlyskip is not canonical native/control/inventory adoption. Current-P6 selector carrier3de actual3411PASS/14FAIL/1native-onlyskip remains RED, so no new adoption, inventory or availability is inferred; P16 and actual P6 own its repair.')
report = report.replace('affected9-case diagnostic pending, unchanged86 other passes retained by exact inputs.', 'affected9-case diagnostic now9PASS, unchanged86 other passes retained by exact inputs.')
start = report.index('Latest full PAPER2dbc run failed earlier')
end = report.index('\n\n## One remaining-work list', start)
report = report[:start] + report[end:]
report = report.replace('Complete filled/protected PAPER backend kill/restart, remaining actual snapshot/restore/recorder/mirror/portal/network/DR-8 states,', 'Promote the now-passing x86 PAPER backend kill/restart component into the actual composed lifecycle; finish snapshot/restore/recorder/mirror/portal/network/DR-8 states,')
assert '\ufffd' not in report
report_path.write_text(report, encoding='utf-8', newline='\n')

row = '- P19 CURRENT 2026-12-03 (Root Codex01a2376f-ab21 / win-naji), claude/p19-lane/PR275: RESUMED whole closure OPEN; sole list docs/evidence/phase-19/report.md; no pending user product answer. NONQUALIFYING x86 DIAG: snapshot/Reader/Core168, EJ22, power metadata26, initializer20 + repaired legacy1; original SYSTEM CREATED/SENT each1PASS with no resend. NEW actual PAPER6ed complete backend kill/join, same-file restart, retained financial/VERIFIED protection and no resend1PASS; premigrationf2be affected9PASS with86 unchanged original passes retained. No native/whole-phase/release credit. Oracle9120 actual663P/16F; bounded327 successor has one SAME-review executed-rebinding finding under original-author repair, no A/adoption; P12 sole composer. Existing copy/init/E4 claims retained; Engine.resume_system reservation RELEASED, original lease proved valid. Active helper startup_binding owns ONLY original Bootstrap/Service/Execution/OrderRecords/FinancialSource/NativeWork/Runtime H-cap and same-attempt completion-custody spans plus NEW venue_startup DATA and test_p19_startup_horizon; BEFORE actual INITIAL expiry/late/post-FULL revocation controls first, no product repair before measurement, no new task/pool/writer/R8 rerun/H renewal. S11 numeric-floor read channel/durable consent/EJ/notice/native budgets remain OPEN. Candidate-only under P6 standing release, preserve/adapt actual P6 changes; no live/frozen writes. Test7 shared P17 official lock/global3 after actual selector/inventory association; current P16 selector3de is3411P14F and grants none. P8 sole manual sync, last own49633 LOCK_HELD; no competing watch/override; foreign/frozen evidence retained.'
handoff_path = ROOT / 'docs/HANDOFF.md'
raw = handoff_path.read_bytes()
lines = raw.splitlines(keepends=True)
own = [i for i, line in enumerate(lines) if line.startswith(b'- P19 CURRENT ') and b'01a2376f-ab21' in line]
assert len(own) == 1
i = own[0]
ending = b'\r\n' if lines[i].endswith(b'\r\n') else b'\n'
lines[i] = row.encode() + ending
handoff_path.write_bytes(b''.join(lines))
(COORD / 'current-row.txt').write_text(row + '\n', encoding='utf-8', newline='\n')
git('diff', '--check')
assert set(git('diff', '--name-only').decode().splitlines()) == {'docs/HANDOFF.md', 'docs/evidence/phase-19/report.md'}
git('add', '--', 'docs/HANDOFF.md', 'docs/evidence/phase-19/report.md')
git('commit', '-m', 'docs(p19): record actual PAPER restart and affected premigration passes')
head = git('rev-parse', 'HEAD').decode().strip()
git('push', 'origin', 'HEAD:refs/heads/claude/p19-lane')
remote = git('ls-remote', '--heads', 'origin', 'refs/heads/claude/p19-lane').decode().split()[0]
assert remote == head and git('status', '--porcelain') == b''

git('fetch', 'origin', 'main')
base = git('rev-parse', 'refs/remotes/origin/main').decode().strip()
main_raw = git('show', base + ':docs/HANDOFF.md')
main_lines = main_raw.splitlines(keepends=True)
own = [i for i, line in enumerate(main_lines) if line.startswith(b'- P19 CURRENT ') and b'01a2376f-ab21' in line]
assert len(own) == 1
idx = own[0]
old_foreign = b''.join(main_lines[:idx] + main_lines[idx + 1:])
ending = b'\r\n' if main_lines[idx].endswith(b'\r\n') else b'\n'
main_lines[idx] = row.encode() + ending
assert b''.join(main_lines[:idx] + main_lines[idx + 1:]) == old_foreign
blob = git('hash-object', '-w', '--stdin', data=b''.join(main_lines)).decode().strip()
index = COORD / 'publish-results-index'
assert not index.exists() and not Path(str(index) + '.lock').exists()
env = os.environ.copy()
env['GIT_INDEX_FILE'] = str(index)
try:
    git('read-tree', base, env=env)
    git('update-index', '--add', '--cacheinfo', '100644', blob, 'docs/HANDOFF.md', env=env)
    tree = git('write-tree', env=env).decode().strip()
finally:
    if index.exists():
        index.unlink()
branch = 'refs/heads/codex/p19-coordination-01a2376fab21-20261203'
previous = git('rev-parse', branch).decode().strip()
parents = ['-p', base]
ancestry = subprocess.run(['git', '-c', f'safe.directory={ROOT}', '-C', str(ROOT), 'merge-base', '--is-ancestor', previous, base], capture_output=True, timeout=180)
assert ancestry.returncode in (0, 1)
if ancestry.returncode == 1:
    parents += ['-p', previous]
commit = git('commit-tree', tree, *parents, data=b'docs(p19): publish actual component results; preserve foreign owner rows\n').decode().strip()
assert git('diff', '--numstat', base, commit).decode().strip() == '1\t1\tdocs/HANDOFF.md'
git('update-ref', branch, commit, previous)
git('push', 'origin', branch + ':' + branch)
git('push', 'origin', commit + ':refs/heads/main')
remote_main = git('ls-remote', '--heads', 'origin', 'refs/heads/main').decode().split()[0]
assert remote_main == commit
record = {'root_head': head, 'main_parent': base, 'coordination_commit': commit, 'remote_main': remote_main, 'foreign_bytes_unchanged': True, 'source_changes': 0, 'paper': paper, 'premigration': premig}
save_json(COORD / 'published-paper-premigration-green.json', record)
print(json.dumps({'published': {k: v for k, v in record.items() if k not in {'paper', 'premigration'}}, 'canonical_offers': {name: sha(offer / name) for name in ['paper-process-6ed86a18.json', 'premigration-f2be77bd.json']}}, ensure_ascii=True))
