import asyncio
import socket
import time

import aiohttp
import pytest

from agent.core.orchestrator import Orchestrator
from tools.approval_handler import AutoApproveProvider


async def test_alert_webhook_bounds_pending_work(monkeypatch):
    monkeypatch.setenv("MAX_PENDING_ALERTS", "1")
    monkeypatch.setenv("ALERT_WORKERS", "1")
    started = asyncio.Event()
    release = asyncio.Event()
    orchestrator = Orchestrator(
        k8s_url="http://k8s",
        prom_url="http://prom",
        gh_token=None,
        approval_provider=AutoApproveProvider(),
    )

    async def _blocked_handle(_alert):
        started.set()
        await release.wait()

    monkeypatch.setattr(orchestrator, "_safe_handle", _blocked_handle)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    listener = asyncio.create_task(orchestrator.listen_for_alerts(port))
    try:
        async with aiohttp.ClientSession() as client:
            deadline = time.monotonic() + 5
            while True:
                try:
                    response = await client.get(f"http://127.0.0.1:{port}/healthz")
                    assert response.status == 200
                    break
                except aiohttp.ClientError:
                    if time.monotonic() >= deadline:
                        raise
                    await asyncio.sleep(0.02)

            batch = await client.post(
                f"http://127.0.0.1:{port}/api/v1/alerts",
                json=[{"labels": {}}, {"labels": {}}],
            )
            assert batch.status == 503
            assert (await batch.json())["received"] == 0

            first = await client.post(
                f"http://127.0.0.1:{port}/api/v1/alerts", json={"labels": {"pod": "one"}}
            )
            assert first.status == 202
            await asyncio.wait_for(started.wait(), timeout=2)

            second = await client.post(
                f"http://127.0.0.1:{port}/api/v1/alerts", json={"labels": {"pod": "two"}}
            )
            third = await client.post(
                f"http://127.0.0.1:{port}/api/v1/alerts", json={"labels": {"pod": "three"}}
            )
            assert second.status == 202
            assert third.status == 503
    finally:
        release.set()
        listener.cancel()
        with pytest.raises(asyncio.CancelledError):
            await listener
