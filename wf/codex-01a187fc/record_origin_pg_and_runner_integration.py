from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain', '-uno').strip()
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1/origin-remedy-v1'
X = Path('\\\\?\\' + str(N))
raw = (X / 'current-pregate/RESULT.json').read_bytes()
pg = json.loads(raw)
assert pg['head'] == 'f4883ec74d486bd263b0baf794dcdc3cd1556787' and pg['exit'] == 0
assert pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 207
assert pg['physical_included_count'] == 2563
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
entry = f'ANSWER {stamp} ROOT CURRENT QUALIFICATION: f488 canonical defaultPG terminal0/current207actualpaths/all2563public+2564metadataheld/sha{hashlib.sha256(raw).hexdigest()}, source review104a CLOSED0 retained; no runtime/performance grant. Root RELEASED SAMEquality branch after actual minimal-patch preflight: claim484a542 then ordinary cherry-pick ONLY qualified PR171 sourcef407; preserve ALL f488 product/test bytes and unrelated current runner serial/installed-metadata code, exact two-code-file patch equality required. AGENTS/HF conflicts expected and preserved, resolve retaining current status and filter lesson; no wholesale older/criss-cross lineage merge. Author source/static/freeze only, Root current integratedPG and fullactualaffectedlocalA plus requirednative afterward. Prior37purehint/5shellclock unaffected evidence may be retained only with exact input proof, NEVER narrow fullaffected qualification. Native targeted changed-input map154=62new+89oldquality+3actualcontract pending integration identity. P6 one actual transfer80999 stillINFLIGHT, current local lock owner288012 matches releasedworkflow; acquisition observed, actual file success NOT confirmed. Original producer includes final sync; no restart/kill/secondtransfer/SSH/native until terminal and postoriginal-IDjoin. Next after actual join is GOVERNED si9b-prepare/O0 judgement BEFORE user U1 copy/create-stopped; prepared native roots cannot be skipped. AnyIO humanmaintenanceanswerpending, bothphasesOPEN.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
for prefix, replacement in {
    '| P5 current PAPER consumer integration |': '| P5 current PAPER consumer integration | p5_nested_resume source integration / Root qualification / win-naji | f488 sourceIR104a/defaultPG0/207paths/sourceheld; runtimeUNRUN. Samebranch claim484a542 integrating ONLY qualified f407 snapshot-filter leaf, exact code inverse required; docs conflicts preserved. Current integratedPG/fullaffectedlocalA/targetednative154 pending freeze. Prior3bd126PASS/financial1F1E6432 retained; no readiness/performance/fullphase claim. |',
    '| P6 sync/deploy mutex lifecycle |': '| P6 sync/deploy mutex lifecycle | Root one actual operation / win-naji | Current3a8/sourceIRf198/defaultPG0/fullaffected1914PASS3864/native20PASSf2be/CLEAN. Adapter9db/ACKbcdeb221: actualexec80999 PID288012 now owns original lock; original two-file producer including final sync stillINFLIGHT. No confirmed copy/acceptance, .3exclusive through terminal and postoriginal-IDjoin. Then governedprepare/O0 before user U1. No override/retry/role/start/full6. |',
}.items():
    hits = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(hits) == 1
    text = text.replace(hits[0], replacement, 1)
text = text.replace('إصلاح النسخ الجديد اجتاز مراجعة المصدر، وفحصه الساكن جارٍ ثم اختبارات التشغيل؛', 'إصلاح النسخ الجديد اجتاز مراجعة المصدر والفحص الساكن؛ يجري دمج أداة الفحص المعتمدة ثم اختبارات التشغيل؛', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('diff', '--check')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: record phase5 preflight and qualified runner integration')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'pg_sha256': hashlib.sha256(raw).hexdigest(), 'native_window': 'held by existing operation80999', 'phase5': 'OPEN', 'phase6': 'OPEN'}))
