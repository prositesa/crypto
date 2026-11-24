"""Keep new owned workflow/review bytes in the canonical project, never transcripts."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parents[2]
canonical=Path('C:/Users/NSDAA/CRYPTO')
names=['measure_archive_stat.py','record_fs_barrier.py','resolve_public_delivery.py','integrate_public_startup.py','publish_data_repair_status.py','preserve_public_context_v2.py','ruff-stall-20261124.json','ruff-stall-before-termination-20261124.json','review/public-market-startup-reconcile-review.json']
files={}
for name in names:
    relative=Path('.cache/p5-closure-20261123')/name
    source=root/relative
    destination=canonical/relative
    assert source.resolve().is_relative_to(root.resolve()) and destination.resolve().is_relative_to(canonical.resolve())
    assert not source.is_symlink() and not destination.is_symlink()
    body=source.read_bytes()
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        assert destination.read_bytes()==body
    else:
        destination.write_bytes(body)
    assert destination.read_bytes()==body
    files[relative.as_posix()]=hashlib.sha256(body).hexdigest()
area=canonical/'.cache/integration/public-market-20261124'
receipt=area/'preserved-root-public-context-v2.json'
assert not receipt.exists()
receipt.write_text(json.dumps(files,indent=2),encoding='utf-8')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
text=memory.read_text(encoding='utf-8')
marker='Public recorder clock and native filesystem lesson (2026-11-24)'
assert marker not in text
text+='\n\n- '+marker+': user PUBLIC-RECORDER-RAW-CLOCK-20261124 permits only the four named recorder/history receive/pacing helpers to use their standalone clock; production recorder venv has websockets but no Pydantic/bot package. Do not import the trading clock into these archival workers. Trading/SafeBox clock rules remain intact. Real RouterOS test filesystem measured same-size foreign ZIP overwrite/restoredmtime with25/32 identical five-field stat collisions and9999920ns ctime steps. Begin full verification after a bounded observed same-filesystem ctime transition, seal receipts, and upgrade legacy consumers once; do not claim ctime is a universal monotonic version through wallclock rollback. Preserve the original RED and native cause/proof; current source/results stay in HANDOFF.\n'
memory.write_text(text,encoding='utf-8',newline='')
print('Preserved',len(files),'owned workflow/review files and updated existing shared memory')
