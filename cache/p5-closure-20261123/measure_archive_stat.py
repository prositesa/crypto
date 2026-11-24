"""Preserve the native RED and measure physical archive stat behavior before a fix."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[2]
repo = root / '.cache/market-data-recorder-20261124'
py = 'C:/Python314/python.exe'
subprocess.run([py, '-I', str(root / '.cache/p5-closure-20261123/static_cleanup.py'), 'tests/unit/scaffold/test_public_market_history.py'], cwd=repo, check=True)
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        lines[i] = '| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 / win-naji | x86 a755 B1606/A382 GREEN remains reusable. Native257c B1527PASS/1FAIL: archive same-size foreign-byte rewrite/restored-mtime still accepted receipt. Original RED archived8b7b79e3/frozen removed. No cause inferred; bounded same-kernel32-write diagnostic records before/after full stat plus actual SHA/changed bytes before any product repair. NativeA pending; no new collector deployed. |\n'
assert path.read_bytes() == before
path.write_text(''.join(lines), encoding='utf-8', newline='')
ledger = repo / 'docs/spec/mistakes-ledger.md'
text = ledger.read_text(encoding='utf-8')
text += '\n\n### Native archive receipt diagnostic must measure bytes and kernel metadata together (Root,2026-11-24)\n\nThe unchanged clean257c nativeB finished1527PASS/1FAIL, while its byte-identical runtime/tests previously passed x86B1606/A382. Only a same-size archive rewrite with restored mtime was incorrectly accepted by the receipt cache. Original source, full RED output and byte archive8b7b79e3 are retained; no filesystem cause or fix is inferred from platform difference. A bounded32-write native diagnostic records actual byte hashes, byte-change proof and all five filesystem fingerprint fields together before changing the real cache policy. This diagnostic is not phase qualification.\n'
ledger.write_text(text, encoding='utf-8', newline='')
def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()
git('add','tests/unit/scaffold/test_public_market_history.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','test: measure native archive cache stat collision before repair')
print(git('rev-parse','HEAD'), flush=True)
git('push','origin','codex/market-data-recorder-20261124')
raise SystemExit(subprocess.run([py,'-I','-X','utf8','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'DIAG-DATA-ARCHIVE-STAT-NATIVE-B','--leg','B','--target','test3','--diagnostic','--router-reason','Measure actual router filesystem fingerprint after equal-size foreign ZIP rewrite with restored mtime; x86 passed and native failed, cause not inferred.','--','tests/unit/scaffold/test_public_market_history.py::test_native_archive_stat_measurement'],cwd=repo).returncode)
