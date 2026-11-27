#!/bin/sh
# Retired by HISTORY-ON-USB-20261127 (Claude 85437152, Deploy B): venues now runs as
# /data/recorder/venues.py under /data/recorder/start-public-market.sh (mode venues) and writes
# only /history/archive. The image entrypoint still calls this path until the next image build.
echo "start-venues.sh: retired; venues runs under /data/recorder/start-public-market.sh"
exit 0
