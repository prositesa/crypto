from pathlib import Path
import json
import subprocess

ids = ['74652d3adec7c6ab8fa56106b74a473d9d270573f1466b2e2978ce278fc3b94f',
       '79093a08cd3c42cd97fbedc49a619ce393bdb1409c6090df1aa904dd52f2e1f3']
rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
proof = [{'id': row['Id'], 'labels': row['Config']['Labels'],
          'mounts': [{'source': m['Source'], 'destination': m['Destination']} for m in row['Mounts']],
          'running': row['State']['Running']} for row in rows]
out = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-R14/obsolete-whole-inspection.json')
out.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof, indent=2))
