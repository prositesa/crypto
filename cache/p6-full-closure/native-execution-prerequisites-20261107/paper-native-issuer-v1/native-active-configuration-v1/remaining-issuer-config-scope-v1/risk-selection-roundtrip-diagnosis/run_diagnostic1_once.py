import subprocess
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-paper-issuer'
SELECTORS=('tests/unit/service/test_paper_configuration.py::test_native_activation_roundtrip_retains_original_default_origins_without_virtual_genesis',)
assert len(SELECTORS)==1
assert subprocess.check_output(["git","-C",WT,"rev-parse","HEAD"],text=True).strip()=='4f0ca61d82f106d0822eb8954bebb6edd8843590'
assert not subprocess.check_output(["git","-C",WT,"status","--porcelain"])
raise SystemExit(subprocess.run(["C:/Python314/python.exe","-I","C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py",WT,"PAPER-CFG-LEAF1-4f0c","pytest","--leg","A","--label","PAPER-CFG-LEAF1-4f0c","--","-x",*SELECTORS],cwd=WT).returncode)
