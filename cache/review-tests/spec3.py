import json
from pathlib import Path
old = r'''_FORBIDDEN_ORIGIN_CHARS: Final = re.compile(r"[\s\@?#\x00-\x1f\x7f]")'''
new = r'''_FORBIDDEN_ORIGIN_CHARS: Final = re.compile(r"[\s\?#\x00-\x1f\x7f]")'''
spec = [dict(id="S5_at_removed_from_origin_filter", file="src/trader/adapters/base/transport/encoding.py",
  old=old, new=new, tests=["tests/unit/transport/test_models.py"])]
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-tests\spec3.json").write_text(json.dumps(spec), encoding="utf-8")
