from pathlib import Path
import ast,hashlib,json,subprocess,copy
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/codex-p5-e0-guardrails";base=root/".cache/continuation-20261024/phase5-continuation/E0";old=base/"r12-diagnostic-proposal/v2/candidate-test_risk_command.py";out=base/"r12-diagnostic-proposal/v3";assert not out.exists();out.mkdir()
raw=old.read_bytes();assert hashlib.sha256(raw).hexdigest()=="441fe334d62e368ef33a8fb5939f498b5dd6cd5d271d7dcb14de2414857df8c4"
text=raw.decode();before_ast=ast.parse(text)
start=text.index("                    caught_label = None\n");end=text.index("                    evidence.account_none.append",start)
oldblock=text[start:end];assert oldblock.count("if type(caught) is virtual.VirtualGenesisUnavailable:")==1
helper="def _r12_native_exception_label(\n    caught: BaseException | None, expected: type[BaseException]\n) -> str | None:\n"
helper+="\n".join(line[16:] if line.strip() else "" for line in oldblock.rstrip("\n").split("\n"))+"\n    return caught_label\n\n\n"
helper=helper.replace("virtual.VirtualGenesisUnavailable","expected")
text=text[:start]+"                    caught_label = _r12_native_exception_label(\n                        caught, virtual.VirtualGenesisUnavailable\n                    )\n"+text[end:]
anchor="@contextmanager\ndef _r12_failure_evidence";assert text.count(anchor)==1;text=text.replace(anchor,helper+anchor,1)
too='"timing_qualification": "Profile observer may affect timing; no original cause inferred.",'
wrap='"timing_qualification": (\n                "Profile observer may affect timing; no original cause inferred."\n            ),'
assert text.count(too)==1;text=text.replace(too,wrap,1)
p=out/"candidate-test_risk_command.py";p.write_text(text,encoding="utf-8",newline="\n")
done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m","ruff","format","--stdin-filename","tests/unit/ctl/test_risk_command.py","-"],cwd=pr,input=p.read_bytes(),capture_output=True)
(out/"format-initial-stderr.log").write_bytes(done.stderr);assert done.returncode==0,done.stderr
ast.parse(done.stdout.decode());p.write_bytes(done.stdout)
after_ast=ast.parse(p.read_text());h=next(n for n in after_ast.body if isinstance(n,ast.FunctionDef) and n.name=="_r12_native_exception_label")
# Prove the extracted helper is the same original two-statement block under an explicit parameter.
original_observe=next(n for n in ast.walk(before_ast) if isinstance(n,ast.FunctionDef) and n.name=="observe")
original_assign=next(n for n in ast.walk(original_observe) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="caught_label")
original_if=next(n for n in ast.walk(original_observe) if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and ast.unparse(n.test)=="type(caught) is virtual.VirtualGenesisUnavailable")
expected_body=copy.deepcopy([original_assign,original_if])
class ReplaceExpected(ast.NodeTransformer):
 def visit_Attribute(self,n):
  if isinstance(n.value,ast.Name) and n.value.id=="virtual" and n.attr=="VirtualGenesisUnavailable":return ast.Name(id="expected",ctx=ast.Load())
  return self.generic_visit(n)
expected_body=[ReplaceExpected().visit(n) for n in expected_body]
assert ast.dump(ast.Module(body=h.body[:-1],type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=expected_body,type_ignores=[]),include_attributes=False)
class Inline(ast.NodeTransformer):
 def visit_Assign(self,n):
  if isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="_r12_native_exception_label":
   assert [ast.unparse(x) for x in n.value.args]==["caught","virtual.VirtualGenesisUnavailable"]
   return copy.deepcopy([original_assign,original_if])
  return self.generic_visit(n)
after_ast.body.remove(h);after_ast=Inline().visit(after_ast)
assert ast.dump(after_ast,include_attributes=False)==ast.dump(before_ast,include_attributes=False)
checks=[]
for label,args in [("ruff",["ruff","check","--no-cache","--stdin-filename","tests/unit/ctl/test_risk_command.py","-"]),("format",["ruff","format","--check","--stdin-filename","tests/unit/ctl/test_risk_command.py","-"])]:
 done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m",*args],cwd=pr,input=p.read_bytes(),capture_output=True)
 q=out/(label+".log");q.write_bytes(done.stdout+done.stderr);checks.append({"name":label,"exit":done.returncode,"log_sha256":hashlib.sha256(q.read_bytes()).hexdigest()})
args=[str(root/".venv/Scripts/python.exe"),"-I","-m","mypy","--platform","linux","--config-file",str(pr/"pyproject.toml"),"--cache-dir",str(out/"mypy-cache"),"--shadow-file",str(pr/"tests/unit/ctl/test_risk_command.py"),str(p),str(pr/"tests/unit/ctl/test_risk_command.py")]
done=subprocess.run(args,cwd=pr,capture_output=True);q=out/"mypy.log";q.write_bytes(done.stdout+done.stderr);checks.append({"name":"mypyactualPR14shadow1","exit":done.returncode,"log_sha256":hashlib.sha256(q.read_bytes()).hexdigest(),"raw":q.read_text()})
assert hashlib.sha256((pr/"tests/unit/ctl/test_risk_command.py").read_bytes()).hexdigest()=="68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad"
record={"status":"FROZEN_R12_STYLE_EXTRACTION_SOURCE_PEER_PENDING","path":"tests/unit/ctl/test_risk_command.py","before_sha256":"68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad","candidate":str(p),"candidate_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"parent":"441fe334d62e368ef33a8fb5939f498b5dd6cd5d271d7dcb14de2414857df8c4","parent_peer":"14d13422fd6363847e505d5daf59f8e59af89372bc96baf957ea5d2b609da8c7","AST_inverse_exact":True,"changes":"Extractonlyoriginalexceptiontype+literalallowlist blockinto purehelper; sys.exception() remainsincallback, sameexpectedtypeidentityandstrcalls; formatnewhelpercode/stringwrap only.","checks":checks,"old_static_RED":"r12-diagnostic-static/result.json (4newRuff;2oldconsolemypy;0native)","native":0,"sourceapply":0,"next":"independent delta peer ROOTapply/checkpoint original2failednodesonce; existingmypy2consoledebt staysqualified/no vaultport inPR14"}
(out/"source-ready.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"ready_sha256":hashlib.sha256((out/"source-ready.json").read_bytes()).hexdigest(),"candidate":record["candidate_sha256"],"checks":checks}),flush=True)
assert all(c["exit"]==0 for c in checks[:2])
assert done.returncode==1 and "Found 2 errors in 1 file" in q.read_text() and all("console.py" in x for x in q.read_text().splitlines() if ": error:" in x),"new typeerrors"