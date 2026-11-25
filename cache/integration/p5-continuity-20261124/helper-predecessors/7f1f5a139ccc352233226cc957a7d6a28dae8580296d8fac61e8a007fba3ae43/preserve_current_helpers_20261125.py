from pathlib import Path
import hashlib,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-closure-20261123');C=Path('C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123');A=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124')
names='''commit_paper_rule_amendment_20261125.py adopt_store_invalidation_20261125.py prepare_guard_inner_current_20261125.py finish_guard_inner_candidate_20261125.py configure_guard_inner_run_20261125.py adopt_paper_local_operating_20261125.py finish_paper_local_metadata_20261125.py record_local_oracle_and_native_20261125.py configure_paper_local_control_20261125.py record_paper_local_green_20261125.py adopt_brain_policy_fixture_20261125.py prepare_guard_cost_current_20261125.py configure_guard_cost_run_20261125.py adopt_native_listing_a2_20261125.py configure_native_listing_failed5_20261125.py adopt_B33_current_repairs_20261125.py configure_B33_remaining_controls_20261125.py adopt_positive_size_20261125.py configure_positive_size_failed5_20261125.py prepare_guard_finite_current_20261125.py configure_guard_finite_unit_20261125.py configure_guard_finite_native_20261125.py adopt_B33_two_fixtures_20261125.py configure_B33_two_controls_20261125.py adopt_IOC_recovery_20261125.py fix_IOC_literal_oracles_20261125.py extract_finite_guard_20261125.py configure_IOC_recovery_controls_20261125.py record_IOC_static_and_outbox_lease_20261125.py record_IOC_controls_terminal_20261125.py resolve_current_main_20261125.py preserve_source_packet.py publish_current_p5_state_20261125.py workflow_protection_cost_baseline.py preserve_current_helpers_20261125.py'''.split()
pending=[]
for n in names:
 p=R/n;assert p.is_file() and not p.is_symlink();b=p.read_bytes();pending.append((n,b))
for n,b in pending:
 p=C/n;assert p.resolve().is_relative_to(C.resolve())
 if p.exists() and p.read_bytes()!=b:
  old=p.read_bytes();target=A/'helper-predecessors'/hashlib.sha256(old).hexdigest()/n;target.parent.mkdir(parents=True,exist_ok=True);assert not target.exists() or target.read_bytes()==old;target.write_bytes(old)
 p.write_bytes(b);assert p.read_bytes()==b
rows={n:hashlib.sha256(b).hexdigest() for n,b in pending};digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest();p=A/f'root-helper-inventory-{digest[:12]}.json';p.write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps({'helpers':len(rows),'inventory':str(p)}))
