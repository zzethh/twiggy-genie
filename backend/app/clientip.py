"""Which address is the client? Forwarded headers are believed only when the TCP peer is a configured trusted proxy."""
import ipaddress
from functools import lru_cache

from fastapi import Request

from app.config import settings


@lru_cache(maxsize=8)
def _networks(spec: str) -> tuple:
    nets = []
    for part in spec.split(","):
        part = part.strip()
        if part:
            nets.append(ipaddress.ip_network(part, strict=False))  # raises on a typo: better a refused start than a silent open door
    return tuple(nets)


def validate_trusted_proxies(spec: str) -> None:
    _networks(spec)


def _ip(text: str):
    try:
        return ipaddress.ip_address(text.strip())
    except ValueError:
        return None


def client_ip(request: Request, trusted: str | None = None) -> str:
    """The TCP peer, unless it is a trusted proxy; then the right-most X-Forwarded-For hop that is not itself a trusted proxy.

    Walking from the right means entries a client invented on the left are never reached: each trusted proxy appends the address
    it actually saw, so the first untrusted address from the right is the real client as seen by the outermost trusted proxy.
    """
    peer = request.client.host if request.client else "unknown"
    nets = _networks(settings.trusted_proxies if trusted is None else trusted)
    peer_ip = _ip(peer)
    if not nets or peer_ip is None or not any(peer_ip in n for n in nets):
        return peer
    hops = [h for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    for hop in reversed(hops):
        addr = _ip(hop)
        if addr is None:
            return peer  # garbage in the chain: fall back to the proxy's own address rather than believe it
        if not any(addr in n for n in nets):
            return str(addr)
    return peer
