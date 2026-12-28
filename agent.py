#!/usr/bin/env python3
"""Higent Gateway connector — outbound-only TCP dialer for private-network hosts."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime
from time import monotonic
from urllib.parse import urlencode, urlparse, urlunparse

import websockets

HEARTBEAT_INTERVAL = 20


def _log(message: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{stamp} {message}", flush=True)


def _agent_url() -> str:
    raw = (os.getenv("HIGENT_GATEWAY_URL") or "").strip()
    token = (os.getenv("HIGENT_GATEWAY_TOKEN") or "").strip()
    if not raw or not token:
        print(
            "HIGENT_GATEWAY_URL and HIGENT_GATEWAY_TOKEN are required",
            file=sys.stderr,
        )
        sys.exit(1)
    parsed = urlparse(raw)
    query = urlencode({"token": token})
    path = parsed.path or "/gateway/v1/agent"
    return urlunparse(
        (parsed.scheme, parsed.netloc, path, "", query, "")
    )


def _stream_url(control_url: str, stream_id: str) -> str:
    parsed = urlparse(control_url)
    token = (os.getenv("HIGENT_GATEWAY_TOKEN") or "").strip()
    query = urlencode({"token": token, "streamId": stream_id})
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            "/gateway/v1/stream",
            "",
            query,
            "",
        )
    )


async def _shuttle_tcp(ws, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async def ws_to_tcp() -> None:
        try:
            async for message in ws:
                if isinstance(message, str):
                    writer.write(message.encode("utf-8"))
                else:
                    writer.write(message)
                await writer.drain()
        except Exception:
            pass
        try:
            writer.close()
        except Exception:
            pass

    async def tcp_to_ws() -> None:
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                await ws.send(data)
        except Exception:
            pass
        try:
            await ws.close()
        except Exception:
            pass

    await asyncio.gather(ws_to_tcp(), tcp_to_ws())


async def _handle_dial(control_url: str, payload: dict) -> None:
    stream_id = str(payload.get("streamId") or "")
    host = str(payload.get("host") or "")
    port = int(payload.get("port") or 0)
    if not stream_id or not host or not port:
        _log(f"Ignored incomplete dial: {payload}")
        return
    target = f"{host}:{port}"
    _log(f"Incoming connection → {target} (stream {stream_id})")
    reader = None
    writer = None
    tcp_error: OSError | None = None
    try:
        reader, writer = await asyncio.open_connection(host, port)
    except OSError as exc:
        tcp_error = exc
        _log(f"Failed to reach {target}: {exc}")
    try:
        async with websockets.connect(
            _stream_url(control_url, stream_id), open_timeout=10
        ) as stream_ws:
            if tcp_error is not None:
                await stream_ws.send(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "Host unreachable from the Gateway Agent site",
                        }
                    )
                )
                return
            peer = writer.get_extra_info("peername") if writer is not None else None
            _log(f"Connected to {target}" + (f" ({peer[0]}:{peer[1]})" if peer else ""))
            await stream_ws.send(json.dumps({"ok": True}))
            await _shuttle_tcp(stream_ws, reader, writer)
            _log(f"Connection closed → {target}")
    except Exception as exc:
        _log(f"Tunnel error → {target}: {exc}")
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def _run() -> None:
    control_url = _agent_url()
    backoff = 1
    while True:
        try:
            async with websockets.connect(control_url, open_timeout=15) as ws:
                backoff = 1
                _log("Connected to Gateway Broker")
                # Dials and acknowledgements must not reset the heartbeat timer.
                next_heartbeat = monotonic() + HEARTBEAT_INTERVAL
                while True:
                    remaining = next_heartbeat - monotonic()
                    if remaining <= 0:
                        await ws.send(json.dumps({"type": "heartbeat"}))
                        next_heartbeat = monotonic() + HEARTBEAT_INTERVAL
                        continue
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                    except asyncio.TimeoutError:
                        continue
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    message = json.loads(raw)
                    if message.get("type") == "error":
                        _log(f"Rejected by broker: {message.get('error')}")
                        break
                    if message.get("type") == "dial":
                        asyncio.create_task(_handle_dial(control_url, message))
                    elif message.get("type") == "ok":
                        continue
        except Exception as exc:
            _log(f"Disconnected from broker: {exc}")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
