"""Correct only the test image's known default home; preserve the failed run verbatim."""
from pathlib import Path
root=Path(__file__).resolve().parent
source=(root/'offline_v3_real_staged_cli.py').read_text()
assert source.count("pathlib.Path('/root')")==1
source=source.replace("pathlib.Path('/root')","pathlib.Path('/home/tester')")
target=root/'offline_v3_real_staged_cli_run2.py'
assert not target.exists()
target.write_text(source)
runner=(root/'run_offline_v3_real_staged_cli.py').read_text()
assert runner.count("'/root:rw,exec,size=805306368'")==1
runner=runner.replace("'/root:rw,exec,size=805306368'","'/home/tester:rw,exec,mode=1777,size=805306368'")
runner=runner.replace('/work/offline_v3_real_staged_cli.py','/work/offline_v3_real_staged_cli_run2.py')
runner=runner.replace('installer-v3-offline-real.','installer-v3-offline-real-run2.')
runner=runner.replace('installer-v3-offline-real-receipt.json','installer-v3-offline-real-run2-receipt.json')
target=root/'run_offline_v3_real_staged_cli_run2.py'
assert not target.exists()
target.write_text(runner)
print('Preserved run1 INFRA; run2 changes only test default-home assertion/tmpfs and result names.')
