from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).parent
SOURCE = '773b8c329743dedbcea861eb483c9149f09c4fe3'
CLAIM = {
    'claimed_at_utc': datetime.now(timezone.utc).isoformat(),
    'assistant': '/root/e11_takeover',
    'parent': '/root',
    'scope': 'READONLY current P5 contract-price forming-close scalar vs closed decision bars; no source/test/plan/native changes',
    'source_commit': SOURCE,
    'latest_root_instruction': 'Root prior forming exclusion was provisional implementation lease, not user decision; determine actual effective scope and default4s usability.',
}
claim_path = Q / 'REVIEW_CLAIM_E11.json'
if not claim_path.exists():
    claim_path.write_text(json.dumps(CLAIM, indent=2) + '\n', encoding='utf-8')

def local(path: str, ranges: list[tuple[int, int]]) -> None:
    data = (ROOT / path).read_bytes()
    lines = data.decode('utf-8-sig').splitlines()
    print(f'\nLOCAL {path} SHA256 {hashlib.sha256(data).hexdigest()}')
    for start, stop in ranges:
        for i in range(start, min(stop, len(lines)) + 1):
            print(f'{i}: {lines[i-1]}')

def source(path: str, ranges: list[tuple[int, int]]) -> None:
    data = subprocess.run(['git', 'show', f'{SOURCE}:{path}'], cwd=ROOT, check=True, capture_output=True).stdout
    lines = data.decode('utf-8-sig').splitlines()
    print(f'\nSOURCE {SOURCE} {path} SHA256 {hashlib.sha256(data).hexdigest()}')
    for start, stop in ranges:
        for i in range(start, min(stop, len(lines)) + 1):
            print(f'{i}: {lines[i-1]}')

if __name__ == '__main__':
    local('docs/spec/master-prompt.md', [(24, 80), (216, 239)])
    local('docs/spec/readme-answers.md', [(156, 166)])
    local('.cache/p5-design/PLAN.md', [(955, 1000), (1859, 1869)])
    local('.cache/p4-design/PLAN.md', [(242, 257), (747, 782)])
    source('src/trader/sys/service/paper_financial_source.py', [(276, 308)])
    source('src/trader/adapters/paper/market.py', [(1, 180)])
    source('src/trader_domain/market_ports.py', [(220, 285), (300, 330)])
    source('src/trader/marketdata/candle_store.py', [(550, 704)])
