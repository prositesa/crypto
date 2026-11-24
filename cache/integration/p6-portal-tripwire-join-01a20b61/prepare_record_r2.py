"""Preserve metadata refusal and state inherited presence/absence exactly."""

import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-portal-tripwire-join-01a20b61")
source = (ROOT / "record_repair.py").read_text(encoding="utf-8")
target = ROOT / "record_repair_r2.py"
if target.exists():
    raise RuntimeError("Preserve prior corrected record preparation")
source = source.replace('old[name] != new.get(name) for name in p5', 'old.get(name) != new.get(name) for name in p5', 1)
source = source.replace('"p5_preexisting_six_declarations_byte_held": p5', '"p5_preexisting_six_differences_presence_and_bytes_unchanged": [{"name": name, "portal_before_present": name in old, "portal_after_present": name in new, "same_bytes_or_same_absence": old.get(name) == new.get(name)} for name in p5]', 1)
source = source.replace('General _portal_core_function/P5 six prefix declarations/scope_portal held;', 'General _portal_core_function and scope_portal byte-held; six inherited P5 differences retain their exact prior presence/absence, not current-P5 acceptance;', 1)
source = source.replace('180 existing declarations including the six inherited P5-prefix differences and scope_portal stay byte-held;', '180 existing Portal declarations and scope_portal stay byte-held. Six inherited P5 differences preserve original bytes or original absence here; the final ordinary union must retain current P5 guard counterparts;', 1)
target.write_text(source, encoding="utf-8", newline="\n")
(ROOT / "context-repair-r2/metadata-refusal.json").write_text(json.dumps({"status": "METADATA_REFUSED_BEFORE_DOC_WRITE_OR_COMMIT", "cause": "P5 inherited difference names include originally absent Portal declarations; do not index them as present", "resolution": "Record source bytes or original absence separately and preserve final P5 union obligation", "dependent_commit_or_push": False}, indent=2) + "\n", encoding="utf-8")
print("Inherited source difference custody corrected without touching source")
