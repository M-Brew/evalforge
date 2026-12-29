import pytest

from app.adapters.url_safety import (
    UnsafeTargetURLError,
    check_target_url,
    parse_target_url,
    resolve_target_url,
)


PUBLIC = "93.184.216.34"


def resolver_for(*addresses):
    def resolve(host, port):
        return list(addresses)

    return resolve


def resolve(url, *addresses, allow_private=False, allowed_hosts=()):
    return resolve_target_url(
        url,
        resolver=resolver_for(*addresses),
        allow_private=allow_private,
        allowed_hosts=list(allowed_hosts),
    )


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("ftp://example.com/x", "http:// or https://"),
        ("file:///etc/passwd", "http:// or https://"),
        ("example.com/query", "http:// or https://"),
        ("https://user:pass@example.com/", "credentials"),
        ("https://example.com/#frag", "fragment"),
        ("https:///path", "no host"),
        ("https://example.com:99999/", "Invalid URL"),
    ],
)
def test_rejects_malformed_urls(url, message):
    with pytest.raises(UnsafeTargetURLError, match=message):
        parse_target_url(url)


def test_parses_host_port_and_path():
    target = parse_target_url("https://API.Example.com:8443/v1/query?x=1")

    assert target.host == "api.example.com"
    assert target.port == 8443
    assert target.path == "/v1/query?x=1"
    assert target.host_header == "api.example.com:8443"
    assert target.with_address(PUBLIC) == f"https://{PUBLIC}:8443/v1/query?x=1"


def test_default_port_is_left_out_of_host_header():
    assert parse_target_url("http://example.com").host_header == "example.com"
    assert parse_target_url("https://example.com").path == "/"


def test_ipv6_addresses_are_bracketed():
    target = parse_target_url("http://example.com/q")

    assert target.with_address("2606:2800::1") == "http://[2606:2800::1]:80/q"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
    ],
)
def test_blocks_non_public_addresses(address):
    with pytest.raises(UnsafeTargetURLError, match="not public"):
        resolve("https://internal.example.com/", address)


def test_blocks_a_host_with_any_private_address():
    with pytest.raises(UnsafeTargetURLError, match="10.0.0.1"):
        resolve("https://mixed.example.com/", PUBLIC, "10.0.0.1")


def test_allows_public_addresses_and_returns_the_first():
    target, address = resolve("https://example.com/q", PUBLIC, "93.184.216.35")

    assert address == PUBLIC
    assert target.host == "example.com"


def test_literal_ip_is_checked_without_dns():
    def no_dns(host, port):
        raise AssertionError("resolved a literal address")

    with pytest.raises(UnsafeTargetURLError):
        resolve_target_url(
            "http://169.254.169.254/latest/meta-data",
            resolver=no_dns,
            allow_private=False,
            allowed_hosts=[],
        )


def test_private_addresses_allowed_when_enabled():
    _, address = resolve("http://localhost:8100/q", "127.0.0.1", allow_private=True)

    assert address == "127.0.0.1"


def test_allowlist_limits_hosts_and_permits_their_private_addresses():
    allowed = ["rag.internal", "*.corp.example"]

    _, address = resolve("http://rag.internal/q", "10.1.2.3", allowed_hosts=allowed)
    assert address == "10.1.2.3"

    resolve("http://search.corp.example/q", "10.1.2.4", allowed_hosts=allowed)

    with pytest.raises(UnsafeTargetURLError, match="TARGET_ALLOWED_HOSTS"):
        resolve("http://example.com/q", PUBLIC, allowed_hosts=allowed)

    # "*.corp.example" does not match a lookalike domain.
    with pytest.raises(UnsafeTargetURLError, match="TARGET_ALLOWED_HOSTS"):
        resolve("http://evilcorp.example/q", PUBLIC, allowed_hosts=allowed)


def test_check_without_dns_rejects_literal_private_ip_only():
    with pytest.raises(UnsafeTargetURLError, match="not public"):
        check_target_url("http://10.0.0.1/q", allow_private=False, allowed_hosts=[])

    # Names are only resolved when the request is made.
    check_target_url("http://localhost/q", allow_private=False, allowed_hosts=[])


def test_unresolvable_host_raises():
    with pytest.raises(UnsafeTargetURLError, match="no addresses"):
        resolve("https://nowhere.example/")
