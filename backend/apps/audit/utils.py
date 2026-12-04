"""Request context helpers for audit logging."""

import ipaddress


def get_client_ip(request) -> str | None:
    """Extract and validate the client IP address from the request."""
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    candidates = []
    if forwarded_for:
        candidates.append(forwarded_for.split(",")[0].strip())
    remote_addr = request.META.get("REMOTE_ADDR", "")
    if remote_addr:
        candidates.append(remote_addr.strip())

    for candidate in candidates:
        try:
            ipaddress.ip_address(candidate)
            return candidate
        except ValueError:
            continue
    return None


def get_user_agent(request) -> str:
    """Return the truncated User-Agent header."""
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]
