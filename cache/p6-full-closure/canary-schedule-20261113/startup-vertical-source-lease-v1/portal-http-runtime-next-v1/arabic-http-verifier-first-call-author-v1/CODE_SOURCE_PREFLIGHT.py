from pathlib import Path
from types import CodeType
from datetime import datetime,UTC
import hashlib,json,sys
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets")
E=Path(__file__).parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
paths=["src/trader_dash/security.py","tests/unit/dash/test_http_static.py"];codes={}
for rel in paths:
    compiled=compile((W/rel).read_text(encoding="utf-8"),rel,"exec",dont_inherit=True)
    def collect(code):
        for value in code.co_consts:
            if isinstance(value,CodeType):
                codes[(rel,value.co_qualname)]=value;collect(value)
    collect(compiled)
rows=[]
for target,donor in [("PortalSecurity.static","NativeCodeDonors.static_body"),("_static_scope","static_scope_code_donor"),("_Definition.check","NativeCodeDonors.definition_check")]:
    a=codes[(paths[0],target)];b=codes[(paths[1],donor)]
    rows.append({"target":target,"donor":donor,"target_freevars":a.co_freevars,"donor_freevars":b.co_freevars,"target_co_flags":a.co_flags,"donor_co_flags":b.co_flags,"exact_flags_equal":a.co_flags==b.co_flags,"argcount_equal":a.co_argcount==b.co_argcount})
passed=all(not row["target_freevars"] and not row["donor_freevars"] and row["exact_flags_equal"] and row["argcount_equal"] for row in rows)
result={"at":datetime.now(UTC).isoformat(),"status":"HOST_NATIVE_SOURCE_COMPILE_PREFLIGHT_PASS" if passed else "HOST_SOURCE_COMPILE_PREFLIGHT_RED","sources":{rel:sha((W/rel).read_bytes()) for rel in paths},"rows":rows,"limits":"Only compile original source into CodeType, no eval/exec/module import or actual assignment. Host3.14.6 source-only. Genuine Linux controls test original/donor closure/freevars/exact flags before each __code__ assignment. No product/test/native runtime credit."}
output=E/sys.argv[1];assert not output.exists();output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":sha(output.read_bytes()),"status":result["status"],"rows":rows},indent=2))
sys.exit(0 if passed else 1)
