# api.py

import ipaddress
import json
import socket
from typing import Any
from urllib.parse import urlsplit

import httpx

from config import get_settings
from telemetry import get_logger


logger = get_logger(__name__)

# Refuse to buffer more than this many bytes from an external API.
MAX_RESPONSE_BYTES = 10 * 1024 * 1024


class APIError(RuntimeError):
    """Base exception for external API failures."""


class APIRequestError(APIError):
    """Raised when an API request cannot be completed."""


class APIResponseError(APIError):
    """Raised when an API response is invalid."""


def _parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """
    Parse ``hostname`` as an IP address, including legacy IPv4 forms
    such as ``127.1`` or ``0x7f000001`` that the OS resolver accepts but
    ``ipaddress`` does not.
    """

    try:
        return ipaddress.ip_address(hostname)
    except ValueError:
        pass

    try:
        return ipaddress.IPv4Address(socket.inet_aton(hostname))
    except OSError:
        return None


def validate_api_url(
    url: str,
    allowed_hosts: frozenset[str] | None = None,
) -> str:
    """
    Validate a URL before making an external HTTP request.

    Only HTTPS URLs are accepted. Localhost names and non-public IP
    literals are rejected. When ``allowed_hosts`` is given, the hostname
    must be one of them (the real SSRF defense; the blocklist alone
    cannot stop DNS names that resolve to private addresses).
    """

    if not isinstance(url, str) or not url.strip():
        raise ValueError(
            "API URL must be a non-empty string."
        )

    try:
        parsed = urlsplit(url.strip())
        hostname = parsed.hostname

        # Accessing .port also validates malformed port values.
        port = parsed.port

    except ValueError as exc:
        raise ValueError(
            "API URL is malformed."
        ) from exc

    if parsed.scheme.lower() != "https":
        raise ValueError(
            "Only HTTPS API URLs are permitted."
        )

    if not hostname:
        raise ValueError(
            "API URL must contain a hostname."
        )

    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "Credentials must not be embedded in API URLs."
        )

    if port is not None and not 1 <= port <= 65535:
        raise ValueError(
            "API URL contains an invalid port."
        )

    # Normalize: lower-case and drop a trailing root dot ("localhost.").
    host = hostname.lower().rstrip(".")

    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError(
            "Localhost destinations are not permitted."
        )

    ip_address = _parse_ip_literal(host)

    if ip_address is not None and not ip_address.is_global:
        raise ValueError(
            "Non-public IP destinations are not permitted."
        )

    if allowed_hosts is not None and host not in allowed_hosts:
        raise ValueError(
            "API host is not in the list of trusted hosts."
        )

    return url.strip()


async def fetch_json(
    url: str,
    api_key: str | None = None,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """
    Retrieve a JSON object from an external API.

    Args:
        url: External API endpoint. If ``FINANCIAL_DATA_BASE_URL`` is
            configured, its host is the only one allowed.
        api_key: Optional bearer token. If omitted, the configured
            financial-data API key is used, but ONLY when ``url`` points
            at the configured trusted host. It is never sent elsewhere.
        client: Optional shared client, for connection pooling and
            tests. A temporary client is created when omitted.

    Raises:
        ValueError: If the URL is invalid or untrusted.
        APIRequestError: If the request fails.
        APIResponseError: If the response is not a JSON object.
    """

    settings = get_settings()
    trusted_host = settings.trusted_api_host
    allowed_hosts = frozenset({trusted_host}) if trusted_host else None

    validated_url = validate_api_url(url, allowed_hosts)
    request_host = urlsplit(validated_url).hostname.lower().rstrip(".")

    if (
        api_key is None
        and settings.financial_data_api_key is not None
        and trusted_host is not None
        and request_host == trusted_host
    ):
        api_key = settings.financial_data_api_key.get_secret_value()

    if api_key is not None and not api_key.strip():
        raise ValueError("api_key must not be empty.")

    headers = {
        "Accept": "application/json",
    }

    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.api_timeout_seconds),
            follow_redirects=False,
        )

    try:
        async with client.stream(
            "GET",
            validated_url,
            headers=headers,
            follow_redirects=False,
        ) as response:
            response.raise_for_status()

            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise APIResponseError(
                        "The API response exceeded the size limit."
                    )

        try:
            payload = json.loads(bytes(body))
        except ValueError as exc:
            raise APIResponseError(
                "The API returned invalid JSON."
            ) from exc

    except APIError:
        raise

    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code

        logger.warning(
            "External API returned HTTP status %s.",
            status_code,
        )

        raise APIRequestError(
            f"External API returned HTTP status {status_code}."
        ) from exc

    except httpx.TimeoutException as exc:
        logger.warning(
            "External API request timed out."
        )

        raise APIRequestError(
            "External API request timed out."
        ) from exc

    except httpx.RequestError as exc:
        logger.warning(
            "External API request failed: %s",
            type(exc).__name__,
        )

        raise APIRequestError(
            "Unable to complete the external API request."
        ) from exc

    finally:
        if owns_client:
            await client.aclose()

    if not isinstance(payload, dict):
        raise APIResponseError(
            "Expected the API to return a JSON object."
        )

    return payload
