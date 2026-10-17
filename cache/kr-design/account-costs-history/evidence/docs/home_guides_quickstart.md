> ## Documentation Index
> Fetch the complete documentation index at: https://docs.kraken.com/llms.txt
> Use this file to discover all available pages before exploring further.

# Quickstart

> From Kraken account to your first programmatic trade in minutes

This guide walks you through the complete setup from creating your API key to placing your first order programmatically.

<Steps>
  <Step title="Create a Kraken account">
    If you don't have one, sign up at [kraken.com](https://www.kraken.com). You'll need to complete identity verification before accessing trading APIs.

    <Note>Spot trading requires a verified account. Futures trading requires additional activation — see your account settings.</Note>
  </Step>

  <Step title="Generate an API key">
    Go to [Settings → API](https://www.kraken.com/u/security/api) and click **Add key**.

    For this quickstart, enable these permissions:

    * **Query Funds** — read balances
    * **Query Open Orders & Trades** — read order status
    * **Create & Modify Orders** — place orders

    Copy your API key and private key. The private key is only shown once.

    <Warning>Store your private key securely. Never commit it to version control or share it. For production use, restrict the key to specific IP addresses.</Warning>
  </Step>

  <Step title="Verify connectivity">
    Check that the API is reachable and your system clock is correct. The `Time` endpoint requires no authentication:

    ```bash theme={null}
    curl https://api.kraken.com/0/public/Time
    ```

    Expected response:

    ```json theme={null}
    {
      "error": [],
      "result": {
        "unixtime": 1700000000,
        "rfc1123": "Thu,  1 Jan 2026 00:00:00 +0000"
      }
    }
    ```

    <Tip>Your system clock must be within a few seconds of real time. An incorrect clock is the most common cause of `EAPI:Invalid nonce` errors.</Tip>
  </Step>

  <Step title="Check your balances">
    Your first authenticated request. The nonce must be a strictly increasing integer — using the current timestamp in milliseconds works well.

    <CodeGroup>
      ```bash cURL theme={null}
      API_KEY="your_api_key"
      API_SECRET="your_private_key"
      NONCE=$(date +%s%3N)
      DATA="nonce=$NONCE"
      API_PATH="/0/private/Balance"

      SIGNATURE=$(echo -n "${NONCE}${DATA}" | \
        openssl dgst -sha256 -binary | \
        cat <(echo -n "$API_PATH") - | \
        openssl dgst -sha512 -binary -hmac "$(echo "$API_SECRET" | base64 -d)" | \
        base64)

      curl -X POST "https://api.kraken.com${API_PATH}" \
        -H "API-Key: $API_KEY" \
        -H "API-Sign: $SIGNATURE" \
        -d "$DATA"
      ```

      ```python Python theme={null}
      import time, base64, hashlib, hmac, urllib.parse, requests

      api_key = "your_api_key"
      api_secret = "your_private_key"

      def kraken_request(url_path, data):
          nonce = str(int(time.time() * 1000))
          data["nonce"] = nonce
          postdata = urllib.parse.urlencode(data)
          encoded = (nonce + postdata).encode()
          message = url_path.encode() + hashlib.sha256(encoded).digest()
          mac = hmac.new(base64.b64decode(api_secret), message, hashlib.sha512)
          sig = base64.b64encode(mac.digest()).decode()
          return requests.post(
              "https://api.kraken.com" + url_path,
              headers={"API-Key": api_key, "API-Sign": sig},
              data=data
          ).json()

      print(kraken_request("/0/private/Balance", {}))
      ```
    </CodeGroup>
  </Step>

  <Step title="Test in a UAT environment">
    Both Spot and Futures provide UAT environments for validating your integration before going live.

    **Spot UAT** is available on request — contact your Account Manager. Once provisioned, it uses a separate base URL and isolated API keys but mirrors the full production trading stack.

    **Futures sandbox** is self-service at `https://demo-futures.kraken.com`. Generate a separate API key on the demo platform to get started immediately.

    ```bash theme={null}
    # Futures sandbox — get available instruments
    curl https://demo-futures.kraken.com/derivatives/api/v3/instruments

    # Place a limit order (buy 1 BTC perpetual at $90,000)
    curl -X POST https://demo-futures.kraken.com/derivatives/api/v3/sendorder \
      -H "APIKey: your_sandbox_api_key" \
      -H "Authent: your_signature" \
      -d "orderType=lmt&symbol=PF_XBTUSD&side=buy&size=1&limitPrice=90000"
    ```

    <Note>The Futures demo environment resets periodically. It is intended for integration validation, not persistent backtesting.</Note>
  </Step>
</Steps>

## Next steps

<CardGroup cols={3}>
  <Card title="API key permissions" icon="key" href="/exchange/guides/rest/api-keys">
    Understand which permissions to enable for each use case
  </Card>

  <Card title="Authentication" icon="lock" href="/exchange/guides/rest/authentication">
    Deep dive into nonce management and signature generation
  </Card>

  <Card title="Rate limits" icon="gauge" href="/exchange/guides/rest/ratelimits">
    Understand trading rate limits and how to stay within them
  </Card>

  <Card title="WebSocket" icon="bolt" href="/exchange/guides/websockets/introduction">
    Switch to WebSocket for real-time order updates and market data
  </Card>

  <Card title="Error reference" icon="triangle-exclamation" href="/exchange/guides/general/errors">
    Common errors and how to fix them
  </Card>

  <Card title="API comparison" icon="table" href="/exchange/guides/general/api-comparison">
    Choose between REST, WebSocket, and FIX for your use case
  </Card>
</CardGroup>
