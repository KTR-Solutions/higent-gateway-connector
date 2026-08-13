# higent-gateway-connector

Outbound-only site process for [Higent](https://higent.ai) **Gateways**. It dials out to the Higent Gateway Broker over WebSocket and opens TCP to allowlisted `host:port` destinations on the private network (MySQL, Postgres, Firebird, …). Nothing inbound is required.

Higent calls this process a **Gateway Agent**. This repository is the public image you run on-site.

```
Higent cloud                    Customer site
─────────────                   ─────────────
executor ──► Gateway Broker ◄── higent-gateway-connector
                                      │
                                      ▼
                               private database
```

## Run (from the Higent UI)

Create a Gateway in Higent. Copy the install command; it looks like:

```bash
docker run --rm -d --name higent-gateway-connector \
  -e HIGENT_GATEWAY_URL=wss://…/gateway/v1/agent \
  -e HIGENT_GATEWAY_TOKEN=gwt_… \
  ghcr.io/ktr-solutions/higent-gateway-connector:latest
```

`HIGENT_GATEWAY_URL` and `HIGENT_GATEWAY_TOKEN` come from Higent. The token is shown once (create or rotate). Destinations are the LAN addresses configured on the Gateway, not public hostnames.

## Build locally

```bash
git clone https://github.com/KTR-Solutions/higent-gateway-connector.git
cd higent-gateway-connector
docker build -t higent-gateway-connector .
```

```bash
docker run --rm -d --name higent-gateway-connector \
  -e HIGENT_GATEWAY_URL=wss://…/gateway/v1/agent \
  -e HIGENT_GATEWAY_TOKEN=gwt_… \
  higent-gateway-connector
```

On Docker Desktop (macOS/Windows), a database on the host is `host.docker.internal`, not `127.0.0.1`. Put that host in the Gateway destination allowlist, or run with `--network host` on Linux.

## Run without Docker

Python 3.12+:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
HIGENT_GATEWAY_URL=ws://localhost:8010/gateway/v1/agent \
HIGENT_GATEWAY_TOKEN=gwt_… \
.venv/bin/python agent.py
```

## Environment

| Variable | Required | Description |
|---|---|---|
| `HIGENT_GATEWAY_URL` | yes | Broker WebSocket URL (`wss://…/gateway/v1/agent` or `ws://…` for local) |
| `HIGENT_GATEWAY_TOKEN` | yes | Enrollment token from the Higent Gateways dialog |

## Logs

The process logs broker connect/disconnect and each tunneled connection:

```
Connected to Gateway Broker
Incoming connection → mysql.internal:3306 (stream gs_…)
Connected to mysql.internal:3306
Connection closed → mysql.internal:3306
```

## Published image

After CI on `main`: `ghcr.io/ktr-solutions/higent-gateway-connector:latest`

## License

MIT
