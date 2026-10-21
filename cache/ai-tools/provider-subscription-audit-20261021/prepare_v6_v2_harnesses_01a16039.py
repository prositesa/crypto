"""Copy public harnesses into a new epoch; no source/identity injection."""
import hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
source=root/"candidates-v6-startup-v2/install_verified_dsh.py"
digest=hashlib.sha256(source.read_bytes()).hexdigest()
extra=(root/"test_v6_startup_lifecycle_01a16039.py").read_text(encoding="utf-8")
extra=extra.replace('Path(__file__).resolve().parent / "candidates-v6-startup/install_verified_dsh.py"','Path(__file__).with_name("install_verified_dsh.py")')
extra=extra.replace('c9e0322a28c4827987d5a4792cb5f749445eb03b02db4acc8de137dc35c6c7cd',digest)
target=source.with_name("test_runner_controls.py")
assert not target.exists()
target.write_text(extra,encoding="utf-8",newline="\n")
host=(root/"run_v6_startup_local_01a16039.py").read_text(encoding="utf-8")
host=host.replace('candidates-v6-startup','candidates-v6-startup-v2').replace('"test_startup_diagnostic.py"','"run_unit_suite.py"').replace('candidates-v6-startup-v2/test_startup_diagnostic.py','candidates-v6-startup-v2/run_unit_suite.py').replace('v6_startup_actual_cli_01a16039.py','v6_v2_startup_actual_cli_01a16039.py')
target=root/"run_v6_v2_startup_local_01a16039.py"
assert not target.exists()
target.write_text(host,encoding="utf-8",newline="\n")
actual=(root/"v6_startup_actual_cli_01a16039.py").read_text(encoding="utf-8").replace('candidates-v6-startup','candidates-v6-startup-v2')
target=root/"v6_v2_startup_actual_cli_01a16039.py"
assert not target.exists()
target.write_text(actual,encoding="utf-8",newline="\n")
print(digest)
