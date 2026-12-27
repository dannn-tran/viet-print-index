"""Small HTTP boundary shared by the discovery operations."""

from __future__ import annotations

import urllib.parse
import urllib.request

_TIMEOUT_SECONDS = 30
_USER_AGENT = "vpi-discovery/0.1 (research asset discovery)"


def fetch_text(url: str, *, encoding: str) -> str:
    """Fetch and decode one page, closing its response before returning."""
    request = urllib.request.Request(
        _encode_url(url), headers={"User-Agent": _USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
        return response.read().decode(encoding, errors="replace")


def _encode_url(url: str) -> str:
    """Percent-encode Unicode URL text while preserving existing escapes."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path, safe="/:@!$&'()*+,;=%-")
    query = urllib.parse.quote(parts.query, safe="/:@!$&'()*+,;=%-?&=")
    return urllib.parse.urlunsplit(parts._replace(path=path, query=query))
