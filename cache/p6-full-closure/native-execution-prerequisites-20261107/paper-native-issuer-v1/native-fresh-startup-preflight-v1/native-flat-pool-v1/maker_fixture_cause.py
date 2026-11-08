from pathlib import Path
import ast
import copy
import hashlib
import json
from decimal import Decimal
from types import SimpleNamespace

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'maker-book-fixture-remedy-v1';Q.mkdir(exist_ok=True)
N=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-flat22-b431/.cache/linux-gate/ROOT-FLAT22-B431-ARM')
test=W/'tests/unit/sim/test_native_allocation.py'
raw=test.read_bytes();(Q/'ORIGINAL_test_native_allocation.py').write_bytes(raw)
receipt=(N/'receipt.json').read_bytes();summary=(N/'run-0001/summary.json').read_bytes()
(Q/'ORIGINAL_NATIVE_RECEIPT.json').write_bytes(receipt)
(Q/'ORIGINAL_NATIVE_SUMMARY.json').write_bytes(summary)
r=json.loads(receipt);s=json.loads(summary)
assert r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head'].startswith('b4315687')
assert s['steps']['pytest-A']['report']['outcomes']=={'failed':1,'passed':3}
core=(W/'src/trader_domain/venue_core.py').read_bytes()
tree=ast.parse(core.decode('utf-8'))
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MarketFrame')
fn=next(n for n in kind.body if isinstance(n,ast.FunctionDef) and n.name=='__post_init__')
predicate=next(n for n in fn.body if isinstance(n,ast.If) and any(
    isinstance(x,ast.Constant) and x.value=='a book must not be crossed or locked' for x in ast.walk(n)))
expr=compile(ast.fix_missing_locations(ast.Expression(body=copy.deepcopy(predicate.test))),
             'EXACT_ORIGINAL_PREDICATE_DATA_ONLY','eval')
def rejected(bid,ask):
    self=SimpleNamespace(bids=(SimpleNamespace(price=Decimal(bid)),),
                         asks=(SimpleNamespace(price=Decimal(ask)),))
    return bool(eval(expr,{'self':self}))
assert rejected('99','99') and not rejected('98','99')
helper=ast.parse((W/'tests/unit/sim/__init__.py').read_text(encoding='utf-8'))
frame=next(n for n in helper.body if isinstance(n,ast.FunctionDef) and n.name=='frame')
defaults={arg.arg:ast.literal_eval(value) for arg,value in zip(frame.args.kwonlyargs,frame.args.kw_defaults,strict=True)
          if value is not None and isinstance(value,(ast.Constant,ast.Tuple))}
assert defaults['bids']==(('99','100'),)
proof={'status':'MEASURED_NATIVE_FIXTURE_SETUP_CAUSE_NOT_PRODUCT_REBATE_FAILURE',
       'native_source':r['before']['head'],'receipt_sha256':hashlib.sha256(receipt).hexdigest(),
       'summary_sha256':hashlib.sha256(summary).hexdigest(),'native':'3PASS/1FAIL/18UNRUN aarch64/Py3.14.8',
       'actual_original_validator':'trader_domain.venue_core.MarketFrame.__post_init__ line106',
       'core_sha256':hashlib.sha256(core).hexdigest(),'old_test_sha256':hashlib.sha256(raw).hexdigest(),
       'cause':'Second frame sets asks99 but retains genuine helper default bids99: locked book rejected before engine.observe or maker fill.',
       'data_only_exact_predicate':{'99/99_rejected':True,'98/99_rejected':False,'limitation':'No target import/execution, no native positive inferred'},
       'remedy':'ONLY second frame bids becomes98/quantity100. Keep original ask99/quantity1, maker request100, original commission/wallet/principal/duplicate assertions. No product changes.',
       'next':'failed1+unrun18 ONLY on qualified frozen successor; preserve original3passed, no replay; extra5ignored draft excluded'}
(Q/'CAUSE.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof,indent=2))
