import ast
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/continuation-20261024/kr5'
tree=root/'.claude/worktrees/codex-kr5-book'
passed=set()
for name in ('windows-r1','windows-r2','windows-r3'):
    for case in ET.parse(out/(name+'.xml')).iter('testcase'):
        if not any(case.find(tag) is not None for tag in ('failure','error','skipped')):
            passed.add(case.get('classname','')+'::'+case.get('name',''))
assert len(passed)==174,len(passed)
current=(tree/'src/trader_domain/ws_book.py').read_text(encoding='utf-8')
prior=(out/'mutations/K5-1/src/trader_domain/ws_book.py').read_text(encoding='utf-8')
assert prior.count('if frame.seq < last_id + 1:')==1
prior=prior.replace('if frame.seq < last_id + 1:','if frame.seq != last_id + 1:',1)
def body(text):
    module=ast.parse(text)
    assert isinstance(module.body[0],ast.Expr)
    module.body.pop(0)  # module description wrapping only; executable statements unchanged
    return ast.dump(module,include_attributes=False)
assert body(current)==body(prior)
record={'status':'FOCUSED_WINDOWS_GREEN_FULL_ACCEPTANCE_OPEN',
        'branch':'codex/kr5-book-sync','checkpoint':'bf377c03f',
        'distinct_terminal_passes':174,'passed_test_ids':sorted(passed),
        'mutation_kills':3,'mutation_details':'mutations/result.json',
        'mutation_baseline_vs_final_source':'Executable AST identical; only module doc wrapping changed.',
        'source_sha256':hashlib.sha256(current.encode()).hexdigest(),
        'peer_review':'mv14c_review read-only review found no concrete correctness defect; default window semantics, resource bound, frontier flags, sequencing and withdrawals checked.',
        'remaining':['focused Linux','full authoritative gate','ARM',
                     'original raw 46960 BTC/ETH messages absent; saved summaries are not a replay',
                     'KR9 actual integrity/recovery integration']}
(out/'result.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print('174 distinct terminal passes;3 causal mutants; executable source AST unchanged.')
