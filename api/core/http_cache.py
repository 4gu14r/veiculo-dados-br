"""Representation-based HTTP cache validation for public API GETs."""

from hashlib import sha256

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class ConditionalGetCacheMiddleware:
    """Add ETags and short-lived cache policy to public API GET responses."""

    def __init__(self, app: ASGIApp, max_age_seconds: int = 60) -> None:
        self.app = app
        self.max_age_seconds = max(0, max_age_seconds)

    @staticmethod
    def _matches_if_none_match(header: str | None, etag: str) -> bool:
        if not header:
            return False

        for candidate in header.split(","):
            candidate = candidate.strip()
            if candidate == "*":
                return True
            if candidate.startswith("W/"):
                candidate = candidate[2:].strip()
            if candidate == etag:
                return True
        return False

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "GET"
            or not scope.get("path", "").startswith("/api/v1/")
        ):
            await self.app(scope, receive, send)
            return

        response_start: Message | None = None
        response_body = bytearray()

        async def capture(message: Message) -> None:
            nonlocal response_start
            if message["type"] == "http.response.start":
                response_start = message
            elif message["type"] == "http.response.body":
                response_body.extend(message.get("body", b""))

        await self.app(scope, receive, capture)

        if response_start is None:
            return

        status_code = response_start["status"]
        headers = [
            (key, value)
            for key, value in response_start.get("headers", [])
            if key.lower() not in {b"etag", b"cache-control"}
        ]
        body = bytes(response_body)

        if status_code == 200:
            etag = f'"{sha256(body).hexdigest()}"'
            headers.append((b"etag", etag.encode("ascii")))

            if self.max_age_seconds:
                cache_control = (
                    f"public, max-age={self.max_age_seconds}, must-revalidate"
                )
            else:
                cache_control = "public, no-cache, must-revalidate"
            headers.append((b"cache-control", cache_control.encode("ascii")))

            request_headers = Headers(scope=scope)
            if self._matches_if_none_match(
                request_headers.get("if-none-match"), etag
            ):
                status_code = 304
                body = b""
                headers = [
                    (key, value)
                    for key, value in headers
                    if key.lower() not in {b"content-length", b"content-type"}
                ]

        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": headers,
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": body,
                "more_body": False,
            }
        )
