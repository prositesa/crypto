from pathlib import Path
import subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
text=(base/"check_actual_linux_recovery49_mypy.py").read_text()
text=text.replace('out=base/"l6-recovery-source-checkpoint"','out=base/"l6-recovery-type-v2-source-checkpoint"')
text=text.replace('"l6-recovery-source-checkpoint"]','"l6-recovery-source-checkpoint","l6-recovery-type-v2-source-checkpoint"]')
text=text.replace('"d7a2ad00fd53f7ae08c7cd144cb8afc7a5e18158"','"f713c2c1801b84774ef95332b5ad70c86f00cbcb"')
p=base/"check_actual_linux_recovery49_v2_mypy.py";assert not p.exists();p.write_text(text,encoding="utf-8",newline="\n")
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(p)],cwd=root).returncode)