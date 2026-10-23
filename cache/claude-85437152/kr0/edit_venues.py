"""Scratch editor for KR0: appends the Kraken rows to src/trader_domain/venues.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''"Where does this contract trade, and what does one unit of it mean?" Three venues trade futures for
the program (``VenueId``): Binance (USD-M and COIN-M), Bybit (USDT linear perpetuals) and OKX (USDT
swaps). A venue is the ACCOUNT identity: one key, one wallet, one reconciliation, one clock
estimator, one rate-pool family, one kill or pause state and one NAV ledger. A listing segment''',
    '''"Where does this contract trade, and what does one unit of it mean?" Four venues trade futures for
the program (``VenueId``): Binance (USD-M and COIN-M), Bybit (USDT linear perpetuals), OKX (USDT
swaps) and Kraken (Kraken Derivatives multi-collateral linear perpetuals, settled in USD). A venue
is the ACCOUNT identity: one key, one wallet, one reconciliation, one clock estimator, one
rate-pool family, one kill or pause state and one NAV ledger. A listing segment''',
)

rep(
    '''    exported from here as well. Members are appended only; none is ever renamed.
''',
    '''    exported from here as well. Members are appended only; none is ever renamed. The Kraken plan
    of 2026-10-16 (.cache/kr-design/PLAN.md section 4.1 "Identity" and task KR0, with the FV
    hand-off H-FV9 of .cache/fv-design/PLAN.md section 9.1) appended the fourth venue:
    ``VenueId.KRAKEN``, its segment ``KRAKEN_PF``, ``MarginModel.KRAKEN_PF``,
    ``CredentialKind.HMAC_SHA512`` and the rows of every table here. Its risk arithmetic is a
    fail-closed placeholder until task KR1.
''',
)

rep(
    '''  HMAC key through the sealed form; OKX an HMAC key with its passphrase (the only kind OKX
  offers).
''',
    '''  HMAC key through the sealed form; OKX an HMAC key with its passphrase (the only kind OKX
  offers); Kraken an API key with its base64 private key, HMAC-SHA512 (the only kind Kraken
  Derivatives offers; Kraken plan 4.7).
* The Kraken MAIN account (the account ``VenueId.KRAKEN`` trades) is margined per symbol in the
  derivatives flex wallet: never a Unified Wallet, never portfolio-margined, and options are never
  enabled on it (FV hand-off H-FV9; the user's decision Q-FV-31). Kraken options belong to a
  separate derivatives subaccount, which is not this venue's account.
''',
)

rep(
    '''    The member order is the fixed order of the routing tie rule (plan conflict C18): Binance, then
    Bybit, then OKX.
    """

    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX = "OKX"
''',
    '''    The member order is the fixed order of the routing tie rule (plan conflict C18): Binance, then
    Bybit, then OKX, then Kraken (Kraken plan 4.1: appended by task KR0, last in every tie).
    """

    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX = "OKX"
    KRAKEN = "KRAKEN"
''',
)

rep(
    '''        ContractVenue.OKX_SWAP: VenueId.OKX,
    }
)
''',
    '''        ContractVenue.OKX_SWAP: VenueId.OKX,
        ContractVenue.KRAKEN_PF: VenueId.KRAKEN,
    }
)
''',
)

rep(
    '''        VenueId.OKX: (ContractVenue.OKX_SWAP,),
    }
)
''',
    '''        VenueId.OKX: (ContractVenue.OKX_SWAP,),
        VenueId.KRAKEN: (ContractVenue.KRAKEN_PF,),
    }
)
''',
)

rep(
    '''    so a Bybit or OKX segment is refused before anything is read, chosen or sent, instead of being
    taken down the COIN-M arm of a two-way branch or reaching a lookup table that has no row for it.
''',
    '''    so a Bybit, OKX or Kraken segment is refused before anything is read, chosen or sent, instead
    of being taken down the COIN-M arm of a two-way branch or reaching a lookup table that has no
    row for it.
''',
)

rep(
    '''        compares the venue's ``liqPx``.
    """

    BINANCE_USDM = "BINANCE_USDM"
    BINANCE_COINM = "BINANCE_COINM"
    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"
''',
    '''        compares the venue's ``liqPx``.
    KRAKEN_PF: Kraken Derivatives multi-collateral linear perpetual (``PF_``), sized in the base coin
        (one contract is one base unit), quoted, margined and settled in USD in the flex wallet of
        the MAIN account, ISOLATED per symbol through its ``maxLeverage`` preference. That account
        is never a Unified Wallet and never portfolio-margined, and options are never enabled on
        it (FV hand-off H-FV9): a margin model outside this isolated one is not this row. Kraken
        plan task KR0 appended the member with NO formula: ``risk_money`` answers CALC_FAILURE for
        its liquidation estimate and refuses its cost and funding until task KR1 gives the row its
        line (``kraken_isolated_line``, an ESTIMATE until Phase 5 compares the venue's own
        liquidation threshold).
    """

    BINANCE_USDM = "BINANCE_USDM"
    BINANCE_COINM = "BINANCE_COINM"
    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"
    KRAKEN_PF = "KRAKEN_PF"
''',
)

rep(
    '''        ContractVenue.OKX_SWAP: MarginModel.OKX_SWAP,
    }
)
''',
    '''        ContractVenue.OKX_SWAP: MarginModel.OKX_SWAP,
        ContractVenue.KRAKEN_PF: MarginModel.KRAKEN_PF,
    }
)
''',
)

rep(
    '''    HMAC_PASSPHRASE: an API key, its secret and its passphrase (HMAC-SHA256).
    """
''',
    '''    HMAC_PASSPHRASE: an API key, its secret and its passphrase (HMAC-SHA256).
    HMAC_SHA512: a Kraken Derivatives API key and its base64 private key; Authent =
        base64(HMAC-SHA512(b64decode(secret), SHA256(postData + nonce + endpointPath))) (Kraken
        plan 4.7 and task KR0). The documented private key is 88 base64 characters (66 bytes);
        the signer never assumes a length.
    """
''',
)

rep(
    '''    HMAC_PASSPHRASE = "HMAC_PASSPHRASE"  # noqa: S105 - a kind name, not a credential
''',
    '''    HMAC_PASSPHRASE = "HMAC_PASSPHRASE"  # noqa: S105 - a kind name, not a credential
    HMAC_SHA512 = "HMAC_SHA512"
''',
)

rep(
    '''            credential_kinds=(CredentialKind.HMAC_PASSPHRASE,),
        ),
    }
)''',
    '''            credential_kinds=(CredentialKind.HMAC_PASSPHRASE,),
        ),
        VenueId.KRAKEN: VenueDescriptor(
            venue=VenueId.KRAKEN,
            display_name="Kraken",
            segments=(ContractVenue.KRAKEN_PF,),
            credential_kinds=(CredentialKind.HMAC_SHA512,),
        ),
    }
)''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
