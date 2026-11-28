"""Temporary -I entry: original child program, unchanged JSON/READY protocol."""

from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from tests.support.p5_cp4_calibration_observer import Collector

collector = Collector(Path(sys.argv[1]), sys.argv[2])
primary = None
try:
    collector.record("IMPORT_START")
    original = runpy.run_path(str(Path(__file__).with_name("paper_cp4s_child.py")), run_name="p5_cp4_original_calibration")
    collector.record("IMPORT_RETURN")
    collector.install(original)
    original["main"]()
except BaseException as error:
    primary = error
    raise
finally:
    try:
        collector.close()
    except BaseException as cleanup:
        if primary is not None:
            raise BaseExceptionGroup("original child failure and observer retirement", [primary, cleanup]) from None
        raise
