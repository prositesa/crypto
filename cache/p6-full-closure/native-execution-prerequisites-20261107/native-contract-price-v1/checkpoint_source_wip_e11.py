from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent
PY = R / '.venv/Scripts/python.exe'
files = [
    'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/ingest.py', 'src/trader/admin/ctl/market_source.py',
    'src/trader/admin/ctl/paper_clock_binding.py', 'src/trader/risk/market_source.py',
    'src/trader/sys/service/paper_contract_prices.py',
]
env = os.environ.copy()
env['MYPYPATH'] = str(W / 'src')
results = []
for label, args in (
    ('SOURCE_WIP_RUFF7', ['-m', 'ruff', 'check', *files]),
    ('SOURCE_WIP_FORMAT7', ['-m', 'ruff', 'format', '--check', *files]),
    ('SOURCE_WIP_MYPY7', ['-m', 'mypy', '--config-file', 'pyproject.toml', '--strict', *files]),
):
    command = [str(PY), '-I', '-X', 'utf8', *args]
    result = subprocess.run(command, cwd=W, env=env, capture_output=True)
    log = Q / (label + '.log')
    log.write_bytes(result.stdout + result.stderr)
    results.append({'label': label, 'command': command, 'exit': result.returncode, 'log': str(log), 'sha256': hashlib.sha256(log.read_bytes()).hexdigest()})
    if result.returncode:
        raise RuntimeError((label, result.stdout.decode('utf-8', errors='replace'), result.stderr.decode('utf-8', errors='replace')))
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(Q / 'prove_source_wip_e11.py')], cwd=R, check=True)
(Q / 'SOURCE_WIP_STATIC_RESULTS_E11.json').write_text(json.dumps({'grade': 'SOURCE_STATIC_ONLY_GREEN7_NOT_NATIVE_OR_READY', 'source': {p: hashlib.sha256((W/p).read_bytes()).hexdigest() for p in files}, 'checks': results, 'mypy_path': str(W/'src')}, indent=2) + '\n', encoding='utf-8')

# Reuse the exact already-canonical lesson23 correction, preserving this branch's rest.
canonical = (R / 'AGENTS.md').read_text(encoding='utf-8')
lesson = 'Never autofix RUF100 under a restricted --select that excludes existing suppressed codes: it can delete valid original noqa clauses. Use the full configured rules and preserve the original comments and suppressions with an exact recovery proof before freezing source.'
assert lesson in canonical
agents_path = W / 'AGENTS.md'
agents = agents_path.read_text(encoding='utf-8')
if lesson not in agents:
    lines = agents.splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.startswith('  (23) Source-proof preparation'))
    lines[index] = lines[index].rstrip('\r\n') + ' ' + lesson + '\n'
    agents_path.write_text(''.join(lines), encoding='utf-8', newline='')

hf = W / 'docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
own_summary = [i for i, line in enumerate(lines) if line.startswith('- E11: بدأ تنفيذ مصدر سعر العقد')]
own_now = [i for i, line in enumerate(lines) if line.startswith('E11 NATIVE CONTRACT PRICE SOURCE CLAIM:')]
own_row = [i for i, line in enumerate(lines) if line.startswith('| P5 native raw1m contract-price publication |')]
assert tuple(map(len, (own_summary, own_now, own_row))) == (1, 1, 1)
lines[own_summary[0]] = '- E11: مصدر سعر العقد من تحديث1m الأصلي مكتوب كقيمة سعرية مستقلة، والفحص الساكن للملفات السبعة ناجح. الشموع الجارية لا تدخل القرار أو المؤشرات، والمهلة الأصلية ثابتة. اختبارات المسار الحقيقي والمراجعة والبوابة والقبول الفعلي ما زالت مفتوحة.\n'
lines[own_now[0]] = 'E11 NATIVE CONTRACT PRICE SOURCE WIP CHECKPOINT: /root/e11_takeover / Root01a187fc / win-naji, temporary codex/p5-native-contract-price from773, leases22daa +ingest00c855 +privateClockWrappers e9c7228c (main9316/f8b/de6b). Seven SOURCE files authored/static Ruff+format+strictmypy7 GREEN with exactW MYPYPATH; SOURCE_WIP_INVERSE_E11.json proves268 other oldfunction AST exact and original reducer/clone/series-update inverses. Actual raw1m scalar joins SAME original decoded event/Receipt/frame/serving IngestSource/generation/sequence, separate SERIES(symbol,CONTRACT_PRICE), actual post-CAS row/body/existing governing witness. Closed histories/StageA/ATR unchanged; no historyclone/tick, age/restamp/feed/API/money/economic/READY change. NativePaperContractPrices exactSource/nativeClock ctor/latest/require_source/close +defining kind/method Code/globals/layout exports. ClockBinding original prefix byteexact; private3wrapper+sharedcurrent Code/globals/closure refs only. Ruff restricted-select preparation mistake preserved/recovered exactoriginal277comments/codeAST, canonicalLesson23 mirrored here. NO new price tests authored yet/native0; source is honestWIP, NOT ready/phaseaccepted. CurrentdefaultPG/integratedreview/native/whole5/6 OPEN. Normal sync27098/status6471 terminalLOCK_HELD/liveholder/nooverride/mirrorsUNCONFIRMED; branchpushed. NEXT: whole genuine graph/handler/price/closed-history/negative tests, fullchangednode inverses/selectors/currentPG, then Root ONEreview/native. Root owns health38 result-only13884; a117source unchanged.\n'
lines[own_row[0]] = '| P5 native raw1m contract-price publication | E11 /root/e11_takeover / Root review+native / win-naji | WIP7source/static7GREEN; source-only268oldfunction AST exact, original reducer/clone/series-update inverse retained. Actual raw event/Receipt/frame/serving-source generation and post-CAS pricewitness; separate scalar scope never repairs closed history. New whole genuine tests NOT YET AUTHORED; PG/review/native/whole acceptance OPEN. Evidence native-contract-price-v1/SOURCE_WIP_{INVERSE,STATIC_RESULTS}_E11.json; no ready/phaseclaim. |\n'
hf.write_text(''.join(lines), encoding='utf-8', newline='')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', *files, 'AGENTS.md', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'WIP: bind raw1m price DATA to actual stream and native source publication'], cwd=W, check=True)
subprocess.run(['git', 'push'], cwd=W, check=True)
head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=W, check=True, capture_output=True, text=True).stdout.strip()
ready = {'grade': 'SOURCE_WIP_CHECKPOINT_ONLY_NOT_NATIVE_READY', 'head': head, 'files': files, 'static7': 'GREEN', 'proof': str(Q/'SOURCE_WIP_INVERSE_E11.json'), 'proof_sha256': hashlib.sha256((Q/'SOURCE_WIP_INVERSE_E11.json').read_bytes()).hexdigest(), 'remaining': 'Whole new tests, full changed-node inverses, currentPG, Root integrated review/native, whole phase acceptance'}
(Q/'SOURCE_WIP_CHECKPOINT_E11.json').write_text(json.dumps(ready, indent=2)+'\n', encoding='utf-8')
print(json.dumps(ready, indent=2))
