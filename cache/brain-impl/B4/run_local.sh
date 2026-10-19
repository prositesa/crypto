#!/bin/sh
# Local pre-screen only (laptop venv; the gate container run is the record).
cd C:/Users/NSDAA/CRYPTO-brain
PYTHONPATH="C:/Users/NSDAA/CRYPTO-brain/src;C:/Users/NSDAA/CRYPTO-brain" PYTHONDONTWRITEBYTECODE=1 \
  C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q "$@"
