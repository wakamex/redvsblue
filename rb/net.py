from __future__ import annotations

import http.client
import ssl
import time
import urllib.error
import urllib.request
from typing import Any

import certifi


def _retryable(exc: Exception) -> bool:
    """Network failures and server errors may clear on retry; other HTTP errors will not."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code == 429
    return True


def http_get(
    url: str,
    *,
    timeout_s: int = 60,
    headers: dict[str, str] | None = None,
    retries: int = 5,
) -> tuple[int, dict[str, Any], bytes]:
    """GET with exponential backoff (2, 4, 8, 16 s between attempts). Returns (status, headers, body)."""
    hdrs = {"User-Agent": "rb/0.1 (+https://example.invalid)"}
    if headers:
        hdrs.update(headers)
    # Ensure HTTPS requests work even in minimal environments.
    ctx = ssl.create_default_context(cafile=certifi.where()) if url.startswith("https://") else None

    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdrs, method="GET")
            with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
                return getattr(resp, "status", 200), dict(resp.headers.items()), resp.read()
        # OSError covers URLError, HTTPError, timeouts, and resets; HTTPException covers truncated bodies.
        except (OSError, http.client.HTTPException) as exc:
            if attempt == retries - 1 or not _retryable(exc):
                raise
            time.sleep(2 ** (attempt + 1))
    raise AssertionError("unreachable")
