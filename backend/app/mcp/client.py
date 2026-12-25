"""HTTP client for the commerce API. The MCP layer reaches commerce data only through this."""
import logging

import httpx

from app.mcp.errors import ToolFailure

log = logging.getLogger("twiggy.mcp.client")

TIMEOUT = httpx.Timeout(connect=3.0, read=15.0, write=10.0, pool=5.0)
# Failures after the request may have reached the server: the outcome is unknown.
_MAYBE_DELIVERED = (httpx.ReadTimeout, httpx.ReadError, httpx.WriteError, httpx.WriteTimeout,
                    httpx.RemoteProtocolError, httpx.PoolTimeout)


class BackendClient:
    """One shared connection pool. The bearer token is passed per call, never stored on the client."""

    def __init__(self, base_url: str = "", transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(base_url=base_url or "http://commerce.internal", transport=transport,
                                       timeout=TIMEOUT)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def call(self, method: str, path: str, token: str, *, params: dict | None = None,
                   json: dict | None = None, unsafe_to_retry: bool = False) -> dict:
        """Returns the JSON body. Raises ToolFailure with the backend's own error code on failure.

        Never retries. `unsafe_to_retry` marks calls that change state: if their outcome is unknown
        the failure is reported as ORDER_STATUS_INDETERMINATE rather than as a plain error.
        """
        try:
            res = await self._http.request(method, path, params=params, json=json,
                                           headers={"Authorization": f"Bearer {token}"})
        except _MAYBE_DELIVERED as exc:
            log.warning("backend %s %s: %s", method, path, type(exc).__name__)
            if unsafe_to_retry:
                raise ToolFailure(
                    "ORDER_STATUS_INDETERMINATE",
                    "The result could not be confirmed. Call track_order (without an order_id) to check recent "
                    "orders before trying again. Do not assume it failed.",
                ) from None
            raise ToolFailure("BACKEND_TIMEOUT", "The commerce service did not answer in time.", retryable=True) from None
        except httpx.HTTPError as exc:  # connection refused, DNS, connect timeout: nothing was delivered
            log.warning("backend %s %s unreachable: %s", method, path, type(exc).__name__)
            raise ToolFailure("BACKEND_UNAVAILABLE", "The commerce service is unavailable.", retryable=True) from None

        log.info("backend %s %s -> %s", method, path, res.status_code)
        try:
            body = res.json()
        except ValueError:
            body = None
        if res.is_success:
            if not isinstance(body, dict):
                raise ToolFailure("BACKEND_BAD_RESPONSE", "The commerce service returned an unexpected response.")
            return body
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict) and "code" in error:
            raise ToolFailure(str(error["code"]), str(error.get("message", "")), details=error.get("details") or {},
                              retryable=False)
        if res.status_code >= 500:
            raise ToolFailure("BACKEND_UNAVAILABLE", "The commerce service had an internal error.", retryable=True)
        raise ToolFailure("BACKEND_BAD_RESPONSE", f"Unexpected response ({res.status_code}).")
