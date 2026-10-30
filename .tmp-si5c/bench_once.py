import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/src/src")
from trader_safebox.gate import bench  # noqa: E402

sys.setswitchinterval(0.001)
for attempt in range(2):
    with tempfile.TemporaryDirectory() as folder:
        report = bench.run(Path(folder))
    print(attempt, report)
