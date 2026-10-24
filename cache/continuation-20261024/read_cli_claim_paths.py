from pathlib import Path
import json
p = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/cli-integration-proposal/proposal.json')
data = json.loads(p.read_text(encoding='utf-8'))
print(json.dumps({'keys': list(data), 'claims': [r['path'] for r in data['proposed_ROOT_cli_claim_exact_15_paths']], 'guard': {k:v for k,v in data.items() if 'guard' in k or 'decision' in k}}, indent=2))
