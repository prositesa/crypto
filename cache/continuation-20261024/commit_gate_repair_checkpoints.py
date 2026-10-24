from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
mode = sys.argv[1]
if mode == 'canonical':
    folder, branch = root, 'claude/project-status-remaining-dd262f'
    pins = {
        'src/trader/adapters/base/transport/__init__.py': '7e47928db0d4c053aaeaa3738485b24318ae5522901682545a8f5c290b77b677',
        'tests/unit/ctl/test_public_composition.py': '9270bfecd55c8ba4f5b3dc0488c9b2075b2d752b78c95ad5e9dcce442992eec3',
        'tests/unit/ctl/test_market_scope.py': 'c81f07998383c227e27ad91f485f8dce26478a6217ae5ab34f1817084348e025',
    }
    message = 'fix: preserve native lazy signing and exact venue host scope\n'
    block = '''
- 2026-10-24, Codex 01a16a93 / win-naji: shared3file native closure SOURCE FROZEN.
  Removed only importlib lookup in favor of ordinary function-local native signing factory;
  preserved lazy capsule/cache/held identity and publiczero signing. Added explicitUTF8 only
  to cold public test subprocess.10failed/affected Windows controlsPASS, scoped2filetoolsPASS,
  independent exactdiff reviewclosed. Hostscope now accounts ONLY exact existing MV Bybit
  path/rule/literal grant, pins its sole occurrence and exact Binance2host counts/location;
  nine negative copies/altered-origin controls added, no source grant/allowlist expansion.
  Hostscope static1filePASS; native Windows collection hit expected fcntl absence,0casecredit.
  FIRST targeted Linux for39hostcases+native cold/static controls is NEXT on committedsource.
  Original KR1/MV8RED and everyINFRA retained; no completed cohort/global seed replay.
  NEXT native Linux targeted closure, then integrate published task branches in isolated
  review source and one coherent whole gate. User still merges main only.
'''
elif mode == 'kr1':
    folder, branch = root / '.claude/worktrees/codex-kr1-risk', 'codex/kr1-risk-recovery'
    pins = {
        'tests/unit/risk/test_inputs.py': '2caf36c12484045780b4567e407a8fb156e96a3abaef0dd20f5be3efe4ebcf87',
        'tests/unit/risk/test_risk_math_properties.py': 'dfbdb573d89b39320a3bc2c1d7887b77cf80667583d200fe7d67a435a4009ebf',
    }
    message = 'test: align Kraken input and maintenance properties with native contracts\n'
    block = '''
- 2026-10-24, Codex 01a16a93 / win-naji: native source336f financial/scanner bytes unchanged;
  authoritative whole gate ended RED: eachA/B32568PASS15FAIL3collect115skip;20newlegfindings.
  Exact10newnodes/sixsharedcauses mapped in canonical kr1/red-causal-overlap-matrix.json.
  Two owned fixture files repaired after published/synced claim44d0f6c1f: exactfour approved
  LEGACY-BYTES None/exclude-onlyNone fields, allother required/nofloat/frozen/forbid guards
  retained; P5 explicitly models native Kraken IM+extra and closingfee against independent
  Fraction equation, cum0, three long/short/1x examples. Kraken stays in generated venue rows;
  Bybit deduction and OKX contractunits unchanged. Actual causal before3FAIL -> after5PASS
  includes2legacyhash controls; affected lint-loop guardrecheckPASS, gate-profileP5PASS and
  scoped2fileRuff/format/strictmypyPASS. No broadseed wrappers/global rerun. All original RED
  and sourcepins under kr1/failed-only-repair. Native financial mutations remain valid on
  unchanged336fsource. Shared UTF8/lazy import/hostscope closure belongs canonicalPR4, saved
  configrepairadf1 is reused forMV8. NEXT review integration with published fixedsource and
  one coherent whole gate; this task is not whollyaccepted/mainmerged.
'''
elif mode == 'hardening-docs':
    folder, branch = root / '.claude/worktrees/codex-p4-hardening', 'codex/p4-hardening-recovery'
    pins = {}
    message = 'docs: record focused Linux success and review PR8\n'
    block = ''
else:
    raise ValueError(mode)

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
assert git('branch', '--show-current') == branch
assert not git('diff', '--cached', '--name-only')
for name, expected in pins.items():
    assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected, name
path = folder / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
if block:
    assert block.strip().splitlines()[0] not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
if mode == 'canonical':
    text = text.replace('  الفحوص المتأثرة والنتائج السابقة غير المتأثرة، دون احتساب الإعادات. أول فحص Linux\n  للفرع الجديد تالٍ؛ البوابات الكاملة وARM واعتماد المرحلة ما زالت مفتوحة.',
                        '  الفحوص المتأثرة والنتائج السابقة غير المتأثرة، دون احتساب الإعادات. نجح أول فحص\n  Linux في1007 حالات بلا فشل أو تخطٍّ؛ البوابات الكاملة وARM واعتماد المرحلة مفتوحة.')
path.write_text(text, encoding='utf-8', newline='\n')
files = ['docs/HANDOFF.md', *pins]
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *files], cwd=folder, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(files)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--check'], cwd=folder, check=True)
message_path = cache / ('checkpoint-' + mode + '-message.txt')
message_path.write_text(message, encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message_path)], cwd=folder, check=True)
head = git('rev-parse', 'HEAD')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
receipt = {'mode': mode, 'branch': branch, 'head': head, 'pins': pins, 'pushed': True, 'main_merged': False}
(cache / ('checkpoint-' + mode + '-result.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
