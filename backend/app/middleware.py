from __future__ import annotations

import time
from collections import OrderedDict

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestGuardMiddleware:
    """Bound request bodies before parsing and apply a bounded per-process rate limit."""

    def __init__(self, app: ASGIApp, max_request_bytes: int, rate_limit_per_minute: int,
                 window_seconds: int = 60, max_tracked_clients: int = 4096,
                 max_body_chunks: int = 1024) -> None:
        self.app = app
        self.max_request_bytes = max_request_bytes
        self.rate_limit = rate_limit_per_minute
        self.window_seconds = window_seconds
        self.max_tracked_clients = max_tracked_clients
        self.max_body_chunks = max_body_chunks
        self.clients: OrderedDict[str, tuple[float, int]] = OrderedDict()

    async def _respond(self, send: Send, status: int, detail: str,
                       headers: list[tuple[bytes, bytes]] | None = None) -> None:
        body = ('{"detail":"' + detail + '"}').encode()
        response_headers = [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]
        if headers:
            response_headers.extend(headers)
        await send({"type": "http.response.start", "status": status, "headers": response_headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if scope.get("method") in {"POST", "PUT", "PATCH"}:
            raw_length = next((v for k, v in scope.get("headers", []) if k.lower() == b"content-length"), None)
            if raw_length is not None:
                try:
                    declared_length = int(raw_length)
                    if declared_length < 0:
                        raise ValueError
                except (TypeError, ValueError):
                    await self._respond(send, 400, "Invalid Content-Length header")
                    return
                if declared_length > self.max_request_bytes:
                    await self._respond(send, 413, "Request body too large")
                    return

            body = bytearray()
            chunk_count = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    continue

                chunk_count += 1
                if chunk_count > self.max_body_chunks:
                    await self._respond(send, 413, "Too many request body chunks")
                    return

                body.extend(message.get("body", b""))
                if len(body) > self.max_request_bytes:
                    await self._respond(send, 413, "Request body too large")
                    return
                if not message.get("more_body", False):
                    break

            buffered_body = bytes(body)
            replayed = False

            async def replay() -> Message:
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {
                        "type": "http.request",
                        "body": buffered_body,
                        "more_body": False,
                    }
                return {"type": "http.request", "body": b"", "more_body": False}

            receive = replay

        if (path.startswith("/api/v1/") and path != "/api/v1/health") or path == "/v1/traces":
            client = scope.get("client")
            key = str(client[0]) if client else "unknown"
            now = time.monotonic()
            window = self.clients.get(key)
            if window is None or now - window[0] >= self.window_seconds:
                self.clients[key] = (now, 1)
            elif window[1] >= self.rate_limit:
                retry_after = max(1, int(self.window_seconds - (now - window[0])))
                await self._respond(send, 429, "Rate limit exceeded",
                                    [(b"retry-after", str(retry_after).encode())])
                return
            else:
                self.clients[key] = (window[0], window[1] + 1)
            self.clients.move_to_end(key)
            while len(self.clients) > self.max_tracked_clients:
                self.clients.popitem(last=False)

        await self.app(scope, receive, send)
