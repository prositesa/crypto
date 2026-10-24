"""Offline exact assertion-move review only; no project imports or test execution."""
from pathlib import Path
import ast
import hashlib
import json

BASE=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
old=BASE/'.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/source/tests/integration/risk/test_guard_independence.py'
new=HERE/'test_guard_independence.py'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(HERE/'one-assert-move.patch')=='8b3a3cbeec0a90862282de2ff9269b42862011356fe4e36be80c7f5bb3b9db12'
assert sha(new)=='72d7f17d86811a57c560e975c7f976addb66bc25471fcfb0b09198d14f1da0ac'
needle='assert approval.target_leverage == 1\n'
before=old.read_text();after=new.read_text()
assert before.count(needle)==after.count(needle)==1
assert before.replace('    '+needle,'')==after.replace('    '+needle,'')
t=ast.parse(after)
functions={n.name:n for n in t.body if isinstance(n,ast.FunctionDef)}
assert needle.strip() not in ast.unparse(functions['_raw_output'])
b=functions['_bridge']; text=ast.unparse(b)
assert text.index('decision = guard.check') < text.index('assert decision.verdict') < text.index(needle.strip())
review={'status':'INDEPENDENT_EXACT_ONE_ASSERT_MOVE_SOURCE_REVIEW_CLOSED_ISSUES_EMPTY',
 'patch_sha256':sha(HERE/'one-assert-move.patch'),'new_ordinary_test_sha256':sha(new),'original_59ac_test_sha256':sha(old),
 'exact_change':'Only move unchanged baseline target_leverage==1 assertion from raw adapter to _bridge after actual guardPASS. Every other byte is identical.',
 'SI1_ordering':['rules.check2099: early envelope hash/effect/age checks; no leverage-equality comparison.',
                '_entry_checks1991 computes _leverage_race but does not return it; categorical G5 then G6 run first, G7 line skipped on mismatch.',
                'Known SBOX_WRITE L1 versus envelope L5 yields categorical ENVELOPE_MISMATCH in race_first at2006; _first1973 selects earlier categorical G6 when present. No state adoption/fixture change.'],
 'limitations':['Original actual UNRELATED_ASSERTION/0credit preserved; this review does not relabel it.',
               'No kernel/frozen helper/HUMAN world/cap/driver marker changed. All baseline predicates retained.',
               'Actual next single-node baseline/mutant/restored evidence still required; source forecast is not a guard catch.'],
 'issues':[],'native_executions_by_reviewer':0,'H4_credit':0}
out=HERE/'mv14-source-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'issues':[]}))
