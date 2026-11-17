from pathlib import Path
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1');V=P/'repair-v4';V.mkdir()
for name in ('batch_driver.py','REMOTE_METRICS.py'):(V/name).write_bytes((P/'repair-v3'/name).read_bytes())
