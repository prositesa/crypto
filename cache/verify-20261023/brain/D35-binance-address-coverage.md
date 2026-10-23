# D35 Binance address coverage of the DNS address list

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 241-245, 254, 1491
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23); review corrections applied 2026-10-23 (see the last section)
- Verdict: **CONTRADICTED**

## Question

Do the five Binance names in BR2 cover Binance's endpoints?

## Answer

No. BR2 lists five names (fapi, dapi, fstream, dstream and api .binance.com). Binance's official docs name at least twelve more hosts, and this list is not exhaustive:

- Spot REST: api-gcp.binance.com, api1.binance.com, api2.binance.com, api3.binance.com, api4.binance.com, and the market-data-only host data-api.binance.vision.
- Spot streams: stream.binance.com. Market-data-only WebSocket host: data-stream.binance.vision.
- Spot WebSocket API: ws-api.binance.com.
- USD-M futures WebSocket API: ws-fapi.binance.com.
- COIN-M futures WebSocket API: ws-dapi.binance.com. COIN-M is one of the charter's four futures families (plan line 1516).
- Portfolio Margin REST: papi.binance.com.

MikroTik's current manual warns that CDN-served or round-robin names can resolve to different addresses on each query, so a list built from names can miss addresses. That page is the unversioned manual labelled "Version: 7.26". The 7.24 address-lists page has no such sentence; it is silent on CDN behaviour, and the 7.24 CLI page only says an address may be "a DNS name". The web cannot show whether the resolved IPs cover all of Binance's CDN addresses.

## Corrected fact

BR2's five names are incomplete per Binance's official endpoint lists. At least twelve more documented hosts exist, and the list is not exhaustive. A DNS-name list can also miss CDN addresses (MikroTik manual 7.26; the 7.24 page is silent).

## Sources (accessed 2026-10-23)

- https://developers.binance.com/docs/binance-spot-api-docs/rest-api/general-api-information
  - quote: "https://api-gcp.binance.com https://api1.binance.com ... https://api4.binance.com ... https://data-api.binance.vision"
- https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info
  - quote: "wss://ws-fapi.binance.com/ws-fapi/v1"
- https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams
  - quote: "wss://stream.binance.com:9443"
- https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-api-general-info
  - quote: "wss://ws-dapi.binance.com/ws-dapi/v1"
- https://developers.binance.com/docs/binance-spot-api-docs/websocket-api/general-api-information
  - quote: "wss://ws-api.binance.com:443/ws-api/v3"
- https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only
  - quote: "data-stream.binance.vision"
- https://developers.binance.com/docs/derivatives/portfolio-margin/general-info
  - quote: "https://papi.binance.com"
- https://manual.mikrotik.com/docs/firewall-and-quality-of-service/firewall/address-lists/ (current unversioned manual; the page shows "Version: 7.26")
  - quote: "Names served by CDNs or by round-robin DNS can return different addresses on each query"
- https://manual.mikrotik.com/docs/7.24/firewall-and-quality-of-service/firewall/address-lists/ (page shows "Version: 7.24")
  - no sentence about CDN or round-robin DNS (checked 2026-10-23)
- https://manual.mikrotik.com/docs/7.24/cli-reference/ip/firewall/address-list/
  - quote: "A single IP address or range of IPs to add to the address list, or a DNS name."

## Plan impact

- BR2 (lines 241-245): add address-list entries for at least these twelve names: api-gcp.binance.com, api1.binance.com, api2.binance.com, api3.binance.com, api4.binance.com, data-api.binance.vision, stream.binance.com, data-stream.binance.vision, ws-api.binance.com, ws-fapi.binance.com, ws-dapi.binance.com and papi.binance.com. The list is not exhaustive.
- Line 254: cite the MikroTik CDN warning as manual 7.26 and note that the 7.24 page is silent. The real control stays "no brain code has any Binance host". An egress allow-list would be stronger than this deny-list.
- Line 1491: the list stays best-effort and is known to be incomplete.

## Review correction 2026-10-23

- REAL (reviewer, medium): the first version proposed eight names as "those eight names". The reviewer named four more official hosts: ws-dapi.binance.com, ws-api.binance.com, data-stream.binance.vision and papi.binance.com. I re-checked all four on the Binance pages above on 2026-10-23. The proposal now has twelve names and is labelled "at least these".
- REAL (reviewer, low): the CDN warning comes from the current manual, version 7.26, not from a 7.24 page. The 7.24 address-lists page is silent on CDN behaviour. The verdict does not change.
- Original bytes: pre-review/D35-binance-address-coverage.md.
