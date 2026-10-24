import json
import re
import subprocess

for name in ['trader-linux-slot-4', 'trader-linux-slot-1', 'trader-linux-slot-0']:
    result = subprocess.run(['docker', 'logs', '--tail', '30', name], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    raw = result.stdout + result.stderr
    percents = re.findall(r'\[\s*(\d+)%\]', raw)
    paths = re.findall(r'(?:tests/[A-Za-z0-9_/.]+\.py)(?=::|\s|:|$)', raw)
    print(json.dumps({'container': name, 'docker_exit': result.returncode, 'last_pytest_percent_if_printed': percents[-1] if percents else None, 'recent_test_paths': list(dict.fromkeys(paths))[-3:], 'captured_chars': len(raw), 'not_a_terminal_result': True}), flush=True)
