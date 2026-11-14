"""Ignored static evidence tool; imports only installed mypy and Python stdlib."""
from pathlib import Path
import json,hashlib,io,sys,datetime
from mypy.main import process_options
from mypy.modulefinder import BuildSource
from mypy.build import build
from mypy.errors import CompileError
r=Path("C:/Users/NSDAA/CRYPTO")
a=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-market-schema-open1-cache-repair-author-v1"
receipt=a/sys.argv[1]
assert receipt.parent==a and not receipt.exists()
existing=["src/trader/store/migrate.py","src/trader/store/runtime.py","src/trader/sys/service/app.py","tests/unit/store/test_e4_migrate.py","tests/unit/store/test_execution_runtime.py","tests/unit/service/test_app.py"]
new={"src/trader/store/market_schema.py":("trader.store.market_schema",r/"src"),"tests/unit/store/test_market_schema.py":("tests.unit.store.test_market_schema",r)}
args=["--config-file",str(r/"pyproject.toml"),"--platform","linux","--python-version","3.14","--no-incremental"]
for rel in existing:args.extend(["--shadow-file",str(r/rel),str(a/"candidate"/rel)])
args.extend(str(r/rel) for rel in existing)
stdout,stderr=io.StringIO(),io.StringIO()
sources,options=process_options(args,stdout=stdout,stderr=stderr)
strict={name:getattr(options,name) for name in ["disallow_untyped_defs","disallow_incomplete_defs","check_untyped_defs","warn_return_any","warn_unused_ignores","implicit_optional","strict_equality"]}
assert all(type(value) is bool for value in strict.values())
assert all(value for key,value in strict.items() if key!="implicit_optional")
assert strict["implicit_optional"] is False
text_inputs={}
for rel,(module,base_dir) in new.items():
    raw=(a/"candidate"/rel).read_bytes()
    sources.append(BuildSource(str(r/rel),module,raw.decode("utf-8"),base_dir=str(base_dir)))
    text_inputs[rel]={"logical_path":str(r/rel),"module":module,"source_sha256":hashlib.sha256(raw).hexdigest()}
paths=[*existing,*new]
pins={rel:hashlib.sha256((a/"candidate"/rel).read_bytes()).hexdigest() for rel in paths}
errors=[]
try:
    result=build(sources=sources,options=options,stdout=stdout,stderr=stderr)
    errors=result.errors
except CompileError as error:
    errors=error.messages
identity_after={rel:hashlib.sha256((a/"candidate"/rel).read_bytes()).hexdigest() for rel in paths}
packet={"at_utc":datetime.datetime.now(datetime.UTC).isoformat(),"tool":"Installed original mypy.build; unmodified configured process_options; existing6 ordinary shadows +new2 exact standard BuildSource text inputs under original logical module IDs. No config/strictness waiver or extra project files.","argv_options":args,"new_source_inputs":text_inputs,"effective_strict_options":strict,"source_before":pins,"source_after":identity_after,"identity_held":pins==identity_after,"errors":errors,"exit_code":int(bool(errors) or pins!=identity_after),"stdout":stdout.getvalue(),"stderr":stderr.getvalue(),"runtime":"No product/test import or execution; mypy tool only."}
receipt.write_text(json.dumps(packet,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("MYPY",packet["exit_code"])
print("\n".join(errors))
print(packet["stderr"])
raise SystemExit(packet["exit_code"])
