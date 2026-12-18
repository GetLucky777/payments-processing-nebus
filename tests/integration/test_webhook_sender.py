import asyncio
import socket
from collections.abc import AsyncIterator
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from dishka import AsyncContainer

from src.application.errors import WebhookError
from src.application.webhook import WebhookSender


class _Receiver:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str, Any]] = []
        self.status = 200
        self.delay = 0.0

    async def handle(self, request: web.Request) -> web.Response:
        self.requests.append(
            (request.method, request.content_type, await request.json())
        )
        await asyncio.sleep(self.delay)
        return web.Response(status=self.status)


@pytest.fixture
def receiver() -> _Receiver:
    return _Receiver()


@pytest.fixture
async def webhook_url(receiver: _Receiver) -> AsyncIterator[str]:
    app = web.Application()
    app.router.add_post("/webhook", receiver.handle)
    server = TestServer(app)
    await server.start_server()
    yield str(server.make_url("/webhook"))
    await server.close()


def _unused_port_url() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}/webhook"


async def test_sends_json_post(
    container: AsyncContainer, receiver: _Receiver, webhook_url: str
) -> None:
    sender = await container.get(WebhookSender)

    await sender.send(webhook_url, {"payment_id": "abc", "status": "succeeded"})

    assert receiver.requests == [
        ("POST", "application/json", {"payment_id": "abc", "status": "succeeded"})
    ]


@pytest.mark.parametrize("status", [201, 204])
async def test_accepts_any_2xx(
    container: AsyncContainer, receiver: _Receiver, webhook_url: str, status: int
) -> None:
    receiver.status = status
    sender = await container.get(WebhookSender)

    await sender.send(webhook_url, {"payment_id": "abc"})

    assert len(receiver.requests) == 1


@pytest.mark.parametrize("status", [400, 404, 500, 503])
async def test_raises_on_error_status(
    container: AsyncContainer, receiver: _Receiver, webhook_url: str, status: int
) -> None:
    receiver.status = status
    sender = await container.get(WebhookSender)

    with pytest.raises(WebhookError):
        await sender.send(webhook_url, {"payment_id": "abc"})


async def test_raises_on_timeout(
    container: AsyncContainer, receiver: _Receiver, webhook_url: str
) -> None:
    receiver.delay = 3
    sender = await container.get(WebhookSender)

    with pytest.raises(WebhookError):
        await sender.send(webhook_url, {"payment_id": "abc"})


async def test_raises_when_client_unreachable(container: AsyncContainer) -> None:
    sender = await container.get(WebhookSender)

    with pytest.raises(WebhookError):
        await sender.send(_unused_port_url(), {"payment_id": "abc"})


async def test_makes_single_attempt(
    container: AsyncContainer, receiver: _Receiver, webhook_url: str
) -> None:
    receiver.status = 503
    sender = await container.get(WebhookSender)

    with pytest.raises(WebhookError):
        await sender.send(webhook_url, {"payment_id": "abc"})

    assert len(receiver.requests) == 1
