import hashlib
import json
from pathlib import Path
ROOT = Path('C:/Users/NSDAA/CRYPTO')
P = Path(__file__).parent.parent
path = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/src/trader/sys/service/recon_runtime.py'
data = path.read_bytes()
(P / 'ABSENCE_RETIRE_PREP_BROKEN.txt').write_bytes(data)
(P / 'ABSENCE_RETIRE_PREP.json').write_text(json.dumps({'grade': 'AUTHOR_PATCH_ANCHOR_PREPARATION_ERROR_BEFORE_STATIC_OR_NATIVE', 'source_bytes_sha256': hashlib.sha256(data).hexdigest(), 'cause': 'New absence-finally loop inserted between original precommit if and postcommit elif. Readback caught original retirement branch displaced under new loop before statics/native; preserve bytes then move only added loop after complete original branch.', 'product_or_native_failure_claim': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
