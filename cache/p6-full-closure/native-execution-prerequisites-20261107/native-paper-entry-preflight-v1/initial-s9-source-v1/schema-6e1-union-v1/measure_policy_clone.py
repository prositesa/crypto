import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
Q=Path(__file__).parent
sys.path[:0]=[str(W),str(W/"src")]
p=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_original_policy_clone_data",p)
assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
f=m.financial
path=W/"src/trader/store/repos/paper_financial.py"
tree=ast.parse(path.read_text(encoding="utf-8"));kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="PaperFinancialRepository")
ctor=next(n for n in kind.body if isinstance(n,ast.FunctionDef) and n.name=="__init__")
assignment=next(n for n in ctor.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Attribute) and n.targets[0].attr=="policy")
expected=ast.parse("PaperFinancialPolicy.model_validate_json(encode_financial(policy), strict=True)",mode="eval").body
assert ast.dump(assignment.value,include_attributes=False)==ast.dump(expected,include_attributes=False)
rows=[]
for native in (True,False):
    policy=m._policy(native=native);raw=f.encode_financial(policy)
    copied=f.PaperFinancialPolicy.model_validate_json(f.encode_financial(policy),strict=True)
    assert copied is not policy and f.encode_financial(copied)==raw
    foreign=f.PaperFinancialPolicy.model_validate_json(raw,strict=True)
    assert foreign is not copied and foreign is not policy
    assert f.encode_financial(foreign)==raw
    rows.append({"kind":"NATIVE_FLAT_PUBLIC_DATA" if native else "LEGACY_PUBLIC_DATA","constructor_clone_is_producer_policy":False,"clone_original_canonical_bytes_equal":True,"foreign_equal_bytes_copy_is_constructor_clone":False,"policy_bytes_sha256":hashlib.sha256(raw).hexdigest()})
out={"grade":"HOST_ORIGINAL_CONSTRUCTOR_CODEC_DATA_ONLY_NOT_NATIVE_REPO_OR_POLICY_AUTHORITY","native_actual":"ROOT-S9-FIRST-A7E-ARM CLEANRED1 afterlocalstatepassed; exact originalStoreSTATE passes financial.policy ->_require_source_policy identity-orbytesguard","constructor_actual_AST_sha256":hashlib.sha256(ast.dump(assignment,include_attributes=False).encode()).hexdigest(),"constructor_path":str(path),"constructor_source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"only_policy_assignment":"actualoriginalPaperFinancialRepository.__init__60; source search retained","native_lineage":"Source.prepare_runtime validates actual original sameRuntime/Store/Paper/financial.source +EXACTclone bytes then capturesfinancial inbinding; _bound rechecksSAMEfinancial +EXACTpolicybytes atS9entry/currentcalls. No real policyreassignment inbetween; originalguard's produceridentity requirement conflicts with originalconstructor clone.","data_controls":rows,"two_predicate_status":"Identityfalse follows native actual originalconstructor; bytecomparison remains originalfullguard, previousactual_bound alreadypassed. HOSTreproducesidentityfalse/bytestrue onexactoriginalcodec forbothnativeflat/legacy; notanactualnativeframeflags capture.","proposed_contract":"Keep originalproducer policy identity path; additionallyONLY originalboundFinancialRepo capturedconstructor-clone reference aftercurrentRuntime/Store/Paper/source/bytevalidation, no arbitraryequalcopy acceptance. Retain all provenance/config/math/custody guards."}
(Q/"HOST_ORIGINAL_POLICY_CLONE_CAUSE.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps(out,indent=2))
