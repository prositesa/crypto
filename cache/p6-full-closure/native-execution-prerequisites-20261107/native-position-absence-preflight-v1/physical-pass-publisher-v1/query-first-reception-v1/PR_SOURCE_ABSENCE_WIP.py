import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
view = json.loads(subprocess.check_output([GH, 'pr', 'view', '156', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid,url']))
assert view['headRefOid'].startswith('5af2378cb')
body = view['body'].replace('\r\n', '\n')
lines = body.splitlines()
assert sum(line.startswith('Current source: ') for line in lines) == 1
body = '\n'.join('Current source: `5af2378cb`, **SOURCE_WIP / NOT READY**. The new three-file Source absence path has static checks only; it has no current default pre-gate or native receiver acceptance. Earlier native storage/Query proofs remain on their exact recorded `f33e96c5c`/`84f6c9527` and other historical heads. PR134 is the separate actual native order/closure supplier; dependencies transfer source lineage, never acceptance.' if line.startswith('Current source: ') else line for line in lines) + '\n'
anchor = '\nCurrent evidence remains in canonical `query-first-reception-v1/`'
assert body.count(anchor) == 1
addition = '\nCurrent `5af2378cb` wires the actual Source absence publication path as **unqualified source work**: original pass/task/read-receipt/corrected-cut/account/root/census references issue private captures; a typed owned Store read prepares every proof from the actual original row/audit sequence before any original OMS or reported-position mutation. The qualified row primitive then executes within the same FULL, the original five-field marker carries its actual references, and the original post-COMMIT receipt/completion task retains unique sorted Cover locks through physical completion. Existing ALGO algorithms, financial lifecycle/FILL/TERMINAL semantics and old empty-marker ABI remain intact. Ruff, formatting and strict mypy pass for all three files; `SOURCE_ABSENCE_WIP_PROOF.json` (SHA256 `54e40b574b8de259d07ae45d34fab590537b37956bdb94a7069827b978604749`) proves unaffected old named nodes and eight critical Source method inverses, including original lock retirement/grouping. Complete full-publisher/marker inverse evidence is still pending. The new whole actual Source receiver test is not authored yet; no passing Source-native or 159-path gate is claimed.\n\nThe current source accepts only genuinely authenticated empty native obligations. Nonzero and recovered nonzero-derived closure remain explicitly held for the original native trade/SYSTEM supplier on PR134. `SOURCE_ABSENCE_CLOSURE_ABI_GAP.json` (SHA256 `4de02ae4f614ab5210f45f2798ab363903788a91b4619cda73bc4ff6b50c6e38`) records actual original callers: legacy SQL trade/leg models have no production closure writer, current close handling does not provide the required original CLOSED custody, and the Source query bridge does not yet support SYSTEM updates. No fake CLOSED row, Cover-status shortcut, new reduced-equals-filled policy, primary-purpose alias, synthesized exchange zero or clock/boot renewal is used. Original explicit-flat FSM closure and a concrete borrowed-lock ABI are being coordinated with the same supplier owner; Protection edits are sequential. Mechanical preparation errors and original restored bytes are preserved separately and were never reported as product/native failures. All new Docker/native work is held during Claude’s exclusive TRAIN8B full gate.\n'
body = body.replace(anchor, addition + anchor)
target = Q / 'PR_BODY_SOURCE_ABSENCE_WIP.md'
target.write_text(body, encoding='utf-8', newline='\n')
subprocess.run([GH, 'pr', 'edit', '156', '--repo', 'prositesa/crypto', '--body-file', str(target)], check=True)
(Q / 'PR_SOURCE_ABSENCE_WIP_UPDATE.json').write_text(json.dumps({'head': view['headRefOid'], 'url': view['url'], 'body_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'grade': 'SOURCE_WIP_NO_NEW_NATIVE_OR_PHASE_ACCEPTANCE'}, indent=2) + '\n', encoding='utf-8', newline='\n')
