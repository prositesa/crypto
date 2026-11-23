from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert not git('status','--porcelain')
git('fetch','-q','origin','main','codex/p5-waveb-store-20261123','claude/p5-path-merge')
git('merge','--ff-only','origin/main')
assert git('rev-parse','origin/codex/p5-waveb-store-20261123')=='725ae2a8d9231833422aff8c0472e6372f8e0751'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx]=lines[idx].rstrip('\r\n')+(
    f' UPDATE {stamp}: current P5 carrier nowa351fc12cd includes ordinary main mergeb31aed2c1b, '
    'measured SYSTEM clock fixab5d6db396, S08ab8db14818 and S13/S14a351fc12cd; all full/runtime acceptance '
    'still OPEN. S11 STORE delivered725ae2a8d9 (13 files,964 additions/4446 deletions), static prep GREEN '
    'and source leases RELEASED, runtime UNRUN. Same STORE helper now claims S12 source risk/paper_config.py, '
    'admin/ctl/virtual_account.py (composition seal only), risk/memory_store.py (identity-link import/held '
    'fee/guard operations only); tests ctl/test_paper_config_wiring.py, test_paper_fee_wiring.py, '
    'risk/test_paper_config_source.py, ctl/test_native_risk_config_source.py, test_virtual_account_wiring.py. '
    'Ordinary-merge pinned current carrier first, no rebase. Root owns remaining S16/S17 unclaimed producer '
    'and test cleanup; memory_store.py unavailable to Root until S12 delivery. Root retires exact donor '
    'nodes in system_journal/order_records/fresh_bootstrap while preserving post-FULL source error, '
    'same SQLite paired history, real intervening audited commit and all physical accounting/reap checks. '
    'S11 source-contract proof exposes missing protection_delivery_lent producer, Store protection delivery '
    'reader and runtime receive_market caller. S10 owner confirms no actual MARKET lender exists on the '
    'base. These are real path implementation gaps, not license to return True/default. Root traces '
    'existing actual MARKET FULL/receiver lifetime and assigns coherent implementation after S10.\n')
for i,line in enumerate(lines):
    if line.startswith('| P5 S11 Store and recovery cleanup |'):
        lines[i]='| P5 S11/S12 Store, recovery and configuration cleanup | Root STORE helper / Codex01a20925 / win-naji | S11 delivered725ae2a8d9 and leases released; S12 newly claimed disjoint config/virtual_account/memory_store subset plus five tests. Runtime unrun. |\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
git('add','--','docs/HANDOFF.md')
git('commit','-m','docs: record S11 delivery and real MARKET path gaps; claim S12 configuration cleanup')
git('push','origin','main')
print(git('log','-1','--format=%h %s'))
