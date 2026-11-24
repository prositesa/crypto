"""CACHE source construction only; never imports product modules."""

import hashlib
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4/status-admission"
NAME = "src/trader_harness/supervisor/account_control.py"
BASE = "f6f239c02184088cefeafcc9753ea1f789212484"
before = subprocess.run(["git", "show", BASE + ":" + NAME], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
assert hashlib.sha256(before).hexdigest() == "67554c6a5d52d03a4051c5b6a59ef5ba289c7e758b028ae9e8d1ad557ff490ea"
path = HERE / "before" / NAME
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(before)
source = before.decode("utf-8")
old = '''            and terminal["wait_status"] == 0
            and row["output_stop"] is None
'''
assert source.count(old) == 2
source = source.replace(old, '''            and os.WIFEXITED(terminal["wait_status"])
            and row["output_stop"] is None
''')
old = '''            else:
                reason, signed_in, method = auth.reason, auth.signed_in, auth.auth_method
'''
assert source.count(old) == 2
source = source.replace(old, '''            else:
                # The captured signed-out STATUS exits1. A clean nonzero exit
                # may preserve a recognized denial, never a signed-in success.
                if terminal["wait_status"] == 0 or auth.reason in (
                    BrainReason.NOT_SIGNED_IN,
                    BrainReason.AUTH_METHOD_REFUSED,
                ):
                    reason, signed_in, method = auth.reason, auth.signed_in, auth.auth_method
''')
path = HERE / "source" / NAME
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(source, encoding="utf-8", newline="\n")
print(hashlib.sha256(before).hexdigest())
