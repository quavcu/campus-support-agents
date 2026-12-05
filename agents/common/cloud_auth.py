"""Shared helper: lets one of our services prove who it is when it calls another one.

On Cloud Run our helper agents and MCP servers are PRIVATE: Google rejects any
request that doesn't carry a valid "ID token". An ID token is a short-lived signed
note from Google saying "this request comes from service account X, meant for URL Y".
Cloud Run then checks that X has the "Cloud Run Invoker" role on that service.

On your own computer there's no Cloud Run, so these helpers simply add nothing.

(This folder has no __init__.py on purpose, so ADK's chat page doesn't list it as an agent.)
"""

import os  # Check environment variables.
import time  # Know when a saved token gets old.
from urllib.parse import urlparse  # Split a URL into its parts (scheme, host, path).

import google.auth.transport.requests  # Lets google-auth make HTTP requests to Google.
import google.oauth2.id_token  # Gets ID tokens from Google.
import httpx  # The HTTP library ADK uses for A2A calls.

# Cloud Run always sets K_SERVICE (the service's name). If it's missing, we're running locally.
ON_CLOUD_RUN = "K_SERVICE" in os.environ

# Saved tokens, so we don't ask Google for a new one on every single request.
# Key: audience URL. Value: (token, time we got it). Tokens last 1 hour; we renew after 50 min.
_cache: dict[str, tuple[str, float]] = {}


def _audience(url: str) -> str:
    """Turn any URL into just "https://host", which is what Cloud Run expects as the audience."""
    parts = urlparse(url)  # e.g. https://advising-123.us-east4.run.app/.well-known/agent-card.json
    return f"{parts.scheme}://{parts.hostname}"  # -> https://advising-123.us-east4.run.app


def id_token_headers(url: str) -> dict[str, str]:
    """Return the HTTP header that proves our identity to the service at `url`.

    Returns {} when running locally (no sign-in needed there).
    """
    if not ON_CLOUD_RUN:
        return {}
    audience = _audience(url)
    token, fetched_at = _cache.get(audience, ("", 0.0))  # Saved token, or an empty one.
    if time.time() - fetched_at > 50 * 60:  # Older than 50 minutes (or never fetched)?
        # Ask Cloud Run's built-in metadata server for a fresh token for this audience.
        token = google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), audience)
        _cache[audience] = (token, time.time())  # Save it with the current time.
    return {"Authorization": f"Bearer {token}"}  # Standard way to send a token in HTTP.


class GoogleIdTokenAuth(httpx.Auth):
    """Plug-in for httpx: adds the ID token header to every request it sends.

    The Coordinator gives this to its A2A client, so both the Agent Card download
    and every A2A message to a private helper are signed in.
    """

    def auth_flow(self, request):  # httpx calls this for each outgoing request.
        request.headers.update(id_token_headers(str(request.url)))  # Add the header (or nothing locally).
        yield request  # Send the request on its way.
