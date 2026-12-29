"""Rate limits for sign-in and session routes, counted per visitor.

Behind a proxy the connecting address is the proxy's, so counting by it would let one
visitor use up the limit for everybody.
"""
from __future__ import annotations

import ipaddress
import secrets

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from .config import get_settings


def _normalize(address: str) -> str | None:
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return None
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        # One visitor normally holds a whole /64
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


def client_address(request: Request) -> str:
    header = get_settings().trusted_ip_header
    # A proxy appends the address it saw; anything before that came from the caller.
    reported = request.headers.get(header, "").rsplit(",", 1)[-1] if header else ""
    return _normalize(reported) or get_remote_address(request)


def forwarded_client_address(request: Request) -> str:
    """For routes that only our frontend may call: the visitor it is acting for."""
    expected = get_settings().internal_api_key
    provided = request.headers.get("x-internal-api-key", "")
    if expected and secrets.compare_digest(provided.encode(), expected.encode()):
        forwarded = _normalize(request.headers.get("x-client-ip", ""))
        if forwarded:
            return forwarded
    return get_remote_address(request)


limiter = Limiter(key_func=client_address)
