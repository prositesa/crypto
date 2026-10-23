# MV-12: Bybit RSA keys on WebSocket auth; public-key paste format

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1592, :2046 (U-2)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED (RSA on WebSocket, by Bybit's official sample linked from the docs); the paste format is NOT WEB-VERIFIABLE (needs his first connect, A5)**

## Question

Can a Bybit self-generated RSA key authenticate the private WebSocket, and which public-key format does the key form accept?

## Answer

The WebSocket connect page shows only an HMAC example, but it links its 'example signature algorithms' to Bybit's official repository bybit-exchange/api-usage-examples, which holds V5_demo/wss_demo/python/ws_private_rsa_demo.py (commit 2023-05-26 'v5 sample code'): it signs 'GET/realtime' + expires with RSA SHA-256 (PKCS#1 v1.5) and sends the base64 signature in the same auth op [api_key, expires, signature]. The integration guide says RSA_SHA256 signatures are base64. The Help Center (updated 2025-11-25) says to paste the public key from Bybit's RSA Key Generator into 'Your Public Key'; it does not say whether a full PEM block or only the body is accepted.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/v5/ws/connect (Authentication section)
   > "Example signature algorithms can be found here."
   Links to github.com/bybit-exchange/api-usage-examples; the inline example is HMAC.
2. https://github.com/bybit-exchange/api-usage-examples/blob/master/V5_demo/wss_demo/python/ws_private_rsa_demo.py (official Bybit repository, commit 2023-05-26)
   > "_val = f'GET/realtime{expires}' ... signature_temp = PKCS1_v1_5.new(private_key).sign(h) ... base64.b64encode(signature_temp)"
   Code excerpt (three fragments of the auth function).
3. https://bybit-exchange.github.io/docs/v5/guide (Authentication)
   > "convert it to a lowercase HEX string for HMAC_SHA256, or base64 for RSA_SHA256"
4. https://www.bybit.com/en/help-center/article/How-to-Create-an-RSA-Key-on-Bybit (page: last updated 2025-11-25)
   > "Copy the Public key you generated from the RSA Key Generator and paste it into Your Public Key box."
   No statement on PEM headers.

## What it changes in the plan

MV19 (:1592): RSA on WS is the documented path (RSA-SHA256, PKCS#1 v1.5, base64, over 'GET/realtime'+expires); the HMAC key stays only as a contingency if A5 fails. The wizard keeps offering both paste forms until A5 records which one Bybit accepted.

## Still open / settled by

A5 (his first connect) for the accepted paste form and the live RSA auth.
