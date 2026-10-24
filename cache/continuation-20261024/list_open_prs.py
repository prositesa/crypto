import subprocess
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--json', 'number,headRefName,title,isDraft'], check=True)
