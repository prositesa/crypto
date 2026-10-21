"""Prepare a NEW StageA epoch auditor; preserve all earlier evidence/auditors."""
from pathlib import Path
import ast,hashlib
h=Path(__file__).resolve().parent;s=(h.parent/'risk-config-source-v1/audit_fullgate_root.py').read_text()
pairs=[("run=root/'.cache/linux-gate/R11-MODEL-FEES/run-0006'","run=root/'.cache/linux-gate/R11-STAGE-A-CONFIG/run-0002'"),
       ("full-gate-root-audit-run0006.json","full-gate-root-audit-run0002.json"),
       ("assert sha(checkpoint)=='5747f321b5898ad9c745881af683e838dab7b2062b647da04c30e3f5547beb24'","assert sha(checkpoint)==sys.argv[2]"),
       ("'passed':23992","'passed':24013"),
       ("'passed_per_leg':23992","'passed_per_leg':24013"),
       ("same-r11-root-configured-fee-risk-reader-r10-full-gate-audit-v1","same-r11-root-stage-a-configured-source-full-gate-audit-v1"),
       ("Configured PAPER/SIM fee model plus risk-selection reader and R10 V1 field-partition repair; not fullR11/69/P01-P18/ENTRY/durability/economic acceptance","Native StageA consumes guarded configured source before/after derivation; not fullR11/69/P01-P18/ENTRY/durability/economic acceptance")]
for a,b in pairs:
    assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
a=s.index("    'orchestration_exception':{");z=s.index("    'raw_fingerprint_scope':",a)
s=s[:a]+'''    'source_freeze_order':{'host_launch_waited_for_freeze_terminal_exit0':True,
        'freeze_completed_mtime_ns':freeze_written_ns,
        'all_three_inner_snapshot_starts_after_completed_freeze':True,
        'all966_bytes_and_only_HF_delta_from_focused_freeze_proven':True},
'''+s[z:]
s=s.replace("assert summary['head']==before['head'] and summary['verdict']=='GREEN' and not summary['findings']","assert summary['label']=='R11-STAGE-A-CONFIG' and summary['head']==before['head'] and summary['verdict']=='GREEN' and not summary['findings']")
ast.parse(s);p=h/'audit_fullgate_root.py';assert not p.exists();p.write_text(s);print(hashlib.sha256(p.read_bytes()).hexdigest())
