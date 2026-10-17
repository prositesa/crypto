Cloud gate (the laptop's Docker gate without Docker): /opt/venv/bin/python /home/user/gate/drive.py LABEL [--src TREE]
Runs tools + pytest legs A and B as uid 1000 in separate mount namespaces, judged by scripts/linux_gate.py observe()/compare()
against scripts/linux_ledger.json. One run at a time (flock). Logs: /home/user/gate/runs/LABEL/. ~40 min.
