from pathlib import Path
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
target=root/".cache/p6-full-closure/published-dependency-integration/native-39d"
runner=root/".cache/p6-full-closure/frozen_native.py"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
prior=json.loads((root/".cache/p6-full-closure/account-custody-v1/production-first-selector-packet.json").read_text(encoding="utf-8"))
chosen=list(prior["scopes"][0][1])
chosen += ["tests/architecture/test_tripwires.py::"+name for name in (
    "test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations",
    "test_phase_5_grants_are_pinned_by_identity_and_name_their_owner",
    "test_phase_5_cannot_inherit_a_restricted_grant_by_copying_its_fields",
    "test_phase_5_later_class_homes_are_closed",
    "test_the_safe_box_adds_exactly_its_pinned_restricted_grants",
    "test_si4_signing_vocabulary_has_exact_identity_and_occurrences",
    "test_si4_signing_vocabulary_rejects_grant_and_occurrence_expansion",
    "test_si7_local_sql_row_is_identity_owned_and_confined_to_its_validator",
    "test_si7_local_sql_row_cannot_hide_another_delete_context",
    "test_e8_exact_builder_data_and_gate_bridge_contexts",
    "test_e8_named_write_grants_remain_token_first_keyless_bridge_only",
)]
chosen += ["tests/architecture/test_venue_static.py::"+name for name in (
    "test_every_mapping_keyed_by_segments_is_total_or_binance_scoped",
    "test_a_binance_scoped_mapping_has_exactly_the_binance_segments",
)]
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-MERGED-DEPENDENCY-ARCH-39d","B",*chosen],cwd=root,check=True)
