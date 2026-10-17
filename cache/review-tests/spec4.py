import json
from pathlib import Path
T = "src/trader/adapters/base/transport/tls.py"
spec = []
for id_, old, new in [
    ("S6_cert_required_assignment_removed", "    context.verify_mode = ssl.CERT_REQUIRED\n", ""),
    ("S6b_check_hostname_assignment_removed", "    context.check_hostname = True\n", ""),
    ("S6c_min_version_removed", "    context.minimum_version = ssl.TLSVersion.TLSv1_2\n", ""),
    ("S6d_strict_flags_removed", "    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN\n", ""),
]:
    spec.append(dict(id=id_, file=T, old=old, new=new, tests=["tests/unit/transport/test_wire_and_tls.py"]))
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-tests\spec4.json").write_text(json.dumps(spec), encoding="utf-8")
