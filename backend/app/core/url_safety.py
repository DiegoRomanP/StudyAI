"""Outbound URL validation to prevent SSRF via user-supplied base_url overrides.

Any URL a user sets here (``LLMCredential.base_url``) ends up as the
``base_url`` of a real outbound ``httpx.Client`` (see
``app.llm.openai_compatible_provider``). Without this check, a user could point
it at a cloud metadata endpoint (``169.254.169.254``), loopback, or another
internal-network address and use "test connection" / plan generation as an
internal port scanner or credential-exfiltration oracle.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from app.core.exceptions import ValidationError

_ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(cidr) for cidr in ("100.64.0.0/10", "64:ff9b::/96", "64:ff9b:1::/48")
)
PRIVATE_ADDRESS_MESSAGE = (
    "La URL base resuelve a una dirección de red privada o interna, lo cual no está permitido."
)


def assert_safe_outbound_url(url: str) -> None:
    """Raise ``ValidationError`` unless ``url`` is a plausibly-public http(s) host.

    Every resolved address must pass ``is_public_ip`` (RFC1918, loopback,
    link-local and the cloud metadata IP, CGNAT, NAT64 and IPv6-embedded IPv4
    are refused); embedded userinfo (``user:pass@host``) and any non-http(s) scheme are rejected too.
    """
    parsed = urlsplit(url)

    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise ValidationError("La URL base debe comenzar con http:// o https://.")
    if parsed.username or parsed.password:
        raise ValidationError("La URL base no puede incluir credenciales embebidas.")

    hostname = parsed.hostname
    if not hostname:
        raise ValidationError("La URL base no es válida.")

    try:
        resolved = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValidationError(f"No se pudo resolver el host de la URL base: {hostname}") from exc

    for _family, _type, _proto, _canonname, sockaddr in resolved:
        if not is_public_ip(sockaddr[0]):
            raise ValidationError(PRIVATE_ADDRESS_MESSAGE)


def is_public_ip(address: str) -> bool:
    """True only for globally routable IPs, including any IPv4 embedded in an IPv6 address."""
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = [ip.ipv4_mapped, ip.sixtofour, *(ip.teredo or ())]
        if any(v4 is not None and not is_public_ip(str(v4)) for v4 in embedded):
            return False
    return ip.is_global and not any(ip in network for network in _BLOCKED_NETWORKS)
