from pathlib import Path
import json
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
archive=root/'.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8'
scanner='tests/architecture/test_working_limits_writers.py::'
composition='tests/unit/risk/test_kr12_composition.py::'
nodes=[
 scanner+'test_a_seeded_writer_anywhere_but_r8_survives_the_allow_lists',
 scanner+'test_only_r8_writes_the_working_limits',
 composition+'test_r8_pre_flow_mark_preserves_working_limits_and_every_non_ledger_field',
 composition+'test_native_flow_publication_keeps_reference_and_units_exactly_once',
 composition+'test_usdt_wallet_flow_books_collateral_usd_and_aggregate_units_not_face_quantity',
 composition+'test_quote_move_never_revalues_previously_booked_reference_capital',
 composition+'test_usd_flow_uses_equity_conversion_without_borrowing_the_inverse_upside',
]
plan=root/'.cache/continuation-20261024/gate-closure-A70/r8/native-selection.json'
with plan.open('x',encoding='utf-8') as f:
 json.dump({'head':'6d8ed76a85e13ef929e2555a122c38b305b0094e','nodes':nodes,'purpose':'Only ten originally failing WLW cases, two new helper controls and directly affected native financial flow controls'},f,indent=2)
raise SystemExit(subprocess.call([sys.executable,'-I',str(root/'.cache/continuation-20261024/run_pinned_linux.py'),str(archive),'P4-R8-REPAIR13',*nodes],cwd=root))
