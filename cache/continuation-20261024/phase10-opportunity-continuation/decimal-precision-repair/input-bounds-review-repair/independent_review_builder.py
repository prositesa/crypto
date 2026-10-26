from pathlib import Path
import ast,hashlib,json
R=Path("C:/Users/NSDAA/CRYPTO");W=Path("C:/Users/NSDAA/.codex/worktrees/p10-opportunity/CRYPTO")
B=R/".cache/continuation-20261024/phase10-opportunity-continuation/decimal-precision-repair";C=B/"input-bounds-review-repair"
def sha(d):return hashlib.sha256(d).hexdigest()
def load(p):return json.loads(p.read_bytes())
rp=C/"ready.json";ready=load(rp)
assert sha(rp.read_bytes())=="d0b98fb8e00ed4a5dc2042df0f27c6e5944233e93dc181d065dfc005b689cde9"
op=B/"integrated-review/by-phase7.json";assert sha(op.read_bytes())=="0851d40ecfd5e3efadeb2fc6c4965e9208e465f44451659ebcd6b60c37db1ade"
pins=[];trees={}
for e in ready["owned2"]:
 a=(C/"before"/e["path"]).read_bytes();b=(W/e["path"]).read_bytes()
 assert sha(a)==e["before_sha256"] and sha(b)==e["after_sha256"] and b==(C/"frozen-source"/e["path"]).read_bytes()
 pins.append({"path":e["path"],"before":sha(a),"after":sha(b),"frozen_actual_exact":True});trees[e["path"]]=(ast.parse(a),ast.parse(b))
def fns(t):
 out={}
 class V(ast.NodeVisitor):
  stack=[]
  def visit_ClassDef(self,n):
   self.stack.append(n.name);self.generic_visit(n);self.stack.pop()
  def visit_FunctionDef(self,n):
   out[".".join([*self.stack,n.name])]=n;self.stack.append(n.name);self.generic_visit(n);self.stack.pop()
  visit_AsyncFunctionDef=visit_FunctionDef
 V().visit(t);return out
sp="src/trader_domain/scan_features.py";tp="tests/unit/scanner/test_scan_features.py"
sb,sa=trees[sp];old,new=fns(sb),fns(sa)
class Inverse(ast.NodeTransformer):
 def visit_ImportFrom(self,n):
  if n.module=="trader_domain.exchange_models":n.names=[x for x in n.names if x.name!="to_decimal"]
  return n
 def visit_FunctionDef(self,n):
  if n.name=="_source_exact":return None
  return old["coinm_quote_volume"] if n.name=="coinm_quote_volume" else self.generic_visit(n)
 def visit_Name(self,n):
  if n.id=="_source_exact":n.id="_exact"
  return n
assert ast.dump(sb,include_attributes=False)==ast.dump(Inverse().visit(ast.parse((W/sp).read_bytes())),include_attributes=False)
raw=[];params=[]
for scope,node in new.items():
 for n in ast.walk(node):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and len(n.args)>1 and isinstance(n.args[1],ast.Constant):
   if n.func.id=="_source_exact":raw.append({"scope":scope,"field":n.args[1].value,"line":n.lineno})
   elif n.func.id=="_exact" and scope!="_source_exact":params.append((scope,n.args[1].value))
assert len(raw)==26 and sorted(params)==sorted([("book_imbalance","half_distance_bps"),("Vpin.__init__","bucket_volume"),("AbsorptionParams.__post_init__","multiple")])
helpers=["_exact","_ratio_float","_amount_decimal","_log_ratio","_median","_ratio_decimal"]
for n in helpers:assert ast.dump(old[n],include_attributes=False)==ast.dump(new[n],include_attributes=False)
tb,ta=trees[tp];fb,fa=fns(tb),fns(ta)
assert all(ast.dump(n,include_attributes=False)==ast.dump(fa[k],include_attributes=False) for k,n in fb.items())
old_asserts=sum(isinstance(n,ast.Assert) for n in ast.walk(tb));old_tests=sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(tb))
top=sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in tb.body)
assert old_asserts==168 and old_tests==42 and top==54 and len(fb)==56
origr=load(B/"source-ready.json");other=[];protected=[]
for e in origr["files"]:
 if e["path"] not in {x["path"] for x in pins}:
  h=sha((W/e["path"]).read_bytes());assert h==e["sha256"];other.append({"path":e["path"],"sha256":h})
for e in origr["protected"]:
 h=sha((W/e["path"]).read_bytes());assert h==e["sha256"];protected.append({"path":e["path"],"sha256":h})
assert len(other)==7 and len(protected)==10
cl=C/"source-callsite-classification.json";classification=load(cl)
expected={(e["scope"],e["field"]) for e in classification["raw_versus_parameter"] if e["boundary"]=="MarketrawsourceboundsbeforeFraction"}
assert {(e["scope"],e["field"]) for e in raw}==expected
model=W/"src/trader_domain/exchange_models.py"
assert sha(model.read_bytes())==load(op)["findings"][0]["existing_bound_evidence"][0]["sha256"]
report={
 "format":1,"reviewer":"phase7_claude; independent Bound2 reviewer resolving original0851",
 "status":"APPROVED_BOUNDED_SOURCE_ZERO_FINDINGS_NATIVE_PENDING","scope":"Only the raw-input-bound repair. Prior exact-unit/precision/38assertion-lift review reused without rereading its settled contents.",
 "ready":{"path":str(rp),"sha256":sha(rp.read_bytes())},"source_pins":pins,
 "original_review":{"path":str(op),"sha256":sha(op.read_bytes()),"preserved":True},
 "resolution":{"id":"P10-DECIMAL-P7-001","state":"CLOSED_BY_EXACT_SOURCE_REPAIR","reason":"Raw values now pass unchanged Decimal-only finite/sign checks then existing normalized exchange representation bounds before Fraction."},
 "findings":[],
 "proofs":{"inverse_full_source_AST_exact":True,"raw_calls":raw,"raw_count":26,"three_retained_parameters":params,"helpers_AST_exact":helpers,
 "old_test_scopes_AST_exact":42,"old_top_level_functions_helpers_AST_exact":54,"all_old_functions_including_nested_AST_exact":56,"old_assertions_AST_exact":168,
 "other7_exact":other,"protected10_exact":protected,"existing_normalizer_sha256":sha(model.read_bytes()),"classification_sha256":sha(cl.read_bytes()),"inverse_controls_sha256":sha((C/"inverse-controls.json").read_bytes())},
 "dispositions":[
 "_source_exact calls unchanged _exact first, retaining Decimal-only/finite and positive/nonnegative semantics. It then reuses unchanged to_decimal40significantdigit/absolute adjusted exponent30 bounds, with fixed data-free error text. It admits no new string/int/float, does not normalize or round, and adds no financial cap.",
 "All26 raw callsites match the independently inspected classification, including hot-input APIs. coinm_quote_volume validates both raw operands before constructing either Fraction. Other stateful paths retain validation before their corresponding state commit.",
 "Ordinary zero and0E+/-30 stay accepted for nonnegative inputs; positive prices still reject zero. Oversized encoded zero exponents are refused by existing adjusted() semantics. Fraction(0) is still valid internal state; no zero exception bypasses source bounds.",
 "The Fraction spy checks finite/40digits/absadjusted30 independently before calling the original Fraction. Therefore a regressed/bypassed production normalizer makes a negative witness fail safely, instead of expanding a huge integer.41new declared cases are reviewed source, not executed here.",
 "Derived exact sums/products are not reclassified as new exchange inputs. Unchanged _amount_decimal and ratio helpers preserve valid1E60products/1.8E31flow totals without new raw caps. Original financial precision and contexts remain qualified by0851positive dispositions.",
 "The3existing configuration parameters bucket_volume/half_distance_bps/multiple retain their old finite/sign checks and formulas; this repair does not claim all possible configuration Fraction values are globally resource-bounded.",
 "All42old test scopes and168assertions are full AST exact.54top-level functions/helpers plus2nested helpers are unchanged; the retained counter54uses top-level scope, not a claim that the file has only54FunctionDef nodes. Other7OWN9 and protected10 assets remain exact.",
 "Historical153PASS on previous1cfbsource remains historical. No native or phase acceptance is upgraded by this source review."],
 "acceptance_holds":"ROOT still binds exact source with current guard/shared metadata and qualifies41new plus meaningfully affected native scopes/required gates. No ARM/performance/OP0/Phase10 or router/runtime acceptance is granted here.",
 "report_builder_note":"An initial cache-only builder assumed54included nested helper nodes and stopped before writing. Corrected to independently verify54top-level plus2nested AST-exact helpers; source/tests unchanged.",
 "reviewer_new_native_pytest_product_Git_calls":0,"reviewer_source_docs_HANDOFF_edits":0,"full_phase_or_merge_acceptance":False}
out=C/"integrated-review/by-phase7.json";out.parent.mkdir(exist_ok=True);assert not out.exists()
out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
assert all(sha((W/e["path"]).read_bytes())==e["after"] for e in pins)
print(json.dumps({"review_path":str(out),"review_sha256":sha(out.read_bytes()),"status":report["status"],"0851preserved":True,"raw_calls":26,"old_assertions":168,"old_top_level_helpers":54,"old_nested_helpers":2,"new_native_calls":0},indent=2))
