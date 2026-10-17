#!/bin/sh
# Read-only probe inside the built image: why systemd and python3 are present, sizes.
echo "--- openssh-server depends (systemd related)"
apt-cache depends openssh-server | grep -i -B1 -A2 sysusers
echo "--- installed rdepends of systemd"
apt-cache rdepends --installed systemd | head -20
echo "--- installed rdepends of python3"
apt-cache rdepends --installed python3 | head -20
echo "--- package count"
dpkg -l | grep -c '^ii'
echo "--- sizes"
du -sh /usr 2>/dev/null
du -sh /usr/share/nodejs /usr/lib/python3.13 /usr/lib/systemd 2>/dev/null
echo "--- versions"
python3 --version; /usr/bin/python3 --version; node --version; npm --version 2>&1; dpkg-query -W openssh-server systemd tini nodejs npm
