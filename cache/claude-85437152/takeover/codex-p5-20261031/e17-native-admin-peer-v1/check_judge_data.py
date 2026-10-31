"""Optional pure DATA rejection self-check; never a Root/native acceptance result."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

assert sys.flags.isolated == 1 and sys.dont_write_bytecode
HERE = Path(__file__).resolve().parent


def main() -> None:
    specification = importlib.util.spec_from_file_location(
        "admin_judge_DATA", HERE / "wrapper/judge_admin.py"
    )
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    # These are invalid DATA only: no synthetic positive peer/Root receipt is minted.
    cases = [
        None,
        True,
        1,
        {},
        [],
        [None],
        [{"event": "ADMIN_NATIVE_PRODUCT"}],
        [{"event": "foreign"}],
        [{"event": "ADMIN_NATIVE_PRODUCT", "cleanup_complete": False}],
        [{"event": "ADMIN_NATIVE_PRODUCT", "cleanup_complete": True}],
        [{"event": "ADMIN_NATIVE_PRODUCT"}, {"event": "ADMIN_NATIVE_PRODUCT"}],
    ]
    for value in cases:
        result = module.judge_authored(value, {})
        assert result["held"] is False and result["native_acceptance"] is False
    print(json.dumps({"DATA_only": True, "cases": len(cases), "native_acceptance": False}))


if __name__ == "__main__":
    main()
