import json
import os
from pathlib import Path


def inventory(name):
    path = Path(name)
    try:
        rows = []
        for item in path.iterdir():
            info = item.lstat()
            rows.append({"name": item.name, "uid": info.st_uid, "dev": info.st_dev,
                         "ino": info.st_ino, "mtime_ns": info.st_mtime_ns,
                         "directory": item.is_dir() and not item.is_symlink()})
        return {"path": name, "status": "READ", "count": len(rows),
                "entries": sorted(rows, key=lambda row: row["name"])}
    except OSError as exc:
        return {"path": name, "status": "UNKNOWN", "errno": exc.errno}


print(json.dumps({"target": "test", "uid": os.getuid(), "load": os.getloadavg(),
                  "inventories": [inventory('/data/test-venv'), inventory('/data/test-runs')]},
                 sort_keys=True))
