from pathlib import Path
import subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO")
p=root/".cache/continuation-20261024/check_actual_linux_integration_v5_mypy.py"
text=p.read_text()
text=text.replace('out=base/"integration-v5-source-checkpoint"','out=base/"integration-v6-type-source-checkpoint"')
text=text.replace('"integration-v5-source-checkpoint"]','"integration-v5-source-checkpoint","integration-v6-type-source-checkpoint"]')
text=text.replace('"3c80d8f28c0e00558c798eb3e501beeffe40774c"','"06e5074ac2164c49a3d8af88ff3aee6a003cf3dd"')
q=root/".cache/continuation-20261024/check_actual_linux_integration_v6_mypy.py";assert not q.exists();q.write_text(text,encoding="utf-8",newline="\n")
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(q)],cwd=root).returncode)