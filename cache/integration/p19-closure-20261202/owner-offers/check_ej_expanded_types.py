"""Type-check proposal text without executing or modifying product modules."""

import json
import os
from pathlib import Path

from mypy import api

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO")
owner = Path(__file__).parent
os.chdir(root)
record_path = owner / "ejournal-no-fsync-retry-expanded.types.json"
previous = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else None
config = (root / "pyproject.toml").read_text(encoding="utf-8")
config = config[config.index("[tool.mypy]"):config.index("[tool.pytest.ini_options]")]
config = "\n".join(
    line for line in config.splitlines()
    if not line.startswith("files =") and not line.startswith("mypy_path =")
    and not line.startswith("cache_dir =")
)
config = config.replace("explicit_package_bases = true", "explicit_package_bases = true\nmypy_path = " + json.dumps(str(root / "src")))
config_path = owner / "ej-expanded-command-mypy.toml"
config_path.write_text(config + "\n", encoding="utf-8")
results = []
for path in ("src/trader/execution/ejournal.py", "tests/unit/execution/test_ejournal.py"):
    code = (owner / "ej-expanded-draft" / path).read_text(encoding="utf-8")
    output, error, status = api.run(
        ["--strict", "--follow-imports=silent", "--no-incremental",
         "--cache-dir", str(owner / "ej-expanded-mypy-cache"),
         "--config-file", str(config_path), "-c", code]
    )
    result = {"path": path, "exit": status, "stdout": output, "stderr": error,
              "scope": "mypy command text as __main__; dependencies from current source, not an official full pre-gate"}
    results.append(result)
    print(json.dumps(result, indent=2))
record_path.write_text(
    json.dumps({"checks": results,
                "derived_config_note": "Exact original mypy/pydantic options, replacing only default file target selection with command-text target and absolute source/cache paths.",
                "previous_attempt": previous}, indent=2) + "\n", encoding="utf-8"
)
