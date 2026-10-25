from pathlib import Path
import subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
p=base/"run_l6_recovery70.py";text=p.read_text()
old='selected=selectors(a)+selectors(b);assert len(selected)==len(set(selected))'
new='assert b["static_expected_cases"]==43\nselected=selectors(a)+[x["node"] for x in b["tests"]];assert len(selected)==len(set(selected))'
assert text.count(old)==1;text=text.replace(old,new)
q=base/"run_l6_recovery70_v2.py";assert not q.exists();q.write_text(text,encoding="utf-8",newline="\n")
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(q)],cwd=root).returncode)