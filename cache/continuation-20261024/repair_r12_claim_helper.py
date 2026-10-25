from pathlib import Path
import re,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");old=root/".cache/continuation-20261024/claim_r12_diagnostic_existing.py";new=old.with_name("claim_r12_diagnostic_existing_v2.py");assert not new.exists()
text=old.read_text()
text=text.replace("assert not out.exists();out.mkdir()","assert out.exists() and not (out/'receipt.json').exists()")
text=re.sub(r"si=next\([^\n]+\)",'si=next(j for j,x in enumerate(lines) if x.startswith("- UserEvent "))',text)
lines=text.splitlines()
for i,line in enumerate(lines):
 if line.strip().startswith("lines[si]="):lines[i]=" "+'lines[si]='+"\"- UserEvent \\u0641\\u064a \\u0627\\u0644\\u062e\\u0627\\u0645\\u0633\\u0629 \\u0627\\u062c\\u062a\\u0627\\u0632133\\u062d\\u0627\\u0644\\u0629 \\u0641\\u0639\\u0644\\u064a\\u0629\\u061b \\u0645\\u0631\\u0634\\u062d \\u0646\\u0637\\u0627\\u0642\\u0647 \\u064a\\u064f\\u0635\\u0644\\u062d \\u0645\\u0644\\u0627\\u062d\\u0638\\u062a\\u064a \\u0627\\u0644\\u0645\\u0631\\u0627\\u062c\\u0639\\u0629 \\u0642\\u0628\\u0644 \\u0627\\u0644\\u062a\\u0637\\u0628\\u064a\\u0642. \\u062a\\u0634\\u062e\\u064a\\u0635 R12 \\u0627\\u0644\\u0645\\u062d\\u0641\\u0648\\u0638 \\u0641\\u064a PR14 \\u0645\\u0631\\u0627\\u062c\\u0639 \\u0648\\u0645\\u062d\\u062c\\u0648\\u0632 \\u0644\\u0644\\u0641\\u062d\\u0635 \\u0648\\u0627\\u0644\\u062a\\u0637\\u0628\\u064a\\u0642\\u061b \\u0627\\u0644\\u062e\\u0627\\u0645\\u0633\\u0629 \\u0644\\u064a\\u0633\\u062a \\u0645\\u0643\\u062a\\u0645\\u0644\\u0629.\""
new.write_text("\n".join(lines)+"\n",encoding="utf-8")
print("Resume claim preparation only; firstattempt failed beforetrackedwrites orcommits.",flush=True)
subprocess.run(["C:/Python314/python.exe","-I",str(new)],cwd=root,check=True)