# MV-02: Router RTT and clock offset to Bybit and OKX

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :92 (K16), :2058 (U-14)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **NOT WEB-VERIFIABLE (needs LA-MV3 keyless time GETs from trader-vps on the router)**

## Question

What are the round-trip time and clock offset from the router (trader-vps) to Bybit and OKX?

## Answer

A measurement from the router, not a web fact. The official Bybit API FAQ confirms only the origin used in K16: AWS Singapore. The OKX region TKY comes from a LIVE response header (x-routed-to), not from an official page. Note: the plan's own addendum at :2077 already records kept-alive REST RTT from the router container through the relay on 2026-10-16 (Bybit 150 ms, OKX 248 ms, 6 requests each); clock offset was not measured there, so LA-MV3 is still needed for the clock offset and the keyless time endpoints.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/faq (FAQ 'Where are Bybit's servers located?')
   > "AWS Singapore, Availability Zone ID apse1-az2 & az3."
   Confirms K16's Bybit origin only.

## What it changes in the plan

None. K16/U-14 stay open until LA-MV3; the :2077 addendum partly covers order-path REST RTT (through the relay) but not clock offset.

## Still open / settled by

LA-MV3 on the router (keyless time endpoints, P10-M0 extension); DR-9-V D8 for order RTT.
