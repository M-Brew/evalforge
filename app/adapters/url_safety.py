"""
Which URLs an endpoint target may call.

Workers make requests to URLs that users supply. Without limits,
a URL could reach services the user cannot reach themselves: the
database, Redis or the API inside the Docker network, or a cloud
provider's metadata service (169.254.169.254), which hands out
credentials. So:

- Only http and https, with no credentials in the URL.
- The host is resolved, and every address must be public, unless
  private addresses are allowed (TARGET_ALLOW_PRIVATE_NETWORKS,
  on by default outside production) or the host is in
  TARGET_ALLOWED_HOSTS.
- If TARGET_ALLOWED_HOSTS is set, only those hosts may be called.
- The caller connects to the address that was checked (see
  http_target), so a DNS answer that changes between the check
  and the connection (DNS rebinding) cannot redirect the request.
"""

import ipaddress
import socket
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.config import settings


class UnsafeTargetURLError(ValueError):
    pass


IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

# Resolves (host, port) to IP address strings.
Resolver = Callable[[str, int], Sequence[str]]


@dataclass(frozen=True)
class TargetURL:
    scheme: str
    host: str
    port: int
    # Path and query, as given.
    path: str

    @property
    def default_port(self) -> bool:
        return self.port == (443 if self.scheme == "https" else 80)

    @property
    def host_header(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return host if self.default_port else f"{host}:{self.port}"

    def with_address(self, address: str) -> str:
        """The URL with its host replaced by the checked address."""

        ip = ipaddress.ip_address(address)
        host = f"[{ip}]" if ip.version == 6 else str(ip)

        return f"{self.scheme}://{host}:{self.port}{self.path}"


def parse_target_url(url: str) -> TargetURL:
    """Check the URL's form. Does not resolve the host."""

    try:
        parts = urlsplit(url.strip())
        port = parts.port

    except ValueError as exc:
        raise UnsafeTargetURLError(f"Invalid URL: {exc}") from exc

    if parts.scheme not in ("http", "https"):
        raise UnsafeTargetURLError(
            "The target URL must start with http:// or https://."
        )

    if not parts.hostname:
        raise UnsafeTargetURLError("The target URL has no host.")

    if parts.username is not None or parts.password is not None:
        raise UnsafeTargetURLError(
            "The target URL cannot contain credentials."
        )

    if parts.fragment:
        raise UnsafeTargetURLError(
            "The target URL cannot contain a fragment (#...)."
        )

    path = parts.path or "/"

    if parts.query:
        path = f"{path}?{parts.query}"

    return TargetURL(
        scheme=parts.scheme,
        host=parts.hostname.lower(),
        port=port or (443 if parts.scheme == "https" else 80),
        path=path,
    )


def host_allowed(host: str, allowed_hosts: Sequence[str]) -> bool:
    """Exact names, or "*.example.com" for its subdomains."""

    for pattern in allowed_hosts:
        pattern = pattern.strip().lower()

        if pattern.startswith("*."):
            if host.endswith(pattern[1:]):
                return True

        elif host == pattern:
            return True

    return False


def is_public(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped

    # is_global excludes private, loopback, link-local (including
    # the metadata address), carrier-grade NAT, reserved and
    # documentation ranges.
    return ip.is_global and not ip.is_multicast


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
        )

    except socket.gaierror as exc:
        raise UnsafeTargetURLError(
            f"The target host {host!r} could not be resolved."
        ) from exc

    return list(dict.fromkeys(info[4][0] for info in infos))


def check_host_policy(
    target: TargetURL,
    *,
    allowed_hosts: Sequence[str] | None = None,
) -> bool:
    """
    Apply TARGET_ALLOWED_HOSTS. Returns whether the host is
    allowlisted, which also permits private addresses.
    """

    if allowed_hosts is None:
        allowed_hosts = settings.target_allowed_hosts

    if not allowed_hosts:
        return False

    if not host_allowed(target.host, allowed_hosts):
        raise UnsafeTargetURLError(
            f"The target host {target.host!r} is not in "
            f"TARGET_ALLOWED_HOSTS."
        )

    return True


def check_target_url(
    url: str,
    *,
    allow_private: bool | None = None,
    allowed_hosts: Sequence[str] | None = None,
) -> TargetURL:
    """
    Check a URL without resolving it: its form, the host
    allowlist, and a literal IP address. Used when an experiment
    is created; resolve_target_url repeats the checks with DNS
    before each request.
    """

    target = parse_target_url(url)
    allowlisted = check_host_policy(target, allowed_hosts=allowed_hosts)

    if allow_private is None:
        allow_private = settings.target_allow_private_networks

    try:
        literal = ipaddress.ip_address(target.host)

    except ValueError:
        return target

    if not (allow_private or allowlisted or is_public(literal)):
        raise UnsafeTargetURLError(
            f"The target address {literal} is not public. Private "
            f"addresses are blocked (TARGET_ALLOW_PRIVATE_NETWORKS)."
        )

    return target


def resolve_target_url(
    url: str,
    *,
    resolver: Resolver = system_resolver,
    allow_private: bool | None = None,
    allowed_hosts: Sequence[str] | None = None,
) -> tuple[TargetURL, str]:
    """
    Check the URL and resolve its host. Returns the URL and the
    address to connect to. Every address the host resolves to
    must be allowed, so a name cannot mix a public address with a
    private one.
    """

    target = parse_target_url(url)
    allowlisted = check_host_policy(target, allowed_hosts=allowed_hosts)

    if allow_private is None:
        allow_private = settings.target_allow_private_networks

    try:
        addresses = [str(ipaddress.ip_address(target.host))]

    except ValueError:
        addresses = list(resolver(target.host, target.port))

    if not addresses:
        raise UnsafeTargetURLError(
            f"The target host {target.host!r} has no addresses."
        )

    if not (allow_private or allowlisted):
        for address in addresses:
            if not is_public(ipaddress.ip_address(address)):
                raise UnsafeTargetURLError(
                    f"The target host {target.host!r} resolves to "
                    f"{address}, which is not public. Private "
                    f"addresses are blocked "
                    f"(TARGET_ALLOW_PRIVATE_NETWORKS)."
                )

    return target, addresses[0]
