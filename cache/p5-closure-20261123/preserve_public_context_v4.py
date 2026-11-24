"""Preserve only named workflow/review bytes in the canonical shared cache."""
from pathlib import Path
import hashlib
import json
import shutil

root = Path(__file__).resolve().parents[2]
canon = Path('C:/Users/NSDAA/CRYPTO')
relative = '.cache/p5-closure-20261123'
names = [
    'begin_public_owned_qual.py', 'fix_public_inventory_transport.py',
    'prepare_public_deploy.py', 'public_release_receipts.py',
    'diagnose_public_seed_transport.py', 'publish_current_bounded_results.py',
    'resolve_data_current_main.py', 'resolve_p5_current_main.py',
    'preserve_public_context_v4.py',
    'review/public-market-final-review-db4d.json',
    'review/public-market-final-review-db4d-transport.json',
]
saved = []
for name in names:
    source, target = root / relative / name, canon / relative / name
    assert source.is_file() and not source.is_symlink() and not source.is_junction()
    assert target.resolve().is_relative_to(canon.resolve())
    target.parent.mkdir(parents=True, exist_ok=True)
    content = source.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    previous = None
    if target.exists():
        assert target.is_file() and not target.is_symlink() and not target.is_junction()
        old = target.read_bytes()
        if old != content:
            previous = target.with_name(target.name + '.before-v4-' + hashlib.sha256(old).hexdigest()[:12])
            if previous.exists():
                assert previous.read_bytes() == old
            else:
                previous.write_bytes(old)
    if not target.exists() or target.read_bytes() != content:
        shutil.copyfile(source, target)
    assert source.read_bytes() == target.read_bytes() == content
    saved.append({'source': str(source), 'canonical': str(target), 'sha256': digest,
                  'preserved_previous': str(previous) if previous else None})

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
before = memory.read_bytes()
marker = b'Public immutable inventory transport'
note = ('\n\n- Public immutable inventory transport (2026-11-24): a seed anchored to raw inventory SHA must deploy with exact canonical pinned bytes. Git blob and fresh detached file were LF2f161921; an older physical Windows workfile had only CRLF differences and SHAd9ffd3b1 despite identical parsed50symbols. Existing eol=lf already works for new checkouts; do not add an unnecessary source normalization patch or relist provider data. Prepared official cache source uses the preserved Git-blob pin; actual readonly Linux check-plan validated3408files/306048977828bytes without HTTP. Deployment remains gated by final full exact-source qualifications and integrated review, not this diagnostic. Current detailed results stay in HANDOFF.\n')
if marker not in before:
    assert memory.read_bytes() == before
    memory.write_bytes(before + note.encode('utf-8'))
report = canon / relative / 'preserved-root-public-context-v4.json'
assert not report.exists()
report.write_text(json.dumps({'files': saved, 'memory': str(memory),
    'memory_sha256': hashlib.sha256(memory.read_bytes()).hexdigest(),
    'grade': 'WORKFLOW_PRESERVATION_NOT_QUALIFICATION'}, indent=2), encoding='utf-8')
print('Preserved', len(saved), 'explicit workflow/review files; prior changed bytes retained')
