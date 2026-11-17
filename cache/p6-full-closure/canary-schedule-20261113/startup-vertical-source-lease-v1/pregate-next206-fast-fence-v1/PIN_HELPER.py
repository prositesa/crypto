from pathlib import Path
import hashlib
E=Path(__file__).parent
p=E/'src/pregate.py';raw=p.read_text(encoding='utf-8');raw=raw.replace('FAST_FENCE_SHA256 = "PENDING"','FAST_FENCE_SHA256 = "'+hashlib.sha256((E/'src/fast_source_fence.py').read_bytes()).hexdigest()+'"');p.write_text(raw,encoding='utf-8')
