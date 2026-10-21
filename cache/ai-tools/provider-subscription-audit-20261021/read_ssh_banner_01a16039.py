"""One read-only TCP/banner observation; no login or remote command."""
import datetime
import json
from pathlib import Path
import socket
import time
root = Path(__file__).resolve().parent
target = root / 'router-ssh-banner-observation-01a16039.json'
assert not target.exists()
result = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
          'address': '172.31.0.2:22', 'authentication_attempted': False,
          'bytes_sent': 0, 'remote_command': False}
started = time.monotonic()
try:
    with socket.create_connection(('172.31.0.2', 22), timeout=12) as connection:
        result['tcp_connect_seconds'] = round(time.monotonic()-started, 3)
        connection.settimeout(12)
        raw = connection.recv(256)
        result.update(received_bytes=len(raw), banner=raw.decode('ascii', errors='backslashreplace'))
except OSError as error:
    result['error'] = type(error).__name__
result['seconds'] = round(time.monotonic()-started, 3)
target.write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, indent=2))
