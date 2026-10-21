"""Retain original actual outcomes; fix only the missing-fixture publication target."""
from pathlib import Path
root = Path(__file__).resolve().parent
driver = (root / 'offline_v4f_real_job_cli.py').read_text()
needle = "    assert not (home / 'ai-runtime/dsh-0.2.1-rc.2').exists()"
assert driver.count(needle) == 1
driver = driver.replace(needle,
    "    assert not (home / '.local/opt/dsh-0.2.1-rc.2').exists()\n"
    "    assert not (home / '.local/bin/dsh').exists()")
path = root / 'offline_v4f_missing_v2_real_job_cli.py'
assert not path.exists()
path.write_text(driver, newline='\n')
runner = (root / 'run_v4f_validation_01a16039.py').read_text()
runner = runner.replace("assert mode in ('tests', 'missing', 'full')", "assert mode == 'missing'")
runner = runner.replace("stem = 'installer-v4f-' + mode", "stem = 'installer-v4f-missing-v2'")
runner = runner.replace('/work/offline_v4f_real_job_cli.py', '/work/offline_v4f_missing_v2_real_job_cli.py')
path = root / 'run_v4f_missing_v2_01a16039.py'
assert not path.exists()
path.write_text(runner, newline='\n')
