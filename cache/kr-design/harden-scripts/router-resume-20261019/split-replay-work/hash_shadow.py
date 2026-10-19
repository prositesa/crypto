import hashlib
import json
from pathlib import Path

folder = Path(__file__).resolve().parent
print(json.dumps({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in folder.glob('*.py')}, indent=2))
