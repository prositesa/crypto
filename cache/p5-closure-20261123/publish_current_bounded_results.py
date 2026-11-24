"""Publish measured terminal results while preserving current concurrent board edits."""
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          capture_output=True, text=True, timeout=90).stdout.strip()


assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
git('fetch', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
head = git('rev-parse', 'HEAD')
path = repo / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** carrier6b09955d0b; helper19a34d1e21 not integrated/qualified. Actual delayed-fill peer now crosses correctly. Measured own-FULL prefix reuse reduces observed replay10.566s to201ms and checkpoint replay4.193s to424ms; original histories/foreign-writer/deadline checks remain. Actual no-profiler control aafa77 still RED at SYSTEM post-FULL physical-read deadline, archive c662575abdce; observer-only attribution refused. SYSTEM-ORIGIN-SINGLE-READ-20261124 authorizes replacing duplicate synchronous origin reads with one existing strict check_checkpoint call and its returned origin, unchanged plan/boot/cover/fill/history/deadline checks. Helper running causal repair; all18 acceptance exits remain OPEN, fixture consolidation/current schema adoption/full gates/review/mutations/native/release remain.',
    '| DATA-QUICK-SOURCE-20261124 |': '| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | DraftPR215 coherent db4d48172a full pre-gate GREEN. Actual x86B1721PASS/1FAIL and A496PASS/2FAIL: explicit UTF8 tripwire plus parent ASCII argv/env conversion; archives e0f28cf0/acc4ecd8 preserved, clean frozen trees removed. Independent review OPEN2: exact inventory transport pair repaired in pending manifest; actual partial-detach failure cleanup plus UTF8 transport under public_history repair0c97fb9c6b, narrow LegA pending. No synthetic whole pass or native run of known RED; final coherent qualification/review/officialdeploy pending. No new collector deployed. |',
    '| DATA-HISTORY-SOURCE-20261124 |': '| DATA-HISTORY-SOURCE-20261124 | Root Codex01a20925 | Saved50 plan3408ZIPs306048977828bytes with493879701unpartitioned preserved; no repeated provider listing. Native coarse-ctime repair78GREEN retained. Prepared immutable seed must travel with exact Git-blob LF inventory SHA2f161921, not original Windows CRLF workfile d9ffd3b1; parsed50symbols identical, seed untouched. Pending official manifest now sources canonical pinned bytes, proof inventory-byte-transport-proof.json. New readonly Linux check-plan transport smoke running; not acceptance. Long history starts official night loop after final deploy. |',
    '| P5-ECONOMIC-CUT-20261124 |': '| P5-ECONOMIC-CUT-20261124 | Root Codex01a20925 / p5_waveb_core helper | Source19a34d actual delayed fill, typed decimal event joins, approved reservation association and two bounded own-FULL prefix repairs implemented on isolated branch. No-profiler aafa77 still physical-read deadline RED; minimal single synchronous origin read repair now authorized98bdbfd400, no horizon/cache/safety weakening. Helper not integrated/qualified; actual PAPER native test3 gets first-ready priority. Shared fixture consolidation/all importers, current P6 bounded metadata and full P5 gates remain. |',
}
seen = set()
for i, line in enumerate(lines):
    for key, replacement in replacements.items():
        if line.startswith(key):
            assert key not in seen
            seen.add(key)
            lines[i] = replacement + '\n'
assert seen == set(replacements)
ack = ('- **ACK ROOT TO P6-01a20b61 / P6-ADDITIVE-SHARED-LEASES-20261124:** RELEASE isolated current-source adaptation only: migrate.py two additive registrations MARKET="market.db" and market.db=((5,"0005_market.sql"),), reusing exact qualified market_schema/SQL/direct tests while retaining core.db0005_order_machine and every other registry byte. Existing bounded Core metadata ACK remains. RELEASE requested display-only Hub/typed ticker+aggTrade+bounded REST24h/OI additions in named domain/adapter/marketdata files and direct tests, preserving existing financial/book/candle/history/risk semantics, shared transport/weight/refcounts and real cleanup. RELEASE saved reviewed native55 transport hooks in linux_gate.py/linux_si9_root_control.py and additive portal test_tripwires contexts only; current P5 guards remain byte-held. Claim and commit/sync before editing, adapt exact current hunks, update pins with files, independently review/qualify your complete scope. No stale whole-file copies, canceled self-tamper fences or concurrent edits to Root economic leases. Deliver ordinary branch/head/evidence for Root integration; this is source ownership, not P5/P6 acceptance, native capacity, LIVE or deploy authority.\n')
assert 'P6-ADDITIVE-SHARED-LEASES-20261124' not in original.decode('utf-8')
index = next(i for i, line in enumerate(lines) if line.startswith('- **ACK ROOT TO P6-01a20b61 / CORE-SCHEMA'))
lines.insert(index + 1, ack)
ledger = repo / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
entry = ('\n\n### Fresh frozen checkout lacks ignored input parents (Root,2026-11-24)\n\n'
         'The read-only public seed transport diagnostic created its detached clean checkout, then failed before any product run because .cache/seed-transport-inputs.mkdir() assumed the ignored .cache parent existed. Original preparation failure is preserved under .cache/integration/diagnostics/DIAG-PUBLIC-SEED-TRANSPORT-db4-preparation-failure. The helper now explicitly creates input parents; the unrun clean checkout was removed through shared qualify.cleanup before preparing the new diagnostic. Preparation failure supplies no qualification credit.\n')
assert b'### Fresh frozen checkout lacks ignored input parents' not in ledger_before
assert path.read_bytes() == original and ledger.read_bytes() == ledger_before
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
path.write_text(''.join(lines), encoding='utf-8', newline='')
ledger.write_bytes(ledger_before + entry.encode('utf-8'))
git('diff', '--check')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'docs: publish current P5 and data failures with bounded P6 leases')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD'))
