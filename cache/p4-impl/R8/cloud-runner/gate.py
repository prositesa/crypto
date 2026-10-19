"""Cloud equivalent: original gate, only runner-image acquisition uses the CA-mounted build.

The original Dockerfile, pinned base and lock packages are unchanged except that pip
reads the session CA from a BuildKit secret for its HTTPS downloads. No CA is stored
in the image. The laptop's original gate remains authoritative. This wrapper changes
no gate commands, environment legs, ledger, observations or verdict comparisons.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import linux_gate


def cloud_image(arch, *, rebuild=False):
    if arch != "amd64" or rebuild:
        raise RuntimeError("this cloud runner covers the amd64 leg only")
    return "trader-linux-test-cloud:r8-ca"


linux_gate.ensure_image = cloud_image
raise SystemExit(linux_gate.main(["gate", "--label", "P4-R8-cloud"]))
