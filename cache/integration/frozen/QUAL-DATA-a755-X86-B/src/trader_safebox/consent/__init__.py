"""His consent and the venue permissions the guard holds him to (si-design 4.5 G2, 4.8; SI6, SI7).

Modules:
* ``charter``: the SafeBox-owned durable human charter baseline.
* ``permissions``: G2's permission states per venue (NOT_CONNECTED, OFF, ON, UNKNOWN), the one
  re-read cadence, RELAY_PATH and KEY_REJECTED, the WITHDRAW resume record and the key's IP
  allow-list check (task SI6).
* ``ceilings``: the ceiling store, the guard's one production source of his hard limits:
  versioned, hashed with the guard constants stored beside each version, attested by the ledger,
  written only by his Save or, when a release changes a constant, as a SYSTEM_RELEASE version that
  voids LIVE (task SI7).
* ``live``: his LIVE consent and every act of his, each one sbox.db transaction with its ledger
  row and its receipt; a Save rebinds the consent in the same transaction (task SI7).
* ``halt``: who may set HALT and that only his GO LIVE clears it (task SI7).
* ``venues``: the durable venue switch records (task SI7, CA-02).
* ``acts``: the SI7 handlers of web.sock, root.sock's mail.set and phrase.set, and sbox.sock's
  ceilings.get and mail.send (task SI7).
* ``charter``: the durable human charter baseline, proposals and decisions (SI7).
"""
