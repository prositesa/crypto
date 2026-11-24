"""Record the scoped actual repair and its measured lesson without losing history."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-actual-adoption-v1'
H = '094bb59116130a7d53c606bc67415e689aac84be'
assert subprocess.check_output(['git', '-C', str(R), 'rev-parse', 'HEAD']).decode().strip() == H
report = json.loads((O / 'STATIC.json').read_bytes())
assert report['status'] == 'GREEN' and all(row['exit_code'] == 0 for row in report['results'])
entries = {
 'docs/HANDOFF.md': '- **P6-SCAFFOLD-PORTAL-SINGLE-OWNER-ACTUAL-20261124:** Codex01a20b61 / p6_scaffold_reconcile / win-naji adopts ONLY Root claim a52c1595/postclaim sync75870 terminal LOCK_HELD caller+NEW ordinary collision test on isolated094 branch. Exact CACHEv2 source059fd5/patchacc1/test82f3 removes the manual portal_tls.py tuple already owned by the original22-library cohort; native_default_ca extra and all remaining production AST/guards/deadlines plus existing four repair paths held. Actual real-path Ruff/check+format2 and normal strictMypy2 GREEN; test reads actual table/extra-loop as DATA and uses ordinary own-UID real dirFD/O_EXCL only, no native Root/capability/constructor/installer claim. SAME094 review OPEN1P2 preserved; successor goes to SAME integrated reviewer. Root full4c B actual RED90/P5455/S1/archivea7d preserved; no helper runtime/DIAG/native/SSH/Windows product tests. Canonical p6-scaffold-reconcile-01a20b61/portal-actual-adoption-v1; explicit custody RETURN to Root after clean push, runtime only after Root exact failed-subset grant. Whole phase/default/native/release/deploy OPEN.\n\n',
 'docs/spec/lessons.md': '- Library-copy ownership after inventory expansion (2026-11-24): trace both the shared cohort and every caller extra-copy loop before adding a source row. SAME review of094 found portal_tls.py newly owned by ROLE_LIBRARY_MODES22 but still manually copied by NativeDefaultLayout.create; real O_CREAT|O_EXCL makes that deterministic composition invalid. Remove only the redundant caller row, retain the default-only native_default_ca.py extra, and use an ordinary own-UID exclusive-create collision control from actual source table/loop DATA. Such a control proves copy-plan collision semantics, never native Root layout, permissions, installation or phase acceptance.\n\n',
 'docs/spec/mistakes-ledger.md': '## 2026-11-24 - Shared library expansion must remove the caller duplicate\n\nSAME integrated review of actual094 scaffold successor found one P2 before native: adding the current IMAGE portal_tls.py row to original ROLE_LIBRARY_MODES made _role_copy_cohort its first producer, while NativeDefaultLayout.create retained a second manual O_CREAT|O_EXCL copy. The review proves the composition defect; no native FileExistsError run or phase result is claimed. Preserve094 and its OPEN finding. Root claim a52c1595 plus terminal normal sync75870 precedes actual bounded two-path adoption: remove the redundant Portal tuple only, retaining native_default_ca.py and every other production AST/guard/deadline. NEW test_default_ca_library_copy reads current copy-plan rows as DATA and exercises real ordinary own-UID directory-FD exclusive creation, with a deliberate duplicate negative; it neither imitates Root metadata nor executes constructors/installers. CACHEv1/v2 and original full4c RED90/P5455/S1/archivea7d remain immutable. Actual Ruff/check+format2/normal strictMypy2 GREEN; Linux causal/changed-subset and SAME successor review remain pending Root assignment. All real default/native/whole-phase obligations remain OPEN.\n\n'
}
records = {}
for name, entry in entries.items():
    p = R / name
    old = p.read_bytes()
    assert entry.split(':', 1)[0].encode() not in old if name == 'docs/HANDOFF.md' else entry.encode() not in old
    if name == 'docs/HANDOFF.md':
        new = entry.encode() + old
    else:
        split = old.index(b'\n\n') + 2
        new = old[:split] + entry.encode() + old[split:]
    assert new.replace(entry.encode(), b'', 1) == old
    p.write_bytes(new)
    records[name] = {'before_sha256': hashlib.sha256(old).hexdigest(), 'after_sha256': hashlib.sha256(new).hexdigest(), 'inserted_text': entry, 'all_old_bytes_held_in_original_order': True}
(O / 'DOCUMENTATION.json').write_bytes((json.dumps(records, indent=2, sort_keys=True) + '\n').encode())
(O / 'START-SYNC.json').write_bytes((json.dumps({'session': 96716, 'exit': 1, 'result': 'LOCK_HELD_PRESERVED', 'no_lock_override': True, 'prior_finish20253': 'tool session unavailable on resume; no result inferred', 'root_post_claim75870': 'TERMINAL LOCK_HELD as explicitly delivered by Root before tracked writes'}, indent=2) + '\n').encode())
print(json.dumps({'documentation': list(records), 'history_preserved': True}))
