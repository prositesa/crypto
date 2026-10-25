from pathlib import Path
import hashlib,json
root=Path("C:/Users/NSDAA/CRYPTO");out=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-note-failed1-result-checkpoint"
mem=Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md");before=(out/"project_pr-workflow.before.md").read_bytes();after=mem.read_bytes();tail=before[before.index(b"name: pr-workflow"):]
assert after.endswith(tail),"actual byte tail mismatch"
record=json.loads((out/"receipt.json").read_text());record.update({"memory_before":hashlib.sha256(before).hexdigest(),"memory_after":hashlib.sha256(after).hexdigest(),"memory_original_tail_byteexact":True,"verification_correction":"Initial postwrite read_text comparison normalized oldCRLF; bytecomparison now proves originaltail exact. No replayofcommits/tests or additionalmemoryrewrite."})
(out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:v for k,v in record.items() if k not in ("native1",)}),flush=True)