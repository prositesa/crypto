from __future__ import annotations
import ast,hashlib,json,re,subprocess,tomllib
from pathlib import Path
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1"; c=e/"checkpoint-002-final-source6";c.mkdir()
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def put(name:str,obj:object)->str:
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
claim_path=h/"arabic-packaged-asset-producer-claim-v1/CLAIM.json"; claim=json.loads(claim_path.read_bytes())
assert sha(claim_path.read_bytes())=="c368be53dc72cf4bb79f403d176c7c4d0f34511b49a3638edd50f4882141317a"
head=git("rev-parse","HEAD").strip();assert head=="050a8aba7a26612d2fa714fb750b60d1857fccb4"
assert not git("diff","--cached","--name-only")
source={}
for path in claim["source_paths6"]:
    raw=(w/path).read_bytes();target=c/"SOURCE"/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);source[path]=sha(raw)
for path,digest in claim["fixed_existing3"].items():assert sha((w/path).read_bytes())==digest,path
effective={}
for path,digest in claim["effective_plan_pins"].items():
    actual=r/path if path.startswith(".cache/") else w/path
    assert sha(actual.read_bytes())==digest,path
    if not path.startswith(".cache/"):assert sha((r/path).read_bytes())==digest
    effective[path]=digest
before=e/"before";static=w/"src/trader_dash/static"
# Exact only browser references: invert all three literal replacements.
css=(static/"app.css").read_bytes();css_before=(before/"src/trader_dash/static/app.css").read_bytes()
fontsha=claim["fixed_existing3"]["src/trader_dash/static/fonts/ArabicSans.woff2"]
fontold=b"./fonts/ArabicSans.woff2";fontnew=f"./fonts/ArabicSans.{fontsha}.woff2".encode("ascii")
assert css.count(fontnew)==1 and css.replace(fontnew,fontold)==css_before
html=(static/"index.html").read_bytes();html_before=(before/"src/trader_dash/static/index.html").read_bytes()
inverse=html
for bare,digest,extension in (("app",sha(css),"css"),("app",claim["fixed_existing3"]["src/trader_dash/static/app.js"],"js")):
    old=f"/static/{bare}.{extension}".encode("ascii");new=f"/static/{bare}.{digest}.{extension}".encode("ascii")
    assert inverse.count(new)==1;inverse=inverse.replace(new,old)
assert inverse==html_before
original_prov=json.loads((before/"src/trader_dash/static/PROVENANCE.json").read_bytes());candidate_prov=json.loads((static/"PROVENANCE.json").read_bytes())
prov_inverse=json.loads((static/"PROVENANCE.json").read_bytes())
for name in ("index.html","app.css"):
    assert candidate_prov["assets"][name]["sha256"]==sha((static/name).read_bytes())
    assert candidate_prov["assets"][name]["bytes"]==len((static/name).read_bytes())
    for key in ("sha256","bytes"):prov_inverse["assets"][name][key]=original_prov["assets"][name][key]
assert prov_inverse==original_prov
assert (json.dumps(prov_inverse,ensure_ascii=False,indent=2)+"\n").encode("utf-8")==(before/"src/trader_dash/static/PROVENANCE.json").read_bytes()
original_toml=tomllib.loads((before/"pyproject.toml").read_text(encoding="utf-8"));candidate_toml=tomllib.loads((w/"pyproject.toml").read_text(encoding="utf-8"))
data_paths=["static/index.html","static/app.css","static/app.js","static/PROVENANCE.json","static/fonts/ArabicSans.woff2","static/fonts/OFL.txt"]
assert candidate_toml["tool"]["setuptools"]["package-data"].pop("trader_dash")==data_paths
assert candidate_toml["tool"]["setuptools"]["packages"]["find"].pop("exclude")==["trader_dash.static","trader_dash.static.*"]
assert original_toml==candidate_toml
tomlraw=(w/"pyproject.toml").read_bytes()
package_literal=b'"trader_dash" = [\n'+b"".join(('  "'+x+'",\n').encode("ascii") for x in data_paths)+b"]\n"
assert tomlraw.count(package_literal)==1
tomlinverse=tomlraw.replace(package_literal,b"").replace(b'exclude = ["trader_dash.static", "trader_dash.static.*"]\n',b"")
assert tomlinverse==(before/"pyproject.toml").read_bytes()
# Literal source declarations independently compared to candidate package bytes.
product_path="src/trader_dash/assets.py";test_path="tests/unit/dash/test_assets.py"
product=ast.parse((w/product_path).read_text(encoding="utf-8"));test=ast.parse((w/test_path).read_text(encoding="utf-8"))
compile((w/product_path).read_bytes(),product_path,"exec");compile((w/test_path).read_bytes(),test_path,"exec")
spec_node=next(n.value for n in product.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="_SPECS")
assert isinstance(spec_node,ast.Tuple)
declared=[]
for call in spec_node.elts:
    assert isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=="_Spec" and not call.keywords and len(call.args)==6
    relative,route,digest,size,media=(ast.literal_eval(n) for n in call.args[:5]);kind=call.args[5]
    assert isinstance(kind,ast.Attribute) and isinstance(kind.value,ast.Name) and kind.value.id=="ResponseKind"
    raw=static.joinpath(*relative).read_bytes()
    assert digest==sha(raw) and type(size)is int and size==len(raw)
    p=Path(*relative);expected_route="/" if relative==("index.html",) else "/static/"+str(p.with_name(p.stem+"."+digest+p.suffix)).replace("\\","/")
    assert route==expected_route
    declared.append({"relative":list(relative),"route":route,"sha256":digest,"size":size,"media_type":media,"kind":kind.attr})
assert declared==json.loads((e/"CANDIDATE_ASSET6.json").read_bytes())
assert len(declared)==6 and len({x["route"] for x in declared})==6
# Closed APIs: no caller root/table/loader/authflags.
klass=next(n for n in product.body if isinstance(n,ast.ClassDef) and n.name=="PortalAssets")
constructor=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=="__init__")
assert [n.arg for n in constructor.args.args]==["self"] and not constructor.args.kwonlyargs and not constructor.args.defaults and constructor.args.vararg is None and constructor.args.kwarg is None
functions=[n for n in test.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
selectors=[];census=[]
for fn in functions:
    cases=1
    for dec in fn.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
            names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names
            assert all(n.strip()!="request" for n in names)
            values=dec.args[1];assert isinstance(values,(ast.List,ast.Tuple));cases*=len(values.elts)
    selectors.append(test_path+"::"+fn.name);census.append({"selector":selectors[-1],"literal_cases":cases,"function_ast_sha256":sha(ast.dump(fn,include_attributes=False).encode("utf-8"))})
assert len(selectors)==12 and sum(x["literal_cases"] for x in census)==39
literal_selectors=put("SELECTORS.json",selectors)
static_result=json.loads((e/"static-004-all2/RESULT.json").read_bytes());assert static_result["status"]=="STATIC_PASS"
for path,digest in static_result["after"].items():assert source[path]==digest
# No other product paths changed vs original asset base; only own HF is auxiliary.
changed=set(git("diff","--name-only","03ddd4a441f4b77ec73faab3d4031ef43b422ba1").splitlines())
allowed=set(claim["source_paths6"])|{"docs/HANDOFF.md"}
assert changed<=allowed,changed-allowed
untracked=git("ls-files","--others","--exclude-standard").splitlines()
assert set(untracked)<={test_path},untracked
proof={"before_claim":"7d9ad22ed1e5bd1b39e7303524e90306b9e0aedc","wip_head":head,"source6":source,"fixed3":claim["fixed_existing3"],"effective6":effective,"hash_graph":declared,"inverse":{"css_font_reference_exact":True,"html_two_references_exact":True,"provenance_only_two_assets_sha_size_four_operands_exact":True,"pyproject_six_literals_and_only_static_namespace_exclusions_byte_inverse":True,"pyproject_all_other_values_deep_exact":True},"namespace_exclusion":"Narrow static/static.* only: existing namespace discovery is enabled by default and these data-only directories lack __init__.py. Actual build/installation test is authored, UNRUN.","API":"Noarg PortalAssets; exact native string route table; same-owned entry check. No HTTP/auth/UID grant.","finite_io":"Anchored read-only nofollow nonblocking directories and singlelink regular files; fixed exact per-file size+one read bound+SHA; FD/path identity before/after; source before IO/later consumption; close all own FDs on success/error and preserve primary/secondary.","total_declared_bytes":sum(x["size"] for x in declared),"controls":census,"old_tests":"No existing test file/body changed; newfile only; 39 cases unexecuted.","reused":"FixedJS47/C0bc489+3d434 and unchangedfont/OFL proof reused by bytes; oldpreview4c3 is historical and is NOT candidatebrowser/serving credit.","static":"static-004-all2/RESULT.json SHA226127870d202cf11edebb29c5b1ad3da107a115fea8831ceda77bff06c79dab","historical_static_refusals":["static001 Ruff2/formatRED MypyPASS1","static002 Ruff4/formatRED/Mypy4 test-only","static003 Ruff1 only embeddedscriptline; format/MypyPASS2"],"preparation_refusals":"TypeError/StopIteration plus inline quoting SyntaxError retained, before source effect for their attempts.","candidate_packaging":"Original pyproject/source exact6 literal DATA; genuine pinned84 offline wheel/RECORD/unpacked producer test authored. NO build/productimports/pytest/native executed.","remaining":"Integrated source review, original gates/runtime including all39, qualified198H5/dependency merge, later app/security serving claim, package/nativeUID/profile/TLS/default/visual/phase acceptance all OPEN."}
proofsha=put("SOURCE_PROOF.json",proof)
cp={"at":datetime.now(timezone.utc).isoformat(),"status":"FINAL_INITIAL6_SOURCE_ONLY_HOLD_RUNTIME_UNRUN","head_before_final_commit":head,"source_paths6":source,"fixed_existing3":claim["fixed_existing3"],"claim_sha256":sha(claim_path.read_bytes()),"source_proof_sha256":proofsha,"static_sha256":"226127870d202cf11edebb29c5b1ad3da107a115fea8831ceda77bff06c79dab","selectors_sha256":literal_selectors,"functions":12,"literal_cases":39,"effective6":effective,"limits":proof["remaining"]}
cpsha=put("CHECKPOINT.json",cp)
assert git("rev-parse","HEAD").strip()==head
for path,digest in source.items():assert sha((w/path).read_bytes())==digest,path
print(json.dumps({"checkpoint":str(c/"CHECKPOINT.json"),"sha256":cpsha,"proof_sha256":proofsha,"selectors_sha256":literal_selectors,"sources":source,"functions":12,"cases":39},indent=2))

