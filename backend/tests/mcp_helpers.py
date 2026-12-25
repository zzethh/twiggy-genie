import asyncio
import json
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


@asynccontextmanager
async def mcp_session(base_url: str, token: str | None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with streamablehttp_client(f"{base_url}/mcp", headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def run(coro):
    return asyncio.run(coro)


def token_for(base_url: str, **profile) -> str:
    body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", **profile}
    res = httpx.post(f"{base_url}/api/eval/token", json=body)
    res.raise_for_status()
    return res.json()["token"]


async def call(session: ClientSession, name: str, **args):
    """Returns (is_error, payload): parsed structured content, or the parsed error JSON."""
    res = await session.call_tool(name, args)
    if res.isError:
        text = res.content[0].text
        start = text.find("{")
        try:
            return True, json.loads(text[start:])["error"] if start >= 0 else {"code": "SDK_ERROR", "message": text}
        except ValueError:
            return True, {"code": "SDK_ERROR", "message": text}
    return False, res.structuredContent


@asynccontextmanager
async def _noop():
    yield


def serve_asgi(asgi_app):
    """Run any ASGI app on a free port in a thread (used to put the MCP server in front of a stub backend)."""
    import contextlib
    import socket
    import threading
    import time

    import uvicorn

    @contextlib.contextmanager
    def ctx():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(asgi_app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.time() + 30
        while not server.started:
            assert time.time() < deadline
            time.sleep(0.05)
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)

    return ctx()
