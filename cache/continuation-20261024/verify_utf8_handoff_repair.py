from pathlib import Path
import hashlib,json
root=Path("C:/Users/NSDAA/CRYPTO");out=root/".cache/continuation-20261024/l7-alias-source-and-utf8-handoff-repair";r=json.loads((out/"receipt.json").read_text(encoding="utf-8"))
roots=[Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO"),root/".claude/worktrees/codex-p5-e1-vocabulary",root/".claude/worktrees/codex-p5-e0-guardrails",root,root/".claude/worktrees/kimi-p6-chatgpt",root/".claude/worktrees/codex-kr6-public-foundation"]
def suffix(raw):
 text=raw.decode("utf-8");b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 return text[z:].encode("utf-8")
checks=[]
for i,t in enumerate(roots):
 old=(out/(str(i)+".HANDOFF.before.md")).read_bytes();new=(t/"docs/HANDOFF.md").read_bytes()
 assert suffix(old)==suffix(new),str(t)
 text=new.decode("utf-8");a=text.index("## ");b=text.index("## Now (");summary=text[a:b]
 assert "\u0645\u0644\u062e\u0635 \u0644\u0644\u0645\u0633\u062a\u062e\u062f\u0645" in summary and len(summary)<2200
 checks.append({"tree":str(t),"summarychars":len(summary),"history_byteexact":True,"history_sha256":hashlib.sha256(suffix(new)).hexdigest()})
p=out/"utf8-readback-verification.json";assert not p.exists();p.write_text(json.dumps({"all6":checks,"host_encoding":"futurehelpers explicitUTF8+python-I-Xutf8","correction":"Replace prior vacuous concatenation assertion with independent saved-before/actual-after exactbytes verification. No native/product test replay."},indent=2)+"\n",encoding="utf-8")
print(json.dumps({"verified6":True,"proof_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"summary_characters":checks[0]["summarychars"]}),flush=True)