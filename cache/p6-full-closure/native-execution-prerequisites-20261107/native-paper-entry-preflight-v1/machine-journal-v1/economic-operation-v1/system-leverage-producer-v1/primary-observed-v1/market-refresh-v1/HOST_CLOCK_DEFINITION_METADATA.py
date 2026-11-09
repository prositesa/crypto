"""HOST stdlib/AST metadata diagnostic only: no product import/native owner."""
import ast, json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Callable, cast
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-paper-system-journal")
s=(W/"src/trader/adapters/paper/state.py").read_text(encoding="utf-8");t=ast.parse(s)
selected=[n for n in t.body if isinstance(n,ast.ClassDef) and n.name=="PaperOperationClock" or isinstance(n,ast.FunctionDef) and n.name=="_complete_native_paper_operation_clock"]
namespace={"__name__":"HOST_METADATA_ONLY","UTC":UTC,"datetime":datetime,"timedelta":timedelta,"_ClockCallable":Callable,"_ClockFunction":FunctionType,"_clock_cast":cast}
exec(compile(ast.Module(selected,type_ignores=[]),"<actual-clock-AST-metadata>","exec"),namespace)
completion,require,role=namespace["_complete_native_paper_operation_clock"]()
namespace.update(_NATIVE_PAPER_OPERATION_CLOCK_COMPLETION=completion,_require_native_paper_operation_clock=require,_NATIVE_PAPER_OPERATION_CLOCK_ROLE=role)
kind=namespace["PaperOperationClock"];assert require(completion) is kind
assert kind(123,456).now_utc_ns()==123
original=kind.now_utc_ns;calls=[]
def donor(*args):calls.append(1);raise AssertionError("donor")
kind.now_utc_ns=property(donor)
try:
    require(completion)
except ValueError as e:assert str(e)=="PAPER_MARKET_ORIGINAL_CLOCK_DEFINITION_REQUIRED"
else:raise AssertionError("changed getter accepted")
kind.now_utc_ns=original;assert require(completion) is kind;assert calls==[]
try:require(object())
except ValueError as e:assert str(e)=="PAPER_MARKET_UNISSUED_CLOCK_DEFINITION"
else:raise AssertionError("copied completion accepted")
result={"status":"HOST_STDLIB_AST_METADATA_ONLY_NOT_NATIVE_OR_PRODUCT_TEST","actual_source_AST_selected":True,"constructor_metadata_execution":True,"getter_donor_calls":len(calls),"restored":True,"unissued_completion_refused":True,"product_imports":False,"native_owner_or_receipt":False}
p=Path(__file__).with_name("HOST_CLOCK_DEFINITION_METADATA.json");p.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result))
