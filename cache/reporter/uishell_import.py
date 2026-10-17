"""Run the project's own VP-08 functions on its optional targets only (throwaway, .cache)."""

import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/scripts")
import vp08_import_check as vp08  # noqa: E402

report = vp08.run(vp08.OPTIONAL_TARGETS)
print(json.dumps(report, indent=2))
sys.exit(0 if report["all_ok"] else 1)
