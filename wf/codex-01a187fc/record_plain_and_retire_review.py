from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/integration/receipts'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
label = 'DIAG-PRICE-PLAIN-T2-ARM-A'
source = R / '.claude/worktrees/run-price-plain-target2-native/.cache/linux-gate' / label / 'run-0001'
for filename, suffix in (('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json')):
    data = (source / filename).read_bytes()
    target = C / (label + suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
receipt = json.loads((C / (label + '.json')).read_text(encoding='utf-8'))
result = json.loads((C / (label + '.RESULT.json')).read_text(encoding='utf-8'))
raw = (C / (label + '.raw.log')).read_text(encoding='utf-8')
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and receipt['exit'] == 1
assert result['router']['removed'] is True and result['verdict'] == 'RED'
assert 'NATIVE_LOOP_CALLBACK_PROFILE ' not in raw
book = [json.loads(line.split(' ', 1)[1]) for line in raw.splitlines() if line.startswith('NATIVE_BOOK_WAIT_DIAG ')]
doc = {'grade': 'ACTUAL_NATIVE_DIAGNOSTIC_NOT_QUALIFYING', 'label': label,
       'head': receipt['before']['head'], 'identity': receipt['identity'],
       'seconds': result['steps']['pytest-A']['seconds'],
       'outcomes': result['steps']['pytest-A']['report']['outcomes'],
       'removed': True, 'raw_sha256': hashlib.sha256((C / (label + '.raw.log')).read_bytes()).hexdigest(),
       'book': book, 'both_test_observers_disabled': True,
       'limit': 'Same connection and strict resource teardown failures persist; observers are not the sole cause. No performance, TCP remedy, source-ready or whole-phase acceptance.'}
out = (P / 'plain-native-baseline-v1/ROOT_ACTUAL_NATIVE_RESULT.json').resolve()
assert out.is_relative_to(R.resolve())
out = Path('\\\\?\\' + str(out))
rendered = json.dumps(doc, indent=2) + '\n'
if out.exists():
    assert out.read_text(encoding='utf-8') == rendered
else:
    out.write_text(rendered, encoding='utf-8')
finding = {'grade': 'SOURCE_REVIEW_OPEN_ONE_NO_ROUTER_CONTACT',
           'head': 'dfdd0edb40c5809fb7b613ca46ab4dc2d584970c',
           'finding': '_retire_link checks host only, but RouterLink.default -> router_target accepts any integer TCP port from manifest before check_target opens SSH.',
           'required_change': 'Before check_target, require type(link.target.port) is int and link.target.port == ROUTER_DEFAULT_PORT (22), in addition to literal .3 host. Add no-contact refusal controls for non22 and bool ports. Keep all other source/program/CLEAN exact; no unrelated tool port required.',
           'basis': 'Root 2026-11-09 14:18 fixed literal target/22 disposition; actual default callable path inspected from frozen dfdd.'}
(B / 'ROOT_DFDD_RETIRE_SOURCE_REVIEW_OPEN.json').write_text(json.dumps(finding, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE: Full 18:05 SI9 dfdd packet READ; exact source review is active, no census/deletion ACK yet. OPEN1: _retire_link checks literal host .3 only; RouterLink.default -> router_target still accepts any integer manifest TCP port, and check_target contacts SSH next. Before check_target require strict int port22 (reject bool/non22) plus existing literal host; add no-contact controls. This is the existing 14:18 fixed-target/22 rule, not a new broad tool port. Please fix in same owned PR, preserve program/CLEAN/pinned segments and qualify affected delta. ROOT_DFDD_RETIRE_SOURCE_REVIEW_OPEN.json saved. Independent whole-program review also active; Root owns actual readonly census and separate actual-census SHA ACK before retirement. No blind deletion or private-key reads.\n'
entry += f'\nANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: ACTUAL {label} RED call+teardown, CLEAN90.5s, exact6ec source held and owned run removed; both test-only observers disabled. Original strict resource failures remain; 117 BUFFERING book updates / zero HTTP depth / 4 snapshot timeouts / p99 loop lag1646ms. Canonical raw, RESULT and per-leaf actual result archived; no observer-only cause, TCP fix or phase acceptance inferred. Whole new5+H1-H5 baseline d312 still running before any product copy-work move. UID a119bc98bf81673427c5124189ab92399d525611 frozen/pushed, static9/inverse qualified only, new12 cases UNRUN; Root next coherent development union frozen9a+guard3271+UIDa119 before one official fullaffected pre-gate. E11 refresh-first contract received: original refresh exists, actual native MARKET driver/context missing; hook review only, no new code lease yet. No accepted PRIMARY order/durable result/restart/recovery/full5/6.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P5 PRICE native target integration |'):
        lines[i] = '| P5 PRICE native target integration | Root01a187fc / win-naji; temporary codex/p5-price-target-integration | Actual6ec both test observers OFF: RED call+teardown / CLEAN90.5s / run removed. 117 BUFFERING, zero HTTP depth, 4 snapshot timeouts, p99 lag1646ms; observers not sole cause. Canonical raw+RESULT archived. d312 whole5+H1-H5 baseline running before proposed copy-work shift; no product optimization yet. |'
    elif line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i] = '| P6 SI9 authenticated initialization and recovery | Root native/release coordinator / Claude source+x86; PR166 DRAFT | dfdd source review OPEN1 strict port22 before SSH; no native census or deletion ACK yet. Claude reports full6820+approved skip1 per x86 leg, evidence being verified. Original d856 actual EACCES/ABSENT refusal and retained foreign layout preserved. RouteB image/mount/init/default/final gates/review/merge/deploy/full5/6 remain OPEN. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record plain native failure and SI9 fixed-port review finding'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print(json.dumps({'plain': doc['outcomes'], 'si9': finding['grade']}))
