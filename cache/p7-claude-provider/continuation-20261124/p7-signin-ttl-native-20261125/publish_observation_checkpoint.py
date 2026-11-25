from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
lane = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 ACTUAL FIRST PUBLIC READ / SOURCE3 SAME REVIEW CLOSED, 2026-11-25:** SAME workflowbf4b46c3 closes only fixed test2 public read; Root actualONE observation07:46:00.962-07:46:01.403 returned0/sourceheld, archiveb9c6d2a0/7CRC/rawfacts in p7-test2-ttl-held-custody-20261125/observation. OriginalRoot6380/birth32238773 absentatread; actor/group/session[] and unobserved[]; boot/ns held. All3 B6 prefixes ABSENT; data dev66304ino35656848 uid/gid1000/mode0750 equals recordedattrs, but currentlegacy2entryhash was NOT measured again. Originalbeforehash48637af2/xattrs[] retained. Uncertainty/staging PRESENT, namespace/resultcensus ABSENT; FLOCK_STATE_UNOBSERVED. Actualobserver6403 ancestry6402/6400/69/1 rechecked; Root6394/6396 in separate session remainUNCLASSIFIED, not inferred from check_target. No processkill/flock/delete/restore/retry. Helper prepares minimal case-specific disposition: freshguards/namedflock/legacy2preservation/ownedstaging-markerlast only; unknownRoot remainsHOLD, SAME completeeffectreview thenRootdecision beforeeffects. Separately SAME source3review6485d443 closes f61/findings[]; clean docsreturn5db and effectiveALL3P6 custody confirmed. Source3manifestddc54e21/ZIPdb60141f/55 and causal2/archiveae4 verified; Rootparentca5654cf verifies source3+observation artifacts. No actual nativecause/900s/composed/currentqual/wholephase/deploy acceptance.\n\n'
for repo in (root, lane):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 ACTUAL FIRST PUBLIC READ / SOURCE3 SAME REVIEW CLOSED' not in old
    path.write_bytes(entry + old)
print('Recorded actual first read and closed scoped reviews; original document bytes retained.')
