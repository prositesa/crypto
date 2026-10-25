from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";out=base/"linux-runtime-reconciliation/l6-ledger-source-checkpoint"
p=tree/"scripts/linux_ledger.json";before=p.read_bytes()
committed=subprocess.check_output(["git","-c","core.fsmonitor=false","show","HEAD:scripts/linux_ledger.json"],cwd=tree)
assert hashlib.sha256(before).hexdigest()=="f415c6cbb5e1da5ca1bc066fdee6b5ee4f54e9e069e5f8058b5e546612c9efaa"
assert before.replace(b"\r\n",b"\n")==committed and json.loads(before)==json.loads(committed)
assert not (out/"ledger-candidate-crlf.before.json").exists()
(out/"ledger-candidate-crlf.before.json").write_bytes(before);p.write_bytes(committed)
subprocess.run(["git","-c","core.fsmonitor=false","add","--","scripts/linux_ledger.json"],cwd=tree,check=True)
subprocess.run(["git","-c","core.fsmonitor=false","diff","--cached","--quiet"],cwd=tree,check=True)
qualification={"path":"scripts/linux_ledger.json","candidate_crlf":hashlib.sha256(before).hexdigest(),"committed_lf":hashlib.sha256(committed).hexdigest(),"only_CRLF_to_LF":True,"JSON_data_exact":True,"HEAD_unchanged":"65696fd08b45ab8ed980f5a8fce6aefa22763d62"}
(out/"line-ending-qualification.json").write_text(json.dumps(qualification,indent=2)+"\n",encoding="utf-8")
subprocess.run([r"C:/Python314/python.exe","-I",str(base/"freeze_linux_task_source.py"),"L6-LEDGER-SOURCE","65696fd08b45ab8ed980f5a8fce6aefa22763d62"],cwd=root,check=True)
plan=base/"linux-runtime-reconciliation/l6-ledger-retirement-candidate/proof/native-selection-proposed.json"
assert hashlib.sha256(plan.read_bytes()).hexdigest()=="ca45940ff1c6eaf8679b631708310cbefe7ed840efd43080ee18cd72d818a1ba"
selectors=json.loads(plan.read_text())["selectors"]
print(json.dumps(qualification),flush=True)
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(base/"run_pinned_linux.py"),str(base/"linux-archives/L6-LEDGER-SOURCE"),"L6-LEDGER-REPAIRED11",*selectors],cwd=root).returncode)