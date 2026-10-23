"""Run a bounded fresh set and pin every source owned by this extraction."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PREFIX = sys.argv[1]
SOURCES = [
    'src/trader/admin/ctl/'+name+'.py' for name in (
        'public_settings', 'output', 'real_wiring', 'market_real_wiring', 'market_wiring',
        'market_observe', 'market_history', 'market_render_history', 'clock_service', 'virtual_account'
    )
] + [
    'src/trader/adapters/base/transport/__init__.py',
    'src/trader/adapters/base/transport/signing.py',
    'src/trader/adapters/binance/adapter.py',
    'src/trader/adapters/binance/client.py',
    'tests/architecture/rules/scope.py',
    'tests/unit/boundary/test_scope_rule.py',
    'tests/unit/ctl/test_market_scope.py',
    'tests/unit/ctl/test_public_composition.py',
    'tests/unit/ctl/test_virtual_account_wiring.py',
    'scripts/linux_ledger.json',
]


def hashes():
    return {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}


log_path=OUT/(PREFIX+'.log')
assert not log_path.exists(), log_path
before=hashes()
command=[str(ROOT/'.venv/Scripts/python.exe'), '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
         f'--basetemp={OUT/(PREFIX+"-temp")}', f'--junitxml={OUT/(PREFIX+".xml")}', *sys.argv[2:]]
started=datetime.now(timezone.utc).isoformat()
with log_path.open('w', encoding='utf-8') as log:
    done=subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
after=hashes()
record={'command':command, 'started_utc':started, 'finished_utc':datetime.now(timezone.utc).isoformat(),
        'exit':done.returncode, 'before':before, 'after':after, 'unchanged':before==after}
(OUT/(PREFIX+'-evidence.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({k:record[k] for k in ('exit','unchanged','started_utc','finished_utc')}))
print(log_path.read_text(encoding='utf-8')[-6500:])
raise SystemExit(done.returncode)
